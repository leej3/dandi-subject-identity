"""Rerun actual local controls on the pinned follow-up without live requests."""

import argparse
from collections import defaultdict
import csv
import json
from importlib.metadata import version
import platform
from pathlib import Path
import subprocess
import sys
import tempfile

from experiments.support import ROOT, SCRATCH, RELEASE, digest, isolate
from followup.pin import stage, verify
from . import WORKFLOWS, ARMS


def capture(cli, work, workflows):
    roots = stage(cli)
    rows = defaultdict(list)

    def launch(role, arm):
        home = work / ("release" if role == "transfer" else arm) / "home"
        src = roots["release" if arm == "release" else "proposal"]
        subprocess.run(
            [
                sys.executable,
                "-m",
                "followup.trials.exercise",
                role,
                arm,
                work,
                *workflows,
            ],
            env=dict(isolate(home), PYTHONPATH=str(src)),
            check=True,
            cwd=ROOT,
        )
        if role != "make":
            for name, records in json.loads(
                (work / arm / f"{role}.json").read_text()
            ).items():
                rows[name].extend(records)

    launch("make", "release")
    for arm in ARMS:
        launch("exercise", arm)
        if workflows == WORKFLOWS:
            subprocess.run(
                [
                    "pixi",
                    "run",
                    "--manifest-path",
                    "experiments/annex/pixi.toml",
                    "--locked",
                    "missing",
                    work / arm / "annex-none",
                    work / "inputs/old.nwb",
                ],
                cwd=ROOT,
                check=True,
            )
            launch("cache", arm)
            if arm != "release":
                launch("transfer", arm)
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cli", type=Path, required=True)
    p.add_argument("--workflow", choices=WORKFLOWS)
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    if not __debug__:
        p.error("Enable Python assertions")
    workflows = (args.workflow,) if args.workflow else WORKFLOWS
    out = args.out or (
        SCRATCH / "followup" / args.workflow
        if args.workflow
        else ROOT / "followup/results/trials"
    )
    cli = args.cli.resolve()
    pin = verify(cli)
    SCRATCH.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=SCRATCH) as t:
        work = Path(t)
        rows = capture(cli, work, workflows)
        inputs = {
            str(p.relative_to(work)): digest(p)
            for p in sorted((work / "inputs").rglob("*.nwb"))
        }
    out.mkdir(exist_ok=True, parents=True)
    outputs = {}
    for name, items in rows.items():
        path = out / (name + ".csv")
        with path.open("w", newline="") as stream:
            writer = csv.DictWriter(
                stream, fieldnames=list(items[0]), lineterminator="\n"
            )
            writer.writeheader()
            writer.writerows(items)
        outputs[path.name] = digest(path)
    paths = [
        "followup/pin.py",
        "followup/trials/__init__.py",
        "followup/trials/__main__.py",
        "followup/trials/exercise.py",
        "experiments/cases.py",
        "experiments/support.py",
        "experiments/worker.py",
        "experiments/pixi.toml",
        "experiments/pixi.lock",
        "experiments/annex/pixi.toml",
        "experiments/annex/pixi.lock",
        "experiments/annex/missing.py",
        "results/experiments/cli.csv",
        "results/experiments/defaults.csv",
        "results/experiments/cache.csv",
        "results/experiments/provenance.json",
    ]
    meta = dict(
        command="pixi run --manifest-path experiments/pixi.toml --locked python -m followup.trials --cli <checkout>"
        + (" --workflow " + args.workflow if args.workflow else "")
        + (" --out <directory>" if args.out else ""),
        release=RELEASE,
        proposal=pin,
        python=platform.python_version(),
        platform=platform.system(),
        architecture=platform.machine(),
        versions={
            n: version(n)
            for n in (
                "dandi",
                "pynwb",
                "hdmf",
                "h5py",
                "requests",
                "click",
                "fscacher",
                "joblib",
            )
        },
        pixi=subprocess.check_output(["pixi", "--version"], text=True).strip(),
        flags={
            "jobs": 1,
            "mode": "copy",
            "session": "required except defaults.csv",
            "network": "offline",
        },
        seed=None,
        random_inputs="Synthetic PyNWB-generated UUIDs vary between runs. Files created once per run.",
        arms=ARMS,
        workflows=workflows,
        code_and_references={k: digest(ROOT / k) for k in paths},
        input_sha256=inputs,
        output_sha256=outputs,
    )
    (out / "provenance.json").write_text(
        json.dumps(meta, sort_keys=True, indent=2) + "\n"
    )
    from .check import check, write_reports

    write_reports(out, check(out))
    print({k: len(v) for k, v in rows.items()})


if __name__ == "__main__":
    main()
