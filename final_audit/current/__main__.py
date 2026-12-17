"""Verify the published branch results against the earlier manifest study."""

import csv
import json
from pathlib import Path
import subprocess
import sys

from final_audit.current import changes
from final_audit.current.offline import run as offline
from final_audit.manifest_cli import cache, run, workflows

HERE = Path("final_audit/current")
PRIOR = Path("final_audit/manifest_cli")


def params(folder):
    return json.loads((folder / "provenance.json").read_bytes())["parameters"]


def compare(left, right, skip):
    """Only the timings may differ. Check every other field in order."""
    with left.open() as before, right.open() as after:
        old, new = csv.DictReader(before), csv.DictReader(after)
        assert old.fieldnames == new.fieldnames
        for n, (a, b) in enumerate(zip(old, new, strict=True), 1):
            for field in skip:
                del a[field], b[field]
            assert a == b, (left, n, a, b)
        print("Matched", n, "rows in", right, "excluding timing")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable Python assertions")
    current = params(HERE / "replay")
    baseline = params(PRIOR / "results")
    assert current["commits"]["current"] == changes.AFTER
    assert baseline["commits"]["current"] == changes.BEFORE
    assert current["uploads"] == baseline["uploads"]
    for name in ("cache", "workflows", "offline/results"):
        assert params(HERE / name)["cli"] == changes.AFTER
    for name in ("workflows", "offline/results"):
        assert params(HERE / name)["tree"] == current["tree"]

    changes.verify(HERE / "changes")
    offline.verify(HERE / "offline/results")
    run.verify(HERE / "replay")
    cache.verify(HERE / "cache")
    workflows.verify(HERE / "workflows")
    for file in ("commands.csv", "controls.csv"):
        compare(PRIOR / "results" / file, HERE / "replay" / file, ["elapsed_ns"])
    inventory = Path("cache/inventory.csv")
    compare(PRIOR / inventory, HERE / inventory, ["cold_ns", "reuse_ns"])
    subprocess.run([sys.executable, "-m", "final_audit.current.sessions"], check=True)
