"""Repeat the public cases on the branch tip with saved responses only."""

import argparse
import csv
import io
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile

from experiments import support
from final_audit.public.run import HERE, digest

REVISION = "756c068560ffbd66757877eadcdcb4f2148eb4e5"


def compare(out):
    with (out / "trials.csv").open() as f:
        rows = list(csv.DictReader(f))
    with (HERE / "results/trials.csv").open() as f:
        live = list(csv.DictReader(f))
    assert len(rows) == len(live) == 20
    for row, old in zip(rows, live, strict=True):
        assert row["mode"] == ("off" if old["mode"] == "off" else "replay")
        for k in (
            "case",
            "links",
            "should_reuse",
            "exit",
            "added",
            "warn",
            "gets",
            "assets",
            "matched_links",
        ):
            assert row[k] == old[k], (k, row, old)
    data = json.loads((out / "run.json").read_text())
    assert data["live_gets"] == 0 and data["revision"] == REVISION
    assert data["hashes"] == hashes(out)
    print("The tip reproduced 20 decisions with no public requests.")


def hashes(out):
    return dict(
        runner=digest(Path(__file__)),
        live=digest(HERE / "results/trials.csv"),
        observed=digest(out / "trials.csv"),
        driver=digest(support.ROOT / "recheck/archive.py"),
    )


def run(args):
    from recheck import archive

    support.SCRATCH.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=support.SCRATCH) as tmp:
        source = Path(tmp)
        payload = subprocess.check_output(
            ["git", "-C", args.cli, "archive", "--format=tar", REVISION, "dandi"]
        )
        with tarfile.open(fileobj=io.BytesIO(payload)) as tar:
            tar.extractall(source, filter="data")
        archive.stage = lambda cli: {"proposal": source}
        archive.verify = lambda cli: subprocess.check_call(
            ["git", "-C", cli, "cat-file", "-e", REVISION]
        )
        archive.main(args)
    path = args.out / "run.json"
    data = json.loads(path.read_text())
    data.update(revision=REVISION, hashes=hashes(args.out))
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.set_defaults(public=True, live=False)
    for option in ("cli", "manifests", "repo"):
        p.add_argument("--" + option, type=Path)
    p.add_argument("--out", type=Path, default=HERE / "replay")
    args = p.parse_args()
    if not __debug__:
        p.error("Enable assertions")
    if args.cli:
        if not args.manifests or not args.repo or args.out.exists():
            p.error("Supply --manifests, --repo and a new --out")
        run(args)
    compare(args.out)
