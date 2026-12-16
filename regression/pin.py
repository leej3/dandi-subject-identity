"""Verify the current CLI and the separately retained pre-fix runtime."""

import json
import os
from pathlib import Path
import shutil
from unittest.mock import patch

from experiments.support import SCRATCH, digest
from recheck import pin as old

PIN = json.loads(Path(__file__).with_name("revision.json").read_bytes())
RUNTIME = {
    k: v
    for k, v in (PIN["tracked"] | PIN["untracked"]).items()
    if k.startswith("dandi/") and "/tests/" not in k
}
ORGANIZE = RUNTIME["dandi/organize.py"]
PREVIOUS = old.RUNTIME


def verify(cli):
    with patch.object(old, "PIN", PIN):
        return old.verify(cli)


def stage(cli):
    assert set(RUNTIME) == set(PREVIOUS) and PIN["base"] == old.PIN["base"]
    with patch.object(old, "PIN", PIN), patch.object(old, "RUNTIME", RUNTIME):
        builds = old.stage(cli)
    snapshot = Path(os.environ.get("BEFORE", SCRATCH / "pre-fixes"))
    for name, expected in PREVIOUS.items():
        target = builds["prior"] / name
        shutil.copyfile(snapshot / name, target)
        if digest(target) != expected:
            raise ValueError("Pre-fix source does not match the earlier benchmark")
    return builds
