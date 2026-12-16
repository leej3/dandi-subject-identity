"""Read-only verification and staging of both sides of the comparison."""

import atexit
from hashlib import sha256
from importlib.metadata import distribution
from io import BytesIO
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

from experiments.support import BASE, SCRATCH, RELEASE, digest
from followup.pin import RUNTIME as PREVIOUS

PIN = json.loads(Path(__file__).with_name("revision.json").read_bytes())
DIFF = PIN["diff_sha256"]
RUNTIME = {
    k: v for k, v in (PIN["tracked"] | PIN["untracked"]).items() if "/tests/" not in k
}
ORGANIZE = RUNTIME["dandi/organize.py"]


def git(cli, *args):
    return subprocess.check_output(
        ["git", "--no-optional-locks", "-C", str(cli), *args]
    )


def verify(cli):
    def hashes(paths):
        return {name: digest(Path(cli) / name) for name in paths.decode().splitlines()}

    found = dict(
        base=git(cli, "rev-parse", "HEAD").decode().strip(),
        diff_sha256=sha256(
            git(cli, "diff", "--no-ext-diff", "--binary", "--full-index", "HEAD")
        ).hexdigest(),
        tracked=hashes(git(cli, "diff", "--name-only", "HEAD")),
        untracked=hashes(git(cli, "ls-files", "-o", "--exclude-standard")),
    )
    if found != PIN:
        raise ValueError("Checkout differs from the pinned revision")
    return found


def stage(cli):
    pin = verify(cli)
    dist = distribution("dandi")
    if (
        dist.version != "0.85.0"
        or RELEASE not in dist.locate_file("dandi/_version.py").read_text()
    ):
        raise ValueError("Unexpected reference distribution")
    SCRATCH.mkdir(exist_ok=True)
    tmp = Path(tempfile.mkdtemp(dir=SCRATCH, prefix="recheck-"))
    atexit.register(shutil.rmtree, tmp)
    for name, revision in [("pr", BASE), ("prior", pin["base"])]:
        with tarfile.open(
            fileobj=BytesIO(git(cli, "archive", "--format=tar", revision, "dandi"))
        ) as src:
            src.extractall(tmp / name, filter="data")
    for name, value in PREVIOUS.items():
        assert digest(tmp / "prior" / name) == value
    shutil.copytree(tmp / "prior", tmp / "proposal")
    for name, value in RUNTIME.items():
        target = tmp / "proposal" / name
        shutil.copyfile(Path(cli) / name, target)
        if digest(target) != value:
            raise ValueError("Checkout changed while staging")
    return dict(
        release=dist.locate_file(""),
        pr=tmp / "pr",
        prior=tmp / "prior",
        proposal=tmp / "proposal",
    )
