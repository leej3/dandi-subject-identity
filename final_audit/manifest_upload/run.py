"""Compare upload checks with cached manifest decisions using synthetic draft replies."""

from argparse import ArgumentParser
from copy import deepcopy
import csv
from fnmatch import fnmatchcase
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from unittest.mock import patch
from uuid import NAMESPACE_URL, uuid5

from experiments.support import isolate
from final_audit.annex.measure import export, git, sha
from final_audit.upload import run as upload

HERE = Path("final_audit/manifest_upload")
SOURCES = [HERE / "run.py", *upload.SOURCES]
CURRENT = "a1b9fd084bbe7841e86d6fc18c862beda1481e5f"
RUNTIME = "7f05857b26057c715b69ee683a081eed010b152f"
REPEATS = 4
# Ground truth in the final draft, independent of the evidence seen by the CLI.
CASES = {
    "unchanged": "match",
    "updated-add-match": "match",
    "updated-add-conflict": "conflict",
    "lag-add-match": "match",
    "lag-add-conflict": "conflict",
    "lag-swap": "conflict",
    "lag-replace": "conflict",
    "lag-edit": "conflict",
    "lag-correction": "match",
    "lag-missing-id": "unknown",
    "truncated-match": "match",
    "truncated-conflict": "conflict",
    "denied-match": "match",
    "page-two": "conflict",
    "in-place-edit": "conflict",
    "pagination-race": "conflict",
}
WARN = {
    "lag-edit": "conflict",
    "lag-missing-id": "unverified",
    "truncated-match": "inventory",
    "truncated-conflict": "inventory",
    "denied-match": "inventory",
}
SERIES = [*upload.INDIVIDUAL, "batch"]
PATTERN = "sub-a*b/*.nwb"


def populate(rows):
    """Give each synthetic asset a stable UUID, content ID and checksum."""
    for row in rows:
        path = row["path"]
        row["blob"] = str(uuid5(NAMESPACE_URL, "blob/" + path))
        row["zarr"] = None
        row["asset_id"] = str(uuid5(NAMESPACE_URL, "asset/" + path))
        row["metadata"].update(
            identifier=row["asset_id"],
            digest={"dandi:sha2-256": sha256(path.encode()).hexdigest()},
        )
    return rows


def change(row, *, content=False, new_uuid=True):
    """Edit the participant without changing other identifiers or the path."""
    row["metadata"]["wasAttributedTo"][0]["identifier"] = "A-B"
    if new_uuid:
        row["asset_id"] = str(uuid5(NAMESPACE_URL, "edit/" + row["path"]))
        row["metadata"]["identifier"] = row["asset_id"]
    if content:
        row["blob"] = str(uuid5(NAMESPACE_URL, "new/" + row["path"]))
        row["metadata"]["digest"] = {"dandi:sha2-256": sha256(b"other").hexdigest()}


def scenario(repo, name):
    def rows(key):
        return populate(upload.remote_rows(repo, key))

    saved = rows("matched")
    live = deepcopy(saved)
    if name in SERIES:
        live = rows(name)
    elif name.endswith("add-match"):
        live = rows("conflict")
        live[1]["metadata"]["wasAttributedTo"][0]["identifier"] = upload.SUB
    elif name.endswith("add-conflict") or name == "truncated-conflict":
        live = rows("conflict")
    elif name == "lag-swap":
        live = rows("conflict")[1:]
    elif name in {"lag-replace", "lag-edit", "in-place-edit"}:
        change(live[0], content=name == "lag-replace", new_uuid=name != "in-place-edit")
    elif name == "lag-correction":
        change(saved[0])
    elif name == "lag-missing-id":
        live = rows("missing-id")
    elif name == "truncated-match":
        live = rows("conflict")
        live[1]["metadata"]["wasAttributedTo"][0]["identifier"] = upload.SUB
    elif name in {"page-two", "pagination-race"}:
        live = rows("page-two")
        if name == "pagination-race":
            live[-2]["metadata"]["wasAttributedTo"][0]["identifier"] = upload.SUB
            saved = deepcopy(live)
    else:
        assert name in {"unchanged", "denied-match"}
    if name in {"lag-edit", "lag-correction", "in-place-edit"}:
        old, new = saved[0], live[0]
        assert old["path"] == new["path"] and old["blob"] == new["blob"]
        assert old["metadata"]["digest"] == new["metadata"]["digest"]
        assert (old["asset_id"] == new["asset_id"]) == (name == "in-place-edit")
    return saved, live


