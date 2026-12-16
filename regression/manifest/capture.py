"""Save new results only where the archived tables no longer suffice."""

import json
from pathlib import Path
import shutil
import sys

from audit.common import FIXTURE, sha

ROOT = Path("regression/manifest")
BASE = Path("recheck/results")
SOURCES = [
    FIXTURE,
    "data/index.json",
    "results/new-subjects/counts.csv",
    "pixi.toml",
    "pixi.lock",
    "experiments/pixi.toml",
    "experiments/pixi.lock",
    "experiments/support.py",
    "lookup/__init__.py",
    "scripts/prepare.py",
    "audit/common.py",
    "audit/prepare.py",
    "audit/model.py",
    "followup/native.py",
    "followup/arrivals.py",
    "followup/growth.py",
    "followup/pin.py",
    "recheck/pin.py",
    "recheck/revision.json",
    "recheck/replay.py",
    "recheck/sessions.py",
    "regression/pin.py",
    "regression/revision.json",
    ROOT / "__main__.py",
    ROOT / "capture.py",
    ROOT / "stream.py",
    BASE / "prior/ordered.csv.gz",
    BASE / "prior/native.csv",
    BASE / "sessions/prior.csv",
    BASE / "sessions/coverage.csv",
    "followup/results/arrivals/arrivals.csv",
    "followup/results/growth/paired.csv",
    "followup/results/growth/batches.csv",
]


def record(scratch, out, tables):
    hashes = {}
    for arm in ("prior", "proposal"):
        hashes[arm] = {k: sha(scratch / arm / k) for k in tables}
    for k, baseline in tables.items():
        assert hashes["prior"][k] == sha(BASE / baseline), k
    out.mkdir(parents=True)
    for k in tables:
        if hashes["proposal"][k] != hashes["prior"][k]:
            shutil.copyfile(scratch / "proposal" / k, out / k)
    for arm in ("prior", "proposal"):
        k = arm + "-parsing.csv"
        shutil.copyfile(scratch / arm / "parsing.csv", out / k)
        hashes[arm][k] = sha(out / k)
    info = dict(
        python=sys.version.split()[0],
        seed=0,
        command="pixi run --locked --manifest-path experiments/pixi.toml python -m regression.manifest --cli CLI --manifests DIR --out OUT",
        inputs={str(k): sha(k) for k in SOURCES},
        reference=tables,
        results=hashes,
    )
    (out / "capture.json").write_text(json.dumps(info, indent=2, sort_keys=True) + "\n")
    print(
        "Verified all pre-fix replay hashes. Saved changed tables and parsing counts."
    )
