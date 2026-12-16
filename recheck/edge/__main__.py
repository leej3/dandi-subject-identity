"""Probe conflicting evidence with real synthetic NWBs and offline HTTP responses."""

import argparse
import csv
from importlib.metadata import version
import json
import logging
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from typing import NamedTuple
from unittest.mock import patch

from experiments.support import ROOT, SCRATCH, digest, isolate, make, organize
from recheck import pin

HERE = Path(__file__).resolve().parent
COMMAND = (
    "pixi run --locked --manifest-path experiments/pixi.toml python -m recheck.edge"
)
INPUTS = (
    "experiments/support.py",
    "experiments/pixi.toml",
    "experiments/pixi.lock",
    "followup/pin.py",
    "recheck/pin.py",
    "recheck/revision.json",
    "recheck/controls/draft.py",
    "recheck/edge/__main__.py",
)
FILES = {
    "a": ("A_B", "1"),
    "b": ("A-B", "1"),
    "next": ("A_B", "2"),
    "day": ("A_B", "D_1"),
    "other-day": ("A_B", "D-1"),
    "misfiled": ("Y", "D_1"),
    "same-day": ("X", "D_1"),
    "changed-day": ("X", "D-1"),
}


class Case(NamedTuple):
    name: str
    folder: str
    old: str
    incoming: str
    local: str
    listing: str
    default: str
    opt_in: str


# One preceding file per case. A listing is a distinct version of that path
# when its fixture key differs from the original file's key.
CASES = [
    Case(
        "session-control",
        "A+B",
        "day",
        "other-day",
        "visible",
        "day",
        "session_id",
        "session_id",
    ),
    Case(
        "dotted-prefix",
        "A.B",
        "day",
        "other-day",
        "visible",
        "day",
        "session-clash",
        "session-clash",
    ),
    Case("indexed", "A+B", "b", "next", "tracked", "b", "tracked", "tracked"),
    Case("git-unavailable", "A+B", "b", "next", "no-git", "b", "grouped", "subject_id"),
    Case("readable-agrees", "A+B", "a", "next", "visible", "a", "reuse", "reuse"),
    Case("draft-differs", "A+B", "a", "next", "visible", "b", "reuse", "reuse"),
    Case(
        "local-differs", "A+B", "b", "next", "visible", "a", "subject_id", "subject_id"
    ),
    Case(
        "json-current", "A+B", "b", "next", "supplied", "b", "subject_id", "subject_id"
    ),
    Case("json-stale", "A+B", "b", "next", "stale-json", "b", "grouped", "grouped"),
    Case("hidden-repeat", "A-B", "a", "next", "omitted", "a", "split", "reuse"),
    Case("repeat-unlisted", "A-B", "a", "next", "omitted", "empty", "split", "split"),
    Case("hidden-other", "A+B", "b", "next", "omitted", "b", "grouped", "subject_id"),
    Case(
        "other-unlisted", "A+B", "b", "next", "omitted", "empty", "grouped", "grouped"
    ),
    Case("different-version", "A+B", "b", "next", "omitted", "a", "grouped", "grouped"),
    Case(
        "transport-failure",
        "A+B",
        "b",
        "next",
        "omitted",
        "offline",
        "grouped",
        "offline",
    ),
    # Out-of-scope boundary controls. Only the session label is ambiguous.
    Case(
        "plain-same-session",
        "X",
        "misfiled",
        "same-day",
        "visible",
        "misfiled",
        "grouped",
        "grouped",
    ),
    Case(
        "plain-other-session",
        "X",
        "misfiled",
        "changed-day",
        "visible",
        "misfiled",
        "session_id",
        "session_id",
    ),
]


def inspect(path):
    """Read original IDs directly from HDF5, independently of the CLI cache."""
    import h5py

    with h5py.File(path, "r") as f:
        return (
            f["general/subject/subject_id"].asstr()[()],
            f["general/session_id"].asstr()[()],
        )


def fixtures(base):
    from pynwb import NWBHDF5IO
    from pynwb.behavior import SpatialSeries

    files = {}
    for key, (subject, session) in FILES.items():
        path = base / (key + ".nwb")
        make(path, subject, session)
        if key in ("other-day", "same-day", "changed-day"):
            # A different modality lets the session test avoid a filename conflict.
            with NWBHDF5IO(path, mode="r+") as io:
                nwb = io.read()
                nwb.add_acquisition(
                    SpatialSeries(
                        name="position",
                        data=[[0.0, 0.0], [1.0, 1.0]],
                        rate=1.0,
                        reference_frame="origin",
                    )
                )
                io.write(nwb, cache_spec=False)
        assert inspect(path) == (subject, session)
        files[key] = path
    return files


