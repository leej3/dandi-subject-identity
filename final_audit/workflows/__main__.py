"""Pair archived CLI decisions with a pinned revision on the same frozen trials."""

from argparse import ArgumentParser
from collections import defaultdict
from contextlib import ExitStack
import csv
import json
from pathlib import Path
import subprocess
import tarfile
from tempfile import TemporaryDirectory

from audit.common import FIXTURE, record, sha, write_csv
from experiments.support import isolate
from precision.policy.__main__ import REVISED as PRIOR
from .report import HISTORICAL, PLACEMENTS, GROUPS, KEY, METRICS, COLUMNS, totals

HERE = Path("final_audit/workflows")
RESULTS = HERE / "results"
INPUTS = [
    FIXTURE,
    "data/index.json",
    HISTORICAL,
    "recheck/results/prior/ordered.csv.gz",
    "recheck/results/native/ordered.csv.gz",
    PLACEMENTS,
    GROUPS,
    "regression/revision.json",
]
SOURCES = [
    HERE / "__main__.py",
    HERE / "worker.py",
    HERE / "report.py",
    "audit/model.py",
    "audit/prepare.py",
    "scripts/prepare.py",
    "lookup/__init__.py",
    "experiments/support.py",
    "experiments/pixi.toml",
    "experiments/pixi.lock",
    "followup/arrivals.py",
    "followup/native.py",
    "followup/growth.py",
    "followup/pin.py",
    "regression/manifest/__main__.py",
    "regression/manifest/stream.py",
    "precision/policy/__main__.py",
]


def run(args):
    from regression.manifest.stream import reconstruct

    final = subprocess.check_output(
        ["git", "-C", args.cli, "rev-parse", "--verify", args.revision + "^{commit}"],
        text=True,
    ).strip()
    python = subprocess.check_output(
        [
            "pixi",
            "run",
            "--locked",
            "--manifest-path",
            "experiments/pixi.toml",
            "python",
            "-c",
            "import sys; print(sys.executable)",
        ],
        text=True,
    ).strip()
    revisions = dict(prior=PRIOR, final=final)
    digests = {}
    with TemporaryDirectory(dir=HERE) as tmp:
        base = Path(tmp).resolve()
        with ExitStack() as stack:
            workers = []
            for arm, commit in revisions.items():
                source = base / arm
                with subprocess.Popen(
                    ["git", "-C", args.cli, "archive", commit, "dandi"],
                    stdout=subprocess.PIPE,
                ) as proc:
                    with tarfile.open(fileobj=proc.stdout, mode="r|") as stream:
                        stream.extractall(source, filter="data")
                    assert proc.wait() == 0
                digests[arm] = sha(source / "dandi/organize.py")
                env = dict(
                    isolate(base / (arm + "-home")),
                    PYTHONPATH=str(source),
                    DANDI_NO_ET="1",
                )
                cmd = [
                    python,
                    "-m",
                    "final_audit.workflows.worker",
                    source,
                    base / (arm + ".csv"),
                ]
                workers.append(
                    stack.enter_context(
                        subprocess.Popen(cmd, stdin=subprocess.PIPE, env=env)
                    )
                )
            try:
                for n, data in enumerate(reconstruct(args.manifests), 1):
                    line = (json.dumps(data, separators=(",", ":")) + "\n").encode()
                    for worker in workers:
                        worker.stdin.write(line)
                assert n == 982
            finally:
                for worker in workers:
                    worker.stdin.close()
            assert [w.wait() for w in workers] == [0, 0]
        pairs = aggregate(base)
    args.out.mkdir(parents=True)
    table = args.out / "paired.csv"
    write_csv(
        table,
        KEY + " prior final reason context " + METRICS,
        [(*k, *v) for k, v in sorted(pairs.items())],
    )
    summary = args.out / "summary.csv"
    write_csv(summary, COLUMNS, totals(table))
    record(
        args.out,
        "python -m final_audit.workflows --cli CLI --revision "
        + final
        + " --manifests DIR --out OUT",
        INPUTS,
        [table, summary],
        SOURCES,
        revisions=revisions,
        organize=digests,
        hash_seed=0,
    )


def aggregate(base):
    pairs = defaultdict(lambda: [0] * 5)
    with (base / "prior.csv").open() as a, (base / "final.csv").open() as b:
        for left, right in zip(csv.reader(a), csv.reader(b), strict=True):
            assert left[:5] == right[:5]
            key = (*left[1:6], *right[5:8])
            old, new = int(left[8]), int(right[8])
            counts = pairs[key]
            for idx, v in enumerate([1, old > 0, new > 0, old, new]):
                counts[idx] += v
    return pairs


def verify(out):
    meta = json.loads((out / "provenance.json").read_bytes())
    for group in ("inputs", "implementation", "outputs"):
        for name, digest in meta[group].items():
            assert sha(out / name if group == "outputs" else name) == digest, name
    assert meta["parameters"]["revisions"]["prior"] == PRIOR
    with (out / "summary.csv").open() as f:
        rows = csv.reader(f)
        assert next(rows) == COLUMNS.split()
        for row, expected in zip(rows, totals(out / "paired.csv"), strict=True):
            assert row == list(map(str, expected))
    print("Verified paired outcomes, original controls and workflow totals")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--cli", type=Path)
    parser.add_argument("--manifests", type=Path)
    parser.add_argument("--revision")
    parser.add_argument("--out", type=Path, default=RESULTS)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Enable assertions")
    if not args.verify:
        if not all((args.cli, args.revision, args.manifests)) or args.out.exists():
            parser.error("Supply --cli, --revision, --manifests and a fresh --out")
        run(args)
    verify(args.out)
