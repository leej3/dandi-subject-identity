"""Check the retained tables without CLI source, manifests or network acquisition."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from audit.verify import copy_inputs
from .report import REFERENCE


def check(root, python):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", TMPDIR=str(root / "scratch"))
    env.pop("PYTHONPATH", None)
    for args in (
        ["unittest", "discover", "-s", "followup", "-t", "."],
        ["followup.report", "--verify"],
    ):
        subprocess.run([python, "-m", *args], cwd=root, check=True, env=env)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clean", action="store_true")
    Path("scratch").mkdir(exist_ok=True)
    if not parser.parse_args().clean:
        check(Path.cwd(), sys.executable)
        return

    with TemporaryDirectory(dir="scratch", prefix="clean-followup-") as tmp:
        root = Path(tmp).resolve()
        (root / "scratch").mkdir()
        copy_inputs(root)
        files = list(REFERENCE)
        files.extend(
            Path("results") / f
            for f in (
                "new-dandisets/batches.csv",
                "new-dandisets/paired.csv",
                "new-subjects/counts.csv",
            )
        )
        files.extend(
            p
            for p in Path("followup").rglob("*")
            if p.suffix in (".csv", ".md", ".json", ".py")
        )
        for p in files:
            (root / p).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, root / p)
        subprocess.run(
            ["pixi", "install", "--locked", "--manifest-path", str(root / "pixi.toml")],
            cwd=root,
            check=True,
        )
        python = (
            root
            / ".pixi/envs/default"
            / ("python.exe" if os.name == "nt" else "bin/python")
        )
        check(root, python)


if __name__ == "__main__":
    main()
