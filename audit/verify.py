"""Replay from an allowlist in a fresh directory, then compare all saved products."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from .common import BASE, WORKFLOWS, sha
from .report import read
from .tally import OUTCOMES


def validate_inputs():
    for name in ("data/baseline.json", "data/provenance.json"):
        meta = json.loads(Path(name).read_text())
        if meta["base"] != BASE:
            raise ValueError("Wrong baseline")
        for file, digest in {
            **meta["inputs"],
            **meta.get("implementation", {}),
        }.items():
            if digest != sha(file):
                raise ValueError(f"Input changed: {file}")
        for file, digest in meta["outputs"].items():
            path = Path(file) if name.endswith("baseline.json") else Path("data") / file
            if digest != sha(path):
                raise ValueError(f"Output changed: {path}")


def copy_inputs(dest):
    paths = [
        Path(v)
        for v in (
            "pixi.toml",
            "pixi.lock",
            "METHODS.md",
            "results/public-drafts.csv",
            "results/benchmark/run.json",
            "results/benchmark/samples.csv",
            "results/experiments/provenance.json",
        )
    ]
    paths.extend(Path("results/experiments").glob("*.csv"))
    for directory in (
        "scripts",
        "audit",
        "data",
        "lookup",
        "tests",
        "experiments",
        "experiments/annex",
        "bench",
    ):
        for p in Path(directory).iterdir():
            if p.suffix in (".py", ".toml", ".lock", ".json", ".gz"):
                paths.append(p)
    for path in paths:
        (dest / path).parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(path, dest / path)


def verify(clean):
    validate_inputs()
    with TemporaryDirectory(dir="scratch", prefix="replay-") as tmp:
        workspace = Path(tmp).resolve()
        copy_inputs(workspace)
        environment = dict(
            os.environ, TMPDIR=str(workspace / "scratch"), PYTHONDONTWRITEBYTECODE="1"
        )
        environment.pop("PYTHONPATH", None)
        (workspace / "scratch").mkdir()
        if clean:
            subprocess.run(
                [
                    "pixi",
                    "install",
                    "--locked",
                    "--manifest-path",
                    str(workspace / "pixi.toml"),
                ],
                cwd=workspace,
                env=environment,
                check=True,
            )
            python = (
                workspace
                / ".pixi/envs/default"
                / ("python.exe" if os.name == "nt" else "bin/python")
            )
        else:
            python = Path(sys.executable)

        def run(*args):
            subprocess.run([python, *args], cwd=workspace, env=environment, check=True)

        run("scripts/analyze.py")
        run("-m", "audit.prepare")
        for directory in ("scripts", "tests", "lookup", "bench"):
            run("-m", "unittest", "discover", "-s", directory)
        for name in WORKFLOWS:
            run("-m", "audit.run", name)
        run("-m", "lookup")
        run("-m", "audit.report")
        run("-m", "experiments.check")
        run("bench/report.py", "--verify")
        products = {
            p.relative_to(workspace)
            for p in (workspace / "results").rglob("*")
            if p.is_file()
        }
        if missing := products - set(Path("results").rglob("*")):
            raise ValueError(f"Missing reference products: {missing}")
        compared = 0
        for p in products:
            if p.suffix in (".md", ".csv", ".json"):
                if sha(p) != sha(workspace / p):
                    raise ValueError(f"Different product: {p}")
                compared += 1
        for name in WORKFLOWS[1:]:
            for r in read(workspace / "results" / name / "counts.csv"):
                if sum(int(r[k]) for k in OUTCOMES.split()) != int(r["trials"]):
                    raise ValueError(f"Overlapping or incomplete outcomes in {name}")
        print(
            f"Verified {compared} products. Saved observations were inputs. No live acquisition."
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--clean",
        action="store_true",
        help="Install the pinned environment anew in scratch",
    )
    Path("scratch").mkdir(exist_ok=True)
    verify(parser.parse_args().clean)
