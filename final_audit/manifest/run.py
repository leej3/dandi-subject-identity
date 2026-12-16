"""Replay 52 additions offline with and without a saved, independently checked inventory."""

from argparse import ArgumentParser
import csv
import json
import os
from pathlib import Path
import shutil
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns as clock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from audit.common import record, sha  # noqa: E402
from experiments.support import isolate, organize  # noqa: E402
from final_audit.annex.measure import invoke  # noqa: E402
from final_audit.inventory_cost import run as old  # noqa: E402
from final_audit.local_cost.run import fixture  # noqa: E402
from final_audit.manifest.snapshot import Snapshot, listing_url, pack  # noqa: E402

CLI = "a1b9fd084bbe7841e86d6fc18c862beda1481e5f"
LIVE = Path("final_audit/manifest_live/results.json")
PUBLIC = "6197_20190718_daijobuDiscD4"
CASES = (
    "git",
    "bare",
    "lookup",
    "snapshot",
    "api-001203",
    "both-001203",
    "lookup-001203",
    "subject-001203",
)
WEEKS = 52


def synthetic(root):
    rows = []
    for n, subject in enumerate([old.AMBIGUOUS, old.PLAIN], start=1):
        prior = old.path_for(root, subject, "w000")
        (row,) = old.rows_for(root, [prior], subject)
        uid = f"00000000-0000-4000-8000-{n:012d}"
        row.update(asset_id=uid, size=prior.stat().st_size)
        row["metadata"].update(identifier=uid, contentSize=row["size"])
        rows.append(row)
    return (
        rows,
        pack(dict(count=2, previous=None, next=None, results=rows)),
        pack([r["metadata"] for r in rows]),
    )


def series(case, capture):
    from dandi.metadata.nwb import get_metadata
    from followup.timing import worker
    from recheck.controls.draft import Draft

    base = Path.cwd().parent
    root = Path.cwd() / case
    state = root.with_name(case + "-state")
    scope = None
    if case.endswith("001203"):
        identifier, subject = "001203", PUBLIC
        root.mkdir()
        (root / "dandiset.yaml").write_text("identifier: DANDI:001203\n")
        kind = "complete"
        if case in ("subject-001203", "lookup-001203"):
            kind = "subject"
        if case == "subject-001203":
            scope = PUBLIC.lower().replace("_", "+")
        url = json.loads((capture / f"{kind}.headers.json").read_bytes())["url"]
        rows, api = [], (capture / f"{kind}.json").read_bytes()
        body = (
            (capture / "manifest.json").read_bytes()
            if case.startswith("both")
            else None
        )
    else:
        identifier, subject = "000001", old.AMBIGUOUS
        exclude = None if case == "git" else shutil.ignore_patterns(".git")
        shutil.copytree(base / "fixture", root, ignore=exclude)
        rows, api, body = synthetic(root)
        url = listing_url(identifier)
        if case == "bare":
            (root / "assets.jsonld").write_bytes(body)
        assert (
            get_metadata(old.path_for(root, subject, "w000"))["subject_id"] == subject
        )

    inputs = root.with_name(case + "-inputs")
    shutil.copytree(base / "inputs" / subject, inputs)

    class Replay(Draft):
        def send(self, request, **kwargs):
            import requests

            assert request.url == url and request.method == "GET"
            assert kwargs["allow_redirects"] is False and kwargs["timeout"] == 10
            response = requests.Response()
            response.status_code = 200
            response.url = request.url
            response._content = api
            self.log.append(dict(returned=2))
            return response

    draft = (Replay if case == "lookup-001203" else Draft)(rows, "ok")
    known = {p: sha(p) for p in root.glob("sub-*/*.nwb")}
    adapter = case == "snapshot" or (subject == PUBLIC and case != "lookup-001203")
    source = "none"
    capture_ns = index_bytes = 0
    if adapter:
        start = clock()
        store = Snapshot(state)
        source = store.capture(root, url, api, body, scope=scope)
        capture_ns = clock() - start
        index_bytes = store.index.stat().st_size
        assert source == ("api" if body is None else "matched")
    extras = ["--archive-lookup"] if case.startswith("lookup") else []
    timings = []
    with draft.intercept():
        for week in range(1, WEEKS + 1):
            incoming = inputs / f"w{week:03}.nwb"
            worker.old.clear()
            worker.old.update(map(str, known))
            worker.metrics.clear()
            prior = len(draft.log)
            start = clock()
            if adapter:
                result = Snapshot(state).add(root, [incoming])
            else:
                result = organize(root, [incoming], extra=extras)
            elapsed = clock() - start
            worker.old.clear()
            if result.exit_code:
                msg = result.output + str(result.exception)
                assert (
                    case == "bare" and old.TAG in msg and "--archive-lookup" in msg
                ), (case, week, msg)
            else:
                target = old.path_for(root, subject, incoming.stem)
                if subject == PUBLIC:
                    target = (
                        root
                        / "sub-6197-20190718-daijobuDiscD4"
                        / f"sub-6197-20190718-daijobuDiscD4_ses-{incoming.stem}.nwb"
                    )
                assert target not in known and target.is_file(), (
                    target,
                    list(root.glob("sub-*/*.nwb")),
                )
                known[target] = sha(incoming)
            timings.append(
                dict(
                    case=case,
                    week=week,
                    copied=int(result.exit_code == 0),
                    mock_gets=len(draft.log) - prior,
                    git=worker.metrics["git"],
                    earlier_ids=worker.metrics["calls"],
                    opens=worker.metrics["opens"] + worker.metrics["hdf5"],
                    elapsed_ns=elapsed,
                )
            )
    assert {p: sha(p) for p in root.glob("sub-*/*.nwb")} == known
    # The wildcard m*1 also matches the unrelated plain subject M1.
    assert all(r["returned"] == 2 for r in draft.log)
    warm = []
    if adapter:
        for _ in range(10):
            start = clock()
            receipt, paths, index = Snapshot(state).open(root)
            warm.append(clock() - start)
            assert (
                paths
                == set(receipt["local"])
                == {str(p.relative_to(root)) for p in known}
            )
            assert len(index) == (83 if subject == PUBLIC and scope is None else 2)
    if scope:
        # Another incoming subject must not inherit the first subject's coverage.
        different = base / "inputs" / old.AMBIGUOUS / "w001.nwb"
        rejected = Snapshot(state).add(root, [different])
        assert (
            rejected.exit_code == 1
            and "[archive inventory]" in rejected.output + str(rejected.exception)
        ), (rejected.output, rejected.exception)
        assert {p: sha(p) for p in root.glob("sub-*/*.nwb")} == known
    return timings, dict(
        checked_scope=int(bool(scope)),
        case=case,
        source=source,
        capture_ns=capture_ns,
        index_bytes=index_bytes,
        final_receipt_bytes=store.state.stat().st_size if adapter else 0,
        median_open_ns=int(median(warm)) if warm else 0,
    )


