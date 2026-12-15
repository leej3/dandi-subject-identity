"""Replay the revised CLI's actual label routine on archived ID proxies, offline."""

import argparse
from collections import Counter, defaultdict
import gzip
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from audit.model import observed, decide, score, Decision
from audit.common import FIXTURE, sha, write_csv
from experiments.support import SCRATCH, isolate
from .pin import stage, verify, ORGANIZE


def raw_data(draft, assets):
    from dandi.organize import _get_entities

    names = {0: ""}
    roots = {}
    rows = []
    for a in assets:
        path = a["path"]
        if path.startswith("sub-") and "/" in path and path.split("/")[0][4:]:
            roots[path.split("/")[0][4:]] = None
        if not path.endswith(".nwb"):
            continue
        ids = [
            str(v["identifier"])
            for v in a.get("wasAttributedTo") or []
            if v.get("schemaKey") == "Participant" and v.get("identifier")
        ]
        sessions = [
            v.get("identifier")
            for v in a.get("wasGeneratedBy") or []
            if v.get("schemaKey") == "Session"
        ]
        sid = ids[0] if len(ids) == 1 else ""
        ses = str(sessions[0] or "") if len(sessions) == 1 else ""
        entities = _get_entities(path.split("/")[-1])
        record = draft["records"][len(rows)]
        for t, v in zip(
            record[:5],
            (
                sid,
                ses,
                path.split("/")[0][4:] if record[2] else "",
                entities.get("sub", ""),
                entities.get("ses", ""),
            ),
        ):
            if names.setdefault(t, v) != v:
                raise ValueError("Broken token alignment")
        rows.append(dict(subject_id=sid, session_id=ses, path=str(len(rows))))
    assert len(rows) == len(draft["records"])
    for k, name in zip(draft["roots"], roots, strict=True):
        assert names.setdefault(k, name) == name
    value = "TrialSession0"
    while value in names.values():
        value += "X"
    names[draft["sessions"][0]] = value
    return names, rows


