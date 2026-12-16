"""Run the organizer on one frozen draft at a time in an isolated CLI process."""

from collections import Counter, defaultdict
from contextlib import nullcontext
import csv
import gzip
import json
import logging
from pathlib import Path
import sys
from unittest.mock import patch

from followup import arrivals, growth, native
from precision.policy.__main__ import cases
from regression.manifest.__main__ import parse


def deny_network(event, args):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
        raise RuntimeError("This replay must stay offline")


def reason(exc):
    """Keep naming collisions separate from comparisons with earlier IDs."""
    if hasattr(exc, "finding"):
        assert exc.finding in ("conflict", "unverified")
        assert exc.context in ("plain", "ambiguous")
        return exc.finding, exc.context
    if str(exc).startswith("Distinct values would not"):
        return "collision"
    if str(exc).startswith("Cannot match"):
        return "alias"
    return "unclassified"


def challenge_groups():
    """Freeze the same 596 holdouts as recheck.sessions before testing either CLI."""
    flags = defaultdict(list)
    root = Path("recheck/results")
    with (
        gzip.open(root / "prior/ordered.csv.gz", "rt") as a,
        gzip.open(root / "native/ordered.csv.gz", "rt") as b,
    ):
        for old, revised in zip(csv.DictReader(a), csv.DictReader(b), strict=True):
            key = tuple(old[k] for k in ("dandiset", "scenario", "order", "release"))
            assert key == tuple(
                revised[k] for k in ("dandiset", "scenario", "order", "release")
            )
            selected = (
                key[1:3] == ("recording", "primary")
                and old["none"] == "reuse"
                and revised["none"] == "blocked"
            )
            flags[key[0]].append((key, selected))
    return flags


def alternate(org, value):
    """Change a session ID while preserving both possible spellings."""
    for idx, ch in enumerate(value):
        if ch.isascii() and ch.isalnum():
            continue
        candidate = value[:idx] + ("_" if ch == "-" else "-") + value[idx + 1 :]
        if all(
            f(candidate) == f(value)
            for f in (org._sanitize_label, org._legacy_sanitize_label)
        ):
            return candidate
    raise ValueError("No alternative session ID")


def session_status(row, original, existing, raw):
    label = row["session_id"]
    paths = existing.get(("ses", row["subject_id"]), {}).get(label, ())
    earlier = {raw[k]["session_id"] for k in paths}
    if not label or not earlier:
        return "unused"
    if earlier - {"", original}:
        return "mixed" if original in earlier else "wrong"
    return "unknown" if "" in earlier else "match"


def returning(org, i, draft, names, raw, flags, emit):
    """Reuse the exact holdouts, scoring and evidence masks of followup.native."""
    assign = org._assign_labels
    observed = []
    completed = 0

    def observe(rows, existing, lookup=None):
        if lookup is None:
            return assign(rows, existing)
        incoming = rows[0].copy()
        calls = []

        def counted(k):
            calls.append(k)
            return lookup(k)

        selected = len(observed) == 1 and flags[completed][1]
        if selected:
            # Use an independent callback for the challenge. The regular trial
            # enforces one lookup per earlier recording per invocation.
            other = alternate(org, incoming["session_id"])
            changed = dict(incoming, session_id=other)
            checked = set()

            live = {
                k
                for labels in existing.values()
                for keys in labels.values()
                for k in keys
            }

            def available(k):
                assert k in live and k not in checked
                checked.add(k)
                return raw[k]

            try:
                assign([changed], existing, available)
            except org.OrganizeImpossibleError as exc:
                result, why = "refused", reason(exc)
            else:
                status = session_status(changed, other, existing, raw)
                result, why = (
                    (
                        "wrong-session"
                        if status in ("wrong", "mixed")
                        else "other-label"
                    ),
                    "-",
                )
            emit(
                "challenge",
                "recording",
                "primary",
                "readable",
                result,
                why,
                len(checked),
            )

        try:
            assign(rows, existing, counted)
        except org.OrganizeImpossibleError as exc:
            observed.append((reason(exc), len(calls), "stopped"))
            raise
        else:
            status = session_status(rows[0], incoming["session_id"], existing, raw)
            if selected:
                assert status == "match"
            observed.append(("-", len(calls), status))

    class Decisions(Counter):
        def __setitem__(self, key, value):
            nonlocal completed
            assert flags[completed][0] == key[:4]
            for mode, result, (why, calls, session) in zip(
                ("none", "readable", "optimistic"), key[4:], observed, strict=True
            ):
                emit("subject", key[1], key[2], mode, result, why, calls)
                emit("session", key[1], key[2], mode, session)
            observed.clear()
            completed += 1
            super().__setitem__(key, value)

    totals = Counter()
    # The stream has already verified the correspondence between the tokens
    # and the original identifiers, including the CLI's filename parser.
    with (
        patch.object(native, "raw_data", return_value=(dict(enumerate(names)), raw)),
        patch.object(org, "_assign_labels", observe),
    ):
        native.measure(i, draft, None, totals, Decisions())
    assert completed == len(flags) and not observed
    for (_, scenario, _, outcome, _, _), count in totals.items():
        if scenario == "root-batch":
            assert count == 1
            emit(
                "layout",
                scenario,
                "batch",
                "batch",
                outcome,
                "collision" if outcome == "refused" else "-",
            )


