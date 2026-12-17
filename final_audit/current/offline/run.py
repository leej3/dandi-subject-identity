"""Check successive additions to a new Dandiset without Git or archive access."""

from argparse import ArgumentParser
import csv
import json
import os
from pathlib import Path
from statistics import median
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from audit.common import record, sha
from experiments.support import isolate
from final_audit.annex.measure import AMBIGUOUS, export, git, make_sources, path_for

HERE = Path("final_audit/current/offline")
REVISION = "b63845d52f72e66cd758cc67dd078bb31f53bdd1"
STEPS = 52
SOURCES = [
    HERE / "run.py",
    HERE / "worker.py",
    "experiments/support.py",
    "final_audit/annex/measure.py",
    "final_audit/annex/worker.py",
    "followup/timing/worker.py",
]


def series(base, python, inputs, initialize):
    root = base / ("study" if initialize else "control")
    env = dict(
        isolate(base / (root.name + "-home")),
        PYTHONPATH=str(base / "cli"),
        GIT_CEILING_DIRECTORIES=str(base),
        DANDI_NO_ET="1",
    )
    expected = {}
    rows = []

    def add(case, index, *flags, subject=AMBIGUOUS):
        session = "conflict" if case == "conflict" else f"w{index:03}"
        file = inputs[subject, session]
        args = [python, (HERE / "worker.py").resolve(), root, file, *flags]
        start = perf_counter_ns()
        output = subprocess.check_output(args, text=True, cwd=base, env=env)
        wall = perf_counter_ns() - start
        row = json.loads(output)
        assert row["earlier"] == len(expected)
        if row["outcome"] == "copied":
            target = path_for(root, subject, session)
            assert target not in expected and not target.is_symlink()
            expected[target] = sha(file)
        assert {p: sha(p) for p in root.rglob("*.nwb")} == expected
        assert not (root / ".git").exists() and not (root / "dandiset.yaml").exists()
        rows.append(dict(case=case, session=session, **row, process_ns=wall))

    if not initialize:
        add("control", 1)
        add("control", 2)
        return rows

    add("initialize", 1, "--init-inventory")
    for n in range(2, STEPS + 1):
        add("repeat", n)

    add("conflict", None, subject="M-1")
    removed = path_for(root, AMBIGUOUS, "w017")
    removed.unlink()
    del expected[removed]
    add("missing", 53)
    add(
        "acknowledge", 53, "--acknowledge-removal", removed.relative_to(root).as_posix()
    )
    add("after", 54)
    return rows


def run(cli, out):
    for key in list(os.environ):
        if key.startswith(("GIT_", "DANDI_", "FSCACHER_")) or key.endswith("_API_KEY"):
            del os.environ[key]
    os.environ.update(
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
        GIT_ALLOW_PROTOCOL="",
        DANDI_NO_ET="1",
    )
    with TemporaryDirectory(dir=HERE) as folder:
        base = Path(folder).resolve()
        assert export(cli, REVISION, base / "cli") == REVISION
        python = cli / ".venv/bin/python"
        inputs, versions = make_sources(base, python, base / "cli", STEPS + 3, False)
        sizes = sorted({p.stat().st_size for p in inputs.values()})
        original = {f: sha(f) for f in inputs.values()}
        rows = series(base, python, inputs, True) + series(base, python, inputs, False)
        assert all(sha(f) == digest for f, digest in original.items())
    out.mkdir(parents=True)
    table = out / "commands.csv"
    with table.open("w") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    record(
        out,
        "python -m final_audit.current.offline.run --cli CLI --out OUT",
        [],
        [table],
        SOURCES,
        cli=REVISION,
        tree=git(cli, "rev-parse", REVISION + ":dandi"),
        versions=versions,
        source_sizes=sizes,
    )


def verify(out):
    record = json.loads((out / "provenance.json").read_text())
    assert record["parameters"]["cli"] == REVISION
    for file, digest in record["implementation"].items():
        assert sha(file) == digest, file
    table = out / "commands.csv"
    assert sha(table) == record["outputs"][table.name]
    with table.open() as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        assert 0 < int(row["command_ns"]) < int(row["process_ns"])
        assert row["opens"] == row["network"] == "0"
        assert row["calls"] == row["hits"]
    additions = rows[:STEPS]
    for index, row in enumerate(additions):
        assert row["case"] == ("initialize" if index == 0 else "repeat")
        assert row["session"] == f"w{index + 1:03}" and row["outcome"] == "copied"
        assert int(row["calls"]) == int(row["earlier"]) == index
    assert [(r["case"], r["outcome"]) for r in rows[STEPS:]] == [
        ("conflict", "conflict"),
        ("missing", "inventory+unverified"),
        ("acknowledge", "copied"),
        ("after", "copied"),
        ("control", "copied"),
        ("control", "inventory"),
    ]
    print(
        REVISION,
        len(additions),
        "placements,",
        sum(int(r["hits"]) for r in additions),
        "cached lookups, all controls verified",
    )
    for column in ("command_ns", "process_ns"):
        times = [int(r[column]) / 1e6 for r in additions]
        print(
            column,
            "ms (total, median, first ten median, last ten median)",
            *[
                round(t, 3)
                for t in (
                    sum(times),
                    median(times),
                    median(times[:10]),
                    median(times[-10:]),
                )
            ],
        )


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--cli", type=Path)
    parser.add_argument("--out", type=Path, default=HERE / "results")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Enable Python assertions")
    if args.cli:
        if args.out.exists():
            parser.error("Supply a fresh --out directory")
        run(args.cli.resolve(), args.out)
    verify(args.out)
