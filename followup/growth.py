"""Exercise actual revised label assignment on the ordinary growth sequences."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
import csv
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from audit.common import sha, write_csv
from experiments.support import SCRATCH, isolate
from followup.pin import ORGANIZE, stage, verify

OLD = Path("results/new-dandisets")
OUT = Path("followup/results/growth")
COMMAND = (
    "pixi run --manifest-path experiments/pixi.toml --locked python -m followup.growth"
)
STEPS = ("ordinary-first", "ordinary-repeat", "ordinary-session")


def ordinary(assets):
    from dandi.organize import _sanitize_label, _legacy_sanitize_label

    distinct = {}
    for asset in assets:
        if asset["path"].endswith(".nwb"):
            people = [
                str(p["identifier"])
                for p in asset.get("wasAttributedTo") or []
                if p.get("schemaKey") == "Participant" and p.get("identifier")
            ]
            if len(people) == 1:
                distinct[people[0]] = None
    # Exclude both sides of every collision, including across the two spellings.
    keys = {
        s: {_sanitize_label(s).lower(), _legacy_sanitize_label(s).lower()}
        for s in distinct
    }
    counts = Counter(k for names in keys.values() for k in names)
    return [s for s, names in keys.items() if all(counts[k] == 1 for k in names)]


def replay(i, order, subjects, transitions, batches):
    from dandi.organize import _assign_labels, OrganizeImpossibleError, _sanitize_label

    rows = [
        dict(subject_id=s, session_id=f"TrialSession{int(n == 2)}", path=str((n, j)))
        for n in range(3)
        for j, s in enumerate(subjects)
    ]
    together = [r.copy() for r in rows]
    _assign_labels(together, {})
    if len({r["subject_id"].lower() for r in together}) != len(subjects):
        raise ValueError("Unexpected batch collision")
    outcomes = defaultdict(list)
    for evidence in ("none", "readable"):
        records = {}
        existing = defaultdict(dict)
        written = 0
        for ordinal, (source, batch) in enumerate(zip(rows, together, strict=True)):
            k, j = divmod(ordinal, len(subjects))
            candidate = _sanitize_label(source["subject_id"])
            # Fresh layouts use only proposed spellings. The admission rule
            # excludes every other subject that could affect this decision.
            scope = existing[candidate]
            calls = []

            def lookup(key):
                if key not in records or key in calls:
                    raise ValueError("Forward or duplicate evidence request")
                calls.append(key)
                return records[key] if evidence == "readable" else {}

            row = source.copy()
            try:
                _assign_labels([row], scope, lookup)
            except OrganizeImpossibleError:
                outcome = "blocked" if k else "refused"
            else:
                label, session = row["subject_id"], row["session_id"]
                if label != candidate or row != batch:
                    raise ValueError("Incremental and collective placements differ")
                path = ordinal
                scope.setdefault(("sub", None), {}).setdefault(label, set()).add(path)
                scope.setdefault(("ses", label), {}).setdefault(session, set()).add(
                    path
                )
                records[path] = source
                written += 1
                outcome = "reuse" if k else "separate"
            outcomes[k, j].append((outcome, len(calls)))
        batches.append(
            [
                i,
                order,
                evidence,
                len(rows),
                len(subjects),
                written,
                int(written == len(rows)),
            ]
        )
    for (k, _), ((a, n), (b, m)) in outcomes.items():
        transitions[i, STEPS[k], order, a, b, n, m] += 1


def capture(args):
    import dandi.organize

    if sha(dandi.organize.__file__) != ORGANIZE:
        raise ValueError("Unexpected organizer")
    logging.disable(logging.CRITICAL)
    transitions, batches = Counter(), []
    inventory = json.loads(Path("data/index.json").read_text())
    with open("results/public-drafts.csv") as f:
        ids = [row["dandiset"] for row in csv.DictReader(f) if int(row["nwb"])]
    for i in ids:
        path = args.manifests / (i + ".json")
        if sha(path) != inventory[i][1]:
            raise ValueError("Manifest hash mismatch")
        assets = json.loads(path.read_bytes())
        if len(assets) != inventory[i][0]:
            raise ValueError("Manifest count mismatch")
        subjects = ordinary(assets)
        del assets
        if subjects:
            replay(i, "primary", subjects, transitions, batches)
            replay(i, "reverse", subjects[::-1], transitions, batches)
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    write_csv(
        out / "paired.csv",
        "dandiset scenario order none readable none_calls readable_calls trials",
        ([*key, n] for key, n in sorted(transitions.items())),
    )
    write_csv(
        out / "batches.csv",
        "dandiset order evidence files subjects written consistent",
        batches,
    )
    (out / "README.md").write_text(compare(out))
    meta = dict(
        command=COMMAND + " --cli CLI --manifests DIR --out OUT",
        pin=verify(args.cli),
        seed=None,
        order="manifest then reversed",
        python=sys.version.split()[0],
        manifests_checked=len(ids),
        inputs={
            str(name): sha(name)
            for name in (
                "data/index.json",
                "results/public-drafts.csv",
                "audit/common.py",
                "experiments/pixi.lock",
                "experiments/pixi.toml",
                "experiments/support.py",
                "followup/pin.py",
                "followup/growth.py",
                OLD / "paired.csv",
                OLD / "batches.csv",
            )
        },
        outputs={
            name: sha(out / name) for name in ("paired.csv", "batches.csv", "README.md")
        },
    )
    (out / "provenance.json").write_text(
        json.dumps(meta, sort_keys=True, indent=2) + "\n"
    )


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def compare(out):
    def key(row, first, second):
        return row["dandiset"], row["scenario"], row["order"], row[first], row[second]

    expected = Counter()
    for row in read(OLD / "paired.csv"):
        if row["scenario"] in STEPS:
            expected[key(row, "proposal", "complete")] += int(row["trials"])
    actual = Counter()
    for row in read(out / "paired.csv"):
        actual[key(row, "none", "readable")] += int(row["trials"])
    if expected != actual:
        raise ValueError("Different per-draft outcomes from the historical comparison")
    prior = {
        (
            r["dandiset"],
            r["order"],
            {"proposal": "none", "complete": "readable"}[r["policy"]],
        ): r
        for r in read(OLD / "batches.csv")
        if r["scenario"] == "ordinary-batch" and r["policy"] in ("proposal", "complete")
    }
    totals = Counter()
    for r in read(out / "batches.csv"):
        old = prior.pop((r["dandiset"], r["order"], r["evidence"]))
        if any(old[f] != r[f] for f in ("files", "subjects", "written", "consistent")):
            raise ValueError("Different agreement with batch placement")
        if r["order"] == "primary":
            totals[r["evidence"]] += int(r["consistent"])
            if r["evidence"] == "none":
                totals["drafts"] += 1
                totals["subjects"] += int(r["subjects"])
    if prior:
        raise ValueError("Missing batch results")
    restored = Counter()
    for (_, step, order, a, b), n in actual.items():
        if order == "primary" and a == "blocked" and b == "reuse":
            restored[step] += n
    return f"""# Can the revised CLI reuse a subject as a new Dandiset grows?

