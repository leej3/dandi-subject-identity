"""Compare revised CLI assignments with saved new-subject trials, entirely offline."""

import argparse
from collections import Counter, defaultdict
import csv
import gzip
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from audit.common import FIXTURE, sha, write_csv
from audit.model import Decision, Row, observed, score
from experiments.support import SCRATCH, isolate
from followup.pin import stage, verify, ORGANIZE

HISTORICAL = Path("results/new-subjects/counts.csv")
INDEX = Path("data/index.json")


def stream(directory, pipe):
    """Reconstruct generated spellings with the same parser and verify token order."""
    from audit.prepare import additions, extract_asset, Tokens, plus
    import ijson

    index = json.loads(INDEX.read_bytes())
    with gzip.open(FIXTURE) as f:
        for i, draft in map(json.loads, f):
            if not draft["cases"]:
                continue
            path = directory / (i + ".json")
            assert sha(path) == index[i][1]
            rows, roots = [], {}
            n = 0
            with path.open("rb") as source:
                for asset in ijson.items(source, "item"):
                    n += 1
                    p = asset["path"]
                    if p.startswith("sub-") and "/" in p:
                        roots[p.split("/")[0][4:]] = None
                    if p.endswith(".nwb"):
                        rows.append(extract_asset(asset))
            assert n == index[i][0]
            token = Tokens()
            for raw, record in zip(rows, draft["records"], strict=True):
                assert list(map(token, raw[:5])) == record[:5]
            assert [token(name) for name in roots if name] == draft["roots"]
            assert additions(rows, token, set(roots)) == draft["cases"]
            used = {plus(v).lower() for v in token.ids}
            for j, expected in enumerate(draft["sessions"]):
                session = "TrialSession" + str(j)
                while session.lower() in used:
                    session += "X"
                used.add(session.lower())
                assert token(session) == expected
            assert token.labels() == draft["labels"]
            print(json.dumps([i, draft, ["", *token.ids]]), file=pipe)


def simulate(i, draft, names):
    from dandi.organize import _assign_labels, OrganizeImpossibleError

    by_name = {v: k for k, v in enumerate(names)}
    layout, records = observed(draft)
    for case, sub in draft["cases"].items():
        first, second = draft["sessions"][:2]
        for order, sessions in (
            ("primary", (first, second)),
            ("reverse", (second, first)),
        ):
            for evidence in ("none", "readable"):
                created = []
                for step, ses in enumerate(sessions):
                    name = case + ("-later" if step else "-first")
                    if step and not created:
                        yield (i, name, order, evidence, "skipped", 0)
                        continue
                    existing = defaultdict(dict)
                    for (scope, label), paths in layout.paths.items():
                        key = ("ses", names[scope]) if scope else ("sub", None)
                        existing[key][names[label]] = paths
                    calls = set()

                    def lookup(key):
                        assert key not in calls
                        calls.add(key)
                        if evidence == "none":
                            return {}
                        row = records[key]
                        return dict(
                            subject_id=names[row.subject], session_id=names[row.session]
                        )

                    incoming = dict(
                        subject_id=names[sub], session_id=names[ses], path="incoming"
                    )
                    try:
                        _assign_labels([incoming], existing, lookup)
                        folder = by_name[incoming["subject_id"]]
                        session = by_name[incoming["session_id"]]
                        outcome = score(
                            layout, records, sub, Decision(folder, session), bool(step)
                        )
                        k = len(records)
                        assert k not in records
                        records[k] = Row(sub, ses, folder, folder, session)
                        layout.update(k, records[k])
                        created.append(k)
                    except OrganizeImpossibleError:
                        outcome = "blocked" if step else "refused"
                    yield (i, name, order, evidence, outcome, len(calls))
                for k in reversed(created):
                    layout.update(k, records.pop(k), remove=True)
                assert len(records) == len(draft["records"])


def worker(cli, out):
    with TemporaryDirectory(dir=SCRATCH) as tmp:
        os.environ.update(isolate(Path(tmp) / "home"))
        sys.path.insert(0, str(stage(cli)["proposal"]))
        logging.disable(logging.CRITICAL)
        import dandi.organize

        assert sha(dandi.organize.__file__) == ORGANIZE
        rows = [r for line in sys.stdin for r in simulate(*json.loads(line))]
    expected = {}
    with HISTORICAL.open(newline="") as f:
        for r in csv.DictReader(f):
            if r["scenario"].startswith("plain-") or r["policy"] not in (
                "proposal",
                "complete",
            ):
                continue
            key = (
                r["dandiset"],
                r["scenario"],
                r["order"],
                "none" if r["policy"] == "proposal" else "readable",
            )
            (outcome,) = [
                k
                for k in "reuse separate refused grouped split mixed blocked unknown skipped".split()
                if int(r[k])
            ]
            expected[key] = outcome
    assert len(rows) == len(expected) == len({r[:4] for r in rows})
    write_csv(
        out / "arrivals.csv",
        "dandiset scenario order evidence actual calls historical",
        ([*r, expected[r[:4]]] for r in sorted(rows)),
    )
    print(sys.version.split()[0])


