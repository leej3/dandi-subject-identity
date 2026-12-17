"""Check the CLI's manifest cache against independent extraction from 982 saved bodies."""

from argparse import ArgumentParser
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from unittest.mock import patch

from audit.common import record, sha
from experiments.support import isolate
from final_audit.annex.measure import export
from final_audit.manifest.census import INDEX

HERE = Path("final_audit/manifest_cli")
CENSUS = Path("final_audit/manifest/census/drafts.csv")


def signature(values):
    return sha256(
        json.dumps(sorted(values), separators=(",", ":")).encode()
    ).hexdigest()


def projected(directory, identifier, digest):
    import requests
    from dandi.support.inventory import archive_ids
    from dandi.support.manifest import load_manifest, cache_dir

    url = f"https://dandiarchive.s3.amazonaws.com/dandisets/{identifier}/draft/assets.jsonld"
    path = directory / (identifier + ".json")
    calls = []

    def serve(adapter, request, **kwargs):
        assert request.method == "GET" and request.url == url and not request.body
        assert (
            "Authorization" not in request.headers and "Cookie" not in request.headers
        )
        response = requests.Response()
        response.request = request
        response.url = request.url
        response.headers["ETag"] = '"synthetic"'
        if calls:
            assert request.headers["If-None-Match"] == '"synthetic"'
            response.status_code = 304
            response._content = b""
            response._content_consumed = True
        else:
            assert "If-None-Match" not in request.headers
            response.status_code = 200
            response.headers["Content-Length"] = str(path.stat().st_size)
            response.raw = body
        calls.append(response.status_code)
        return response

    assert cache_dir().is_relative_to(Path.home())
    with (
        path.open("rb") as body,
        patch.object(requests.adapters.HTTPAdapter, "send", serve),
    ):
        start = perf_counter_ns()
        fresh = load_manifest(identifier)
        cold = perf_counter_ns() - start
        assert fresh and fresh.revision == digest, identifier
        start = perf_counter_ns()
        warm = load_manifest(identifier)
        reuse = perf_counter_ns() - start
    assert calls == [200, 304] and warm == fresh, identifier
    (saved,) = cache_dir().glob("*" + identifier + ".json")
    items = []
    for p, md in warm.records.items():
        ids = archive_ids(md)
        items.append(
            [
                p,
                md["identifier"],
                md.get("digest", {}).get("dandi:sha2-256"),
                ids.get("subject_id"),
                ids.get("session_id"),
            ]
        )
    return dict(
        draft=identifier,
        direct=len(items),
        signature=signature(items),
        cache_bytes=saved.stat().st_size,
        cold_ns=cold,
        reuse_ns=reuse,
    )


def worker(directory):
    network = []

    def deny(event, args):
        if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
            network.append(event)
            raise RuntimeError("No network in this study")

    sys.addaudithook(deny)
    import dandi

    assert Path(dandi.__file__).parent.parent == Path.cwd()
    index = json.loads((Path(os.environ["AUDIT_ROOT"]) / INDEX).read_bytes())
    rows = [projected(directory, k, index[k][1]) for k in sorted(index)]
    assert not network
    print(json.dumps(rows))


def check_values(directory, rows):
    import ijson

    def value(row, field, kind):
        values = [
            entry.get("identifier")
            for entry in row.get(field) or []
            if entry["schemaKey"] == kind
        ]
        if len(values) == 1 and isinstance(values[0], str) and values[0].strip():
            return values[0]

    for row in rows:
        items = []
        with (directory / (row["draft"] + ".json")).open("rb") as f:
            for md in ijson.items(f, "item"):
                p = md["path"]
                if p.startswith("sub-") and p.count("/") == 1 and p.endswith(".nwb"):
                    items.append(
                        [
                            p,
                            md["identifier"],
                            (md.get("digest") or {}).get("dandi:sha2-256"),
                            value(md, "wasAttributedTo", "Participant"),
                            value(md, "wasGeneratedBy", "Session"),
                        ]
                    )
        assert signature(items) == row["signature"], row["draft"]


def run(cli, revision, directory, out):
    with TemporaryDirectory(dir=HERE) as tmp:
        base = Path(tmp).resolve()
        pin = export(cli, revision, base)
        env = dict(
            isolate(base / "home"),
            PYTHONPATH=str(Path.cwd()),
            DANDI_NO_ET="1",
            AUDIT_ROOT=str(Path.cwd()),
        )
        rows = json.loads(
            subprocess.check_output(
                [
                    cli / ".venv/bin/python",
                    "-B",
                    "-m",
                    "final_audit.manifest_cli.cache",
                    "--worker",
                    directory,
                ],
                cwd=base,
                env=env,
                text=True,
            )
        )
    check_values(directory, rows)
    out.mkdir(parents=True)
    file = out / "inventory.csv"
    with file.open("w") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    record(
        out,
        "python -m final_audit.manifest_cli.cache --cli CLI --revision "
        + pin
        + " --manifests DIR --out OUT",
        [INDEX, CENSUS],
        [file],
        [
            HERE / "cache.py",
            "final_audit/manifest/census.py",
            "experiments/support.py",
            "final_audit/annex/measure.py",
        ],
        cli=pin,
    )


def verify(out):
    saved = json.loads((out / "provenance.json").read_bytes())
    for group in ("inputs", "outputs", "implementation"):
        for path, hash_value in saved[group].items():
            assert sha(out / path if group == "outputs" else path) == hash_value
    with (out / "inventory.csv").open() as f, CENSUS.open() as original:
        rows = list(csv.DictReader(f))
        assert len(rows) == 982
        for r, c in zip(rows, csv.DictReader(original), strict=True):
            assert r["draft"] == c["draft"] and r["direct"] == c["direct"]
            assert all(int(r[k]) > 0 for k in ("cache_bytes", "cold_ns", "reuse_ns"))
    print(
        "CLI",
        saved["parameters"]["cli"],
        len(rows),
        "manifests",
        sum(int(r["direct"]) for r in rows),
        "NWBs",
    )
    print("Total cache bytes", sum(int(r["cache_bytes"]) for r in rows))
    for k in ("cold_ns", "reuse_ns"):
        print(k, "median ms", round(median(int(r[k]) for r in rows) / 1e6, 3))


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    for key in ("cli", "manifests", "worker"):
        p.add_argument("--" + key, type=Path)
    p.add_argument("--revision")
    p.add_argument("--out", type=Path, default=HERE / "cache")
    a = p.parse_args()
    if not __debug__:
        p.error("Enable assertions")
    if a.worker:
        worker(a.worker)
    else:
        if a.cli or a.manifests or a.revision:
            if not (a.cli and a.revision and a.manifests) or a.out.exists():
                p.error("Supply --cli, --revision, --manifests and a fresh --out")
            run(a.cli.resolve(), a.revision, a.manifests.resolve(), a.out)
        verify(a.out)
