"""Verify and export only the runtime files of the revised CLI, in scratch."""

import atexit
import importlib.metadata
import io
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

from experiments.support import BASE, RELEASE, SCRATCH, digest

DIFF = "fe67bafad5c36c47730f2bc1f975df72c88a70f64d98c9c541531789505559dd"
ORGANIZE = "16082a646ad3fd6377ce092c5edc878b2470ce4f5cb75a3c5e254277a65270ad"
RUNTIME = {
    "dandi/organize.py": ORGANIZE,
    "dandi/cli/cmd_organize.py": "f4622b6defbcdf61d40691bc8f6373459c5f51540c1c53de83e042e1eb5356f3",
}
UNTRACKED = {
    "dandi/tests/test_organize_identity.py": "bab4961fea0d1bd99b4c0144b4c7d5224c564873f5af7dc94891a917dd160d20"
}
TRACKED_TEST = {
    "dandi/tests/test_organize.py": "752fc21448bf5dee072261f32e93bc65b1741e553f4fdfee6685a560ae26fbce"
}


def verify(cli: Path):
    def git(*args):
        return subprocess.check_output(
            ["git", "--no-optional-locks", "-C", str(cli), *args]
        )

    patch = git("diff", "--no-ext-diff", "--binary", "--full-index", "HEAD")
    if (
        git("rev-parse", "HEAD").decode().strip() != BASE
        or sha256(patch).hexdigest() != DIFF
        or set(git("ls-files", "-o", "--exclude-standard").decode().splitlines())
        != set(UNTRACKED)
        or any(
            digest(cli / k) != v
            for k, v in (RUNTIME | TRACKED_TEST | UNTRACKED).items()
        )
    ):
        raise ValueError("The revised proposal differs from the recorded pin")
    return dict(
        base=BASE,
        diff_sha256=DIFF,
        runtime=RUNTIME,
        tracked_test=TRACKED_TEST,
        untracked=UNTRACKED,
    )


def stage(cli: Path) -> dict[str, Path]:
    cli = Path(cli).resolve()
    verify(cli)
    dist = importlib.metadata.distribution("dandi")
    if (
        dist.version != "0.85.0"
        or RELEASE not in dist.locate_file("dandi/_version.py").read_text()
    ):
        raise ValueError("Unexpected reference distribution")
    SCRATCH.mkdir(exist_ok=True)
    dest = Path(tempfile.mkdtemp(dir=SCRATCH, prefix="revised-"))
    atexit.register(shutil.rmtree, dest)
    data = subprocess.check_output(
        ["git", "-C", str(cli), "archive", "--format=tar", BASE, "dandi"]
    )
    with tarfile.open(fileobj=io.BytesIO(data)) as src:
        src.extractall(dest / "pr", filter="data")
    shutil.copytree(dest / "pr", dest / "proposal")
    for name, value in RUNTIME.items():
        target = dest / "proposal" / name
        shutil.copyfile(cli / name, target)
        if digest(target) != value:
            raise ValueError("Runtime file changed while staging")
    return dict(
        release=dist.locate_file(""), pr=dest / "pr", proposal=dest / "proposal"
    )
