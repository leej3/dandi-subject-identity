"""Read only public Git trees and symlink objects at pinned commits. Never get content."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import posixpath
import re
import subprocess
import tempfile
import time

from experiments.support import SCRATCH, digest

PINS = {
    "001706": "c13a9e2defb19b9c5c467c04ed2585736735e84c",
    "001460": "6077c40db005906078ff33a64782676a66a491b8",
    "001092": "cfd542950d029894b70ba4e01511c4c8aeee7bec",
    "001250": "64b835481a28668b52bf3781f061ec749774deaf",
    "001538": "6b58213494b11118e3108cb874e4b8b910c9880a",
    "000246": "7bf898ab07a517baefed08d1102aee4949f38e7e",
    "000552": "1bfadb7a80923ae91ad0d8870f5f74051a0d134b",
    "001211": "62d4a6c251a32961e1457f7eaff7a664f35abd9f",
    "002105": "f2631ec47356260b9e59ab52e5b1010dd5af6631",
}


def links(i, commit):
    with tempfile.TemporaryDirectory(dir=SCRATCH) as work:

        def git(*args, data=None):
            result = subprocess.run(
                ["git", *args],
                input=data,
                cwd=work,
                capture_output=True,
                env=dict(
                    os.environ,
                    GIT_TERMINAL_PROMPT="0",
                    GIT_CONFIG_GLOBAL=os.devnull,
                    GIT_CONFIG_NOSYSTEM="1",
                    GIT_NO_LAZY_FETCH="1",
                ),
                timeout=60,
            )
            if result.returncode or b"filtering not recognized" in result.stderr:
                raise RuntimeError(
                    f"Git {args[0]} failed on {i}: {result.stderr[:140]!r}"
                )
            return result.stdout

        git("init", "-q", "--bare")
        git("config", "annex.private", "true")
        git("remote", "add", "origin", f"https://github.com/dandisets/{i}.git")
        git(
            "fetch",
            "-q",
            "--depth=1",
            "--no-tags",
            "--filter=blob:none",
            "origin",
            commit,
        )
        objects = {}
        for line in git("ls-tree", "-rz", commit).split(b"\0"):
            if not line:
                continue
            spec, path = line.split(b"\t", 1)
            mode, _, oid = spec.split()
            if mode == b"120000" and path.endswith(b".nwb"):
                objects[path.decode()] = oid
        if not objects:
            return {}
        # Request the exact symlink object IDs only. Never check out files.
        keys = b"\n".join(sorted(set(objects.values()))) + b"\n"
        git(
            "fetch",
            "-q",
            "--no-tags",
            "--no-write-fetch-head",
            "--stdin",
            "origin",
            data=keys,
        )
        payload = git("cat-file", "--batch", data=keys).splitlines()
        linked = {}
        for head, text in zip(payload[::2], payload[1::2], strict=True):
            oid, kind, size = head.split()
            assert kind == b"blob" and len(text) == int(size)
            linked[oid] = text.decode()
        return {p: linked[k] for p, k in objects.items()}


def compare(rows, targets):
    counts = Counter(git_links=len(targets))
    for asset in rows:
        path = asset["path"]
        if not path.endswith(".nwb"):
            continue
        counts["nwb"] += 1
        if path not in targets:
            counts["missing_path"] += 1
            continue
        target = posixpath.normpath(
            posixpath.join(posixpath.dirname(path), targets[path])
        )
        key = target.split("/")[-1]
        if not target.startswith(".git/annex/objects/") or target.split("/")[-2] != key:
            counts["other_layout"] += 1
            continue
        match = re.fullmatch(r"(SHA256E?)-s(\d+)--([0-9a-f]{64})(?:[.].*)?", key)
        if not match:
            counts["other_key"] += 1
            continue
        counts[match[1]] += 1
        sha = asset["digest"].get("dandi:sha2-256")
        counts[
            "digest_missing"
            if not sha
            else "verified"
            if sha == match[3] and int(match[2]) == asset["contentSize"]
            else "mismatch"
        ] += 1
    return dict(counts)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifests", required=True, type=Path)
    p.add_argument("--output", type=Path, default=SCRATCH / "keys.json")
    p.add_argument("--dandiset", choices=PINS)
    opt = p.parse_args()
    if opt.output.exists():
        p.error("Choose a fresh output path")
    SCRATCH.mkdir(exist_ok=True)
    index = json.loads(Path("data/index.json").read_text())
    from followup.archive.fixtures import select_cases

    selected = {}
    for case in select_cases(opt.manifests):
        selected.setdefault(case.draft, {}).update({a["path"]: a for a in case.assets})
    report = {}
    for i, commit in PINS.items():
        if opt.dandiset and opt.dandiset != i:
            continue
        file = opt.manifests / (i + ".json")
        assert digest(file) == index[i][1]
        rows = json.loads(file.read_bytes())
        assert len(rows) == index[i][0]
        targets = links(i, commit)
        report[i] = dict(commit=commit, **compare(rows, targets))
        live = compare(selected.get(i, {}).values(), targets)
        report[i].update(
            sampled=live.get("nwb", 0), sampled_match=live.get("verified", 0)
        )
        print(i, report[i], flush=True)
        time.sleep(1)
    detail = dict(
        command="python -m followup.keys --manifests DIR --output FILE",
        inputs={
            k: digest(Path(k))
            for k in [
                "followup/keys.py",
                "followup/archive/fixtures.py",
                "lookup/acquire.py",
                "experiments/annex/pixi.lock",
                "data/index.json",
            ]
        },
        git=subprocess.check_output(["git", "--version"], text=True).strip(),
        dandiset=opt.dandiset,
        results=report,
    )
    opt.output.parent.mkdir(exist_ok=True, parents=True)
    opt.output.write_text(json.dumps(detail, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
