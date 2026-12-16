"""Exercise the pinned proposal offline with synthetic recordings."""

import argparse
import csv
from collections import defaultdict
from importlib.metadata import version
import json
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

from experiments.support import ROOT, RELEASE, digest, isolate
from recheck.pin import stage, verify
from .check import verify as check

HERE = Path(__file__).resolve().parent


def capture(work, roots):
    rows = defaultdict(list)
    proof = {}

    def launch(role, arm):
        home = work / ("release" if role == "transfer" else arm) / "home"
        src = roots["release" if arm == "release" else "proposal"]
        subprocess.run(
            [sys.executable, "-m", "recheck.controls.worker", role, arm, work],
            env=dict(isolate(home), PYTHONPATH=str(src), DANDI_NO_ET="1"),
            cwd=ROOT,
            check=True,
        )
        if role != "make":
            report = json.loads((work / arm / f"{role}.json").read_text())
            proof.update(report["proof"])
            for section, entries in report["rows"].items():
                rows[section].extend(entries)

    launch("make", "release")
    launch("seed", "release")
    for arm in ("default", "opt-in"):
        launch("exercise", arm)
        launch("cache", arm)
        launch("transfer", arm)
    return rows, proof


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=HERE / "results")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Enable assertions")
    cli = args.cli.resolve()
    out = args.out.resolve()
    roots = stage(cli)
    with tempfile.TemporaryDirectory(prefix="controls-") as tmp:
        work = Path(tmp)
        rows, proof = capture(work, roots)
        inputs = {
            p.relative_to(work).as_posix(): digest(p)
            for p in sorted((work / "inputs").rglob("*.nwb"))
        }
        ids = json.loads((work / "ids.json").read_text())
    out.mkdir(exist_ok=True, parents=True)
    for section, entries in rows.items():
        with (out / f"{section}.csv").open("w", newline="") as fp:
            writer = csv.DictWriter(
                fp, fieldnames=list(entries[0]), lineterminator="\n"
            )
            writer.writeheader()
            writer.writerows(entries)
    (out / "proof.jsonl").write_text(
        "".join(
            json.dumps(dict(key=k, **v), sort_keys=True) + "\n"
            for k, v in proof.items()
        )
    )
    dependencies = [
        "recheck/pin.py",
        "recheck/revision.json",
        "recheck/controls/__main__.py",
        "recheck/controls/draft.py",
        "recheck/controls/check.py",
        "recheck/controls/worker.py",
        "followup/pin.py",
        "followup/trials/__init__.py",
        "followup/trials/exercise.py",
        "experiments/pixi.toml",
        "experiments/pixi.lock",
        "experiments/support.py",
        "experiments/worker.py",
        "experiments/cases.py",
        *[
            f"followup/results/trials/{name}"
            for name in (
                "cli.csv",
                "defaults.csv",
                "cache.csv",
                "paired.csv",
                "scenarios.csv",
                "provenance.json",
            )
        ],
    ]
    record = dict(
        command='pixi run --locked --manifest-path experiments/pixi.toml python -m recheck.controls --cli "$CLI"',
        proposal=verify(cli),
        release_seed=RELEASE,
        platform=platform.system(),
        architecture=platform.machine(),
        python=platform.python_version(),
        git=subprocess.check_output(["git", "--version"], text=True).strip(),
        pixi=subprocess.check_output(["pixi", "--version"], text=True).strip(),
        versions={
            n: version(n)
            for n in [
                "dandi",
                "pynwb",
                "hdmf",
                "h5py",
                "requests",
                "click",
                "fscacher",
                "joblib",
            ]
        },
        code_and_references={k: digest(ROOT / k) for k in dependencies},
        inputs=inputs,
        identities=ids,
        outputs={
            name: digest(out / name)
            for name in [*(f"{n}.csv" for n in rows), "proof.jsonl"]
        },
        network="Simulated requests only, with a Python socket audit guard.",
    )
    (out / "provenance.json").write_text(
        json.dumps(record, indent=2, sort_keys=True) + "\n"
    )
    print(check(out, write=True))


if __name__ == "__main__":
    main()