class Probe(upload.Draft):
    def __init__(self, name, rows):
        self.case = name
        self.rows = deepcopy(rows)
        self.events = []
        self.metadata_rows = 0
        self.unexpected = []
        self.bodies = []

    def listing(self, query):
        if query.get("glob"):
            assert query["glob"] == PATTERN
            if self.case == "pagination-race" and query.get("page") == "2":
                # A different client edits a row that we have already read.
                change(self.rows[0])
        kind, status, data = super().listing(query)
        if kind == "subject":
            if self.case.startswith("truncated-"):
                assert data["count"] == 2
                data["results"].pop()
                self.metadata_rows -= 1
            if self.case == "denied-match":
                self.metadata_rows = 0
                return kind, 403, {"detail": "Permission denied"}
        return kind, status, data

    def send(self, request, **kwargs):
        response = super().send(request, **kwargs)
        if self.events[-1] in {"subject", "path", "metadata"}:
            self.bodies.append(response.content)
        return response


def encode(obj):
    return json.dumps(obj).encode()


def summarize(bodies):
    return dict(
        gets=len(bodies),
        bytes=sum(map(len, bodies)),
        gzip_bytes=sum(
            len(gzip.compress(b, compresslevel=9, mtime=0)) for b in bodies if b
        ),
    )


def command(repo, name, stage, rows, warning=""):
    probe = Probe("saved" if stage == "replay" else name, rows)
    selected = upload.CASES.get(name, [upload.NEW])
    with (
        patch.object(upload, "Draft", return_value=probe),
        patch.dict(upload.CASES, {name: selected}),
    ):
        start = perf_counter_ns()
        result = upload.trial(repo, stage, name, warning)
        elapsed = perf_counter_ns() - start
    assert result["asset_gets"] == len(probe.bodies)
    if name == "pagination-race" and stage == "current":
        assert probe.rows[0]["metadata"]["wasAttributedTo"][0]["identifier"] == "A-B"
    values = dict(
        case=name,
        method=stage,
        truth=CASES.get(name, "match"),
        selected=result["selected"],
        stopped_by=result["error"],
        warned=result["warning"],
        proceeds=result["intents"],
        rows=result["metadata_rows"],
        **summarize(probe.bodies),
        elapsed_ns=elapsed,
    )
    return values, probe.bodies


def model(name, saved, live, current, bodies, replay, receipts):
    """Price alternative checks using the CLI's decision on each available view."""

    def record(method, decision, responses, rows, source):
        return dict(
            case=name,
            method=method,
            truth=decision["truth"],
            selected=decision["selected"],
            stopped_by=decision["stopped_by"],
            proceeds=decision["proceeds"],
            rows=rows,
            **summarize(responses),
            source=source,
        )

    # A conditional object GET returns 304 unless the manifest generator has run.
    updated = name.startswith("updated-")
    object_rows = [r["metadata"] for r in live] if updated else []
    if name == "lag-replace":
        # The regenerated object changed only publication metadata on an
        # unrelated asset. The conflicting replacement happened later.
        object_rows = deepcopy([r["metadata"] for r in saved])
        object_rows[-1]["datePublished"] = "2026-12-02T00:00:00Z"
    obj = encode(object_rows) if object_rows else b""
    manifest_rows = len(object_rows)
    yield record(
        "etag",
        current if updated else replay,
        [obj],
        manifest_rows,
        "new-object" if updated else ("lagging-object" if obj else "cache"),
    )
    yield record(
        "etag+fresh", current, [obj, *bodies], manifest_rows + current["rows"], "live"
    )

    # Estimate the same subject query without metadata. A rejected or short
    # listing is an inventory failure even when a saved manifest is available.
    stripped, received = [], []
    for body in bodies:
        page = json.loads(body)
        for item in page.get("results", []):
            del item["metadata"]
            received.append(item)
        if page.get("next"):
            page["next"] = page["next"].replace("metadata=true&", "")
        stripped.append(encode(page))
    assert len(received) == current["rows"]
    earlier = [r for r in saved if fnmatchcase(r["path"].lower(), PATTERN)]

    def signature(items, key):
        if key == "count":
            return len(items)
        return [(r["path"], r[key]) for r in items]

    for key in ("count", "blob", "asset_id"):
        if current["stopped_by"] == "inventory":
            yield record(key, current, stripped, len(received), "unavailable")
        elif signature(earlier, key) == signature(received, key):
            yield record(key, replay, stripped, len(received), "cache")
        else:
            yield record(
                key,
                current,
                [*stripped, *bodies],
                len(received) + current["rows"],
                "fallback",
            )
    if name in SERIES:
        # Optimistic ledger updated after each accepted transfer. Require every
        # path and UUID in the listing to match the prior successful writes.
        expected = signature(earlier, "asset_id")
        if name in upload.INDIVIDUAL:
            assert len(receipts) == upload.INDIVIDUAL[name]
            expected.extend(receipts)
        assert sorted(expected) == signature(received, "asset_id")
        yield record("asset_id+receipts", current, stripped, len(received), "receipts")


