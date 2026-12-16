"""Measure 52 attempted additions with and without evidence of earlier paths."""

import argparse
import csv
import io
import json
import logging
import os
from pathlib import Path
import shutil
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))

from experiments.support import isolate, organize  # noqa: E402
from final_audit.annex.measure import (  # noqa: E402
    AMBIGUOUS,
    PLAIN,
    export,
    git,
    make_sources,
    path_for,
    rows_for,
    sha,
)

BASE = "1871cd982d55e086da84bf47e6487aa89e0be52a"
WEEKS = 52
REPS = 4
CASES = {
    "new": AMBIGUOUS,
    "local-git": AMBIGUOUS,
    "registered-git": AMBIGUOUS,
    "plain-git": PLAIN,
    "copy": AMBIGUOUS,
    "plain-copy": PLAIN,
    "draft": AMBIGUOUS,
    "draft-batch": AMBIGUOUS,
    "warn": AMBIGUOUS,
}
INPUTS = (
    "final_audit/inventory_cost/run.py",
    "experiments/support.py",
    "final_audit/annex/measure.py",
    "final_audit/annex/worker.py",
    "followup/timing/worker.py",
    "recheck/controls/draft.py",
)
TAG = "[ambiguous inventory]"


def fixture(base, files):
    root = base / "fixture"
    root.mkdir()
    git(root, "init", "--quiet", "--template=")
    for subject in (AMBIGUOUS, PLAIN):
        target = path_for(root, subject, "w000")
        target.parent.mkdir()
        shutil.copy2(files[subject, "w000"], target)
    git(root, "add", ".")
    git(
        root,
        "-c",
        "user.name=Synthetic fixture",
        "-c",
        "user.email=fixture@example.invalid",
        "commit",
        "--quiet",
        "-m",
        "test(inventory): track two synthetic NWB recordings",
    )
    assert not git(root, "remote") and len(git(root, "ls-files").splitlines()) == 2


def experiment(case, weeks):
    from dandi.metadata.nwb import get_metadata
    from followup.timing import worker
    from recheck.controls.draft import Draft

    subject = CASES[case]
    root = Path.cwd() / case
    source = root.parent.parent / "inputs" / subject
    inputs = root.parent / (case + "-inputs")
    shutil.copytree(source, inputs)
    files = {}
    if case != "new":
        exclude = None if case.endswith("-git") else shutil.ignore_patterns(".git")
        shutil.copytree(root.parent.parent / "fixture", root, ignore=exclude)
        if case != "local-git":
            (root / "dandiset.yaml").write_text("identifier: DANDI:000001\n")
        files = {p: sha(p) for p in root.glob("sub-*/*.nwb")}
        prior = path_for(root, subject, "w000")
        assert get_metadata(prior)["subject_id"] == subject
    flags = []
    if case.startswith("draft"):
        flags = ["--archive-lookup"]
    if case == "warn":
        flags = ["--identity-check", "ambiguous", "inventory", "warn"]
    draft = Draft(
        list(rows_for(root, [prior], subject)) if case.startswith("draft") else [], "ok"
    )
    logs = io.StringIO()
    logger = logging.getLogger("dandi")
    handler = logging.StreamHandler(logs)
    logger.addHandler(handler)
    copied = stopped = git_calls = lookups = opens = elapsed = 0
    incoming = [inputs / f"w{n:03}.nwb" for n in range(1, weeks + 1)]
    batches = [incoming] if case == "draft-batch" else [[p] for p in incoming]
    with draft.intercept():
        for batch in batches:
            worker.old.clear()
            worker.old.update(map(str, files))
            worker.metrics.clear()
            start = perf_counter_ns()
            result = organize(root, batch, extra=flags)
            elapsed += perf_counter_ns() - start
            lookups += worker.metrics["calls"]
            opens += worker.metrics["opens"] + worker.metrics["hdf5"]
            git_calls += worker.metrics["git"]
            assert not worker.metrics["network"]
            if result.exit_code:
                msg = result.output + str(result.exception)
                assert (
                    result.exit_code == 1 and TAG in msg and "--archive-lookup" in msg
                ), (case, msg)
                stopped += len(batch)
            else:
                for current in batch:
                    path = path_for(root, subject, current.stem)
                    assert path not in files and path.is_file()
                    files[path] = sha(current)
                    copied += 1
    logger.removeHandler(handler)
    worker.old.clear()
    assert {p: sha(p) for p in root.glob("sub-*/*.nwb")} == files
    assert all(entry["returned"] == 1 for entry in draft.log)
    return dict(
        case=case,
        commands=len(batches),
        copied=copied,
        inventory_errors=stopped,
        inventory_warnings=logs.getvalue().count(TAG),
        mock_gets=len(draft.log),
        git_calls=git_calls,
        earlier_ids=lookups,
        earlier_opens=opens,
        command_ns=elapsed,
    )


