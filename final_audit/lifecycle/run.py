"""Verify which local identity checks survive a change in storage or CLI version."""

import argparse
import csv
from hashlib import sha256
from importlib.metadata import version
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = "89499b0c30ce25110b466f7b860583a5282d48b5"
MODES = ("copy", "move", "hardlink", "symlink")
KEYS = ("SHA256E", "SHA256", "SHA512E", "SHA512", "WORM")
CASES = (*MODES, *KEYS, "old-only", "early-drop", "changed", "ls")
READABLE = tuple(c for c in CASES if c not in ("old-only", "early-drop"))
VERIFIED = {
    "copy",
    "move",
    "hardlink",
    "SHA256E",
    "SHA256",
    "SHA512E",
    "SHA512",
    "ls",
}
DROPPED = ("dropped", "disabled", "other-path", "token-change", "recovered")
PHASES = {
    "before-annex": (*MODES, "early-drop"),
    "old-locked": ("SHA256E", "old-only"),
    "promote": READABLE,
    "warm": READABLE,
    "unlocked": ("changed",),
    "other-path": ("SHA256E",),
    "disabled": ("SHA256E",),
    "token-change": ("SHA256E",),
    "dropped": CASES,
    "addition": CASES,
    "restored": ("early-drop",),
    "recovered": ("early-drop",),
}
INPUTS = (
    "experiments/support.py",
    "experiments/pixi.toml",
    "experiments/pixi.lock",
    "experiments/annex/pixi.toml",
    "experiments/annex/pixi.lock",
    "final_audit/lifecycle/run.py",
)


def checksum(p):
    return sha256(Path(p).read_bytes()).hexdigest()


def target(case):
    label = f"sub-A+{CASES.index(case)}"
    return Path(label, f"{label}_ses-D+1.nwb")


def worker(phase, work):
    """Run one transition in a new interpreter. Observe only the prior recording."""
    active = set()
    counts = dict(network_attempts=0)

    def monitor(event, args):
        if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
            counts["network_attempts"] += 1
            raise AssertionError("Unexpected network access")
        if event == "open" and active and args[0] in active:
            counts["python_opened"] += 1

    sys.addaudithook(monitor)
    import h5py
    import dandi

    if phase == "token-change":
        # Exercise version invalidation without installing an unrelated release.
        assert "dandi.pynwb_utils" not in sys.modules
        dandi.__version__ = "9999.0"
    from dandi.metadata import nwb
    from dandi.pynwb_utils import dandi_cache_tokens, metadata_cache
    from dandi.support.digests import Digester
    from click.testing import CliRunner
    from dandi.cli.cmd_ls import ls
    from experiments.support import make, organize

    assert Path(dandi.__file__).parents[1] == Path(os.environ["STAGE"])
    assert Path(metadata_cache._memory.location).is_relative_to(work)
    repo = work / "repo"
    incoming = work / "incoming"
    if phase == "create":
        for case in CASES:
            source = repo / "inputs" / f"{case}.nwb"
            subject = f"A_{CASES.index(case)}"
            make(incoming / f"{case}.nwb", subject, "2")
            if case in MODES or case == "early-drop":
                make(source, subject, "D_1")
                mode = "copy" if case == "early-drop" else case
                result = organize(repo, [source], mode)
                assert result.exit_code == 0, (result.output, result.exception)
                p = repo / target(case)
                assert p.exists()
                if mode == "copy":
                    assert not p.samefile(source) and not p.is_symlink()
                if mode == "hardlink":
                    assert p.samefile(source) and not p.is_symlink()
                if mode == "move":
                    assert not source.exists()
                if mode == "symlink":
                    assert p.is_symlink() and p.samefile(source)
            else:
                make(repo / target(case), subject, "D_1")
        make(work / "changed.nwb", "different", "D_1")

    def count(original, field):
        def call(*args, **kw):
            path = args[0] if field == "extractions" else args[1]
            path = getattr(path, "filepath", path)
            if not isinstance(path, (str, Path)):
                path = getattr(path, "name", None)
            if isinstance(path, (str, Path)) and str(path) in active:
                counts[field] += 1
            return original(*args, **kw)

        return call

    Digester.__call__ = count(Digester.__call__, "digest_reads")
    nwb._get_pynwb_metadata = count(nwb._get_pynwb_metadata, "extractions")
    h5py.File.__init__ = count(h5py.File.__init__, "hdf5_opened")
    rows = []
    for case in PHASES.get(phase, ()):
        p = repo / ("other.nwb" if phase == "other-path" else target(case))
        expected = f"A_{CASES.index(case)}"
        form = "regular"
        if p.is_symlink():
            form = "locked" if "annex/objects/" in str(p.readlink()) else "symlink"
            if not p.exists():
                form = "dropped" if form == "locked" else "broken-symlink"
        counts.update(extractions=0, digest_reads=0, python_opened=0, hdf5_opened=0)
        active.update((str(p), str(p.resolve())))
        if phase in DROPPED:
            assert not p.exists()
            ids = nwb.get_cached_annex_ids(p)
            if ids:
                assert (ids["subject_id"], ids["session_id"]) == (expected, "D_1")
            result = "hit" if ids else "miss"
        elif phase == "addition":
            before = set(repo.glob("sub-*/**/*.nwb"))
            result = organize(repo, [incoming / f"{case}.nwb"])
            added = p.with_name(p.name.replace("D+1", "2"))
            if result.exit_code == 0:
                assert set(repo.glob("sub-*/**/*.nwb")) == before | {added}
                assert added.is_file() and checksum(added) == checksum(
                    incoming / f"{case}.nwb"
                )
                result = "accepted"
            else:
                assert (
                    set(repo.glob("sub-*/**/*.nwb")) == before
                    and "subject" in (result.output + str(result.exception)).lower()
                ), (case, result.output, result.exception)
                result = "stopped"
            assert not p.exists()
        else:
            assert p.is_file()
            if phase == "unlocked":
                assert not p.is_symlink() and not nwb.get_cached_annex_ids(p)
                expected = "different"
            if case == "ls":
                listing = CliRunner().invoke(
                    ls, ["-f", "json", "-F", "subject_id,session_id", str(p)]
                )
                assert listing.exit_code == 0, (listing.output, listing.exception)
                (ids,) = json.loads(listing.stdout)
            else:
                ids = nwb.get_metadata(p)
            assert (ids["subject_id"], ids["session_id"]) == (expected, "D_1")
            result = "changed" if phase == "unlocked" else "matched"
        active.clear()
        # One extraction can open HDF5 more than once. Record any access.
        counts["python_opened"] = int(counts["python_opened"] > 0)
        counts["hdf5_opened"] = int(counts["hdf5_opened"] > 0)
        rows.append(dict(case=case, phase=phase, form=form, result=result, **counts))
    assert not counts["network_attempts"]
    print(
        json.dumps(
            dict(tokens=dandi_cache_tokens, rows=rows, fscacher=version("fscacher"))
        )
    )


