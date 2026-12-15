"""Benchmark paired synthetic additions with the real DANDI persistent cache."""

from argparse import ArgumentParser
import csv
from dataclasses import asdict
from datetime import datetime, timezone
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import random
import subprocess
import sys
import tempfile
from time import perf_counter_ns
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from bench.cases import Case, arms, build, cases  # noqa: E402
from bench.evidence import Check, payloads  # noqa: E402
from experiments import support  # noqa: E402

SEED = 1981


def no_network(event, args):
    if event == "socket.connect":
        raise RuntimeError("Network access forbidden during replay")


def invoke(check, paths, full=False):
    """Control uses the unmodified proposal. Other arms add evidence at label assignment."""
    import dandi.organize as org

    if check.strategy == "input":
        assign = org._assign_labels
        if check.digests and check.case.ambiguous:
            check.decision = "match" if check.case.name == "in-place" else "missing"
    else:
        assign = check.wrap(org._assign_labels)

    with patch.object(org, "_assign_labels", assign):
        if full:
            from click.testing import CliRunner
            from dandi.cli.command import main

            r = CliRunner().invoke(
                main,
                [
                    "organize",
                    "-J",
                    "1",
                    "-f",
                    "copy",
                    "--dandiset-path",
                    str(check.root),
                    "--required-field=session_id",
                    *map(str, paths),
                ],
            )
        else:
            r = support.organize(check.root, paths)
    if r.exit_code and not any(
        s in r.output for s in ("Cannot verify subject_id", "Subject evidence")
    ):
        raise RuntimeError((r.exit_code, repr(r.exception), r.output))
    return r.exit_code


def fresh():
    """Full entry point with isolated cache, startup and shutdown timed by parent."""
    job = json.load(sys.stdin)
    case = Case(**job["case"])
    tree = Path(job["tree"])
    paths = list(map(Path, job["paths"]))
    digests = {Path(k): v for k, v in job["digests"].items()}
    check = Check(case, tree, paths, digests, {}, job["scope"], job["strategy"])
    exit_code = invoke(check, paths, full=True)
    print(json.dumps(dict(exit_code=exit_code, **check.result())))


def launch(case, tree, paths, digests, strategy, scope, proposal, home):
    job = dict(
        case=asdict(case),
        tree=str(tree),
        paths=list(map(str, paths)),
        digests={str(k): v for k, v in digests.items()},
        scope=scope,
        strategy=strategy,
    )
    env = dict(support.isolate(home), PYTHONPATH=str(proposal))
    command = [sys.executable, __file__, "_fresh"]
    start = perf_counter_ns()
    result = subprocess.check_output(command, env=env, input=json.dumps(job).encode())
    return dict(wall_ns=perf_counter_ns() - start, **json.loads(result))


def placement(case, tree, before, paths, result):
    """Score outcomes and restore the same initial tree outside the timed interval."""
    accepted = result["exit_code"] == 0
    writes = set(tree.rglob("*.nwb")) - before
    target = tree / f"sub-{case.label}"
    if accepted != (result["decision"] in ("skip", "match")):
        raise AssertionError(result)
    if accepted and case.collision:
        raise AssertionError("Joined distinct IDs")
    if accepted and case.name != "in-place":
        if {p.parent for p in writes} != {target} or sorted(
            map(support.digest, writes)
        ) != sorted(map(support.digest, paths)):
            raise AssertionError("Incorrect placement or altered file")
        for path in writes:
            path.unlink()
        if not case.prior:
            target.rmdir()
    elif writes:
        raise AssertionError("Unexpected writes")
    if accepted:
        return (
            "unchanged"
            if case.name == "in-place"
            else ("reuse" if case.prior else "new")
        )
    return "refused" if case.collision else "blocked"