def worker_main(rep, capture):
    from followup.timing import worker

    network = []

    def audit(event, args):
        if event == "subprocess.Popen" and Path(args[0]).name == "git":
            worker.metrics["git"] += 1
        if event in {"socket.getaddrinfo", "socket.connect", "socket.sendto"}:
            network.append(event)
        if event == "socket.sendto":
            raise RuntimeError("Unexpected network request")
        worker.audit(event, args)

    sys.addaudithook(audit)
    worker.observe()
    src = Path.cwd().parent / "inputs" / old.PLAIN / "w000.nwb"
    assert organize(Path.cwd() / "preload", [src]).exit_code == 0
    results = [
        series(case, capture) for case in (CASES if rep % 2 else reversed(CASES))
    ]
    assert not network
    print(json.dumps(results))


def run(cli, capture, out):
    live = json.loads(LIVE.read_bytes())
    for name in ("complete", "manifest", "subject"):
        assert (
            sha(capture / (name + ".json")) == live["requests"][name]["decoded_sha256"]
        )
    for key in list(os.environ):
        if key.startswith("GIT_"):
            del os.environ[key]
    os.environ.update(
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
        GIT_ALLOW_PROTOCOL="",
        GIT_TERMINAL_PROMPT="0",
    )
    python = cli / ".venv/bin/python"
    runs, costs = [], []
    with TemporaryDirectory(dir=HERE, prefix=".work-") as tmp:
        base = Path(tmp)
        source = base / "cli"
        assert old.export(cli, CLI, source) == CLI
        files, versions = old.make_sources(base, python, source, WEEKS + 1, True)
        extra = [
            (str(base / "inputs" / PUBLIC / f"w{i:03}.nwb"), PUBLIC, f"w{i:03}")
            for i in range(1, WEEKS + 1)
        ]
        invoke(python, source, base / "generator", base, create=extra)
        fixture(cli, base, files)
        originals = {p: sha(p) for p in (base / "inputs").rglob("*.nwb")}
        sizes = sorted({p.stat().st_size for p in originals})
        for rep in range(1, 5):
            with TemporaryDirectory(dir=base) as cwd:
                env = dict(
                    isolate(Path(cwd) / "home"), PYTHONPATH=str(source), DANDI_NO_ET="1"
                )
                result = subprocess.check_output(
                    [python, "-B", __file__, "worker", str(rep), capture],
                    cwd=cwd,
                    env=env,
                    text=True,
                )
                for rows, cost in json.loads(result):
                    runs.extend(dict(rep=rep, **row) for row in rows)
                    costs.append(dict(rep=rep, **cost))
                print("Completed repetition", rep, flush=True)
        assert all(sha(p) == digest for p, digest in originals.items())
    out.mkdir(parents=True)
    for name, rows in (("commands", runs), ("acquisition", costs)):
        with (out / (name + ".csv")).open("w") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    record(
        out,
        "python -m final_audit.manifest.run --cli CLI --capture CAPTURE --out OUT",
        [LIVE],
        [out / "commands.csv", out / "acquisition.csv"],
        [
            "final_audit/manifest/run.py",
            "final_audit/manifest/snapshot.py",
            "final_audit/local_cost/run.py",
            *old.INPUTS,
        ],
        cli=CLI,
        versions=versions,
        source_bytes=sizes,
    )