def run(cli, revision, work):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
        GIT_ALLOW_PROTOCOL="",
        GIT_TERMINAL_PROMPT="0",
        HOME=str(work),
        XDG_CACHE_HOME=str(work),
        TMPDIR=str(work),
        DANDI_CACHE="",
        DANDI_NO_ET="1",
        PYTHONHASHSEED="0",
        PYTHONNOUSERSITE="1",
        PYTHONDONTWRITEBYTECODE="1",
    )
    repo = work / "repo"
    repo.mkdir()

    def git(*args, folder=repo, binary=False):
        data = subprocess.check_output(["git", "-C", folder, *args], env=env)
        return data if binary else data.decode().strip()

    assert Path(shutil.which("git-annex")).is_relative_to(Path(sys.prefix))
    git("init", "--quiet", "--template=")
    git("config", "--local", "annex.private", "true")
    git("config", "user.email", "fixture@example.invalid")
    git("config", "user.name", "Synthetic cache fixture")
    assert git("config", "--bool", "annex.private") == "true"
    git("annex", "init", "fixture")
    assert git("config", "--bool", "annex.private") == "true" and not git("remote")
    (repo / "dandiset.yaml").write_text("{}\n")

    revised = git("rev-parse", "--verify", f"{revision}^{{commit}}", folder=cli)
    for commit in (BASE, revised):
        raw = git("archive", commit, "dandi", folder=cli, binary=True)
        with tarfile.open(fileobj=io.BytesIO(raw)) as f:
            f.extractall(work / commit, filter="data")

    python = ROOT / "experiments/.pixi/envs/default/bin/python"
    rows = []
    tokens = {}
    versions = set()

    def phase(name, commit=revised):
        stage = work / commit
        output = subprocess.check_output(
            [python, "-B", __file__, "worker", name, work],
            cwd=ROOT,
            text=True,
            env=dict(
                env,
                STAGE=str(stage),
                PYTHONPATH=os.pathsep.join(map(str, (stage, ROOT))),
                DANDI_CACHE="ignore" if name == "disabled" else "",
            ),
        )
        data = json.loads(output)
        versions.add(data["fscacher"])
        if name == "token-change":
            expected = tokens[commit].copy()
            expected[1] = "9999.0"
            assert expected != tokens[commit] and data["tokens"] == expected
        else:
            assert tokens.setdefault(commit, data["tokens"]) == data["tokens"]
        rows.extend(data["rows"])

    phase("create", commit=BASE)
    phase("before-annex")
    for backend in KEYS:
        paths = [target(c) for c in CASES if (c if c in KEYS else "SHA256E") == backend]
        git("annex", "add", "--backend=" + backend, "--", *paths)
    assert (repo / target("symlink")).resolve() == repo / "inputs/symlink.nwb"
    for case in CASES:
        if case != "symlink":
            key = (repo / target(case)).readlink().name
            assert key.split("-")[0] == (case if case in KEYS else "SHA256E")
    phase("old-locked", BASE)
    git("annex", "drop", "--force", "--", target("old-only"), target("early-drop"))
    phase("promote")
    phase("warm")
    assert tokens[BASE] == tokens[revised], (
        "Test requires the same cache version tokens"
    )

    change = target("changed")
    initial_key = (repo / change).readlink().name
    git("annex", "unlock", "--", change)
    shutil.copyfile(work / "changed.nwb", repo / change)
    phase("unlocked")
    git("annex", "add", "--backend=SHA256E", "--", change)
    git("annex", "lock", "--", change)
    assert (repo / change).readlink().name != initial_key
    source = Path("inputs/symlink.nwb")
    git("annex", "add", "--backend=SHA256E", "--", source)
    git(
        "annex",
        "drop",
        "--force",
        "--",
        source,
        *(target(c) for c in READABLE if c != "symlink"),
    )
    key = (repo / target("SHA256E")).readlink().name
    git("annex", "fromkey", "--force", key, "other.nwb")
    for name in ("other-path", "disabled", "token-change", "dropped", "addition"):
        phase(name)

    # An earlier miss must not prevent verification after restoring the bytes.
    restore = target("early-drop")
    git("annex", "reinject", "inputs/early-drop.nwb", restore)
    phase("restored")
    git("annex", "drop", "--force", "--", restore)
    phase("recovered")
    assert len(versions) == 1
    return rows, dict(
        baseline=BASE,
        revision=revised,
        git_annex=git("annex", "version", "--raw"),
        git=git("--version"),
        datalad=version("datalad"),
        fscacher=versions.pop(),
        tokens=tokens[BASE],
    )