def measure(case, temp, proposal, reps, launches):
    from dandi.metadata.nwb import get_metadata

    tree, paths, digests = build(case, temp / case.name)
    before = set(tree.rglob("*.nwb"))
    assert len(before) == case.total
    pages = payloads(case, tree, digests)
    # Inputs are held warm in the in-process comparisons. Never re-read
    # priors via this getter during the timed treatment.
    for path in paths:
        get_metadata(str(path))
    # Ensure the lazy CLI imports are paid once, outside the timed loop.
    if proposal:
        check = Check(case, tree, paths, digests, pages, "ambiguous", "input")
        placement(
            case,
            tree,
            before,
            paths,
            dict(exit_code=invoke(check, paths), **check.result()),
        )

    rng = random.Random(f"{SEED}-{case.name}")
    conditions = {"cold": 0, "warm": case.prior}
    if case.name == "unavailable":
        conditions = {"cold": 0}
    elif case.name == "legacy":
        conditions = {"cold": 0, "partial": case.prior // 2, "warm": case.prior}
    elif case.name == "in-place":
        conditions = {"warm": case.prior}
    elif not case.prior:
        conditions = {"empty": 0}

    for state, n in conditions.items():
        for path in list(digests)[:n]:
            get_metadata(str(path))
        if sum(support.peek(p) is not None for p in digests) != n:
            raise AssertionError("Unexpected cache state")
        for rep in range(1, reps + 1):
            pairs = list(arms(case))
            rng.shuffle(pairs)
            for scope, strategy in pairs:
                check = Check(case, tree, paths, digests, pages, scope, strategy)
                if proposal:
                    start = perf_counter_ns()
                    code = invoke(check, paths)
                    result = dict(
                        wall_ns=perf_counter_ns() - start,
                        exit_code=code,
                        **check.result(),
                    )
                    outcome = placement(case, tree, before, paths, result)
                else:
                    check.run(case.added, digests)
                    result = dict(wall_ns=check.ns, exit_code="", **check.result())
                    outcome = check.decision
                yield dict(
                    engine="click" if proposal else "resolver",
                    cache=state,
                    rep=rep,
                    scope=scope,
                    strategy=strategy,
                    outcome=outcome,
                    **result,
                )

    if proposal and case.name in {
        "from-scratch",
        "legacy",
        "plain",
        "unseen",
        "grown",
        "dense",
    }:
        pairs = [("ambiguous", "input"), ("ambiguous", "cache-local-archive")]
        if case.prior and case.ambiguous:
            pairs += [("ambiguous", "local"), ("ambiguous", "cache")]
        if case.name == "plain":
            pairs.append(("all", "cache-local-archive"))
        for state in ["cold", "warm"] if case.name == "legacy" else ["cold"]:
            for rep in range(1, launches + 1):
                rng.shuffle(pairs)
                for scope, strategy in pairs:
                    home = temp / (
                        "home"
                        if state == "warm"
                        else f"{case.name}-{rep}-{strategy}-{scope}"
                    )
                    result = launch(
                        case, tree, paths, digests, strategy, scope, proposal, home
                    )
                    outcome = placement(case, tree, before, paths, result)
                    yield dict(
                        engine="process",
                        cache=state,
                        rep=rep,
                        scope=scope,
                        strategy=strategy,
                        outcome=outcome,
                        **result,
                    )
    if set(tree.rglob("*.nwb")) != before:
        raise AssertionError("Original tree changed")
    for path, digest in digests.items():
        if case.name == "unavailable" and path == max(digests):
            assert path.readlink() == Path("missing-content")
        elif support.digest(path) != digest:
            raise AssertionError("Original content changed")


def environment():
    if sys.platform == "darwin":
        from plistlib import loads

        mount = next(parent for parent in ROOT.parents if parent.is_mount())
        disk = loads(
            subprocess.check_output(["diskutil", "info", "-plist", str(mount)])
        )

        def sysctl(key):
            return subprocess.check_output(["sysctl", "-n", key], text=True).strip()

        cpu = sysctl("machdep.cpu.brand_string")
        ram = int(sysctl("hw.memsize"))
        storage = {
            k: disk.get(k)
            for k in ("FilesystemName", "BusProtocol", "SolidState", "Internal")
        }
    else:
        cpu, ram, storage = platform.processor(), None, None
    return dict(
        cpu=cpu,
        memory_bytes=ram,
        storage=storage,
        os=platform.platform(),
        network="offline, socket.connect blocked",
        python=platform.python_version(),
        packages={
            k: importlib.metadata.version(k)
            for k in ("dandi", "pynwb", "h5py", "joblib", "fscacher", "click")
        },
    )


def main():
    os.chdir(ROOT)
    choices = list(cases())
    p = ArgumentParser(description=__doc__)
    p.add_argument(
        "--cli",
        type=Path,
        default=os.getenv("DANDI_CLI"),
        help="Pinned proposal checkout. Without this, time the resolver only.",
    )
    p.add_argument(
        "--workflow",
        choices=["all", *sorted(set(c.workflow for c in choices))],
        default="all",
    )
    p.add_argument("--scenario", choices=[c.name for c in choices])
    p.add_argument("--repetitions", type=int, default=20)
    p.add_argument(
        "--launches",
        type=int,
        default=3,
        help="Fresh processes per arm for representative cases",
    )
    p.add_argument(
        "--output",
        type=Path,
        default=Path("scratch/benchmark")
        / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
    )
    args = p.parse_args()
    selected = [
        c
        for c in choices
        if args.workflow in ("all", c.workflow) and args.scenario in (None, c.name)
    ]
    if not selected or args.repetitions < 1 or args.launches < 0:
        p.error("Select at least one trial")
    out = args.output
    if (out / "samples.csv").exists():
        p.error("Choose a fresh output directory to preserve prior timings")
    out.mkdir(parents=True, exist_ok=True)
    meta = dict(
        date=datetime.now(timezone.utc).isoformat(),
        seed=SEED,
        environment=environment(),
        scenarios=[c.name for c in selected],
        baseline="72b3188abaeb2a2700b52585c76a557abb80e42d",
        proposal=[support.BASE, support.DIFF, support.ORGANIZE] if args.cli else None,
        invocation="pixi run --locked benchmark"
        + (" --cli <proposal>" if args.cli else "")
        + f" --workflow {args.workflow}"
        + (f" --scenario {args.scenario}" if args.scenario else "")
        + f" --repetitions {args.repetitions} --launches {args.launches} --output <output>",
    )
    inputs = [Path("bench") / name for name in ("cases.py", "run.py", "evidence.py")]
    inputs += [
        Path("lookup/__init__.py"),
        Path("experiments/support.py"),
        Path("experiments/pixi.lock"),
        Path("experiments/pixi.toml"),
        Path("results/public-drafts.csv"),
        Path("data/features.json.gz"),
    ]
    meta["inputs"] = {str(k): support.digest(k) for k in inputs}
    proposal = support.stage(args.cli)["proposal"] if args.cli else None
    if proposal:
        sys.path.insert(0, str(proposal))
    support.SCRATCH.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=support.SCRATCH) as temporary:
        temp = Path(temporary)
        os.environ.update(support.isolate(temp / "home"))
        table = temp / "samples.csv"
        with table.open("w") as f:
            writer = None
            for c in selected:
                print("Measuring", c.name, flush=True)
                for result in measure(
                    c, temp, proposal, args.repetitions, args.launches
                ):
                    row = dict(
                        workflow=c.workflow,
                        scenario=c.name,
                        total=c.total,
                        prior=c.prior,
                        incoming=c.incoming,
                        **result,
                    )
                    if not writer:
                        writer = csv.DictWriter(
                            f, fieldnames=list(row), lineterminator="\n"
                        )
                        writer.writeheader()
                    writer.writerow(row)
        table.replace(out / "samples.csv")
    from bench.report import report

    meta["outputs"] = {"samples.csv": support.digest(out / "samples.csv")}
    (out / "run.json").write_text(json.dumps(meta, sort_keys=True, indent=2) + "\n")
    report(out)
    print("Saved results in", out)


if __name__ == "__main__":
    os.environ["DANDI_NO_ET"] = "1"
    sys.addaudithook(no_network)
    fresh() if sys.argv[1:] == ["_fresh"] else main()
