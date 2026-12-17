"""Measure 52 additions, test ID changes and compare upload decisions offline."""

from argparse import ArgumentParser
import csv
import json
import os
from pathlib import Path
from statistics import median
import subprocess
from tempfile import TemporaryDirectory

from audit.common import record, sha
from experiments.support import isolate
from final_audit.annex.measure import export, git, invoke, make_sources
from final_audit.inventory_cost.run import INPUTS
from final_audit.local_cost.run import fixture
from final_audit.manifest.run import CLI as PRIOR, LIVE, PUBLIC
from final_audit.manifest_live.run import read_capture
from final_audit.manifest_upload import run as changes
from final_audit.upload import run as upload
from .worker import SERIES, WEEKS

HERE = Path("final_audit/manifest_cli")
TIMINGS = HERE / "results"
REPEATS = 3
UPLOAD = upload.HERE / "results/trials.csv"
CHANGES = changes.HERE / "results/observations.csv"


def read_rows(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def start(cli, base, capture, case, cwd):
    stage = "prior" if case.startswith("prior-") else "current"
    env = dict(
        isolate(cwd / "home"),
        PYTHONPATH=str(base / stage),
        SOURCE_REPO=str(cli),
        GIT_CEILING_DIRECTORIES=str(base),
        DANDI_NO_ET="1",
    )
    output = subprocess.check_output(
        [
            cli / ".venv/bin/python",
            "-B",
            (HERE / "worker.py").resolve(),
            case,
            capture,
            base,
        ],
        cwd=cwd,
        env=env,
        text=True,
    )
    return json.loads(output)


def compare(actual, path, method, key, omit):
    original = [r for r in read_rows(path) if r[key] == method]
    records = [{k: str(v) for k, v in r.items() if k != omit} for r in actual]
    assert len(records) == len(original)
    for r, ref in zip(records, original, strict=True):
        del ref[omit]
        assert r == ref, (r, ref)
    return len(records)


def check_upload(cli, base, capture):
    setup = start(cli, base, capture, "upload-setup", base)
    decisions = upload.invoke(cli, base, "current", "revised")
    actual, _ = changes.invoke(cli, base, "current")
    return dict(
        setup=setup,
        cases=compare(decisions, UPLOAD, "revised", "version", "additional_gets"),
        changing=compare(
            [r for r in actual if r["method"] == "current"],
            CHANGES,
            "current",
            "method",
            "elapsed_ns",
        ),
    )


def setup(cli, base, revision):
    for name in list(os.environ):
        if name.startswith(("GIT_", "DANDI_", "FSCACHER_")) or name.endswith(
            "_API_KEY"
        ):
            del os.environ[name]
    os.environ.update(
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
        GIT_ALLOW_PROTOCOL="",
        GIT_TERMINAL_PROMPT="0",
        DANDI_NO_ET="1",
    )
    sources = {
        "prior": export(cli, PRIOR, base / "prior"),
        "current": export(cli, revision, base / "current"),
    }
    python = cli / ".venv/bin/python"
    files, versions = make_sources(base, python, base / "prior", WEEKS + 1, True)
    extra = [
        (str(base / "inputs" / PUBLIC / f"w{i:03}.nwb"), PUBLIC, f"w{i:03}")
        for i in range(WEEKS + 1)
    ]
    invoke(python, base / "prior", base / "generator", base, create=extra)
    fixture(cli, base, files)
    return sources, versions


def write(path, rows):
    with path.open("w") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def run(cli, capture, revision, out):
    from .controls import CASES

    assert read_capture(capture) == json.loads(LIVE.read_bytes())
    runs = []
    cases = []
    with TemporaryDirectory(dir=HERE) as tmp:
        base = Path(tmp).resolve()
        refs, versions = setup(cli, base, revision)
        original = {p: sha(p) for p in (base / "inputs").rglob("*.nwb")}
        sizes = sorted({p.stat().st_size for p in original if p.stem.startswith("w")})
        for rep in range(1, REPEATS + 1):
            for case in SERIES if rep % 2 else reversed(SERIES):
                with TemporaryDirectory(dir=base) as cwd:
                    labels = ["seed", case] if case == "saved" else [case]
                    for label in labels:
                        group = start(cli, base, capture, label, Path(cwd))
                        runs.extend(dict(repeat=rep, **row) for row in group)
            print("Completed repetition", rep, flush=True)
        for case in CASES:
            with TemporaryDirectory(dir=base) as cwd:
                cases.extend(start(cli, base, capture, case, Path(cwd)))
        uploads = check_upload(cli, base, capture)
        assert all(sha(p) == digest for p, digest in original.items())
    out.mkdir(parents=True)
    write(out / "commands.csv", runs)
    write(out / "controls.csv", cases)
    sources = [HERE / name for name in ("worker.py", "controls.py", "run.py")]
    sources.extend(
        [
            *INPUTS,
            "final_audit/local_cost/run.py",
            "final_audit/manifest/run.py",
            "final_audit/manifest_live/run.py",
            "final_audit/manifest_live/fetch.py",
            changes.HERE / "run.py",
            upload.HERE / "run.py",
        ]
    )
    record(
        out,
        "python -m final_audit.manifest_cli.run --cli CLI --capture CAPTURE --revision "
        + refs["current"]
        + " --out OUT",
        [LIVE, UPLOAD, CHANGES],
        [out / "commands.csv", out / "controls.csv"],
        sources,
        commits=refs,
        tree=git(cli, "rev-parse", refs["current"] + ":dandi"),
        versions=versions,
        source_sizes=sizes,
        uploads=uploads,
    )


def validate(row):
    case = row["case"]
    step = int(row["step"])
    early = int(step <= 1)
    network = (0, 0, 0, 0)
    if case in ("default", "permission", "seed"):
        network = (early, 1 - early, 0, 0)
    elif case in ("refresh", "prior-lookup"):
        network = (0, 0, 0, 1)
    elif case in ("saved", "failure-git", "offline-git", "fallback"):
        network = (0, 0, 1, int(case == "fallback" and step == 1))
    assert (
        tuple(int(row[f]) for f in ("manifest", "conditional", "failure", "subject"))
        == network
    ), row
    assert int(row["bytes"]) == network[0] * 1148808 + network[-1] * 2038, row
    assert row["outcome"] == ("inventory" if case == "prior-copy" else "copied"), row
    assert int(row["opens"]) == 0 and int(row["elapsed_ns"]) > 0, row
    if case in ("offline-git", "failure-git"):
        assert int(row["git"]) in (1, 2), row
    else:
        assert int(row["git"]) == int(case == "prior-git"), row
    expected = (
        0 if case in ("seed", "prior-copy") else step - 1 + int(case.endswith("-git"))
    )
    assert int(row["earlier_ids"]) == expected, row


def verify(out):
    from .controls import check

    saved = json.loads((out / "provenance.json").read_bytes())
    for group in ("inputs", "implementation", "outputs"):
        for path, digest in saved[group].items():
            assert sha(out / path if group == "outputs" else path) == digest, path
    params = saved["parameters"]
    assert params["commits"]["prior"] == PRIOR
    print("CLI", params["commits"]["current"])
    outcomes = params["uploads"]
    assert outcomes["cases"] == sum(
        r["version"] == "revised" for r in read_rows(UPLOAD)
    )
    assert outcomes["changing"] == sum(
        r["method"] == "current" for r in read_rows(CHANGES)
    )
    assert outcomes["setup"] == dict(organized=56, requests={"failure": 56}), outcomes
    print("Upload checks", outcomes)
    check(read_rows(out / "controls.csv"))
    rows = read_rows(out / "commands.csv")
    assert len(rows) == (len(SERIES) * WEEKS + 1) * REPEATS
    for row in rows:
        validate(row)
    for case in [*SERIES, "seed"]:
        group = [r for r in rows if r["case"] == case]
        runs = [
            [r for r in group if int(r["repeat"]) == rep]
            for rep in range(1, REPEATS + 1)
        ]
        for run in runs:
            steps = [0] if case == "seed" else list(range(1, WEEKS + 1))
            assert [int(r["step"]) for r in run] == steps
        totals = [sum(int(r["elapsed_ns"]) for r in run) for run in runs]
        print(
            case,
            "median ms (total, first, last)",
            *(
                round(median(x) / 1e6, 3)
                for x in (
                    totals,
                    [int(run[0]["elapsed_ns"]) for run in runs],
                    [int(run[-1]["elapsed_ns"]) for run in runs],
                )
            ),
            "earlier IDs",
            sum(int(r["earlier_ids"]) for r in runs[0]),
        )


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--cli", type=Path)
    p.add_argument("--revision")
    p.add_argument("--capture", type=Path)
    p.add_argument("--out", type=Path, default=TIMINGS)
    args = p.parse_args()
    if not __debug__:
        p.error("Enable Python assertions")
    if args.cli or args.capture or args.revision:
        if args.out.exists() or not (args.cli and args.capture and args.revision):
            p.error("Supply --cli, --revision, --capture and a fresh --out")
        run(args.cli.resolve(), args.capture.resolve(), args.revision, args.out)
    verify(args.out)
