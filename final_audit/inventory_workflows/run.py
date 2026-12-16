"""Measure what the inventory rule changes in the four placement workflows."""

from argparse import ArgumentParser, SUPPRESS
from collections import Counter
from contextlib import ExitStack
import csv
import json
from pathlib import Path
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
from unittest.mock import patch

from audit.common import record, sha, write_csv
from experiments.support import isolate
from final_audit.workflows import __main__ as base
from final_audit.workflows.report import KEY, read

HERE = Path("final_audit/inventory_workflows")
CONTROL = base.RESULTS / "paired.csv"
REVISION = "8c66d49ef1588110eac015ce5d629c6a0eeee316"
COLUMNS = KEY + " assigned offline reason context trials"


def worker(source, output):
    from final_audit.workflows import worker as workflows

    if output.stem == "assigned":
        workflows.worker(source, output)
        return

    sys.addaudithook(workflows.deny_network)
    import dandi.organize as org

    assign = org._assign_labels
    reason = workflows.reason
    empty, copy = source.parent / "empty", source.parent / "copy"
    empty.mkdir()
    copy.mkdir()
    (copy / "dandiset.yaml").write_text("identifier: DANDI:000001\n")

    def checked(rows, existing, lookup=None, *, identity_checks=(), draft_ids=None):
        # Growth starts with the first recording of the first subject.
        # All other individual trials have a nonempty destination. Batch
        # assignments (no lookup) always start from an empty directory.
        first = rows[0]["path"] == str((0, 0))
        if first:
            assert not existing
        root = empty if lookup is None or first else copy
        assert draft_ids is None
        checks = org.IdentityChecks(identity_checks, None)
        org._check_inventory(root, rows, existing, checks)
        return assign(rows, existing, lookup, identity_checks=checks)

    def finding(exc):
        if getattr(exc, "finding", None) == "inventory":
            return exc.finding, exc.context
        return reason(exc)

    with (
        patch.object(org, "_assign_labels", checked),
        patch.object(workflows, "reason", finding),
    ):
        workflows.worker(source, output)


def run(cli, manifests, out):
    from regression.manifest.stream import reconstruct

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
    counts = Counter()
    with TemporaryDirectory(dir=HERE) as tmp:
        root = Path(tmp).resolve()
        source = root / "final"
        with subprocess.Popen(
            ["git", "-C", cli, "archive", REVISION, "dandi"], stdout=subprocess.PIPE
        ) as proc:
            with tarfile.open(fileobj=proc.stdout, mode="r|") as stream:
                stream.extractall(source, filter="data")
            assert proc.wait() == 0
        files = [root / name for name in ("assigned.csv", "offline.csv")]
        with ExitStack() as stack:
            workers = []
            for path in files:
                cmd = [
                    python,
                    "-m",
                    "final_audit.inventory_workflows.run",
                    "--worker",
                    source,
                    path,
                ]
                env = dict(
                    isolate(root / path.stem), PYTHONPATH=str(source), DANDI_NO_ET="1"
                )
                workers.append(
                    stack.enter_context(
                        subprocess.Popen(cmd, stdin=subprocess.PIPE, env=env)
                    )
                )
            try:
                for n, data in enumerate(reconstruct(manifests), 1):
                    line = (json.dumps(data, separators=(",", ":")) + "\n").encode()
                    for proc in workers:
                        proc.stdin.write(line)
                assert n == 982
            finally:
                for proc in workers:
                    proc.stdin.close()
            assert [proc.wait() for proc in workers] == [0, 0]
        with files[0].open() as a, files[1].open() as b:
            for left, right in zip(csv.reader(a), csv.reader(b), strict=True):
                assert left[:5] == right[:5]
                counts[(*left[1:6], *right[5:8])] += 1
        code = {
            p: sha(source / "dandi" / p)
            for p in ("organize.py", "support/identity.py", "support/git_inventory.py")
        }
    out.mkdir(parents=True)
    table = out / "paired.csv"
    write_csv(table, COLUMNS, [(*k, v) for k, v in sorted(counts.items())])
    record(
        out,
        "python -m final_audit.inventory_workflows.run --cli CLI --manifests DIR --out OUT",
        [*base.INPUTS, CONTROL],
        [table],
        [*base.SOURCES, HERE / "run.py"],
        revision=REVISION,
        code=code,
    )


def verify(out):
    meta = json.loads((out / "provenance.json").read_bytes())
    assert meta["parameters"]["revision"] == REVISION
    for group in ("inputs", "implementation", "outputs"):
        for name, digest in meta[group].items():
            assert sha(out / name if group == "outputs" else name) == digest, name
    expected, seen = Counter(), Counter()
    for r in read(CONTROL):
        expected[*(r[k] for k in KEY.split()), r["final"]] += int(r["trials"])
    for r in read(out / "paired.csv"):
        seen[*(r[k] for k in KEY.split()), r["assigned"]] += int(r["trials"])
        if r["reason"] == "inventory":
            assert r["context"] == "ambiguous" and r["offline"] in {
                "blocked",
                "refused",
            }
        if r["assigned"] != r["offline"]:
            assert r["kind"] in {"growth", "arrival", "subject", "session"}
            assert r["reason"] == "inventory" or r["offline"] in {
                "skipped",
                "stopped",
                "incomplete",
            }
    assert seen == expected
    print("Verified paired inventory decisions and all four workflow controls")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--worker", nargs=2, type=Path, help=SUPPRESS)
    parser.add_argument("--cli", type=Path)
    parser.add_argument("--manifests", type=Path)
    parser.add_argument("--out", type=Path, default=HERE / "results")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Enable assertions")
    if args.worker:
        worker(*args.worker)
    else:
        if args.cli or args.manifests:
            if not (args.cli and args.manifests) or args.out.exists():
                parser.error("Supply --cli, --manifests and a fresh --out")
            run(args.cli, args.manifests, args.out)
        verify(args.out)