def worker_main(stage, weeks):
    from followup.timing import worker

    network = []

    def audit(event, args):
        if event == "subprocess.Popen" and Path(args[0]).name == "git":
            worker.metrics["git"] += 1
        if event in {"socket.getaddrinfo", "socket.connect", "socket.sendto"}:
            network.append(event)
        if event == "socket.sendto":
            raise RuntimeError("Unexpected network request")
        worker.audit(event, args)

    sys.addaudithook(audit)
    worker.observe()
    src = Path.cwd().parent / "inputs" / PLAIN / "w000.nwb"
    assert organize(Path.cwd() / "preload", [src]).exit_code == 0
    rows = [
        experiment(case, weeks)
        for case in CASES
        if case != "warn" or stage == "revised"
    ]
    assert not network
    print(json.dumps(rows))


def run(cli, revision, out, weeks=WEEKS, reps=REPS):
    for key in list(os.environ):
        if key.startswith("GIT_") and key != "GIT_CONFIG_GLOBAL":
            del os.environ[key]
    os.environ.setdefault("GIT_CONFIG_GLOBAL", os.devnull)
    os.environ.update(
        GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0", GIT_ALLOW_PROTOCOL=""
    )
    with TemporaryDirectory(dir=HERE, prefix=".work-") as tmp:
        base = Path(tmp)
        refs = {
            "prior": export(cli, BASE, base / "prior"),
            "revised": export(cli, revision, base / "revised"),
        }
        python = cli / ".venv/bin/python"
        files, versions = make_sources(base, python, base / "prior", weeks + 1, True)
        originals = {p: sha(p) for p in files.values()}
        sizes = sorted({p.stat().st_size for p in originals})
        fixture(base, files)
        runs = []
        for rep in range(reps):
            for stage in refs if rep % 2 == 0 else reversed(refs):
                with TemporaryDirectory(dir=base) as cwd:
                    env = isolate(Path(cwd) / "home")
                    env.update(
                        PYTHONPATH=str(base / stage),
                        DANDI_NO_ET="1",
                        GIT_CONFIG_GLOBAL=os.devnull,
                    )
                    raw = subprocess.check_output(
                        [python, "-B", __file__, "worker", stage, str(weeks)],
                        env=env,
                        text=True,
                        cwd=cwd,
                    )
                    rows = json.loads(raw)
                    for row in rows:
                        runs.append(dict(repetition=rep + 1, stage=stage, **row))
                    print(
                        rep + 1,
                        stage,
                        {r["case"]: r["copied"] for r in rows},
                        flush=True,
                    )
        assert all(sha(p) == expected for p, expected in originals.items())
    out.mkdir(parents=True)
    path = out / "runs.csv"
    with path.open("w") as f:
        writer = csv.DictWriter(f, fieldnames=list(runs[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(runs)
    provenance = dict(
        commits=refs,
        versions=versions,
        file_sizes=sizes,
        hashes={p: sha(ROOT / p) for p in INPUTS},
        observations=sha(path),
    )
    (out / "provenance.json").write_text(
        json.dumps(provenance, indent=2, sort_keys=True) + "\n"
    )


def verify(out):
    path = out / "runs.csv"
    saved = json.loads((out / "provenance.json").read_bytes())
    assert saved["observations"] == sha(path)
    assert saved["hashes"] == {p: sha(ROOT / p) for p in INPUTS}
    assert saved["commits"]["prior"] == BASE != saved["commits"]["revised"]
    with path.open() as f:
        rows = list(csv.DictReader(f))
    durations = {}
    for rep in range(REPS):
        order = ("prior", "revised") if rep % 2 == 0 else ("revised", "prior")
        for stage in order:
            for case in CASES:
                if case == "warn" and stage == "prior":
                    continue
                row = rows.pop(0)
                assert (row["stage"], row["case"], int(row["repetition"])) == (
                    stage,
                    case,
                    rep + 1,
                )
                copied = (
                    WEEKS
                    if stage == "prior"
                    else {"new": 1, "copy": 0, "registered-git": 0}.get(case, WEEKS)
                )
                assert int(row["copied"]) == copied, row
                assert int(row["inventory_errors"]) == WEEKS - copied
                assert int(row["inventory_warnings"]) == (
                    WEEKS if case == "warn" else 0
                )
                calls = 1 if case == "draft-batch" else WEEKS
                assert int(row["commands"]) == calls
                assert int(row["mock_gets"]) == (
                    calls if case.startswith("draft") else 0
                )
                assert int(row["git_calls"]) == (
                    calls if case.endswith("-git") else 0
                ), row
                assert int(row["earlier_opens"]) == 0, row
                if copied == WEEKS:
                    first = 0 if case == "new" else 1
                    assert int(row["earlier_ids"]) == sum(
                        range(first, first + calls)
                    ), row
                assert int(row["command_ns"]) > 0
                durations.setdefault((case, stage), []).append(
                    int(row["command_ns"]) / 1e9
                )
    assert not rows
    for case in CASES:
        old, new = (durations.get((case, key)) for key in ("prior", "revised"))
        if old:
            diff = median(y - x for x, y in zip(old, new, strict=True))
            print(
                f"{case}: {median(old):.3f} -> {median(new):.3f} s; paired difference {diff:+.3f} s"
            )
        else:
            print(f"{case}: {median(new):.3f} s")
    print(f"Checked {sum(map(len, durations.values()))} groups of {WEEKS} recordings.")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    if sys.argv[1:2] == ["worker"]:
        worker_main(sys.argv[2], int(sys.argv[3]))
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
