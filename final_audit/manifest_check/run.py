"""Verify the saved public dry runs, or explicitly repeat them against DANDI."""

from argparse import ArgumentParser
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns as clock
from unittest.mock import patch
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PIN = "3bd4356e5cd9a9b3794925e34e74e9a00bb7ffd5"
S3 = "https://dandiarchive.s3.amazonaws.com/dandisets/001203/draft/assets.jsonld"
API = (
    "https://api.dandiarchive.org/api/dandisets/001203/versions/draft/assets/"
    "?glob=sub-6197%2A20190718%2Adaijobudiscd4%2F%2A.nwb&metadata=true&order=path&page_size=1000"
)
# Public participant and session IDs from the saved 001203 manifest.
INCOMING = ("6197_20190718_daijobuDiscD4", "6197-2019-07-18-16-31-26-daijobuDiscD4")
OTHER = ("Ast_NPX_06", "Disc4-NPX6-NPX7-g0-imec0")
SUB = "sub-6197-20190718-daijobuDiscD4"
EXPECTED = f"{SUB}/{SUB}_ses-{INCOMING[1]}.nwb"
CASES = [
    ("default", [], S3),
    ("permission", ["--allow-archive-lookup"], S3),
    ("current", ["--force-latest"], API),
    ("local_conflict", ["--force-latest"], API),
]


HOST = None


def restrict(event, args):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
        if HOST is None or event == "socket.sendto":
            raise RuntimeError("Blocked unexpected network access")
        if event == "socket.getaddrinfo" and args[0] != HOST:
            raise RuntimeError("Blocked unexpected host")


def observe(root, path, args, url, tag):
    """Allow one exact anonymous GET and measure the real adapter and body reads."""
    from requests.adapters import HTTPAdapter

    from experiments.support import organize

    original = HTTPAdapter.send
    calls = []
    payload = bytearray()

    def send(adapter, request, **kwargs):
        global HOST
        if (
            calls
            or request.method != "GET"
            or request.url != url
            or request.body is not None
            or kwargs.get("proxies")
            or kwargs.get("cert")
            or adapter.max_retries.total != 0
            or request.headers.get("If-None-Match") != tag
            or set(k.lower() for k in request.headers)
            - {"user-agent", "accept-encoding", "accept", "connection", "if-none-match"}
        ):
            raise RuntimeError("Blocked unexpected HTTP request")
        calls.append(request.url)
        HOST = urlsplit(url).hostname
        try:
            start = clock()
            response = original(adapter, request, **kwargs)
            headers = clock() - start
        finally:
            HOST = None
        if response.status_code != (304 if tag else 200):
            raise RuntimeError(f"Unexpected status {response.status_code}")
        http.update(
            status=response.status_code,
            if_none_match=tag,
            etag=response.headers.get("ETag"),
            encoding=response.headers.get("Content-Encoding", "identity"),
            headers_ns=headers,
            request_ns=headers,
            body_bytes=0,
        )
        stream = response.raw.stream

        def measure(*a, **kw):
            chunks = stream(*a, **kw)
            while True:
                t = clock()
                chunk = next(chunks, None)
                http["request_ns"] += clock() - t
                http["body_bytes"] = response.raw.tell()
                if chunk is None:
                    break
                payload.extend(chunk)
                yield chunk

        response.raw.stream = measure
        return response

    http = {}
    with patch.object(HTTPAdapter, "send", send):
        t = clock()
        result = organize(root, [path], mode="dry", extra=args)
        elapsed = clock() - t
    if calls != [url] or not http:
        raise RuntimeError(result.output) from result.exception
    http.update(
        url=calls[0],
        decoded_bytes=len(payload),
        decoded_sha256=sha256(payload).hexdigest(),
    )
    if payload:
        body = json.loads(payload)
        rows = body if url == S3 else [row["metadata"] for row in body["results"]]
        http["rows"] = len(rows)
        pairs = []
        for row in rows:
            if row.get("path", "").endswith(".nwb"):
                pair = [
                    entry.get("identifier")
                    for field, kind in [
                        ("wasAttributedTo", "Participant"),
                        ("wasGeneratedBy", "Session"),
                    ]
                    for entry in row.get(field, [])
                    if entry["schemaKey"] == kind
                ]
                pairs.append(pair)
        http["incoming_matches"] = pairs.count(list(INCOMING))
        http["control_matches"] = pairs.count(list(OTHER))
    lines = [
        line.replace(str(Path.cwd()) + os.sep, "")
        for line in result.output.splitlines()
        if line.startswith(("DRY:", "Error:"))
    ]
    if not lines:
        raise RuntimeError(result.output) from result.exception
    return dict(
        exit_code=result.exit_code,
        cli=lines,
        command_ns=elapsed,
        remaining_ns=elapsed - http["request_ns"],
        requests=[http],
    )


