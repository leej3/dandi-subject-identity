"""Replay the four placement models with this CLI revision and compare every row."""

from argparse import ArgumentParser
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from audit.common import record, sha
from final_audit.annex.measure import git
from final_audit.inventory_workflows import run as workflows
from final_audit.manifest.census import HERE as MANIFEST, PAIRS, TRIALS, placement

HERE = Path("final_audit/manifest_cli")
REPORT = MANIFEST / "census/workflows.csv"


def run(cli, revision, manifests, out):
    pin = git(cli, "rev-parse", "--verify", f"{revision}^{{commit}}")
    with (
        TemporaryDirectory(dir=HERE) as folder,
        patch.object(workflows, "REVISION", pin),
        patch.object(
            workflows, "TemporaryDirectory", lambda **kw: TemporaryDirectory(dir=folder)
        ),
    ):
        results = Path(folder) / "results"
        workflows.run(cli, manifests, results)
        workflows.verify(results)
        assert (results / "paired.csv").read_bytes() == PAIRS.read_bytes()
        checked = json.loads((results / "provenance.json").read_bytes())
    out.mkdir(parents=True)
    record(
        out,
        "python -m final_audit.manifest_cli.workflows --cli CLI --revision "
        + pin
        + " --manifests DIR --out OUT",
        [*workflows.base.INPUTS, workflows.CONTROL, PAIRS, REPORT],
        [],
        [
            *workflows.base.SOURCES,
            workflows.HERE / "run.py",
            MANIFEST / "census.py",
            HERE / "workflows.py",
            "final_audit/annex/measure.py",
        ],
        cli=pin,
        tree=git(cli, "rev-parse", pin + ":dandi"),
        code=checked["parameters"]["code"],
        paired_sha256=checked["outputs"]["paired.csv"],
    )


def verify(out):
    evidence = json.loads((out / "provenance.json").read_bytes())
    for group in ("inputs", "implementation"):
        for path, digest in evidence[group].items():
            assert sha(path) == digest, path
    params = evidence["parameters"]
    assert params["paired_sha256"] == sha(PAIRS)
    with REPORT.open() as f:
        assert list(csv.reader(f)) == [
            TRIALS.split(),
            *[list(map(str, row)) for row in placement()],
        ]
    print("Verified all four models at", params["cli"], "against", PAIRS)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--cli", type=Path)
    parser.add_argument("--revision")
    parser.add_argument("--manifests", type=Path)
    parser.add_argument("--out", type=Path, default=HERE / "workflows")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Enable assertions")
    if args.cli or args.revision or args.manifests:
        if not (args.cli and args.revision and args.manifests) or args.out.exists():
            parser.error("Supply --cli, --revision, --manifests and a fresh --out")
        run(args.cli.resolve(), args.revision, args.manifests.resolve(), args.out)
    verify(args.out)