def verify(out):
    saved = json.loads((out / "provenance.json").read_bytes())
    assert saved["parameters"]["cli"] == CLI
    for group in ("inputs", "implementation", "outputs"):
        for name, digest in saved[group].items():
            assert sha(out / name if group == "outputs" else name) == digest
    with (out / "commands.csv").open() as fp:
        runs = list(csv.DictReader(fp))
    with (out / "acquisition.csv").open() as fp:
        costs = list(csv.DictReader(fp))
    assert len(costs) == 4 * len(CASES) and len(runs) == WEEKS * len(costs)
    for case in CASES:
        totals = []
        acquisitions = [c for c in costs if c["case"] == case]
        assert sorted(int(c["rep"]) for c in acquisitions) == [1, 2, 3, 4]
        for c in acquisitions:
            rows = [r for r in runs if r["case"] == case and r["rep"] == c["rep"]]
            assert [int(r["week"]) for r in rows] == list(range(1, WEEKS + 1))
            assert int(c["checked_scope"]) == (case == "subject-001203")
            if case in ("snapshot", "subject-001203", "both-001203", "api-001203"):
                assert c["source"] == (
                    "api" if case in ("api-001203", "subject-001203") else "matched"
                )
                assert all(
                    int(c[k]) > 0
                    for k in (
                        "capture_ns",
                        "index_bytes",
                        "median_open_ns",
                        "final_receipt_bytes",
                    )
                )
            for r in rows:
                assert int(r["copied"]) == (case != "bare")
                assert int(r["mock_gets"]) == case.startswith("lookup")
                assert int(r["opens"]) == 0
                assert int(r["git"]) == (case == "git")
                expected = (
                    1
                    if case == "bare"
                    else int(r["week"])
                    - int(case.endswith("001203"))
                    + int(case == "snapshot")
                )
                assert int(r["earlier_ids"]) == expected
                assert int(r["elapsed_ns"]) > 0
            totals.append(sum(int(r["elapsed_ns"]) for r in rows))
        print(
            case,
            "median ms for 52, acquisition and reopening",
            *(
                round(median(v) / 1e6, 3)
                for v in (
                    totals,
                    [int(c["capture_ns"]) for c in acquisitions],
                    [int(c["median_open_ns"]) for c in acquisitions],
                )
            ),
        )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    if sys.argv[1:2] == ["worker"]:
        worker_main(int(sys.argv[2]), Path(sys.argv[3]))
    else:
        p = ArgumentParser(description=__doc__)
        p.add_argument("--cli", type=Path)
        p.add_argument("--capture", type=Path)
        p.add_argument("--out", type=Path, default=HERE / "results")
        a = p.parse_args()
        if a.cli or a.capture:
            if a.out.exists() or not (a.cli and a.capture):
                p.error("Use a new --out with both --cli and --capture")
            run(a.cli.resolve(), a.capture.resolve(), a.out)
        verify(a.out)