The real label assignment routine reproduced the earlier proposal and complete-evidence model for every ordinary draft, stage and order.
Among {totals["subjects"]:,} simulated subjects in {totals["drafts"]:,} drafts, making all earlier metadata readable restored {restored[STEPS[1]]:,} blocked same-session repeats and {restored[STEPS[2]]:,} blocked new sessions.
These stages reuse the same subjects and should be read separately.
Incremental placement matched the complete batch in {totals["none"]:,} drafts without lookup evidence and {totals["readable"]:,} with readable metadata.

Each draft starts empty.
Use one unambiguous Participant field per NWB file as the recorded ID proxy and exclude both sides of any case-insensitive label conflict under either spelling.
Replay a first file, a second in the same session and one in a new session, using two synthetic session IDs and distinct path tokens.
The callback can return only metadata for earlier accepted recordings.
Only the candidate subject and its sessions need to enter each incremental call because no other retained label can match.
A separate batch call checks every subject together.
Counts above use manifest order, with reverse order as a sensitivity check.
This models metadata availability and tests actual label assignment only.
It cannot establish biological identity, historical cache hits or final filenames.

[Paired outcomes and callback counts](paired.csv) · [Batch agreement](batches.csv) · [Provenance](provenance.json)

Rebuild from the pinned private checkout and retained manifests, or verify the saved tables offline.

```sh
{COMMAND} --cli "$PROPOSAL" --manifests "$MANIFESTS" --out scratch/growth
pixi run --locked python -m followup.growth --verify
```
"""


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument("--verify", action="store_true")
    p.add_argument("--out", type=Path)
    p.add_argument("--manifests", type=Path)
    p.add_argument("--cli", type=Path)
    args = p.parse_args()
    if args.verify:
        out = args.out or OUT
        meta = json.loads((out / "provenance.json").read_text())
        for base, group in ((Path("."), "inputs"), (out, "outputs")):
            for name, value in meta[group].items():
                if sha(base / name) != value:
                    raise ValueError(f"Changed {name}")
        if compare(out) != (out / "README.md").read_text():
            raise ValueError("Different growth interpretation")
        print("Verified both orders of all ordinary growth sequences")
        return
    if not args.cli or not args.manifests:
        p.error("Supply --cli and --manifests to rebuild")
    args.out = args.out or SCRATCH / "growth"
    if os.environ.get("GROWTH_REPLAY_WORKER"):
        capture(args)
        return
    source = stage(args.cli)["proposal"]
    with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp:
        env = dict(
            isolate(Path(tmp) / "home"),
            PYTHONPATH=str(source),
            GROWTH_REPLAY_WORKER="1",
        )
        subprocess.run(
            [sys.executable, "-m", "followup.growth", *sys.argv[1:]],
            env=env,
            check=True,
        )


if __name__ == "__main__":
    main()
