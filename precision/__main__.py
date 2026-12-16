"""Rebuild the inventory or verify the whole precision study without API access."""

from argparse import ArgumentParser
from collections import Counter
import csv
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from audit.common import sha
from .capture import require
from .inventory import ROOT, inventory

PROOF = ROOT / "provenance.json"
RESULTS = ROOT / "results"


def read(name):
    with Path(name).open(newline="") as f:
        return list(csv.DictReader(f))


def reconcile(study):
    """Compare every draft with earlier counts and independent CLI cases."""
    t = study.totals
    require(
        study.review.total() == study.partition.total() == t["all"],
        "Incomplete partition",
    )
    require(t["eligible"] + t["path_error"] + t["bids"] == t["all"], "Layout coverage")
    require(
        t["subject_warning"] + t["session_warning"] - t["both_warnings"]
        == t["any_warning"],
        "Warning overlap",
    )
    require(study.outside.total() == t["outside_root"], "Unclassified nested paths")
    require(
        sum(x.nwbs for x in study.folder_groups.values()) == t["root"],
        "Folder coverage",
    )
    require(
        study.review_folders.keys()
        == study.folders["identity_review"] | study.folders["folder_missing_id"],
        "Unexpected folder review membership",
    )
    for tag in (
        "subject_review",
        "identity_review",
        "folder_difference",
        "root_missing",
    ):
        require(
            sum(c[tag] for _, c in study.review_folders.values()) == t[tag],
            f"Unaccounted {tag} in direct folders",
        )
    columns = dict(
        nwb="all",
        unknown_id="missing_participant",
        missing_session="missing_session",
        bids="bids",
        path_error="path_error",
        hints="hint",
        warnings="any_warning",
    )
    baseline = {
        r["dandiset"]: r
        for r in read("results/existing-layouts/layouts.csv")
        if r["scenario"] == "observed" and r["policy"] == "proposal"
    }
    require(set(baseline) == study.drafts["all"], "Changed baseline membership")
    mixed = Counter(i for i, _ in study.folders["mixed"])
    for i, r in baseline.items():
        require(
            all(study.by_draft[i][v] == int(r[k]) for k, v in columns.items())
            and mixed[i] == int(r["mixed"]),
            f"Changed layout counts in {i}",
        )
    plain = Counter(i for i, _ in study.folders["plain_difference"])
    arrivals, earlier = Counter(), Counter()
    for row in read(ROOT / "policy/results/placements.csv"):
        if row["naming"] == "default":
            arrivals[row["dandiset"]] += int(row["folders"])
            earlier[row["dandiset"]] += int(row["files"])
    require(
        arrivals == plain
        and earlier
        == Counter({i: c["plain_difference"] for i, c in study.by_draft.items()}),
        "Plain-folder replay disagrees with inventory",
    )
    for row in read(ROOT / "spelling/results/drafts.csv"):
        i = row["dandiset"]
        require(
            int(row["mixed_folders"]) == mixed[i]
            and int(row["mixed_folder_nwbs"]) == study.by_draft[i]["mixed"],
            f"Spelling study disagrees in {i}",
        )


def build(out):
    study = inventory()
    reconcile(study)
    study.save(out)


def verify():
    proof = json.loads(PROOF.read_bytes())
    for path, expected in proof["hashes"].items():
        require(sha(path) == expected, f"Hash mismatch for {path}")
    with TemporaryDirectory(dir="scratch") as tmp:
        rebuilt = Path(tmp) / "results"
        build(rebuilt)

        def hashes(d):
            return {p.name: sha(p) for p in d.glob("*.csv")}

        require(hashes(rebuilt) == hashes(RESULTS), "Regenerated inventory differs")
    for sub in ("policy", "spelling", "duplicates"):
        subprocess.run(
            [sys.executable, "-m", "precision." + sub, "--verify"], check=True
        )
    subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "precision", "-t", "."],
        check=True,
    )
    print(
        f"Verified {len(proof['hashes'])} hashes, the regenerated inventory and all three comparisons."
    )


def clean():
    with TemporaryDirectory(dir="scratch") as tmp:
        root = Path(tmp).resolve()
        for name in [*json.loads(PROOF.read_bytes())["hashes"], PROOF]:
            path = Path(name)
            require(
                not path.is_absolute() and ".." not in path.parts, "Invalid input path"
            )
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, root / path)
        env = os.environ.copy()
        for k in ("PYTHONPATH", "CLI", "DIR", "MANIFESTS"):
            env.pop(k, None)
        subprocess.run(
            [
                "pixi",
                "run",
                "--locked",
                "--manifest-path",
                str(root / "pixi.toml"),
                "python",
                "-m",
                "precision",
                "--verify",
            ],
            cwd=root,
            env=env,
            check=True,
        )


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="Write the inventory to a new directory")
    mode.add_argument("--verify", action="store_true")
    mode.add_argument(
        "--clean",
        action="store_true",
        help="Verify from only the recorded inputs in scratch",
    )
    args = parser.parse_args()
    Path("scratch").mkdir(exist_ok=True)
    if args.verify:
        verify()
    elif args.clean:
        clean()
    else:
        build(args.out)