def worker():
    sys.addaudithook(restrict)
    sys.path.insert(0, str(ROOT))
    import dandi
    from dandi.cli.cmd_organize import organize  # noqa: F401
    from dandi.support.manifest import cache_dir
    from experiments.support import make

    assert Path(dandi.__file__).resolve().is_relative_to(Path.cwd() / "source")
    assert cache_dir().is_relative_to(Path.home())
    root = Path("dandiset")
    root.mkdir()
    (root / "dandiset.yaml").write_text("identifier: DANDI:001203\n")
    path = Path("incoming.nwb")
    make(path, *INCOMING)
    results = {}
    for name, args, url in CASES:
        if name == "local_conflict":
            make(root / SUB / "misplaced.nwb", *OTHER)
        before = sorted(root.rglob("*"))
        tag = (
            results["default"]["requests"][0]["etag"] if name == "permission" else None
        )
        results[name] = observe(root, path, args, url, tag)
        assert sorted(root.rglob("*")) == before and path.exists()
    print(json.dumps(results))


def check(data):
    prior = json.loads((HERE.parent / "manifest_live/results.json").read_text())[
        "requests"
    ]
    assert data["revision"] == PIN
    assert data["script_sha256"] == sha256(Path(__file__).read_bytes()).hexdigest()
    cases = data["cases"]
    assert set(cases) == {case[0] for case in CASES}
    for name, _, url in CASES:
        row = cases[name]
        (http,) = row["requests"]
        previous = {"default": "manifest", "permission": "conditional"}.get(
            name, "subject"
        )
        assert http["url"] == url
        assert http["status"] == (304 if name == "permission" else 200)
        assert http["decoded_sha256"] == prior[previous]["decoded_sha256"]
        assert http["decoded_bytes"] == prior[previous]["decoded_bytes"]
        assert http["body_bytes"] >= 0 and bool(http["body_bytes"]) == bool(
            http["decoded_bytes"]
        )
        if name == "permission":
            assert http["if_none_match"] is not None
            assert http["if_none_match"] == cases["default"]["requests"][0]["etag"]
        else:
            assert http["if_none_match"] is None and http["incoming_matches"] == 2
            assert http["rows"] == (706 if name == "default" else 2)
            assert http["control_matches"] == (1 if name == "default" else 0)
        assert 0 < http["headers_ns"] <= http["request_ns"] < row["command_ns"]
        assert http["request_ns"] + row["remaining_ns"] == row["command_ns"]
        (line,) = row["cli"]
        if name == "local_conflict":
            assert row["exit_code"] == 1
            for value in (
                "Conflicting subject_id",
                INCOMING[0],
                OTHER[0],
                "misplaced.nwb",
            ):
                assert value in line
        else:
            assert row["exit_code"] == 0 and line.endswith(" -> " + EXPECTED)


def run(cli):
    sys.path.insert(0, str(ROOT))
    from final_audit.annex.measure import export

    with TemporaryDirectory(dir=HERE) as temp:
        base = Path(temp)
        home = base / "home"
        home.mkdir()
        revision = export(cli, PIN, base / "source")
        env = dict(
            HOME=str(home),
            TMPDIR=str(home),
            XDG_CACHE_HOME=str(home),
            PYTHONPATH=str(base / "source"),
            PYTHONNOUSERSITE="1",
            DANDI_NO_ET="1",
            GIT_CEILING_DIRECTORIES=temp,
            GIT_CONFIG_NOSYSTEM="1",
            GIT_ALLOW_PROTOCOL="",
            PATH=os.environ["PATH"],
        )
        start = datetime.now(timezone.utc).isoformat()
        out = subprocess.check_output(
            [cli / ".venv/bin/python", "-B", __file__, "--worker"], cwd=temp, env=env
        )
    return dict(
        revision=revision,
        started=start,
        script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        cases=json.loads(out),
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Use Python without -O")
    if sys.argv[1:] == ["--worker"]:
        worker()
    else:
        parser = ArgumentParser(description=__doc__)
        parser.add_argument("--live", type=Path, metavar="CLI_CHECKOUT")
        parser.add_argument("--result", type=Path, default=HERE / "results.json")
        args = parser.parse_args()
        if args.live:
            with args.result.open("x") as file:
                json.dump(run(args.live.resolve()), file, indent=2)
                file.write("\n")
        check(json.loads(args.result.read_bytes()))
        print("Verified four commands, four GETs and the saved public response hashes.")
