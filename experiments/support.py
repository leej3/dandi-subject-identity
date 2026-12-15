"""Build isolated CLI controls and exercise real NWB inputs and cache entries."""

import atexit
from datetime import datetime, timezone
from hashlib import sha256
import importlib.metadata
import inspect
import io
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SCRATCH = ROOT / "scratch"
BASE = "7ef60307792c08d32bf47cc1ea9f8bd4c56d1b18"
RELEASE = "fe0e3d15f3de2bc403f98fe1fc8563a3222cb9bf"
DIFF = "071c8018ca234c4385275f326b174d84781b82ced40f23615683f38cd9372aa0"
ORGANIZE = "ed3d2f4d5c4b94e89e6c6fb58e9f2fab9c61dcbee1dfe3b986be2f039e77d3e5"
UNTRACKED = {
    "dandi/tests/test_organize_identity.py": "6d1a76a18fe0033a577d8714d5e6d42a62bc5d5ec34aff02f7af27c223fee7ba",
}


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def stage(cli: Path) -> dict[str, Path]:
    """Export pinned PR sources to a private directory, never importing the checkout."""

    def git(*args):
        return subprocess.check_output(["git", "-C", str(cli), *args])

    patch = git("diff", "--no-ext-diff", "--binary", "--full-index", "HEAD")
    source = cli / "dandi/organize.py"
    if (
        git("rev-parse", "HEAD").decode().strip() != BASE
        or sha256(patch).hexdigest() != DIFF
        or digest(source) != ORGANIZE
        or set(git("ls-files", "-o", "--exclude-standard").decode().splitlines())
        != set(UNTRACKED)
        or any(digest(cli / k) != v for k, v in UNTRACKED.items())
    ):
        raise ValueError("CLI checkout differs from the pinned proposal")
    release = importlib.metadata.distribution("dandi")
    if release.version != "0.85.0" or RELEASE not in (
        release.locate_file("dandi/_version.py").read_text()
    ):
        raise ValueError("Expected the 0.85.0 release wheel")

    SCRATCH.mkdir(exist_ok=True)
    dest = Path(tempfile.mkdtemp(dir=SCRATCH, prefix="sources-"))
    atexit.register(shutil.rmtree, dest)
    archive = git("archive", "--format=tar", BASE, "dandi")
    with tarfile.open(fileobj=io.BytesIO(archive)) as src:
        src.extractall(dest / "pr", filter="data")
    shutil.copytree(dest / "pr", dest / "proposal")
    target = dest / "proposal/dandi/organize.py"
    shutil.copyfile(source, target)
    if digest(target) != ORGANIZE:
        raise ValueError("Proposal changed during staging")
    return dict(
        release=release.locate_file(""), pr=dest / "pr", proposal=dest / "proposal"
    )


def isolate(home: Path) -> dict[str, str]:
    """Give each experiment its own cache and scratch space before importing DANDI."""
    home.mkdir(exist_ok=True, parents=True)
    return dict(
        os.environ,
        HOME=str(home.absolute()),
        XDG_CACHE_HOME=str(home.absolute()),
        TMPDIR=str(home.absolute()),
        DANDI_CACHE="",
        PYTHONHASHSEED="0",
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONNOUSERSITE="1",
    )


def make(path: Path, subject: str, session: str):
    from dandi.pynwb_utils import make_nwb_file
    from pynwb.file import Subject

    when = datetime(2020, 1, 1, tzinfo=timezone.utc)
    path.parent.mkdir(parents=True, exist_ok=True)
    make_nwb_file(
        path,
        subject=Subject(subject_id=subject),
        session_id=session,
        session_description="synthetic",
        session_start_time=when,
        file_create_date=when,
        identifier=path.stem,
    )


def organize(root: Path, paths: list[Path], mode="copy", extra=()):
    from click.testing import CliRunner
    from dandi.cli.cmd_organize import organize as command

    return CliRunner().invoke(
        command,
        [
            "-J",
            "1",
            "-f",
            mode,
            "--dandiset-path",
            str(root),
            "--required-field=session_id",
            *extra,
            *map(str, paths),
        ],
    )


def peek(path: Path) -> dict | None:
    """Probe fscacher/joblib without executing the NWB reader on a miss.

    Lab adapter specific to these pinned dependencies. Load only trusted caches.
    """
    from dandi.metadata.nwb import get_metadata

    wrapped = inspect.getclosurevars(get_metadata).nonlocals
    store, memo = wrapped["self"], wrapped["fingerprinted"]
    fp = store._get_fingerprint(path, wrapped["custom_fingerprint"])
    if fp is None or fp.modified_in_window(store._min_dtime):
        return None
    key = fp.to_tuple() + tuple(store._tokens or ())
    kwargs = {wrapped["fingerprint_kwarg"]: key}
    if not memo.check_call_in_cache(path, **kwargs):
        return None
    try:
        return memo._load_item((memo.func_id, memo._get_args_id(path, **kwargs)))
    except (OSError, EOFError, ValueError):
        return None
