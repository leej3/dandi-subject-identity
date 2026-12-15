"""Benchmark local repeats in the revised CLI and unmodified PR."""

from argparse import ArgumentParser
from contextlib import ExitStack
import csv
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
from time import perf_counter_ns as clock

from bench.cases import Case, build
from bench.run import environment
from experiments.support import ROOT, SCRATCH, digest, isolate
from followup import pin

SEED = 1981
CMD = [sys.executable, "-m", "followup.timing.worker"]


def cases():
    yield Case("returning-subjects", "plain-5", 50, 5, 1, "Test1", "Test1", "Test1")
    for n in (1, 5, 43, 100):
        for style, label in (("legacy", "Test-1"), ("plus", "Test+1")):
            yield Case("returning-subjects", f"{style}-{n}", max(50, n), n, 1, label)


def worker(src, home):
    return dict(isolate(home), PYTHONPATH=str(src), DANDI_NO_ET="1")


def request(proc, job):
    proc.stdin.write(json.dumps(job) + "\n")
    proc.stdin.flush()
    text = proc.stdout.readline()
    if not text:
        raise RuntimeError("CLI worker stopped")
    return json.loads(text)


def fresh(env, job):
    data = json.dumps(job).encode()
    start = clock()
    text = subprocess.check_output(CMD, input=data, env=env)
    return {**json.loads(text), "wall_ns": clock() - start}


def validate(row, case, previous, tree, incoming):
    refused = row["arm"] == "pr" and case.label == "Test+1"
    expected = case.prior if case.ambiguous and row["arm"] != "pr" else 0
    warm = row["cache"] == "warm"
    if (
        row["exit"] != int(refused)
        or row["calls"] != expected
        or row["hits"] != expected * warm
        or row["misses"] != expected * (not warm)
        or bool(row["opens"]) != bool(row["misses"])
        or row["labels_ns"] <= 0
    ):
        raise RuntimeError(f"Unanticipated decision or I/O: {row}")
    additions = set(tree.rglob("*.nwb")) - previous
    if refused:
        if additions:
            raise RuntimeError("Prior PR wrote a file before refusing")
        return "refusal"
    if len(additions) != 1:
        raise RuntimeError("Expected exactly one addition")
    path = additions.pop()
    if path.parent.name != "sub-" + case.label or digest(path) != digest(incoming):
        raise RuntimeError("Wrong folder or contents")
    path.unlink()
    return "reuse"


def trials(case, temp, sources, processes, args, hashes):
    tree, (incoming,), originals = build(case, temp / case.name)
    previous = set(tree.rglob("*.nwb"))
    if len(previous) != case.total:
        raise RuntimeError("Unexpected fixture size")
    hashes[case.name] = dict(
        incoming=digest(incoming),
        earlier=sha256("".join(originals.values()).encode()).hexdigest(),
    )
    job = dict(
        tree=str(tree), incoming=str(incoming), prior=case.prior, label=case.label
    )
    rng = random.Random(f"{SEED}-{case.name}")
    for cache in ("cold", "warm"):
        job.update(cache=cache)
        if cache == "warm":
            for proc in processes.values():
                request(proc, dict(job, action="prime"))
        for engine, repetitions in (
            ("click", args.repetitions),
            ("process", args.launches),
        ):
            if case.prior >= 100:
                repetitions = min(repetitions, 3 if engine == "click" else 1)
            job.update(action=engine)
            for rep in range(1, repetitions + 1):
                arms = ["pr", "default", "enabled"]
                rng.shuffle(arms)
                for arm in arms:
                    job.update(arm=arm)
                    key = "pr" if arm == "pr" else "proposal"
                    if engine == "click":
                        metric = request(processes[key], job)
                    else:
                        home = temp / (
                            key if cache == "warm" else f"{case.name}-{arm}-{rep}"
                        )
                        metric = fresh(worker(sources[key], home), job)
                    row = dict(
                        scenario=case.name,
                        prior=case.prior,
                        total=case.total,
                        cache=cache,
                        engine=engine,
                        rep=rep,
                        arm=arm,
                        **metric,
                    )
                    row["outcome"] = validate(row, case, previous, tree, incoming)
                    yield row
    if previous != set(tree.rglob("*.nwb")) or any(
        digest(p) != h for p, h in originals.items()
    ):
        raise RuntimeError("Original tree changed")


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument("--cli", type=Path, required=True)
    p.add_argument("--scenario", choices=[c.name for c in cases()])
    p.add_argument("--repetitions", type=int, default=20)
    p.add_argument("--launches", type=int, default=3)
    p.add_argument(
        "--output",
        type=Path,
        default=Path("scratch/timing")
        / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
    )
    args = p.parse_args()
    if args.repetitions < 1 or args.launches < 0:
        p.error("Need positive repetitions and nonnegative launches")
    args.output.mkdir(exist_ok=True, parents=True)
    if (args.output / "samples.csv").exists():
        p.error("Choose a new directory to preserve earlier timings")
    pin_info = pin.verify(args.cli)
    sources = pin.stage(args.cli)
    files = [
        "followup/timing/__main__.py",
        "followup/timing/worker.py",
        "followup/pin.py",
        "bench/cases.py",
        "bench/run.py",
        "experiments/support.py",
        "experiments/pixi.toml",
        "experiments/pixi.lock",
    ]
    details = dict(
        created=datetime.now(timezone.utc).isoformat(),
        cli=pin_info,
        environment=environment(),
        seed=SEED,
        fixtures={},
        command="pixi run --manifest-path experiments/pixi.toml --locked python -m followup.timing --cli <checkout>"
        + (f" --scenario {args.scenario}" if args.scenario else "")
        + f" --repetitions {args.repetitions} --launches {args.launches} --output <output>",
        inputs={f: digest(Path(f)) for f in files},
    )
    with tempfile.TemporaryDirectory(dir=SCRATCH) as work, ExitStack() as stack:
        temp = Path(work)
        os.environ.update(isolate(temp / "fixtures"))
        processes = {
            k: stack.enter_context(
                subprocess.Popen(
                    CMD,
                    env=worker(sources[k], temp / k),
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    text=True,
                    cwd=ROOT,
                )
            )
            for k in ("pr", "proposal")
        }
        # Import each command before timed in-process runs. The dry fixture
        # has a plain subject and no earlier recordings.
        tree, (incoming,), _ = build(
            Case("returning-subjects", "prime", 0, 0, 1, "Test1", "Test1", "Test1"),
            temp / "warmup",
        )
        for proc in processes.values():
            request(
                proc,
                dict(
                    action="click",
                    cache="cold",
                    tree=str(tree),
                    incoming=str(incoming),
                    prior=0,
                    label="Test1",
                    arm="default",
                ),
            )
            next(tree.rglob("*.nwb")).unlink()
        table = temp / "samples.csv"
        with table.open("w") as f:
            writer = None
            for case in cases():
                if args.scenario and args.scenario != case.name:
                    continue
                print("Measuring", case.name, flush=True)
                for row in trials(
                    case, temp, sources, processes, args, details["fixtures"]
                ):
                    if writer is None:
                        writer = csv.DictWriter(
                            f, fieldnames=list(row), lineterminator="\n"
                        )
                        writer.writeheader()
                    writer.writerow(row)
                f.flush()
        table.replace(args.output / "samples.csv")
    details["samples_sha256"] = digest(args.output / "samples.csv")
    (args.output / "run.json").write_text(
        json.dumps(details, indent=2, sort_keys=True) + "\n"
    )
    from .report import report

    report(args.output)
    print("Saved", args.output)


if __name__ == "__main__":
    main()
