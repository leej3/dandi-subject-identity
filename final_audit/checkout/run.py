"""Evaluate decisions against the complete folder even when files are hidden."""

import argparse
import csv
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
from unittest.mock import patch

from experiments.support import SCRATCH, ROOT, digest, isolate, organize
from recheck.edge import __main__ as edge

HERE = Path(__file__).resolve().parent
REVISION = "756c068560ffbd66757877eadcdcb4f2148eb4e5"
OLD = "regression/results/edge/cases.csv"
INPUTS = (
    *edge.INPUTS,
    OLD,
    "final_audit/checkout/run.py",
)
NEW = (
    edge.Case(
        "plain-hidden",
        "X",
        "misfiled",
        "same-day",
        "omitted",
        "misfiled",
        "grouped",
        "subject_id",
    ),
    edge.Case(
        "plain-unlisted",
        "X",
        "misfiled",
        "same-day",
        "omitted",
        "empty",
        "grouped",
        "grouped",
    ),
)


def trial(case, flag, base, files):
    from recheck.controls.draft import Draft, asset

    root, old, saved, source = edge.setup(base, case, files)
    before = edge.snap(root)
    records = []
    if case.listing in files:
        file = files[case.listing]
        records.append(
            asset(old.relative_to(root).as_posix(), *edge.inspect(file), digest(file))
        )
    draft = Draft(records, case.listing)
    env = {}
    if case.local == "no-git":
        tools = base / "bin"
        tools.mkdir()
        (tools / "cp").symlink_to(shutil.which("cp"))
        env["PATH"] = str(tools)
    with patch.dict(os.environ, env), draft.intercept():
        result = organize(root, [source], extra=["--archive-lookup"] if flag else [])
    after = edge.snap(root)
    assert before.items() <= after.items() and digest(saved) == digest(files[case.old])
    message = result.output + str(result.exception)
    if result.exit_code:
        assert result.exit_code == 1 and before == after
        reasons = {
            "git": "Cannot check Git",
            "tracked": "missing from this checkout",
            "stale": "Regenerate",
            "offline": "Synthetic transport failure",
            "subject_id": "Conflicting subject_id",
            "session_id": "Conflicting session_id",
        }
        outcome = next((k for k, phrase in reasons.items() if phrase in message), None)
        assert outcome, (case, message)
    else:
        (added,) = after.keys() - before.keys()
        assert after[added] == digest(files[case.incoming])
        outcome = edge.score(old, edge.inspect(saved), added, edge.inspect(added))
    return dict(
        case=case.name,
        local=case.local,
        draft=case.listing,
        flag=int(flag),
        mock_gets=len(draft.log),
        outcome=outcome,
    )


def verify(path):
    meta = json.loads((path / "provenance.json").read_text())
    assert meta["revision"] == REVISION
    assert all(digest(ROOT / p) == sha for p, sha in meta["inputs"].items())
    assert meta["results"] == digest(path / "decisions.csv")
    with (ROOT / OLD).open() as f:
        old = {(r["case"], int(r["flag"])): r["outcome"] for r in csv.DictReader(f)}
    with (path / "decisions.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 38
    for i, row in enumerate(rows):
        c = (*edge.CASES, *NEW)[i // 2]
        flag = i % 2
        assert (row["case"], row["flag"]) == (c.name, str(flag))
        assert int(row["mock_gets"]) == int(
            flag and c.local not in ("stale-json", "tracked", "no-git")
        )
        expected = old.get((c.name, flag), c.opt_in if flag else c.default)
        if c.local == "no-git":
            expected = "git"
        elif c.local == "stale-json":
            expected = "stale"
        elif c.old == "misfiled" and c.local == "visible":
            expected = "subject_id"
        assert row["outcome"] == expected, (row, expected)
    print(
        "Verified 19 pairs of default and opt-in decisions, including two plain folders."
    )


def run(cli, out):
    SCRATCH.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=SCRATCH) as temp:
        stage = Path(temp)
        payload = subprocess.check_output(
            ["git", "-C", cli, "archive", "--format=tar", REVISION, "dandi"]
        )
        with tarfile.open(fileobj=io.BytesIO(payload)) as tar:
            tar.extractall(stage, filter="data")
        os.environ.update(isolate(stage / "home"))
        sys.path.insert(0, str(stage))
        attempts = []

        def guard(event, args):
            if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
                attempts.append(event)
                raise RuntimeError("Offline experiment")

        sys.addaudithook(guard)
        import dandi

        assert Path(dandi.__file__).parents[1] == stage
        files = edge.fixtures(stage / "inputs")
        hashes = {k: digest(p) for k, p in files.items()}
        rows = [
            trial(c, f, stage / c.name / str(f), files)
            for c in (*edge.CASES, *NEW)
            for f in (False, True)
        ]
        assert not attempts and hashes == {k: digest(p) for k, p in files.items()}
    out.mkdir(parents=True)
    with (out / "decisions.csv").open("w") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    data = dict(
        revision=REVISION,
        inputs={p: digest(ROOT / p) for p in INPUTS},
        results=digest(out / "decisions.csv"),
        fixtures=hashes,
    )
    (out / "provenance.json").write_text(
        json.dumps(data, indent=2, sort_keys=True) + "\n"
    )
    verify(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", type=Path)
    parser.add_argument("--out", type=Path, default=HERE / "results")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Enable assertions")
    if args.cli:
        run(args.cli, args.out)
    else:
        verify(args.out)
