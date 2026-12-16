"""Reuse the December 15 fixtures and scorers with the staged CLI revisions."""

import argparse
from collections import Counter
import gzip
import json
import logging
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

from audit.common import FIXTURE, sha, write_csv
from experiments.support import SCRATCH, isolate
from followup import arrivals, growth, native
from recheck import pin


def compress_trials(out):
    ordered = out / "ordered.csv"
    zipped = out / "ordered.csv.gz"
    with zipped.open("xb") as stream:
        stream.write(gzip.compress(ordered.read_bytes(), mtime=0))
    assert gzip.decompress(zipped.read_bytes()) == ordered.read_bytes()
    ordered.unlink()


def returning(args):
    import dandi.organize as org

    assign = org._assign_labels
    index = json.loads(Path("data/index.json").read_bytes())
    checks, counts, ordered = Counter(), Counter(), []
    with gzip.open(FIXTURE) as f:
        for i, draft in map(json.loads, f):
            if not draft["records"]:
                continue
            p = args.manifests / (i + ".json")
            assert sha(p) == index[i][1]
            assets = json.loads(p.read_bytes())
            assert len(assets) == index[i][0]
            evidence = []
            # Score the returned session against prior path occupants only after
            # assignment. The lookup itself is the unmodified audit callback.
            names, raw = native.raw_data(draft, assets)

            def observe(rows, existing, lookup=None):
                if lookup is None:
                    return assign(rows, existing)
                original = rows[0].copy()
                try:
                    assign(rows, existing, lookup)
                except org.OrganizeImpossibleError:
                    evidence.append("stopped")
                    raise
                s = rows[0]["session_id"]
                paths = existing.get(("ses", rows[0]["subject_id"]), {}).get(s, ())
                prior = {raw[k]["session_id"] for k in paths}
                if not s or not paths:
                    state = "unused"
                elif prior - {"", original["session_id"]}:
                    state = "mixed" if original["session_id"] in prior else "wrong"
                elif "" in prior:
                    state = "unknown"
                else:
                    state = "match"
                evidence.append(state)

            class TrialCounter(Counter):
                def __setitem__(self, key, val):
                    assert len(evidence) == 3
                    ordered.append((*key, *evidence))
                    evidence.clear()
                    super().__setitem__(key, val)

            trial = TrialCounter()
            with patch.object(org, "_assign_labels", observe):
                native.measure(i, draft, assets, checks, trial)
            counts.update(trial)
            del assets
    out = args.out
    columns = "dandiset scenario order release none readable optimistic"
    write_csv(
        out / "decisions.csv",
        columns + " trials",
        ((*key, n) for key, n in sorted(counts.items())),
    )
    write_csv(
        out / "native.csv",
        "dandiset scenario evidence outcome required calls trials",
        ((*key, n) for key, n in sorted(checks.items())),
    )
    # Trial sequence and draft numbers suffice for pairing. No original path or ID.
    write_csv(
        out / "ordered.csv",
        columns + " session_none session_readable session_optimistic",
        ordered,
    )
    compress_trials(out)
    if args.arm == "prior":
        for name in ["native.csv", "decisions.csv"]:
            assert sha(out / name) == sha(Path("followup/results/native") / name)
    print(args.arm, len(ordered), "holdouts and additions in both orders", flush=True)


def run(args):
    if args.worker:
        import dandi.organize as org

        expected = (
            pin.ORGANIZE
            if args.arm == "proposal"
            else pin.PREVIOUS["dandi/organize.py"]
        )
        assert sha(org.__file__) == expected
        logging.disable(logging.CRITICAL)
        if args.task == "native":
            returning(args)
        elif args.task == "growth":
            index = json.loads(Path("data/index.json").read_bytes())
            transitions, batches = Counter(), []
            with gzip.open(FIXTURE) as f:
                for i, draft in map(json.loads, f):
                    if not draft["records"]:
                        continue
                    path = args.manifests / (i + ".json")
                    assert sha(path) == index[i][1]
                    assets = json.loads(path.read_bytes())
                    assert len(assets) == index[i][0]
                    subjects = growth.ordinary(assets)
                    del assets
                    if subjects:
                        growth.replay(i, "primary", subjects, transitions, batches)
                        growth.replay(
                            i, "reverse", subjects[::-1], transitions, batches
                        )
            write_csv(
                args.out / "paired.csv",
                "dandiset scenario order none readable none_calls readable_calls trials",
                ((*key, n) for key, n in sorted(transitions.items())),
            )
            write_csv(
                args.out / "batches.csv",
                "dandiset order evidence files subjects written consistent",
                batches,
            )
            print(len(batches), "growth comparisons")
        else:
            # Reuse the December 15 scoring and input joins exactly.
            arrivals.ORGANIZE = expected
            arrivals.stage = lambda _: {"proposal": Path(org.__file__).parents[1]}
            arrivals.worker(args.cli, args.out)
        return
    args.out.mkdir(parents=True, exist_ok=False)
    src = pin.stage(args.cli)[args.arm]
    with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp:
        env = dict(isolate(Path(tmp) / "home"), PYTHONPATH=str(src))
        cmd = [sys.executable, "-m", "recheck.replay", *sys.argv[1:], "--worker"]
        if args.task == "arrivals":
            # Parse streamed asset JSON with the original ijson environment.
            reader = [
                "pixi",
                "run",
                "--locked",
                "python",
                "-c",
                "from followup.arrivals import stream,Path,sys;stream(Path(sys.argv[1]),sys.stdout)",
                args.manifests,
            ]
            with subprocess.Popen(reader, stdout=subprocess.PIPE) as feed:
                subprocess.run(cmd, env=env, stdin=feed.stdout, check=True)
                assert feed.wait() == 0
        else:
            subprocess.run(cmd, env=env, check=True)
    pin.verify(args.cli)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("task", choices=["native", "growth", "arrivals"])
    p.add_argument("--cli", type=Path, required=True)
    p.add_argument("--manifests", type=Path, required=True)
    p.add_argument("--arm", choices=["prior", "proposal"], default="proposal")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    run(p.parse_args())