def summarize(path):
    groups = defaultdict(Counter)
    mismatches = calls = skips = 0
    with path.open(newline="") as f:
        for r in csv.DictReader(f):
            mismatches += r["actual"] != r["historical"]
            calls += r["actual"] != "skipped"
            skips += r["actual"] == "skipped"
            if r["order"] == "primary":
                c = groups[r["scenario"], r["evidence"]]
                c["trials"] += 1
                c[r["actual"]] += 1
                c["lookup"] += int(r["calls"]) > 0
    print(calls, "calls", skips, "skipped", mismatches, "disagreements")
    return groups, calls, skips, mismatches


def render(path):
    groups, calls, skips, mismatches = summarize(path)
    rows = [
        "# What happens after a new subject arrives?",
        "",
        "We ran the revised CLI’s `_assign_labels` on the original layout plus one generated subject and then a second recording.",
        "Each successful first assignment entered the layout before the next call.",
        "The lookup returned either no evidence or all available recorded identifiers, including those on the first addition.",
        "The historical controls are the proposal and complete columns of the [new-subject comparison](../../../results/new-subjects/README.md).",
        "",
        f"Across both orders there were {calls:,} calls and {skips:,} skipped follow-ups after refusals.",
        f"The [paired outcomes](arrivals.csv) differed from their controls in {mismatches:,} rows.",
        "The table counts the primary order only.",
        "",
        "| Scenario | Prior IDs | Trials | Separate | Reuse | Refused | Blocked | Skipped | Used lookup |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for (scenario, mode), c in sorted(groups.items()):
        fields = (
            "trials",
            "separate",
            "reuse",
            "refused",
            "blocked",
            "skipped",
            "lookup",
        )
        assert sum(c[f] for f in fields[1:-1]) == c["trials"]
        rows.append(
            f"| {scenario} | {mode} | " + " | ".join(str(c[f]) for f in fields) + " |"
        )
    old = groups["ordinary-later", "none"]
    new = groups["ordinary-later", "readable"]
    rows += [
        "",
        f"Supplying earlier IDs raised correct reuse from {old['reuse']} to {new['reuse']} of {old['trials']} ordinary repeats.",
        "The case, legacy and plus scenarios deliberately challenge existing spellings.",
        "These counts cannot estimate how often those challenges arise.",
        "We excluded the separate plain-label conflict test.",
        "This checks label assignment with modeled evidence and distinct filenames.",
        "It does not test file moves, cache availability or live API requests.",
        "",
        "## Reproduce from the worktree root",
        "",
        "The [runner](../../arrivals.py) needs the private pinned CLI checkout and retained manifests to reconstruct the generated spellings.",
        "The verification command needs only the saved inputs and outputs.",
        "",
        "```sh",
        'pixi run --locked python -m followup.arrivals --cli "$CLI" --manifests "$DIR" --out scratch/arrivals',
        "pixi run --locked python -m followup.arrivals --verify --out followup/results/arrivals",
        "```",
    ]
    return "\n".join(rows) + "\n"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cli", type=Path)
    p.add_argument("--verify", action="store_true")
    p.add_argument("--manifests", type=Path)
    p.add_argument("--out", type=Path, default=SCRATCH / "arrivals")
    p.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = p.parse_args()
    if not __debug__:
        p.error("Enable assertions")
    out = args.out
    if args.verify:
        meta = json.loads((out / "provenance.json").read_bytes())
        for filename, digest in meta["inputs"].items():
            assert sha(filename) == digest, filename
        for filename, digest in meta["outputs"].items():
            assert sha(out / filename) == digest, filename
        assert render(out / "arrivals.csv") == (out / "README.md").read_text()
        return
    if not args.cli:
        p.error("Supply the pinned CLI")
    if args.worker:
        return worker(args.cli, args.out)
    if not args.manifests:
        p.error("Supply the recorded manifests")
    SCRATCH.mkdir(exist_ok=True)
    args.out.mkdir(parents=True, exist_ok=True)
    cmd = [
        "pixi",
        "run",
        "--locked",
        "--manifest-path",
        "experiments/pixi.toml",
        "python",
        "-m",
        "followup.arrivals",
        "--worker",
        "--cli",
        args.cli,
        "--out",
        args.out,
    ]
    with subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        env=dict(os.environ, PYTHONHASHSEED="0"),
    ) as process:
        stream(args.manifests, process.stdin)
        process.stdin.close()
        version = process.stdout.read().strip()
        if process.wait():
            raise RuntimeError("CLI worker failed")
    path = out / "arrivals.csv"
    (out / "README.md").write_text(render(path))
    inputs = (
        FIXTURE,
        HISTORICAL,
        INDEX,
        "followup/arrivals.py",
        "followup/pin.py",
        "experiments/support.py",
        "audit/model.py",
        "audit/prepare.py",
        "audit/common.py",
        "scripts/prepare.py",
        "lookup/__init__.py",
        "pixi.lock",
        "experiments/pixi.lock",
        "pixi.toml",
        "experiments/pixi.toml",
    )
    meta = dict(
        command="pixi run --locked python -m followup.arrivals --cli CLI --manifests DIR --out OUT",
        pin=verify(args.cli),
        seed=0,
        python=sys.version.split()[0],
        worker_python=version,
        inputs={str(f): sha(f) for f in inputs},
        outputs={f.name: sha(f) for f in (path, out / "README.md")},
    )
    (out / "provenance.json").write_text(
        json.dumps(meta, sort_keys=True, indent=2) + "\n"
    )


if __name__ == "__main__":
    main()
