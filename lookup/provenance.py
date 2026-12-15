"""Portable inventory for the optional probe and deterministic replay."""

import hashlib
from pathlib import Path
import platform


def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def record(command, scripts, inputs, outputs, parameters):
    return dict(
        base="72b3188abaeb2a2700b52585c76a557abb80e42d",
        code_sha256={
            name: sha(Path("lookup", name))
            for name in ("__init__.py", "provenance.py", *scripts)
        },
        command=command,
        parameters=parameters,
        seed=None,
        python=platform.python_version(),
        pixi_lock_sha256=sha("pixi.lock"),
        input_sha256={Path(i).name: sha(i) for i in inputs},
        output_sha256={Path(o).name: sha(o) for o in outputs},
    )
