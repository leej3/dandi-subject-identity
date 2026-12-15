"""Positive and contradictory live controls using a pre-existing public Git tree."""

import argparse
from collections import defaultdict
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile
import time

from experiments.support import digest, isolate, make, organize, SCRATCH, ROOT
from .pin import verify, stage, ORGANIZE

DRAFT = "001203"
COMMIT = "709e791c1c205a1736cb0d8964a5693f21531145"


def source(repo, manifests):
    def git(*cmd):
        return subprocess.check_output(
            ["git", "--no-optional-locks", "-C", str(repo), *cmd],
            stderr=subprocess.DEVNULL,
        )

    if git("rev-parse", "HEAD").decode().strip() != COMMIT:
        raise ValueError("Expected pinned Dandiset HEAD")
    inventory = json.loads(Path("data/index.json").read_text())
    file = manifests / (DRAFT + ".json")
    if digest(file) != inventory[DRAFT][1]:
        raise ValueError("Manifest mismatch")
    rows = json.loads(file.read_bytes())
    assert len(rows) == inventory[DRAFT][0]
    groups = defaultdict(list)
    for r in rows:
        p = r["path"]
        if not p.endswith(".nwb"):
            continue
        old = repo / p
        assert old.is_symlink() and not old.exists()
        link = os.readlink(old)
        assert (
            not os.path.isabs(link) and link == git("show", COMMIT + ":" + p).decode()
        )
        target = old.resolve()
        assert target.is_relative_to((repo / ".git/annex/objects").resolve())
        key = re.fullmatch(r"SHA256E-s(\d+)--([0-9a-f]{64})\.nwb", target.name)
        assert (
            key
            and key[2] == r["digest"]["dandi:sha2-256"]
            and int(key[1]) == r["contentSize"]
        )
        groups[p.split("/")[0]].append((r, link))
    return groups


def measure(repo, manifests, base):
    import dandi.organize
    import requests
    from unittest.mock import patch

    assert digest(Path(dandi.organize.__file__)) == ORGANIZE
    groups = source(repo, manifests)
    result = dict(
        dandiset=DRAFT,
        git_commit=COMMIT,
        commit_time=subprocess.check_output(
            ["git", "-C", str(repo), "log", "-1", "--format=%cI"], text=True
        ).strip(),
        observed_dropped_sha256e=sum(map(len, groups.values())),
        repeated_groups=sum(len(v) > 1 for v in groups.values()),
        trials=[],
    )
    folder, group = next((f, g) for f, g in groups.items() if len(g) == 2)
    row, link = group[0]
    name = row["path"]
    sid = row["wasAttributedTo"][0]["identifier"]
    assert folder == "sub-" + sid.replace("_", "-") and "_" in sid
    get = requests.get
    for case, identity in (("same", sid), ("different", sid.replace("_", "-", 1))):
        path = base / (case + ".nwb")
        make(path, identity, "SyntheticDay99")
        for flag in (False, True):
            root = base / f"run-{case}-{int(flag)}"
            old = root / name
            old.parent.mkdir(parents=True)
            old.symlink_to(link)
            assert old.resolve().is_relative_to(root / ".git/annex/objects")
            (root / "dandiset.yaml").write_text("identifier: DANDI:" + DRAFT + "\n")
            calls = []

            def record(url, **kwargs):
                assert flag and not calls
                assert (
                    url
                    == f"https://api.dandiarchive.org/api/dandisets/{DRAFT}/versions/draft/assets/"
                )
                assert kwargs["params"] == dict(path=name, metadata="true")
                start = time.perf_counter()
                res = get(url, **kwargs)
                ms = round(1000 * (time.perf_counter() - start), 3)
                data = res.json()
                exact = [a for a in data["results"] if a["path"] == name]
                assert len(exact) == 1 and not data["next"]
                md = exact[0]["metadata"]
                assert (
                    md["path"] == name
                    and md["digest"]["dandi:sha2-256"]
                    == row["digest"]["dandi:sha2-256"]
                )
                ids = [
                    p.get("identifier")
                    for p in md["wasAttributedTo"]
                    if p.get("schemaKey") == "Participant"
                ]
                assert ids == [sid]
                calls.append(
                    dict(
                        status=res.status_code,
                        ms=ms,
                        bytes=len(res.content),
                        exact_path=True,
                        digest_match=True,
                        participant_agrees=ids == [identity],
                    )
                )
                return res

            time.sleep(1.1 if flag else 0.04)
            # Warm the incoming metadata independently in both arms.
            from dandi.metadata.nwb import get_metadata

            get_metadata(path)
            with patch.object(requests, "get", record):
                start = time.perf_counter()
                cmd = organize(root, [path], extra=["--archive-lookup"] if flag else [])
                wall = round((time.perf_counter() - start) * 1000, 3)
            assert len(calls) == int(flag)
            assert old.is_symlink() and os.readlink(old) == link
            additions = set(root.rglob("*.nwb")) - {old}
            ok = case == "same" and flag
            assert (cmd.exit_code == 0) == ok and len(additions) == int(ok)
            if ok:
                new = additions.pop()
                assert new.parent == old.parent and digest(new) == digest(path)
            else:
                assert "subject_id" in cmd.output + str(cmd.exception)
            result["trials"].append(
                dict(
                    case=case,
                    archive=flag,
                    exit=cmd.exit_code,
                    placed=ok,
                    old_preserved=True,
                    wall_ms=wall,
                    calls=calls,
                    synthetic_sha256=digest(path),
                )
            )
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo", required=True, type=Path)
    p.add_argument("--manifests", required=True, type=Path)
    p.add_argument("--cli", required=True, type=Path)
    p.add_argument("--output", type=Path, default=SCRATCH / "independent.json")
    p.add_argument("--live", action="store_true", required=True)
    args = p.parse_args()
    if args.output.exists():
        p.error("Choose a fresh output")
    if not __debug__:
        p.error("Verification requires assertions")
    if os.environ.get("IDENTITY_CHILD"):
        data = measure(args.repo, args.manifests, Path(os.environ["IDENTITY_CHILD"]))
        data.update(
            command="python -m followup.independent --live --repo REPO --cli CLI --manifests DIR --output FILE",
            pin=verify(args.cli),
            python=platform.python_version(),
            seed=None,
            inputs={
                p: digest(Path(p))
                for p in (
                    "data/index.json",
                    "experiments/pixi.lock",
                    "experiments/support.py",
                    "followup/pin.py",
                    "followup/independent.py",
                )
            },
        )
        args.output.parent.mkdir(exist_ok=True, parents=True)
        with args.output.open("x") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
        print(
            data["observed_dropped_sha256e"],
            "verified keys",
            len(data["trials"]),
            "trials",
        )
    else:
        src = stage(args.cli)["proposal"]
        with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp:
            env = isolate(Path(tmp) / "home")
            env.update(PYTHONPATH=str(src), IDENTITY_CHILD=tmp)
            subprocess.run(
                [sys.executable, "-m", "followup.independent", *sys.argv[1:]],
                env=env,
                cwd=ROOT,
                check=True,
            )


if __name__ == "__main__":
    main()
