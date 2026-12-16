"""Replay both pinned CLIs with the original scenarios and each CLI's path parser."""

from argparse import ArgumentParser, Namespace
from collections import Counter
import csv
import gzip
import json
import logging
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from audit.common import sha, write_csv
from experiments.support import isolate
from followup import arrivals, growth
from recheck import replay, sessions

ROOT = Path("regression/manifest")
REFERENCE = Path("recheck/results")
TABLES = {
    "ordered.csv.gz": "native/ordered.csv.gz",
    "decisions.csv": "native/decisions.csv",
    "native.csv": "native/native.csv",
    "arrivals.csv": "arrivals/arrivals.csv",
    "paired.csv": "growth/paired.csv",
    "batches.csv": "growth/batches.csv",
    "proposal.csv": "sessions/proposal.csv",
}


def parse(draft, names, files, arm):
    from dandi.organize import _get_entities

    ids = {v: k for k, v in enumerate(names)}
    counts = Counter()
    for record, filename in zip(draft["records"], files, strict=True):
        entities = _get_entities(filename)
        before = record[3:5]
        after = [ids[entities.get(k, "")] for k in ("sub", "ses")]
        if arm == "prior":
            assert before == after
        for prefix in ["", "root_"] if record[2] else [""]:
            counts[prefix + "nwb"] += 1
            counts[prefix + "changed"] += before != after
            counts[prefix + "subject"] += before[0] != after[0]
            counts[prefix + "session"] += before[1] != after[1]
            counts[prefix + "recovered_session"] += not before[1] and bool(after[1])
        record[3:5] = after
    return counts


def worker(args):
    from regression import pin
    import dandi.organize as org

    expected = pin.ORGANIZE if args.arm == "proposal" else replay.pin.ORGANIZE
    assert sha(org.__file__) == expected
    logging.disable(logging.CRITICAL)
    out = args.out
    historical = {}
    with arrivals.HISTORICAL.open(newline="") as f:
        for row in csv.DictReader(f):
            if row["policy"] not in ("proposal", "complete") or row[
                "scenario"
            ].startswith("plain-"):
                continue
            mode = "none" if row["policy"] == "proposal" else "readable"
            (outcome,) = [
                k
                for k in "reuse separate refused grouped split mixed blocked unknown skipped".split()
                if int(row[k])
            ]
            historical[row["dandiset"], row["scenario"], row["order"], mode] = outcome
    added, parsing, batches, transitions = [], [], [], Counter()
    fields = "nwb changed subject session recovered_session".split()
    fields += ["root_" + k for k in fields]
    with gzip.open(args.fixture, "wt") as stream:
        for i, draft, names, files in map(json.loads, sys.stdin):
            counts = parse(draft, names, files, args.arm)
            parsing.append([i, *(counts[k] for k in fields)])
            print(json.dumps([i, draft], separators=(",", ":")), file=stream)
            if draft["cases"]:
                for row in arrivals.simulate(i, draft, names):
                    added.append([*row, historical.pop(row[:4])])
            # The first token was independently checked against each manifest's
            # single Participant above. Growth starts empty and uses no old paths.
            subjects = growth.ordinary(
                {
                    "path": name,
                    "wasAttributedTo": [
                        {"schemaKey": "Participant", "identifier": names[record[0]]}
                    ],
                }
                for name, record in zip(files, draft["records"], strict=True)
            )
            if subjects:
                growth.replay(i, "primary", subjects, transitions, batches)
                growth.replay(i, "reverse", subjects[::-1], transitions, batches)
    assert not historical and len(parsing) == 982
    write_csv(out / "parsing.csv", "dandiset " + " ".join(fields), parsing)
    write_csv(
        out / "arrivals.csv",
        "dandiset scenario order evidence actual calls historical",
        sorted(added),
    )
    write_csv(
        out / "paired.csv",
        "dandiset scenario order none readable none_calls readable_calls trials",
        ((*key, n) for key, n in sorted(transitions.items())),
    )
    write_csv(
        out / "batches.csv",
        "dandiset order evidence files subjects written consistent",
        batches,
    )

    # Use the pre-fix pair to select the 596 trials, even for the revised code.
    # The sole layout substitution is the parser-specific token fixture.
    task = Namespace(
        arm="proposal", results=REFERENCE, out=out, manifests=args.manifests
    )
    with patch.object(replay, "FIXTURE", args.fixture):
        replay.returning(task)
    with (
        patch.object(sessions, "FIXTURE", args.fixture),
        patch.object(sessions, "ORGANIZE", expected),
    ):
        sessions.run(task)


def run(args):
    from regression import pin
    from .capture import record

    stages = pin.stage(args.cli)
    with TemporaryDirectory(dir=ROOT) as tmp:
        scratch = Path(tmp).absolute()
        commands = [
            "pixi",
            "run",
            "--locked",
            "python",
            "-m",
            "regression.manifest.stream",
            args.manifests,
        ]
        processes = []
        for arm in ("prior", "proposal"):
            out = scratch / arm
            out.mkdir()
            env = dict(
                isolate(scratch / (arm + "-home")),
                PYTHONPATH=str(stages[arm]),
                DANDI_NO_ET="1",
            )
            cmd = [
                sys.executable,
                "-m",
                "regression.manifest",
                "--arm",
                arm,
                "--out",
                out,
                "--manifests",
                args.manifests,
                "--fixture",
                scratch / (arm + ".gz"),
            ]
            processes.append(subprocess.Popen(cmd, env=env, stdin=subprocess.PIPE))
        try:
            with subprocess.Popen(commands, stdout=subprocess.PIPE) as reader:
                for line in reader.stdout:
                    for p in processes:
                        p.stdin.write(line)
                assert reader.wait() == 0
        finally:
            for p in processes:
                p.stdin.close()
            codes = [p.wait() for p in processes]
        assert codes == [0, 0]
        pin.verify(args.cli)
        record(scratch, args.out, TABLES)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    p = ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=ROOT / "results")
    p.add_argument("--cli", type=Path)
    p.add_argument("--manifests", type=Path)
    p.add_argument("--verify", action="store_true")
    p.add_argument("--arm", choices=["prior", "proposal"], help="internal worker")
    p.add_argument("--fixture", type=Path, help="internal worker")
    args = p.parse_args()
    if args.verify:
        from .report import verify

        verify(args.out, TABLES)
    elif args.arm:
        worker(args)
    elif not args.cli or not args.manifests or args.out.exists():
        p.error("Supply --cli, --manifests and an unused --out")
    else:
        run(args)
