"""Repeat the ten bounded public draft cases with the organizer under test."""

import argparse
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REVISION = "82601b3be52bd3a6dcabb9895d03a11023bb31a6"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def verify(path):
    data = json.loads((path / "run.json").read_text())
    assert data["revision"] == REVISION
    assert data["live_gets"] == 10
    for file, expected in data["hashes"].items():
        assert digest(ROOT / file) == expected, file
    with (path / "trials.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 20 and digest(path / "trials.csv") == data["observations"]
    with (ROOT / "regression/results/live/trials.csv").open() as f:
        for row, old in zip(rows, csv.DictReader(f), strict=True):
            for field in (
                "case",
                "mode",
                "links",
                "should_reuse",
                "exit",
                "added",
                "gets",
            ):
                assert row[field] == old[field], (row, field)
            if row["mode"] == "off":
                context = "plain" if row["case"].startswith("session-") else "ambiguous"
                assert data["findings"][row["case"]]["off"] == f"{context} unverified"
            else:
                assert row["matched_links"] == row["links"]
                finding = data["findings"][row["case"]]["live"]
                assert finding == (
                    "archive conflict" if int(row["exit"]) else "accepted"
                )
    print("Verified 10 offline and 10 live decisions from saved observations.")


def run(args):
    from experiments import support
    from recheck import archive

    def git(*cmd):
        return subprocess.check_output(["git", "-C", args.cli, *cmd])

    support.SCRATCH.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=support.SCRATCH) as tmp:
        source = Path(tmp)
        payload = git("archive", "--format=tar", REVISION, "dandi")
        with tarfile.open(fileobj=io.BytesIO(payload)) as tar:
            tar.extractall(source, filter="data")
        assert git("rev-parse", REVISION).decode().strip() == REVISION
        archive.stage = lambda cli: {"proposal": source}
        archive.verify = lambda cli: git("cat-file", "-e", REVISION)
        invoke = support.organize
        findings = {}

        def observed(root, paths, **kwargs):
            result = invoke(root, paths, **kwargs)
            message = result.output + str(result.exception)
            label = re.search(r"\[(\w+ (?:unverified|conflict))\]", message)
            mode = "live" if kwargs["extra"] else "off"
            findings.setdefault(root.name, {})[mode] = (
                label[1] if label else "accepted" if not result.exit_code else "other"
            )
            return result

        support.organize = observed
        archive.main(args)

    meta = args.out / "run.json"
    data = json.loads(meta.read_text())
    data.update(
        revision=REVISION,
        findings=findings,
        observations=digest(args.out / "trials.csv"),
        hashes={
            name: digest(ROOT / name)
            for name in (
                "final_audit/public/run.py",
                "regression/results/live/trials.csv",
                "recheck/archive.py",
                "experiments/support.py",
                "experiments/pixi.lock",
                "experiments/annex/pixi.lock",
                "followup/archive/annex.py",
                "followup/archive/fixtures.py",
                "followup/independent.py",
                "data/index.json",
            )
        },
    )
    meta.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    verify(args.out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "results")
    for arg in ("cli", "manifests", "repo"):
        parser.add_argument("--" + arg, type=Path)
    parser.add_argument("--live", action="store_true")
    parser.set_defaults(public=True)
    options = parser.parse_args()
    if not __debug__:
        parser.error("Enable assertions for the audit")
    if options.live:
        if (
            not all([options.cli, options.manifests, options.repo])
            or options.out.exists()
        ):
            parser.error("Supply --cli, --manifests, --repo and an unused --out")
        run(options)
    else:
        verify(options.out)