def worker(stage):
    def deny(event, args):
        if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
            network.append(event)
            raise RuntimeError("Network access denied")

    network = []
    sys.addaudithook(deny)
    import dandi

    base = Path.cwd()
    assert Path(dandi.__file__).resolve().parent == base / stage / "dandi"
    repo = base / "registered"
    before = {p: sha(p) for p in repo.glob("sub-*/*.nwb")}
    actual, modeled, receipts = [], [], []
    for name in [*CASES, *SERIES]:
        saved, live = scenario(repo, name)
        current, bodies = command(repo, name, stage, live)
        actual.append(dict(current, repeat=1))
        if stage == "current":
            replay, _ = command(repo, name, "replay", saved)
            actual.append(dict(replay, repeat=1))
            modeled.extend(model(name, saved, live, current, bodies, replay, receipts))
            if name in upload.INDIVIDUAL:
                assert current["proceeds"] == 1
                (key,) = upload.CASES[name]
                path = upload.target(repo, key).relative_to(repo).as_posix()
                receipts.append((path, str(uuid5(NAMESPACE_URL, "asset/" + path))))
            if name in WARN:
                test, _ = command(repo, name, stage, live, WARN[name])
                actual.append(dict(test, repeat=1))
    for repeat in range(2, REPEATS + 1):
        for name in SERIES:
            _, live = scenario(repo, name)
            trial, _ = command(repo, name, stage, live)
            actual.append(dict(trial, repeat=repeat))
    assert before == {p: sha(p) for p in repo.glob("sub-*/*.nwb")}
    assert not network
    print(json.dumps([actual, modeled]))


def invoke(cli, base, stage):
    env = isolate(base / ("home-" + stage))
    for key in list(env):
        if key.startswith(("GIT_", "DANDI_")) or key.endswith("_API_KEY"):
            del env[key]
    env.update(
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
        GIT_ALLOW_PROTOCOL="",
        GIT_CEILING_DIRECTORIES=str(base),
        DANDI_CACHE="",
        DANDI_NO_ET="1",
        PYTHONPATH=os.pathsep.join((str(base / stage), str(Path.cwd()))),
        AUDIT_API_KEY="synthetic",
    )
    return json.loads(
        subprocess.check_output(
            [
                cli / ".venv/bin/python",
                "-B",
                "-m",
                "final_audit.manifest_upload.run",
                "--worker",
                stage,
            ],
            cwd=base,
            env=env,
            text=True,
        )
    )


def run(cli, out):
    with TemporaryDirectory(dir=HERE) as d:
        base = Path(d).resolve()
        refs = {
            "prior": export(cli, upload.BASE, base / "prior"),
            "current": export(cli, CURRENT, base / "current"),
        }
        tree = git(cli, "rev-parse", CURRENT + ":dandi")
        assert tree == git(cli, "rev-parse", RUNTIME + ":dandi")
        info = upload.invoke(cli, base, "current", "organize")
        prev, _ = invoke(cli, base, "prior")
        actual, modeled = invoke(cli, base, "current")
    out.mkdir(parents=True)
    tables = {"observations.csv": prev + actual, "models.csv": modeled}
    for name, rows in tables.items():
        with (out / name).open("w") as handle:
            writer = csv.DictWriter(
                handle, fieldnames=list(rows[0]), lineterminator="\n"
            )
            writer.writeheader()
            writer.writerows(rows)
    provenance = dict(
        commits=refs,
        cli_tree=tree,
        same_runtime=RUNTIME,
        setup=info,
        hashes={str(p): sha(p) for p in SOURCES},
        outputs={name: sha(out / name) for name in tables},
    )
    (out / "provenance.json").write_text(
        json.dumps(provenance, sort_keys=True, indent=2) + "\n"
    )