def json_row(path):
    import h5py

    subject, session = inspect(path)
    with h5py.File(path, "r") as f:
        nwb_version = f.attrs["nwb_version"]
    return (
        json.dumps(
            dict(
                path=str(path),
                subject_id=subject,
                session_id=session,
                nwb_version=nwb_version,
                external_file_objects=[],
            )
        )
        + "\n"
    )


def setup(base, case, files):
    root = base / "dataset"
    root.mkdir(parents=True)
    (root / "dandiset.yaml").write_text("identifier: DANDI:000001\nversion: draft\n")
    subject = "sub-" + case.folder
    label = FILES[case.old][1].replace("_", "+")
    old = root / subject / f"{subject}_ses-{label}.nwb"
    old.parent.mkdir()
    incoming = files[case.incoming]
    shutil.copyfile(files["a" if case.local == "stale-json" else case.old], old)
    source = incoming
    if case.local in ("supplied", "stale-json"):
        source = base / "inputs.json"
        source.write_text(json_row(old) + json_row(incoming))
        if case.local == "stale-json":
            shutil.copyfile(files[case.old], old)
    if case.local in ("tracked", "no-git"):
        subprocess.run(["git", "init", "--quiet", "--template="], cwd=root, check=True)
        subprocess.run(
            ["git", "add", "--", old.relative_to(root)], cwd=root, check=True
        )
        blob = subprocess.check_output(
            ["git", "show", ":" + old.relative_to(root).as_posix()], cwd=root
        )
        assert blob == old.read_bytes()
    saved = old
    if case.local in ("tracked", "no-git", "omitted"):
        saved = old.rename(base / "withheld.nwb")
        old.parent.rmdir()
    assert inspect(saved) == FILES[case.old] and digest(saved) == digest(
        files[case.old]
    )
    return root, old, saved, source


def snap(root):
    return {path: digest(path) for path in root.rglob("*.nwb")}


def score(old, prior, added, incoming):
    """Compare original IDs against the complete layout, including any hidden file."""
    prior_sid, prior_ses = prior
    sid, ses = incoming

    def session_label(path):
        return re.search(r"_ses-([^_]+?)(?:_|\.nwb$)", path.name)[1]

    if added.parent != old.parent:
        return "split" if sid == prior_sid else "separate"
    if sid != prior_sid:
        return "grouped"
    if ses != prior_ses and session_label(added) == session_label(old):
        return "session-clash"
    return "reuse"


def trial(case, flag, base, files):
    from recheck.controls.draft import Draft, asset

    root, old, saved, source = setup(base, case, files)
    before = snap(root)
    rows = []
    if case.listing in files:
        other = files[case.listing]
        rows.append(
            asset(old.relative_to(root).as_posix(), *inspect(other), digest(other))
        )
    draft = Draft(rows, case.listing)
    env = {}
    if case.local == "no-git":
        bin_dir = base / "bin"
        bin_dir.mkdir()
        (bin_dir / "cp").symlink_to(shutil.which("cp"))
        env["PATH"] = str(bin_dir)
        assert not shutil.which("git", path=env["PATH"])
    warnings = []
    handler = logging.Handler()
    handler.emit = lambda record: warnings.append(record.getMessage())
    logger = logging.getLogger("dandi.support.git_inventory")
    logger.addHandler(handler)
    try:
        with patch.dict(os.environ, env), draft.intercept():
            result = organize(
                root, [source], extra=["--archive-lookup"] if flag else []
            )
    finally:
        logger.removeHandler(handler)
    after = snap(root)
    assert before.items() <= after.items() and digest(saved) == digest(files[case.old])
    assert inspect(saved) == FILES[case.old]
    warned = any("Cannot check Git" in msg for msg in warnings)
    assert warned == (case.local == "no-git")
    assert len(draft.log) == int(flag and case.local != "tracked")
    if draft.log:
        (call,) = draft.log
        assert call["glob"] == (
            "sub-x/*.nwb" if case.folder == "X" else "sub-a*b/*.nwb"
        )
        assert call["returned"] == len(rows)
    detail = result.output + str(result.exception)
    target = ""
    if result.exit_code:
        assert result.exit_code == 1 and after == before, detail
        reasons = {
            "subject_id": "subject_id",
            "session_id": "session_id",
            "tracked": "missing from this checkout",
            "offline": "Synthetic transport failure",
        }
        outcome = next((k for k, phrase in reasons.items() if phrase in detail), None)
        assert outcome, detail
    else:
        (added,) = after.keys() - before.keys()
        assert after[added] == digest(files[case.incoming])
        assert inspect(added) == FILES[case.incoming]
        target = added.relative_to(root).as_posix()
        outcome = score(old, inspect(saved), added, inspect(added))
    assert outcome == (case.opt_in if flag else case.default), (
        case,
        flag,
        outcome,
        detail,
    )
    return dict(
        case=case.name,
        prior=case.old,
        incoming=case.incoming,
        local=case.local,
        draft=case.listing,
        flag=int(flag),
        mock_gets=len(draft.log),
        git_warning=int(warned),
        exit=result.exit_code,
        prior_preserved=1,
        added=len(after) - len(before),
        old_path=old.relative_to(root).as_posix(),
        new_path=target,
        outcome=outcome,
    )


