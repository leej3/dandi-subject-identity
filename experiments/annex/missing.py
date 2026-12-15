"""Create one unpopulated git-annex NWB link inside a disposable private dataset."""

from hashlib import sha256
import os
from pathlib import Path
import subprocess
import sys

root = Path(sys.argv[1])
if not root.resolve().is_relative_to(Path(__file__).resolve().parents[2] / "scratch"):
    raise ValueError("Expected disposable scratch directory")
root.mkdir()
os.environ.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")


def git(*args):
    return subprocess.check_output(["git", "-C", root, *args], text=True).strip()


git("init", "-q")
git("config", "--local", "annex.private", "true")
git("config", "user.email", "fixture@example.invalid")
git("config", "user.name", "Synthetic cache fixture")
git("annex", "init", "fixture")
if git("config", "--get", "annex.private") != "true":
    raise ValueError("Private fixture required")
source = Path(sys.argv[2]).read_bytes()
key = f"SHA256E-s{len(source)}--{sha256(source).hexdigest()}.nwb"
relative = "sub-A+B/sub-A+B_ses-1.nwb"
git("annex", "fromkey", "--force", key, relative)
if not (root / relative).is_symlink() or (root / relative).exists():
    raise ValueError("Expected a git-annex link without local content")
print(git("annex", "version", "--raw"))