def additions(org, i, draft, names, files, emit):
    """Retain the historical arrival and growth checks and record refusal reasons."""
    assign = org._assign_labels
    trace = []

    def observe(rows, existing, lookup=None):
        if lookup is None:
            return assign(rows, existing)
        try:
            assign(rows, existing, lookup)
        except org.OrganizeImpossibleError as exc:
            trace.append(reason(exc))
            raise
        trace.append("-")

    with patch.object(org, "_assign_labels", observe):
        for _, name, order, mode, outcome, calls in arrivals.simulate(i, draft, names):
            why = "-" if outcome == "skipped" else trace.pop()
            assert not trace
            emit("arrival", name, order, mode, outcome, why, calls)

        subjects = growth.ordinary(
            {
                "path": file,
                "wasAttributedTo": [
                    {"schemaKey": "Participant", "identifier": names[row[0]]}
                ],
            }
            for file, row in zip(files, draft["records"], strict=True)
        )
        if not subjects:
            return
        for order, people in (("primary", subjects), ("reverse", subjects[::-1])):
            batches = []

            class Transitions(Counter):
                def __setitem__(self, key, value):
                    _, name, sequence, a, b, n, m = key
                    idx = self.total_count
                    assert name == growth.STEPS[idx // len(people)]
                    emit("growth", name, sequence, "none", a, trace[idx], n)
                    emit(
                        "growth",
                        name,
                        sequence,
                        "readable",
                        b,
                        trace[idx + 3 * len(people)],
                        m,
                    )
                    self.total_count += 1
                    super().__setitem__(key, value)

                total_count = 0

            growth.replay(i, order, people, Transitions(), batches)
            assert len(trace) == 6 * len(people)
            trace.clear()
            for _, _, mode, _, _, _, complete in batches:
                emit(
                    "growth",
                    "batch",
                    order,
                    mode,
                    "consistent" if complete else "incomplete",
                )


def occupied(org, draft, names, files, raw, emit, final):
    """Use the actual path validator and filename generator on occupied folders."""
    labels = defaultdict(dict)
    for key in draft["roots"]:
        labels["sub", None][names[key]] = set()
    paths, unknown = {}, set()
    for k, (row, name) in enumerate(zip(draft["records"], files, strict=True)):
        if not row[2]:
            continue
        label = names[row[2]]
        path = Path("sub-" + label, name)
        assert path not in paths
        paths[path] = k
        if not row[0]:
            unknown.add(row[2])
        org._register_recording(labels, label, path)
        assert path in labels["sub", None][label]
        # The reusable holdout model indexes the parent plus any registered
        # subject token. Let this CLI decide whether to include a second label.
        if row[3] and row[3] != row[2]:
            registered = path in labels["sub", None].get(names[row[3]], ())
            emit(
                "layout",
                "membership",
                "direct",
                "path",
                "parent-and-filename" if registered else "parent-only",
            )
            if not registered:
                row[3] = 0
        if row[5] == "bids":
            state = "excluded"
        else:
            checks = org.validate_organized_path(str(path), path, Path("."))
            if any(c.id == "DANDI.NON_BIDS_LABEL" for c in checks):
                emit("layout", "spelling", "direct", "readable", "hint")
            if any(c.id != "DANDI.NON_BIDS_LABEL" for c in checks):
                state = "path-error"
            else:
                warnings = org.validate_organized_path_metadata(
                    str(path), raw[k], path, Path(".")
                )
                state = (
                    "+".join(sorted(w.id.split("_")[-2].lower() for w in warnings))
                    or "clear"
                )
        emit("layout", "validation", "direct", "readable", state)
    selected = {folder: "mismatch" for folder, *_ in cases(draft, names)}
    assert not unknown.intersection(selected)
    selected.update({folder: "missing" for folder in unknown})
    for folder, scenario in sorted(selected.items()):
        label = names[folder]
        assert label.isascii() and label.isalnum()
        for naming, setting in (
            ("default", None),
            ("required-session", None),
            ("required-session", "unverified"),
            ("required-session", "conflict"),
        ):
            required = [] if naming == "default" else ["session_id"]
            # Repeat the original control under the same naming rule.
            opts = {}
            if setting and final:
                opts["identity_checks"] = (("plain", setting, "warn"),)
            for mode in ("none", "readable"):
                incoming = dict(
                    path="incoming.nwb",
                    subject_id=label,
                    session_id=names[draft["sessions"][0]],
                )
                calls = set()

                def lookup(path):
                    assert path not in calls
                    calls.add(path)
                    return raw[paths[path]] if mode == "readable" else {}

                warning = (
                    patch.object(logging.getLogger("dandi.support.identity"), "warning")
                    if opts
                    else nullcontext()
                )
                with warning as log:
                    try:
                        (item,) = org.create_unique_filenames_from_metadata(
                            [incoming],
                            required_fields=required,
                            existing_labels=labels,
                            lookup=lookup,
                            **opts,
                        )
                    except org.OrganizeImpossibleError as exc:
                        result, why = "refused", reason(exc)
                    else:
                        target = Path(item["dandi_path"])
                        assert target.parent == Path("sub-" + label)
                        result = "occupied-filename" if target in paths else "available"
                        why = "-"
                if log and log.called:
                    log.assert_called_once()
                    warning_error = log.call_args.args[-1]
                    assert reason(warning_error) == (setting, "plain")
                    assert warning_error.path in calls and result == "available"
                    why = ("warn-" + setting, "plain")
                kind = "warn-" + setting if setting else "alphanumeric"
                emit(kind, scenario, naming, mode, result, why, len(calls))


def worker(source, output):
    sys.addaudithook(deny_network)
    logging.disable(logging.CRITICAL)
    import dandi.organize as org

    assert Path(org.__file__).resolve() == source / "dandi/organize.py"
    flags = challenge_groups()
    with output.open("x", newline="") as target:
        writer = csv.writer(target, lineterminator="\n")
        for line in sys.stdin:
            i, draft, names, files = json.loads(line)
            if not files:
                continue

            def emit(kind, scenario, order, mode, outcome, why="-", calls=0):
                finding, context = why if isinstance(why, tuple) else (why, "-")
                writer.writerow(
                    (i, kind, scenario, order, mode, outcome, finding, context, calls)
                )

            parse(draft, names, files, "proposal")
            raw = [
                dict(subject_id=names[r[0]], session_id=names[r[1]], path=str(k))
                for k, r in enumerate(draft["records"])
            ]
            occupied(org, draft, names, files, raw, emit, source.name == "final")
            returning(org, i, draft, names, raw, flags.pop(i, []), emit)
            additions(org, i, draft, names, files, emit)
    assert not flags


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    worker(*map(Path, sys.argv[1:]))
