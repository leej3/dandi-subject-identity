"""Compute lookup estimates and replay sanitized metadata offline."""

import argparse
import csv
import json
from pathlib import Path

from .analysis import (
    SCENARIOS,
    by_dandiset,
    optimistic,
    read_histograms,
    required,
    sensitivity,
)
from .provenance import record
from .replay import replay
from .report import report

TABLES = {"sensitivity": sensitivity, "thresholds": required, "snapshot": optimistic}
BLOCKED = Path("results/returning-subjects/blocked.csv")
SAMPLE = Path("lookup/sample.json")


def write(path, rows):
    rows = list(rows)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--input",
        type=Path,
        default=BLOCKED,
        help="blocked.csv with adjacent snapshot.csv and paired.csv",
    )
    p.add_argument("--sample", type=Path, default=SAMPLE)
    p.add_argument("--output", type=Path)
    p.add_argument("--dandiset")
    p.add_argument("--scenario", choices=SCENARIOS)
    args = p.parse_args()
    subset = (
        args.scenario or args.dandiset or args.input != BLOCKED or args.sample != SAMPLE
    )
    out = args.output or Path("scratch" if subset else "results") / "lookup"
    snapshot = args.input.with_name("snapshot.csv")
    paired = args.input.with_name("paired.csv")
    if out.resolve() == snapshot.parent.resolve():
        p.error("Choose an output directory separate from the source tables")
    groups, by_draft = read_histograms(
        args.input, snapshot, paired, args.dandiset, args.scenario
    )
    if not any(groups.values()):
        p.error("No blocked repeats for these inputs")
    queries = list(replay(args.sample))
    out.mkdir(exist_ok=True, parents=True)
    outputs = [out / "drafts.csv"]
    write(outputs[0], by_dandiset(by_draft))
    for name, fn in TABLES.items():
        outputs.append(out / (name + ".csv"))
        write(
            outputs[-1],
            (row for case, hist in groups.items() for row in fn(case, hist)),
        )
    write(out / "api.csv", queries)
    report(out)
    meta = record(
        "pixi run --locked lookup --input BLOCKED --sample SAMPLE --output DIR",
        ["__main__.py", "analysis.py", "replay.py", "report.py"],
        [args.input, snapshot, paired, args.sample],
        [*outputs, out / "api.csv", out / "README.md"],
        dict(dandiset=args.dandiset, scenario=args.scenario, order="primary"),
    )
    (out / "provenance.json").write_text(
        json.dumps(meta, sort_keys=True, indent=2) + "\n"
    )
    print("lookup →", out)


if __name__ == "__main__":
    main()
