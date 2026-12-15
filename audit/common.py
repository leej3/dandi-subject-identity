"""Portable paths, reproducible tables and command records."""

import csv
import hashlib
import json
from pathlib import Path
import platform
from importlib.metadata import version

BASE = "72b3188abaeb2a2700b52585c76a557abb80e42d"
FIXTURE = Path("data/layouts.jsonl.gz")
WORKFLOWS = ("existing-layouts", "returning-subjects", "new-subjects", "new-dandisets")


def sha(path):
    with Path(path).open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def write_csv(path, columns, records):
    with path.open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(columns.split())
        writer.writerows(records)


def record(directory, command, inputs, outputs, sources, **params):
    def hashes(paths):
        return {str(p): sha(p) for p in paths}

    document = dict(
        command="pixi run --locked " + command,
        base=BASE,
        seed=None,
        parameters=params,
        python=platform.python_version(),
        ijson=version("ijson"),
        inputs=hashes(inputs),
        outputs={p.name: sha(p) for p in outputs},
        implementation=hashes(["pixi.toml", "pixi.lock", "audit/common.py", *sources]),
    )
    (directory / "provenance.json").write_text(
        json.dumps(document, sort_keys=True, indent=2) + "\n"
    )