def measure(i, draft, assets, totals, decisions):
    from dandi.organize import _assign_labels, OrganizeImpossibleError, _sanitize_label

    names, raw = raw_data(draft, assets)
    layout, records = observed(draft)
    roots = [k for k, r in records.items() if r.folder and r.subject]
    if not roots:
        return
    # Batch mode uses all input rows. Only identifiers are supplied.
    batch = [raw[k].copy() for k in roots]
    try:
        _assign_labels(batch, {})
        outcome = "accepted"
    except OrganizeImpossibleError:
        outcome = "refused"
    totals[i, "root-batch", "batch", outcome, 0, 0] += 1

    by_name = {v: k for k, v in names.items()}
    path_index = defaultdict(list)
    for scope, label in layout.paths:
        path_index[scope].append(label)

    def visible(scope):
        return {
            names[k]: layout.paths[scope, k]
            for k in path_index[scope]
            if (scope, k) in layout.paths
        }

    # Only one subject and session value occur per holdout. All other entity
    # scopes are invisible to this call, so exclude them to bound CPU cost.
    ids = defaultdict(list)
    by_person = defaultdict(list)
    for k, r in records.items():
        if r.subject:
            by_person[r.subject].append(k)
            if r.folder:
                ids[r.folder, r.subject].append(k)
    groups = Counter(folder for folder, _ in ids)
    for (folder, sub), keys in ids.items():
        ordered = (
            sorted(keys, key=lambda k: records[k].rank)
            if all(records[k].rank for k in keys)
            else keys
        )
        trials = [("new-session", "primary", [], draft["sessions"][0])]
        if groups[folder] > 1:
            trials.append(("mixed-arrival", "primary", by_person[sub], 0))
        if len(keys) > 1:
            sessions = {records[k].session for k in keys}
            for order, latest in (("primary", ordered[-1]), ("reverse", ordered[0])):
                old_session = records[latest].session
                trials.append(("recording", order, [latest], old_session))
                if (
                    len(by_person[sub]) == len(keys)
                    and 0 not in sessions
                    and len(sessions) > 1
                ):
                    trials.append(
                        (
                            "session",
                            order,
                            [k for k in keys if records[k].session == old_session],
                            old_session,
                        )
                    )

        for scenario, order, held, ses in trials:
            returning = scenario != "mixed-arrival"
            for k in held:
                layout.update(k, records[k], remove=True)
            release = score(
                layout, records, sub, decide(layout, sub, ses, "release"), returning
            )
            previous = decide(layout, sub, ses, "proposal")
            # Only spelling aliases and case variants can influence this single ID.
            # Include all paths for every such label, even when its set is empty.
            plus, old, *_ = layout.labels[sub]
            potential = {plus, old}.union(layout.aliases.get((0, plus), ()))
            relevant = set().union(
                *(layout.folded.get((0, layout.labels[k].fold), ()) for k in potential)
            )
            subjects = {names[k]: layout.paths[0, k] for k in relevant}
            existing = {("sub", None): subjects}
            for label in subjects:
                if _sanitize_label(label) == _sanitize_label(names[sub]):
                    existing["ses", label] = visible(by_name[label])
            outcomes = []
            for supply in ("none", "readable", "optimistic"):
                calls = []

                def lookup(key):
                    calls.append(key)
                    if supply == "none" or (
                        supply == "optimistic" and not records[key].archive
                    ):
                        return {}
                    return raw[key]

                # One input stands for the held group with identical IDs and session.
                inputs = [
                    dict(subject_id=names[sub], session_id=names[ses], path="incoming")
                ]
                try:
                    _assign_labels(inputs, existing, lookup)
                    label = by_name.get(inputs[0]["subject_id"], -1)
                    result = score(layout, records, sub, Decision(label, 0), returning)
                except OrganizeImpossibleError:
                    result = "blocked" if returning else "refused"
                if set(held).intersection(calls) or len(set(calls)) != len(calls):
                    raise ValueError("Held evidence leaked or duplicate lookup")
                outcomes.append(result)
                if (
                    order == "primary"
                    and release == "reuse"
                    and previous.reason == "evidence"
                ):
                    totals[
                        i, scenario, supply, result, len(previous.files), len(calls)
                    ] += 1
            decisions[i, scenario, order, release, *outcomes] += 1
            for k in held:
                layout.update(k, records[k])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cli", type=Path, required=True)
    p.add_argument("--manifests", type=Path, required=True)
    p.add_argument("--out", type=Path, default=SCRATCH / "native")
    args = p.parse_args()
    if not __debug__:
        p.error("Enable assertions")
    if not os.environ.get("NATIVE_IDENTITY_WORKER"):
        source = stage(args.cli)["proposal"]
        with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp:
            env = isolate(Path(tmp) / "home")
            env.update(PYTHONPATH=str(source), NATIVE_IDENTITY_WORKER="1")
            subprocess.run(
                [sys.executable, "-m", "followup.native", *sys.argv[1:]],
                env=env,
                check=True,
            )
        return
    import dandi.organize

    assert sha(dandi.organize.__file__) == ORGANIZE
    logging.disable(logging.CRITICAL)
    totals, decisions = Counter(), Counter()
    index = json.loads(Path("data/index.json").read_text())
    with gzip.open(FIXTURE) as f:
        for i, draft in map(json.loads, f):
            if not draft["records"]:
                continue
            manifest = args.manifests / (i + ".json")
            if sha(manifest) != index[i][1]:
                raise ValueError("Manifest mismatch")
            assets = json.loads(manifest.read_bytes())
            assert len(assets) == index[i][0]
            measure(i, draft, assets, totals, decisions)
    args.out.mkdir(exist_ok=True, parents=True)
    path = args.out / "native.csv"
    write_csv(
        path,
        "dandiset scenario evidence outcome required calls trials",
        ([*k, n] for k, n in sorted(totals.items())),
    )
    pairs = args.out / "decisions.csv"
    write_csv(
        pairs,
        "dandiset scenario order release none readable optimistic trials",
        ([*k, n] for k, n in sorted(decisions.items())),
    )
    meta = dict(
        command="python -m followup.native --manifests DIR --cli CLI --out OUT",
        pin=verify(args.cli),
        inputs={
            str(k): sha(k)
            for k in (
                FIXTURE,
                "data/index.json",
                "audit/model.py",
                "audit/common.py",
                "lookup/__init__.py",
                "experiments/pixi.lock",
                "experiments/support.py",
                "followup/pin.py",
                "followup/native.py",
            )
        },
        outputs={path.name: sha(path), pairs.name: sha(pairs)},
        seed=0,
        python=sys.version.split()[0],
    )
    (args.out / "provenance.json").write_text(
        json.dumps(meta, sort_keys=True, indent=2) + "\n"
    )
    print(
        3 * sum(decisions.values())
        + sum(n for key, n in totals.items() if key[1] == "root-batch"),
        "actual label calls with modeled evidence",
    )


if __name__ == "__main__":
    main()
