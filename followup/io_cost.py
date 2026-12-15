"""Count logical bytes for real CLI workflows with the earlier audit fixtures."""

import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
from time import perf_counter_ns
from unittest.mock import patch

from audit.common import sha, write_csv
from bench.cases import build, cases
from bench.run import placement
from experiments import support
from .pin import stage, verify, ORGANIZE
from .timing import worker as w

SEED = 1981
COLUMNS = "workflow scenario prior total incoming cache flag rep outcome wall_ns getter_ns calls hits misses opens hdf5 logical_bytes network"


def observe_bytes():
    """Count bytes returned to the existing HDF5 file-object driver only."""
    from dandi import pynwb_utils

    original = pynwb_utils.open_readable

    @contextmanager
    def counted(*args, **kwargs):
        with original(*args, **kwargs) as f:
            if not w.is_old(f.name):
                yield f
                return
            w.metrics["streams"] += 1
            read, readinto = f.read, f.readinto

            def data(*args, **kwargs):
                value = read(*args, **kwargs)
                w.metrics["logical_bytes"] += len(value)
                return value

            def buffer(*args, **kwargs):
                value = readinto(*args, **kwargs)
                w.metrics["logical_bytes"] += value
                return value

            with patch.object(f, "read", data), patch.object(f, "readinto", buffer):
                yield f

    pynwb_utils.open_readable = counted


def measure(case, base, fixtures):
    from dandi.metadata.nwb import get_metadata
    from dandi.pynwb_utils import metadata_cache

    tree, inputs, originals = build(case, base / case.name)
    before = set(tree.rglob("*.nwb"))
    assert len(before) == case.total
    fixtures[case.name] = sha256(
        "".join(sha(p) for p in sorted(before.union(inputs))).encode()
    ).hexdigest()
    w.old.clear()
    w.old.update(map(str, set(originals) - set(inputs)))
    rng = random.Random(f"{SEED}-{case.name}")
    for cache in ("cold", "warm") if w.old else ("input",):
        for rep in range(6):
            for flag in rng.sample([0, 1], 2):
                metadata_cache.clear()
                for p in inputs:
                    get_metadata(str(p))
                if cache == "warm":
                    for p in originals:
                        get_metadata(str(p))
                extra = ["--archive-lookup"] if flag else []
                w.metrics.clear()
                start = perf_counter_ns()
                result = support.organize(tree, inputs, extra=extra)
                wall = perf_counter_ns() - start
                m = w.metrics.copy()
                if case.collision:
                    assert (
                        result.exit_code == 1
                        and "subject_id" in result.output + str(result.exception)
                    )
                decision = dict(
                    exit_code=result.exit_code,
                    decision="conflict" if case.collision else "match",
                )
                outcome = placement(case, tree, before, inputs, decision)
                assert all(sha(p) == value for p, value in originals.items())
                assert not m["network"] and m["opens"] == m["streams"] == m["hdf5"]
                expected = 1 if case.collision else len(w.old)
                assert (
                    m["calls"] == expected and m["hits"] == (cache == "warm") * expected
                )
                assert bool(m["logical_bytes"]) == (cache == "cold")
                if rep:
                    yield (
                        case.workflow,
                        case.name,
                        case.prior,
                        case.total,
                        case.incoming,
                        cache,
                        flag,
                        rep,
                        outcome,
                        wall,
                        *(m[k] for k in COLUMNS.split()[10:]),
                    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cli", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--workflow")
    args = p.parse_args()
    if not __debug__ or args.out.exists():
        p.error("Enable assertions and supply a fresh output directory")
    if not os.environ.get("BYTES_WORKER"):
        proposal = stage(args.cli)["proposal"]
        with tempfile.TemporaryDirectory(dir=support.SCRATCH) as work:
            env = dict(
                support.isolate(Path(work) / "home"),
                PYTHONPATH=str(proposal),
                BYTES_WORKER=work,
                DANDI_NO_ET="1",
            )
            subprocess.run(
                [sys.executable, "-m", "followup.io_cost", *sys.argv[1:]],
                env=env,
                check=True,
            )
        return
    sys.addaudithook(w.audit)
    w.observe()
    import dandi.organize

    assert sha(dandi.organize.__file__) == ORGANIZE
    observe_bytes()
    fixtures = {}
    rows = []
    for case in cases():
        if (
            case.name in ("plain", "unavailable")
            or args.workflow
            and case.workflow != args.workflow
        ):
            continue
        rows.extend(measure(case, Path(os.environ["BYTES_WORKER"]), fixtures))
        print(case.name, len(rows), flush=True)
    assert rows
    args.out.mkdir(parents=True)
    path = args.out / "reads.csv"
    write_csv(path, COLUMNS, rows)
    inputs = [
        "followup/io_cost.py",
        "followup/pin.py",
        "followup/timing/worker.py",
        "bench/run.py",
        "bench/cases.py",
        "bench/evidence.py",
        "experiments/support.py",
        "experiments/pixi.lock",
        "data/features.json.gz",
        "results/public-drafts.csv",
        "audit/common.py",
    ]
    meta = dict(
        command="python -m followup.io_cost --cli CLI --out OUT",
        workflow=args.workflow,
        seed=SEED,
        python=sys.version.split()[0],
        pin=verify(args.cli),
        fixtures=fixtures,
        inputs={f: sha(f) for f in inputs},
        outputs={path.name: sha(path)},
    )
    (args.out / "provenance.json").write_text(
        json.dumps(meta, indent=2, sort_keys=True) + "\n"
    )


if __name__ == "__main__":
    main()
