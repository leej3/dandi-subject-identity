"""Independent, deterministic workflow entry point."""

import argparse
from collections import Counter
import gzip
from importlib import import_module
import json
from pathlib import Path

from .common import FIXTURE, WORKFLOWS, record, write_csv
from .tally import Tally, COUNTS

MODULES = dict(zip(WORKFLOWS, ("existing", "returning", "new", "growth")))


def write_tables(out, tally):
    write_csv(
        out / "counts.csv",
        "dandiset scenario order policy " + " ".join(COUNTS),
        tally.rows(),
    )
    write_csv(
        out / "paired.csv",
        "dandiset scenario order release pr proposal complete check_all trials",
        ([*key, n] for key, n in sorted(tally.transitions.items())),
    )
    blocked = Counter()
    for key, n in tally.snapshot.items():
        blocked[key[:-2]] += n
    columns = "dandiset scenario order files eligible "
    write_csv(
        out / "blocked.csv",
        columns + "count",
        ([*k, n] for k, n in sorted(blocked.items())),
    )
    write_csv(
        out / "snapshot.csv",
        columns + "archive_files count check",
        ([*k[:-1], n, k[-1]] for k, n in sorted(tally.snapshot.items())),
    )
    write_csv(
        out / "availability.csv",
        "scenario order strategy blocked expected_recovered",
        (
            [*k, c["blocked"], round(c["recovered"], 4)]
            for k, c in sorted(tally.lookup.items())
        ),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workflow", choices=WORKFLOWS)
    parser.add_argument("--dandiset", action="append", default=[])
    parser.add_argument("--scenario")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--cases", type=Path)
    args = parser.parse_args()
    name = args.workflow
    module = import_module("audit." + MODULES[name])
    tally = Tally(args.scenario)
    subset = args.scenario or args.dandiset or args.cases
    out = args.output or Path("scratch" if subset else "results") / name
    if subset and out.resolve() == (Path("results") / name).resolve():
        parser.error("Choose a separate output directory for a subset")
    inputs = [FIXTURE]
    with gzip.open(FIXTURE) as f:
        for i, draft in map(json.loads, f):
            if (not args.dandiset or i in args.dandiset) and draft["records"]:
                module.run(i, draft, tally)
    if name == "new-dandisets" and not args.dandiset:
        cases = args.cases or Path("data/sequences.json")
        inputs.append(cases)
        module.synthetic(json.loads(cases.read_text()), tally)
    elif args.cases:
        parser.error("--cases is specific to new-dandisets")
    if not tally.counts and (not tally.details or name == "returning-subjects"):
        parser.error("No eligible trials. Check scenario and Dandiset filters.")
    out.mkdir(exist_ok=True, parents=True)
    if name == "existing-layouts":
        write_csv(out / "layouts.csv", module.COLUMNS, tally.details)
        tables = ["layouts.csv"]
    else:
        write_tables(out, tally)
        tables = [
            "counts.csv",
            "paired.csv",
            "blocked.csv",
            "snapshot.csv",
            "availability.csv",
        ]
    if tally.details and name != "existing-layouts":
        detail = "batches.csv" if name == "new-dandisets" else "reconciliation.csv"
        write_csv(out / detail, module.COLUMNS, tally.details)
        tables.append(detail)
    from .report import interpret

    interpret(name, out, tables)
    tables.append("summary.csv")
    record(
        out,
        name,
        inputs,
        [out / t for t in tables + ["README.md"]],
        [
            "audit/" + p + ".py"
            for p in ("run", "model", "tally", "report", MODULES[name])
        ]
        + ["lookup/__init__.py"]
        + (
            ["audit/new.py", "audit/prepare.py", "scripts/prepare.py"]
            if name == "new-dandisets"
            else []
        ),
        dandisets=args.dandiset,
        scenario=args.scenario,
        cases=str(args.cases) if args.cases else None,
    )
    print(name, "→", out)


if __name__ == "__main__":
    main()