def verify(out):
    meta = json.loads((out / "provenance.json").read_text())
    assert meta["commits"] == {"prior": upload.BASE, "current": CURRENT}
    assert meta["same_runtime"] == RUNTIME
    assert meta["setup"]["requests"] == 0 and meta["setup"]["organized"] == 56
    assert {str(p): sha(p) for p in SOURCES} == meta["hashes"]
    for file, digest in meta["outputs"].items():
        assert sha(out / file) == digest
    with (out / "observations.csv").open() as f:
        actual = list(csv.DictReader(f))
    with (out / "models.csv").open() as f:
        models = list(csv.DictReader(f))
    n = len(CASES) + len(SERIES)
    assert len(actual) == 3 * n + len(WARN) + 2 * (REPEATS - 1) * len(SERIES)
    assert len(models) == 5 * n + len(SERIES)
    for r in actual + models:
        name = r["case"]
        assert r["truth"] == CASES.get(name, "match")
        assert int(r["selected"]) == (52 if name == "batch" else 1)
        assert int(r["proceeds"]) == (0 if r["stopped_by"] else int(r["selected"]))
    for r in actual:
        name, method = r["case"], r["method"]
        err = ""
        if method == "current":
            if name.startswith(("truncated-", "denied-")):
                err = "inventory"
            elif r["truth"] == "unknown":
                err = "unverified"
            elif r["truth"] == "conflict" and name != "pagination-race":
                err = "conflict"
        elif method == "replay" and name == "lag-correction":
            err = "conflict"
        if r["warned"]:
            assert r["warned"] == WARN[name] == err
            err = ""
        assert r["stopped_by"] == err, r
        assert int(r["elapsed_ns"]) > 0
        if method == "prior":
            assert r["gets"] == r["selected"] and int(r["rows"]) == 0
        if method == "current":
            assert int(r["gets"]) == 1 + (
                name in {"page-two", "pagination-race"} or r["warned"] == "inventory"
            )
    assert {r["case"] for r in actual if r["warned"]} == set(WARN)
    index = {
        (r["case"], r["method"]): r
        for r in actual
        if not r["warned"] and r["repeat"] == "1"
    }
    assert len(index) == n * 3
    for r in models:
        name, source = r["case"], r["source"]
        reference = "replay" if source in {"cache", "lagging-object"} else "current"
        assert r["stopped_by"] == index[name, reference]["stopped_by"]
        if r["method"] == "etag+fresh":
            assert int(r["gets"]) == 1 + int(index[name, "current"]["gets"])
    tests = [*index.values(), *models]
    expected = {
        "prior": (6, 0, 1),
        "current": (0, 0, 0),
        "etag": (5, 1, 1),
        "etag+fresh": (0, 0, 0),
        "count": (3, 1, 0),
        "blob": (1, 1, 0),
        "asset_id": (0, 0, 0),
    }
    for method, counts in expected.items():
        group = [
            r
            for r in tests
            if r["method"] == method
            and r["case"] in CASES
            and not r["case"].startswith(
                ("denied-", "truncated-", "in-place-", "pagination-")
            )
        ]
        assert len(group) == 11
        assert (
            tuple(
                sum(
                    r["truth"] == k and bool(r["stopped_by"]) == (k == "match")
                    for r in group
                )
                for k in ("conflict", "match", "unknown")
            )
            == counts
        )
        for batch, size in [(True, 1), (False, 52)]:
            seq = [
                r
                for r in tests
                if r["method"] == method
                and r["case"] in SERIES
                and (r["case"] == "batch") == batch
            ]
            assert len(seq) == size and sum(int(r["proceeds"]) for r in seq) == 52
    for method in ("prior", "current", "asset_id", "asset_id+receipts", "etag+fresh"):
        for batch in (False, True):
            group = [
                r
                for r in actual + models
                if r["method"] == method
                and r["case"] in SERIES
                and (r["case"] == "batch") == batch
            ]
            values = [
                sum(int(r[field]) for r in group if r.get("repeat", "1") == "1")
                for field in ("gets", "rows", "bytes", "gzip_bytes")
            ]
            if method in {"prior", "current"}:
                totals = [
                    sum(int(r["elapsed_ns"]) for r in group if int(r["repeat"]) == i)
                    / 1e9
                    for i in range(1, REPEATS + 1)
                ]
                values.extend([round(totals[0], 3), round(median(totals[1:]), 3)])
            print(method, "batch" if batch else "separate", *values)
    print(f"Verified {len(actual)} command trials and {len(models)} modeled checks.")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--cli", type=Path)
    parser.add_argument("--out", type=Path, default=HERE / "results")
    parser.add_argument("--worker", choices=["prior", "current"])
    args = parser.parse_args()
    if not __debug__:
        parser.error("Enable assertions")
    if args.worker:
        worker(args.worker)
    else:
        if args.cli:
            if args.out.exists():
                parser.error("Supply a fresh --out")
            run(args.cli.resolve(), args.out)
        verify(args.out)
