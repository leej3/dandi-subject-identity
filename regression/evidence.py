"""Measure cold and warm local checks and the extra cost for JSON exports."""

from argparse import ArgumentParser
from collections import Counter
import json
import os
from pathlib import Path
import random
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from audit.common import sha, write_csv
from bench.cases import Case, build
from experiments import support
from recheck.edge.__main__ import json_row
from regression.pin import ORGANIZE, PREVIOUS, stage, verify


def worker(arm, kind):
    expected = ORGANIZE if arm == "proposal" else PREVIOUS["dandi/organize.py"]
    if kind == "nwb":
        # Both revisions have the same opt-in public draft request contract.
        from recheck import cold
        from argparse import Namespace

        cold.ORGANIZE = expected
        cold.run(Namespace(arm="proposal"))
        return
    from followup.timing import worker as w
    from followup.io_cost import observe_bytes
    from dandi.metadata import nwb
    from dandi.pynwb_utils import metadata_cache
    import dandi.organize as org

    assert sha(org.__file__) == expected
    assert Path(metadata_cache._memory.location).is_relative_to(Path.home())
    sys.addaudithook(w.audit)
    w.observe()
    observe_bytes()
    for line in sys.stdin:
        job = json.loads(line)
        inputs = [
            json.loads(s)["path"]
            for s in Path(job["incoming"]).read_text().splitlines()
        ]
        metadata_cache.clear()
        if job["cache"] == "warm":
            for f in inputs:
                assert nwb.get_metadata(f)["subject_id"] == "Test_1"
        w.old.clear()
        w.old.update(inputs)
        w.metrics.clear()
        t = perf_counter_ns()
        result = support.organize(Path(job["tree"]), [job["incoming"]])
        elapsed = perf_counter_ns() - t
        assert result.exit_code == 0, (result.output, result.exception)
        m = w.metrics
        count = len(inputs) if arm == "proposal" else 0
        assert m["network"] == 0 and m["calls"] == count == m["hits"] + m["misses"]
        assert m["misses"] == (count if job["cache"] == "cold" else 0)
        # Unlike the NWB-only control, this set also contains the incoming
        # source. shutil.copy2 opens that file once to copy it on macOS.
        assert m["hdf5"] == m["streams"] == 4 * m["misses"], (arm, job["cache"], m)
        assert m["opens"] - m["hdf5"] in (0, 1), m
        print(json.dumps(dict(wall_ns=elapsed, **m)), flush=True)


def main(args):
    sources = stage(args.cli)
    rows = []
    hashes = {}
    rng = random.Random(1981)
    with TemporaryDirectory(dir=support.SCRATCH) as temp:
        base = Path(temp)
        os.environ.update(support.isolate(base / "factory"))
        workers = {}
        for kind in ["nwb", "export"]:
            for arm in ["prior", "proposal"]:
                workers[kind, arm] = subprocess.Popen(
                    [
                        sys.executable,
                        "-m",
                        "regression.evidence",
                        "--worker",
                        arm,
                        kind,
                    ],
                    env=dict(
                        support.isolate(base / kind / arm), PYTHONPATH=str(sources[arm])
                    ),
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    text=True,
                )
        for n in (1, 5, 43, 100):
            tree, files, _ = build(
                Case("returning-subjects", str(n), max(n, 50), n, 1), base / str(n)
            )
            (tree / "dandiset.yaml").write_text("identifier: DANDI:000001\n")
            old = sorted((tree / "sub-Test-1").glob("*.nwb"))
            target = tree / "sub-Test-1/sub-Test-1_ses-N0.nwb"
            incoming = files[0]
            export = tree.parent / "all.json"
            export.write_text("".join(json_row(p) for p in [*old, incoming]))
            original = {p: sha(p) for p in [*tree.rglob("*.nwb"), incoming]}
            hashes[n] = [original[p] for p in [*old, incoming]]
            for rep in range(3):
                jobs = [
                    (kind, arm, cache, flag)
                    for kind, arm in workers
                    for cache in ["cold", "warm"]
                    for flag in (
                        ["disabled", "enabled"] if kind == "nwb" else ["disabled"]
                    )
                ]
                rng.shuffle(jobs)
                for kind, arm, cache, flag in jobs:
                    process = workers[kind, arm]
                    job = dict(
                        tree=str(tree),
                        arm=flag,
                        cache=cache,
                        label="Test-1",
                        prior=n,
                        action="click",
                        incoming=str(incoming if kind == "nwb" else export),
                    )
                    process.stdin.write(json.dumps(job) + "\n")
                    process.stdin.flush()
                    m = Counter(json.loads(process.stdout.readline()))
                    assert sha(target) == original[incoming]
                    assert set(tree.rglob("*.nwb")) == set(original) - {incoming} | {
                        target
                    }
                    assert all(sha(k) == v for k, v in original.items())
                    target.unlink()
                    rows.append(
                        [
                            kind,
                            arm,
                            n,
                            rep,
                            cache,
                            flag,
                            *[
                                m[k]
                                for k in "wall_ns getter_ns hits misses opens hdf5 logical_bytes gets network".split()
                            ],
                        ]
                    )
            print(n, "prior files, all comparisons verified", flush=True)
        for p in workers.values():
            p.stdin.close()
            assert p.wait() == 0
    verify(args.cli)
    args.out.mkdir(parents=True)
    write_csv(
        args.out / "cost.csv",
        "kind arm prior rep cache flag wall_ns getter_ns hits misses opens hdf5 logical_bytes gets network",
        rows,
    )
    (args.out / "hashes.json").write_text(json.dumps(hashes, indent=2) + "\n")


if __name__ == "__main__":
    p = ArgumentParser()
    p.add_argument("--cli", type=Path)
    p.add_argument("--worker", nargs=2)
    p.add_argument("--out", type=Path)
    opt = p.parse_args()
    if opt.worker:
        worker(*opt.worker)
    else:
        main(opt)
