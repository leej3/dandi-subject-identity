"""Freeze hashes after a private rerun. No credentials or absolute input paths."""

import json
from pathlib import Path
from platform import python_version
import subprocess
import sys

from audit.common import sha
from recheck.pin import verify


def main(cli):
    root = Path("recheck")
    files = set(
        p
        for p in root.rglob("*")
        if p.is_file()
        and "__pycache__" not in p.parts
        and p != root / "provenance.json"
    )
    for folder in ("audit", "bench", "lookup", "experiments", "followup", "scripts"):
        files.update(
            Path(folder).rglob("*.py")
            if folder not in ("experiments", "bench")
            else Path(folder).glob("*.py")
        )
    for name in (
        "data/index.json",
        "data/layouts.jsonl.gz",
        "data/baseline.json",
        "results/public-drafts.csv",
        "results/new-subjects/counts.csv",
        "followup/results/native/native.csv",
        "followup/results/native/decisions.csv",
        "followup/results/live.csv",
        "followup/results/independent.json",
        "followup/results/archive/requests.csv",
        "followup/results/arrivals/arrivals.csv",
        "followup/results/growth/paired.csv",
        "followup/results/growth/batches.csv",
        "followup/results/mixed/trials.csv",
        "pixi.lock",
        "pixi.toml",
        "experiments/pixi.lock",
        "experiments/pixi.toml",
        "experiments/annex/pixi.lock",
        "experiments/annex/pixi.toml",
    ):
        files.add(Path(name))
    controls = json.loads((root / "controls/results/provenance.json").read_bytes())
    files.update(map(Path, controls["code_and_references"]))
    assert verify(cli) == json.loads((root / "revision.json").read_bytes())
    assert not any(".pixi" in p.parts for p in files)
    meta = dict(
        audit_commit=subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        revision="recheck/revision.json",
        snapshot="2026-12-15",
        date="2026-12-16",
        commands="recheck/METHODS.md",
        offline_command="pixi run --locked python -m recheck.report",
        timing_seed=1981,
        hash_seed=0,
        experiment_versions=controls["versions"],
        report_python=python_version(),
        hashes={str(p): sha(p) for p in sorted(files)},
    )
    (root / "provenance.json").write_text(
        json.dumps(meta, indent=2, sort_keys=True) + "\n"
    )
    print(len(files), "input, code, observation and summary files hashed")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
