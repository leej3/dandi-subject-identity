"""Pair real copy chains and keep the cache between additions, never between arms."""

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import random
import subprocess
import sys
import tempfile
from time import perf_counter_ns as now

from audit.common import sha, write_csv
from experiments import support
from recheck.pin import stage, verify, ORGANIZE, PREVIOUS

SEED = 1981
FIELDS = "kind group arm rep step prior incoming command_ns process_ns labels_ns getter_ns prime_ns hits misses opens hdf5 logical_bytes network"


def child():
    from followup.timing import worker as w

    sys.addaudithook(w.audit)
    from followup.io_cost import observe_bytes
    from click.testing import CliRunner
    from dandi.cli.command import main
    from dandi.metadata import nwb
    import dandi.organize as org

    assert sha(org.__file__) == os.environ["EXPECTED"]
    w.observe()
    observe_bytes()
    # Do not infer successful cache hits from lack of I/O alone.
    original = nwb.get_metadata
    looked = set()

    def audited(path, *args, **kwargs):
        record = original(path, *args, **kwargs)
        if w.is_old(path):
            assert (
                record["subject_id"] == subject
                and record["session_id"] in Path(path).stem
            )
            assert str(path) not in looked
            looked.add(str(path))
        return record

    nwb.get_metadata = audited
    if hasattr(nwb, "_OrganizeCache"):
        prime = nwb._OrganizeCache.prime

        def timed(self):
            t = now()
            prime(self)
            w.metrics["prime_ns"] += now() - t

        nwb._OrganizeCache.prime = timed
    for line in sys.stdin:
        job = json.loads(line)
        root = Path(job["root"])
        subject = job["subject"]
        files = job["files"]
        w.old.clear()
        w.old.update(str(p) for p in root.glob("sub-*/*.nwb"))
        assert len(w.old) == job["prior"]
        looked.clear()
        w.metrics.clear()
        start = now()
        if job["kind"] == "sequence":
            result = support.organize(root, files)
        else:
            result = CliRunner().invoke(
                main,
                [
                    "organize",
                    "-J",
                    "1",
                    "-f",
                    "copy",
                    "-d",
                    str(root),
                    "--required-field=session_id",
                    *files,
                ],
            )
        elapsed = now() - start
        if result.exit_code:
            raise RuntimeError((result.output, repr(result.exception)))
        m = w.metrics
        assert (
            len(looked)
            == m["calls"]
            == m["hits"] + m["misses"]
            == (len(w.old) if "_" in subject else 0)
        )
        assert m["network"] == 0 and m["opens"] == m["hdf5"] == m["streams"]
        assert bool(m["opens"]) == bool(m["misses"])
        print(json.dumps(dict(command_ns=elapsed, **m)), flush=True)


def run(args):
    out = args.out
    out.mkdir(parents=True, exist_ok=False)
    sources = stage(args.cli)
    rows = []
    rng = random.Random(SEED)
    cmd = [sys.executable, "-m", "recheck.weekly", "--worker"]
    with tempfile.TemporaryDirectory(dir=support.SCRATCH) as tmp:
        base = Path(tmp)
        home = base / "fixtures"
        os.environ.update(support.isolate(home))
        import dandi

        assert dandi.__version__ == "0.85.0"
        fixtures = {}
        for label, subject, num in [("plus", "Test_1", 102), ("plain", "Test1", 7)]:
            for j in range(num):
                p = home / label / f"w{j:03}.nwb"
                support.make(p, subject, p.stem)
                fixtures[p] = sha(p)
        fingerprint = sha256("".join(fixtures.values()).encode()).hexdigest()
        for kind, group, n, reps in [
            ("fresh", "plus", k, args.reps) for k in (1, 5, 43, 100)
        ] + [("fresh", "plain", 5, args.reps), ("sequence", "plus", 1, 5)]:
            subject = "Test_1" if group == "plus" else "Test1"
            sub = "sub-" + subject.replace("_", "+")
            for rep in range(reps):
                for arm in rng.sample(["prior", "proposal"], 2):
                    with tempfile.TemporaryDirectory(dir=base) as tmpchain:
                        tmpchain = Path(tmpchain)
                        env = dict(
                            support.isolate(tmpchain / "home"),
                            PYTHONPATH=str(sources[arm]),
                            DANDI_NO_ET="1",
                            EXPECTED=ORGANIZE
                            if arm == "proposal"
                            else PREVIOUS["dandi/organize.py"],
                        )
                        root = tmpchain / "dataset"
                        root.mkdir()
                        (root / "dandiset.yaml").write_text("{}\n")
                        steps = [n, 1, 1] if kind == "fresh" else [1] * 53
                        previous = {}
                        if kind == "sequence":
                            process = subprocess.Popen(
                                cmd,
                                env=env,
                                stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE,
                                text=True,
                            )
                        for step, count in enumerate(steps):
                            first = len(previous)
                            inputs = [
                                home / group / f"w{i:03}.nwb"
                                for i in range(first, first + count)
                            ]
                            data = (
                                json.dumps(
                                    dict(
                                        root=str(root),
                                        subject=subject,
                                        files=list(map(str, inputs)),
                                        prior=first,
                                        kind=kind,
                                    )
                                )
                                + "\n"
                            )
                            if kind == "fresh":
                                t = now()
                                result = subprocess.check_output(
                                    cmd, env=env, input=data, text=True
                                )
                                wall = now() - t
                            else:
                                process.stdin.write(data)
                                process.stdin.flush()
                                result = process.stdout.readline()
                                wall = 0
                            metrics = Counter(json.loads(result))
                            previous.update(
                                {
                                    root / sub / f"{sub}_ses-{p.stem}.nwb": fixtures[p]
                                    for p in inputs
                                }
                            )
                            # Hashing and placement checks are outside all timers.
                            assert set(root.rglob("*.nwb")) == set(previous)
                            assert all(sha(p) == v for p, v in previous.items())
                            row = dict(
                                kind=kind,
                                group=group,
                                arm=arm,
                                rep=rep,
                                step=step,
                                prior=first,
                                incoming=count,
                                process_ns=wall,
                                **metrics,
                            )
                            rows.append([row.get(k, 0) for k in FIELDS.split()])
                        if kind == "sequence":
                            process.stdin.close()
                            assert process.wait() == 0
                print(kind, group, n, rep, "paired and verified", flush=True)
                write_csv(out / "additions.csv", FIELDS, rows)
        assert all(sha(p) == v for p, v in fixtures.items())
    verify(args.cli)
    (out / "machine.json").write_text(
        json.dumps(
            dict(
                arch=platform.machine(),
                system=platform.platform(),
                processor=subprocess.check_output(
                    ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
                ).strip(),
                python=platform.python_version(),
                fixture_hash=fingerprint,
                seed=SEED,
                fresh_reps=args.reps,
                sequence_reps=5,
                week_count=53,
                storage="work-code external volume",
                git_index=False,
                network=False,
            ),
            indent=2,
        )
        + "\n"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--worker", action="store_true")
    p.add_argument("--cli", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--reps", type=int, default=3)
    args = p.parse_args()
    child() if args.worker else run(args)
