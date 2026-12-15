"""Prepare disposable private repositories inside the git-annex Pixi environment."""

import json
import os
from pathlib import Path
import subprocess
import sys


def build(root, rows):
    def git(*args):
        return subprocess.check_output(["git", "-C", root, *args], text=True).strip()

    root.mkdir()
    git("init", "-q")
    git("config", "--local", "annex.private", "true")
    git("config", "--local", "user.name", "Local fixture")
    git("config", "--local", "user.email", "fixture@example.invalid")
    assert git("config", "--get", "annex.private") == "true"
    git("annex", "init", "fixture")
    for row in rows:
        p = root / row["path"]
        assert p.resolve().is_relative_to(root)
        key = f"SHA256E-s{row['contentSize']}--{row['digest']['dandi:sha2-256']}.nwb"
        if "local" in row:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(Path(row["local"]).read_bytes())
            git("annex", "add", "--backend=SHA256E", "--", row["path"])
            assert git("annex", "lookupkey", row["path"]) == key
            git("annex", "drop", "--force", "--", row["path"])
        else:
            git("annex", "fromkey", "--force", key, row["path"])
        assert p.is_symlink() and not p.exists() and p.resolve().name == key
    return git("annex", "version", "--raw")


if __name__ == "__main__":
    os.environ.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    base = Path(__file__).resolve().parents[2] / "scratch"
    for root, rows in json.load(sys.stdin).items():
        folder = Path(root).resolve()
        assert __debug__ and folder.is_relative_to(base)
        version = build(folder, rows)
    print(version)