def check(rows):
    table = {(row["case"], row["phase"]): row for row in rows}
    assert len(table) == len(rows)
    assert set(table) == {
        (case, phase) for phase, cases in PHASES.items() for case in cases
    }
    for (case, phase), row in table.items():
        assert int(row["network_attempts"]) == 0
        if phase in DROPPED or phase == "addition":
            assert (
                int(row["python_opened"])
                == int(row["hdf5_opened"])
                == int(row["extractions"])
                == int(row["digest_reads"])
                == 0
            ), row
            if phase == "addition":
                expected = "accepted" if case in VERIFIED else "stopped"
            elif phase == "recovered" or (phase == "dropped" and case in VERIFIED):
                expected = "hit"
            else:
                expected = "miss"
            assert row["result"] == expected, row
        elif phase == "unlocked":
            assert row["result"] == "changed" and int(row["extractions"]) == 1
        elif phase == "before-annex" and case == "symlink":
            assert int(row["extractions"]) == 1 and int(row["hdf5_opened"]) > 0, row
        elif phase in ("before-annex", "warm"):
            assert (
                int(row["hdf5_opened"])
                == int(row["extractions"])
                == int(row["digest_reads"])
                == 0
            ), row
        elif phase in ("promote", "restored"):
            extracted = case not in ("SHA256E", "symlink")
            assert int(row["extractions"]) == int(extracted), row
            assert (int(row["hdf5_opened"]) > 0) == extracted, row
            assert int(row["digest_reads"]) == int(case not in ("WORM", "symlink")), row
        elif phase == "old-locked":
            assert int(row["extractions"]) == 1 and int(row["hdf5_opened"]) > 0, row
        else:
            raise AssertionError(phase)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", type=Path)
    parser.add_argument("--revision")
    parser.add_argument("--out", type=Path, default=HERE / "results")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    data = args.out / "transitions.csv"
    proof = args.out / "provenance.json"
    if args.verify:
        with data.open() as f:
            rows = list(csv.DictReader(f))
        check(rows)
        saved = json.loads(proof.read_text())
        assert saved["baseline"] == BASE
        assert set(saved["inputs"]) == set(INPUTS)
        assert saved["rows"] == checksum(data)
        for name, h in saved["inputs"].items():
            assert checksum(ROOT / name) == h
    else:
        if not args.cli or not args.revision or args.out.exists():
            parser.error("Supply --cli, --revision and a new --out directory")
        (ROOT / "scratch").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT / "scratch") as tmp:
            rows, saved = run(args.cli.resolve(), args.revision, Path(tmp))
        check(rows)
        args.out.mkdir(parents=True)
        with data.open("w") as f:
            writer = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        saved.update(
            inputs={p: checksum(ROOT / p) for p in INPUTS}, rows=checksum(data)
        )
        proof.write_text(json.dumps(saved, sort_keys=True, indent=2) + "\n")
    print(f"Verified {len(rows)} observations for {len(CASES)} cache transitions.")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled.")
    if sys.argv[1:2] == ["worker"]:
        worker(sys.argv[2], Path(sys.argv[3]))
    else:
        main()
