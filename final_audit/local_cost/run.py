"""Measure offline organization in a registered Git checkout, without uploading."""

import argparse
import csv
import json
import os
from pathlib import Path
import shutil
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from final_audit.inventory_cost import run as earlier  # noqa: E402

BASE = "8c66d49ef1588110eac015ce5d629c6a0eeee316"
CASES = {
    "registered-git": earlier.AMBIGUOUS,
    "draft-git": earlier.AMBIGUOUS,
    "plain-git": earlier.PLAIN,
    "copy": earlier.AMBIGUOUS,
    "plain-copy": earlier.PLAIN,
    "draft": earlier.AMBIGUOUS,
    "draft-batch": earlier.AMBIGUOUS,
    "new": earlier.AMBIGUOUS,
}
INPUTS = ("final_audit/local_cost/run.py", *earlier.INPUTS)
WEEKS = earlier.WEEKS
REPS = earlier.REPS


def fixture(cli, base, files):
    root = base / "fixture"
    subprocess.run(
        [
            "git",
            "clone",
            "--quiet",
            "--shared",
            "--local",
            "--no-checkout",
            "--template=",
            cli,
            root,
        ],
        env=dict(os.environ, GIT_ALLOW_PROTOCOL="file"),
        check=True,
    )

    def git(*args):
        return earlier.git(root, *args)

    git("remote", "remove", "origin")
    git("update-ref", "HEAD", BASE)
    git("read-tree", "--empty")
    paths = {"dandiset.yaml"}
    (root / "dandiset.yaml").write_text("identifier: DANDI:000001\n")
    for subject in (earlier.AMBIGUOUS, earlier.PLAIN):
        target = earlier.path_for(root, subject, "w000")
        target.parent.mkdir()
        shutil.copy2(files[subject, "w000"], target)
        paths.add(str(target.relative_to(root)))
    git("add", "--", *sorted(paths))
    # Only the disposable clone sees the replacement. No commit is created.
    git("replace", git("rev-parse", "HEAD^{tree}"), git("write-tree"))
    assert set(git("ls-tree", "-r", "--name-only", "HEAD").splitlines()) == paths
    assert set(git("ls-files").splitlines()) == paths
    assert not git("remote") and not git("status", "--porcelain")


def order():
    for n in range(1, REPS + 1):
        for stage in ("prior", "revised") if n % 2 else ("revised", "prior"):
            yield n, stage


def run(cli, revision, out):
    for key in list(os.environ):
        if key.startswith("GIT_"):
            del os.environ[key]
    os.environ.update(
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
        GIT_ALLOW_PROTOCOL="",
        GIT_TERMINAL_PROMPT="0",
    )
    python = cli / ".venv/bin/python"
    runs = []
    with TemporaryDirectory(dir=HERE, prefix=".work-") as tmp:
        base = Path(tmp)
        commits = {
            "prior": earlier.export(cli, BASE, base / "prior"),
            "revised": earlier.export(cli, revision, base / "revised"),
        }
        files, versions = earlier.make_sources(
            base, python, base / "prior", WEEKS + 1, True
        )
        originals = {p: earlier.sha(p) for p in files.values()}
        sizes = sorted({p.stat().st_size for p in originals})
        fixture(cli, base, files)
        for n, stage in order():
            with TemporaryDirectory(dir=base) as cwd:
                env = earlier.isolate(Path(cwd) / "home")
                env.update(PYTHONPATH=str(base / stage), DANDI_NO_ET="1")
                rows = json.loads(
                    subprocess.check_output(
                        [python, "-B", __file__, "worker", stage, str(WEEKS)],
                        env=env,
                        cwd=cwd,
                        text=True,
                    )
                )
                runs.extend(dict(repetition=n, stage=stage, **row) for row in rows)
                print(n, stage, {r["case"]: r["copied"] for r in rows}, flush=True)
        assert all(earlier.sha(p) == digest for p, digest in originals.items())
    out.mkdir(parents=True)
    path = out / "runs.csv"
    with path.open("w") as fp:
        writer = csv.DictWriter(fp, fieldnames=list(runs[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(runs)
    provenance = dict(
        commits=commits,
        versions=versions,
        file_sizes=sizes,
        hashes={p: earlier.sha(ROOT / p) for p in INPUTS},
        observations=earlier.sha(path),
    )
    (out / "provenance.json").write_text(
        json.dumps(provenance, indent=2, sort_keys=True) + "\n"
    )


def verify(out):
    path = out / "runs.csv"
    saved = json.loads((out / "provenance.json").read_bytes())
    assert saved["commits"]["prior"] == BASE != saved["commits"]["revised"]
    assert saved["hashes"] == {p: earlier.sha(ROOT / p) for p in INPUTS}
    assert saved["observations"] == earlier.sha(path)
    with path.open() as fp:
        rows = list(csv.DictReader(fp))
    durations = {}
    for n, stage in order():
        for case in CASES:
            row = rows.pop(0)
            assert (row["repetition"], row["stage"], row["case"]) == (
                str(n),
                stage,
                case,
            )
            calls = 1 if case == "draft-batch" else WEEKS
            copies = {"new": 1, "copy": 0}.get(case, WEEKS)
            if case == "registered-git" and stage == "prior":
                copies = 0
            ids = sum(range(1, calls + 1)) if copies == WEEKS else WEEKS - copies
            expected = dict(
                commands=calls,
                copied=copies,
                inventory_errors=WEEKS - copies,
                inventory_warnings=0,
                mock_gets=calls if case.startswith("draft") else 0,
                git_calls=calls if case.endswith("-git") else 0,
                earlier_ids=ids,
                earlier_opens=0,
            )
            assert all(int(row[k]) == v for k, v in expected.items()), (row, expected)
            assert int(row["command_ns"]) > 0
            durations.setdefault((case, stage), []).append(int(row["command_ns"]) / 1e9)
    assert not rows
    for case in CASES:
        before, after = (durations[case, stage] for stage in ("prior", "revised"))
        print(f"{case}: {median(before):.3f} -> {median(after):.3f} s")
    print(f"Verified {len(CASES) * REPS * 2} groups of {WEEKS} recordings.")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    if sys.argv[1:2] == ["worker"]:
        earlier.CASES = CASES
        earlier.worker_main(sys.argv[2], int(sys.argv[3]))
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--cli", type=Path)
        parser.add_argument("--revision")
        parser.add_argument("--out", type=Path, default=HERE / "results")
        args = parser.parse_args()
        if args.cli:
            assert args.revision and not args.out.exists()
            run(args.cli.resolve(), args.revision, args.out)
        verify(args.out)