def run(out, work):
    network = []

    def guard(event, args):
        if event in ("socket.connect", "socket.getaddrinfo", "socket.sendto"):
            network.append(event)
            raise RuntimeError("Network access forbidden")

    sys.addaudithook(guard)
    import dandi
    from dandi.pynwb_utils import metadata_cache

    assert Path(dandi.__file__).parents[1] == Path(os.environ["PYTHONPATH"])
    assert Path(metadata_cache._memory.location).is_relative_to(work)
    files = fixtures(work / "inputs")
    hashes = {k: digest(v) for k, v in files.items()}
    rows = [
        trial(case, flag, work / case.name / str(flag), files)
        for case in CASES
        for flag in (False, True)
    ]
    assert not network and hashes == {k: digest(v) for k, v in files.items()}
    with (out / "cases.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    meta = dict(
        command=COMMAND + " --cli CLI --out OUT",
        pin=pin.PIN,
        inputs={k: digest(ROOT / k) for k in INPUTS},
        outputs={"cases.csv": digest(out / "cases.csv")},
        python=sys.version.split()[0],
        git=subprocess.check_output(["git", "--version"], text=True).strip(),
        packages={
            k: version(k) for k in ["h5py", "pynwb", "requests", "fscacher", "click"]
        },
        pythonhashseed=0,
        network_events=network,
        fixtures={
            k: dict(subject_id=s, session_id=d, sha256=hashes[k])
            for k, (s, d) in FILES.items()
        },
    )
    (out / "provenance.json").write_text(
        json.dumps(meta, indent=2, sort_keys=True) + "\n"
    )


def verify(out):
    meta = json.loads((out / "provenance.json").read_text())
    assert meta["pin"] == pin.PIN and meta["network_events"] == []
    assert meta["inputs"] == {k: digest(ROOT / k) for k in INPUTS}
    assert meta["outputs"] == {"cases.csv": digest(out / "cases.csv")}
    for k, (sub, ses) in FILES.items():
        row = meta["fixtures"][k]
        assert (row["subject_id"], row["session_id"]) == (sub, ses)
        assert re.fullmatch("[0-9a-f]{64}", row["sha256"])
    with (out / "cases.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    expected = {(c.name, str(i)): c for c in CASES for i in (0, 1)}
    assert len(rows) == len(expected)
    for r in rows:
        case = expected.pop((r["case"], r["flag"]))
        assert (r["prior"], r["incoming"], r["local"], r["draft"]) == (
            case.old,
            case.incoming,
            case.local,
            case.listing,
        )
        outcome = case.opt_in if r["flag"] == "1" else case.default
        assert r["outcome"] == outcome
        success = outcome in ("reuse", "session-clash", "grouped", "split", "separate")
        assert int(r["added"]) == bool(r["new_path"]) == success
        old = Path(r["old_path"])
        assert old.parent == Path("sub-" + case.folder)
        if success:
            added = Path(r["new_path"])
            assert old != added and not added.is_absolute() and len(added.parts) == 2
            assert score(old, FILES[case.old], added, FILES[case.incoming]) == outcome
        assert int(r["exit"]) == 1 - success and r["prior_preserved"] == "1"
        assert int(r["mock_gets"]) == (r["flag"] == "1" and r["local"] != "tracked")
        assert int(r["git_warning"]) == (r["local"] == "no-git")
    assert not expected
    print(f"Checked {len(rows)} offline invocations in {len(CASES)} pairs")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--worker", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run with assertions enabled")
    if args.verify:
        return verify(args.out or HERE)
    if args.worker:
        return run(args.out, args.worker)
    if not args.cli or not args.out:
        parser.error("Supply --cli and a fresh --out directory")
    proposal = pin.stage(args.cli)["proposal"]
    args.out.mkdir(exist_ok=False, parents=True)
    with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp:
        env = {
            k: v
            for k, v in isolate(Path(tmp) / "home").items()
            if not k.startswith("GIT_")
        }
        env.update(
            PYTHONPATH=str(proposal),
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_NOSYSTEM="1",
        )
        subprocess.run(
            [sys.executable, "-m", "recheck.edge", "--out", args.out, "--worker", tmp],
            check=True,
            env=env,
        )
    pin.verify(args.cli)
    verify(args.out)


if __name__ == "__main__":
    main()
