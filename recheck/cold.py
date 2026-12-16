"""Compare unprimed legacy folders with the same folders after metadata reads."""

from argparse import ArgumentParser
import json
import os
from pathlib import Path
import random
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from audit.common import sha, write_csv
from bench.cases import build, Case
from experiments.support import isolate, SCRATCH
from recheck.pin import stage, verify, ORGANIZE, PREVIOUS


def run(args):
    from followup.timing import worker as w
    from followup.io_cost import observe_bytes
    from dandi.metadata import nwb
    from dandi.pynwb_utils import metadata_cache
    import dandi.organize as org
    import requests

    assert sha(org.__file__) == (
        ORGANIZE if args.arm == "proposal" else PREVIOUS["dandi/organize.py"]
    )
    assert Path(metadata_cache._memory.location).is_relative_to(Path.home())
    sys.addaudithook(w.audit)
    w.observe()
    observe_bytes()
    for line in sys.stdin:
        job = json.loads(line)
        folder = Path(job["tree"]) / "sub-Test-1"
        prior = sorted(folder.glob("*.nwb"))
        assert len(prior) == job["prior"]
        metadata_cache.clear()
        if job["cache"] == "warm":
            for path in prior:
                assert nwb.get_metadata(path)["subject_id"] == "Test_1"
        gets = []

        def fake(url, **kw):
            assert (
                url
                == "https://api.dandiarchive.org/api/dandisets/000001/versions/draft/assets/"
            )
            assert kw["params"]["glob"] == "sub-test*1/*.nwb"
            gets.append(url)
            rows = []
            for p in prior:
                rel = p.relative_to(folder.parent).as_posix()
                rows.append(
                    dict(
                        path=rel,
                        metadata=dict(
                            path=rel,
                            wasAttributedTo=[
                                dict(schemaKey="Participant", identifier="Test_1")
                            ],
                        ),
                    )
                )
            res = requests.Response()
            res.status_code = 200
            res._content = json.dumps(
                dict(count=len(rows), results=rows, next=None)
            ).encode()
            return res

        with patch("requests.get", fake):
            m = w.invoke(dict(job, cache="prepared"))
        assert m["exit"] == 0 and not m["network"]
        assert m["hits"] == (len(prior) if job["cache"] == "warm" else 0)
        assert m["misses"] + m["hits"] == len(prior)
        assert m["opens"] == m["hdf5"] == 4 * m["misses"]
        assert len(gets) == int(args.arm == "proposal" and job["arm"] == "enabled")
        print(
            json.dumps(
                dict(m, gets=len(gets), logical_bytes=w.metrics["logical_bytes"])
            ),
            flush=True,
        )


def measure(args):
    code = stage(args.cli)
    output = []
    rng = random.Random(1981)
    with TemporaryDirectory(dir=SCRATCH) as tmp:
        tmp = Path(tmp)
        os.environ.update(isolate(tmp / "factory"))
        workers = {}
        for arm in ["prior", "proposal"]:
            workers[arm] = subprocess.Popen(
                [sys.executable, "-m", "recheck.cold", "--arm", arm],
                env=dict(isolate(tmp / arm), PYTHONPATH=str(code[arm])),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
            )
        for n in (1, 5, 43, 100):
            tree, inputs, before = build(
                Case("returning-subjects", str(n), max(50, n), n, 1), tmp / str(n)
            )
            (tree / "dandiset.yaml").write_text("identifier: DANDI:000001\n")
            target = tree / "sub-Test-1/sub-Test-1_ses-N0.nwb"
            original = {p: sha(p) for p in [*tree.rglob("*.nwb"), *inputs]}
            for rep in range(3):
                jobs = [
                    (a, c, f)
                    for a in workers
                    for c in ("cold", "warm")
                    for f in ("disabled", "enabled")
                ]
                rng.shuffle(jobs)
                for arm, cache, flag in jobs:
                    proc = workers[arm]
                    job = dict(
                        tree=str(tree),
                        label="Test-1",
                        incoming=str(inputs[0]),
                        prior=n,
                        cache=cache,
                        action="click",
                        arm=flag,
                    )
                    proc.stdin.write(json.dumps(job) + "\n")
                    proc.stdin.flush()
                    m = json.loads(proc.stdout.readline())
                    assert sha(target) == original[inputs[0]]
                    assert set(tree.rglob("*.nwb")) == set(original) - set(inputs) | {
                        target
                    }
                    assert all(sha(p) == v for p, v in original.items())
                    target.unlink()
                    output.append(
                        dict(arm=arm, prior=n, cache=cache, flag=flag, rep=rep, **m)
                    )
        for proc in workers.values():
            proc.stdin.close()
            assert proc.wait() == 0
    verify(args.cli)
    write_csv(args.out, " ".join(output[0]), (r.values() for r in output))
    print(len(output), "verified legacy-folder controls")


if __name__ == "__main__":
    p = ArgumentParser()
    p.add_argument("--cli", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--arm")
    args = p.parse_args()
    run(args) if args.arm else measure(args)
