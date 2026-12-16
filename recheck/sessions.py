"""Challenge the additional session checks on a defined subset of recording holdouts."""

import argparse
from collections import defaultdict, Counter
import csv
import gzip
import json
import logging
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from audit.common import FIXTURE, sha, write_csv
from experiments.support import isolate, SCRATCH
from followup import native
from recheck.pin import stage, ORGANIZE, PREVIOUS


def run(args):
    import dandi.organize as org

    assert sha(org.__file__) == (
        ORGANIZE if args.arm == "proposal" else PREVIOUS["dandi/organize.py"]
    )
    logging.disable(logging.CRITICAL)
    # Select by paired outcome, independent of the subsequent challenge.
    flags = defaultdict(list)

    def rows(arm):
        with gzip.open(args.results / arm / "ordered.csv.gz", "rt") as f:
            yield from csv.DictReader(f)

    for a, b in zip(rows("prior"), rows("native"), strict=True):
        assert all(a[k] == b[k] for k in ("dandiset", "scenario", "order", "release"))
        eligible = (
            a["scenario"] == "recording"
            and a["order"] == "primary"
            and a["none"] == "reuse"
            and b["none"] == "blocked"
        )
        flags[a["dandiset"]].append((a, eligible))
    assign = org._assign_labels
    totals = Counter()
    index = json.loads(Path("data/index.json").read_bytes())
    with gzip.open(FIXTURE) as file:
        for i, draft in map(json.loads, file):
            if not any(b for a, b in flags[i]):
                continue
            path = args.manifests / (i + ".json")
            assert sha(path) == index[i][1]
            assets = json.loads(path.read_bytes())
            assert len(assets) == index[i][0]
            idx = 0

            def challenge(rows, existing, lookup=None):
                nonlocal idx
                if lookup is None:
                    return assign(rows, existing)
                trial, arm = divmod(idx, 3)
                idx += 1
                expected, selected = flags[i][trial]
                original = rows[0].copy()
                assign(rows, existing, lookup)
                if not selected or arm != 1:
                    return
                assert expected["session_readable"] == "match"
                session = original["session_id"]
                s = rows[0]["session_id"]
                subject = rows[0]["subject_id"]
                paths = existing["ses", subject][s]
                assert paths and all(raw[k]["session_id"] == session for k in paths)
                changed = None
                for j, ch in enumerate(session):
                    if ch.isascii() and ch.isalnum():
                        continue
                    candidate = (
                        session[:j] + ("_" if ch == "-" else "-") + session[j + 1 :]
                    )
                    if org._sanitize_label(candidate) == org._sanitize_label(
                        session
                    ) and org._legacy_sanitize_label(
                        candidate
                    ) == org._legacy_sanitize_label(session):
                        changed = candidate
                        break
                if changed is None:
                    totals[i, "no-alternative"] += 1
                    return
                assert changed != session
                modified = dict(original, session_id=changed)
                # The holdout has already been removed from the supplied index.
                # Return evidence only for files still present.
                live = {
                    k
                    for labels in existing.values()
                    for keys in labels.values()
                    for k in keys
                }

                def available(k):
                    assert k in live
                    return raw[k]

                try:
                    assign([modified], existing, available)
                    outcome = (
                        "wrong-session"
                        if (modified["subject_id"], modified["session_id"])
                        == (subject, s)
                        else "other-label"
                    )
                except org.OrganizeImpossibleError as exc:
                    assert "session_id" in str(exc)
                    outcome = "refused"
                totals[i, outcome] += 1

            _, raw = native.raw_data(draft, assets)
            with patch.object(org, "_assign_labels", challenge):
                native.measure(i, draft, assets, Counter(), Counter())
            assert idx == len(flags[i]) * 3
    assert sum(totals.values()) == 596
    write_csv(
        args.out / (args.arm + ".csv"),
        "dandiset outcome trials",
        ((*key, n) for key, n in sorted(totals.items())),
    )
    print(
        args.arm,
        Counter(
            {s: sum(n for (_, k), n in totals.items() if k == s) for _, s in totals}
        ),
    )


def coverage(args):
    # Independent scan for the dotted prefix condition in the edge controls.
    counts = Counter()
    index = json.loads(Path("data/index.json").read_bytes())
    assert len(index) == 982
    for i, (n, h) in index.items():
        path = args.manifests / (i + ".json")
        assert sha(path) == h
        assets = json.loads(path.read_bytes())
        assert len(assets) == n
        counts[i, "assets"] = n
        for asset in assets:
            p = asset["path"]
            if not p.endswith(".nwb"):
                continue
            counts[i, "nwb"] += 1
            if not p.startswith("sub-") or p.count("/") != 1:
                continue
            counts[i, "direct"] += 1
            folder, name = p.split("/")
            if "." in folder:
                counts[i, "dotted_folder"] += 1
            m = re.search(r"(?:^|_)ses-([^_]+)", name[:-4])
            if m and "." in name[: m.start()]:
                counts[i, "dot_before_session"] += 1
                if re.search("[^A-Za-z0-9]", m[1]):
                    counts[i, "ambiguous"] += 1
                    if "." in folder:
                        counts[i, "both"] += 1
        del assets
    keys = "assets nwb direct dotted_folder dot_before_session ambiguous both".split()
    write_csv(
        args.out / "coverage.csv",
        "dandiset " + " ".join(keys),
        ([i, *(counts[i, k] for k in keys)] for i in sorted(index)),
    )
    print({k: sum(counts[i, k] for i in index) for k in keys})


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for k in ["cli", "out", "results", "manifests"]:
        p.add_argument("--" + k, type=Path, required=True)
    p.add_argument("--arm")
    args = p.parse_args()
    if args.arm:
        run(args)
    else:
        args.out.mkdir(parents=True)
        code = stage(args.cli)
        for arm in ["prior", "proposal"]:
            with TemporaryDirectory(dir=SCRATCH) as tmp:
                subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "recheck.sessions",
                        *sys.argv[1:],
                        "--arm",
                        arm,
                    ],
                    env=dict(isolate(Path(tmp) / "home"), PYTHONPATH=str(code[arm])),
                    check=True,
                )
        coverage(args)
