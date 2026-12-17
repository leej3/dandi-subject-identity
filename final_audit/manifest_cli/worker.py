"""Run the real CLI in a private workspace. Only the HTTP transport is simulated."""

from collections import Counter
from io import BytesIO
import json
from pathlib import Path
import re
import shutil
import sys
from time import perf_counter_ns
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from experiments.support import organize  # noqa: E402
from final_audit.annex.measure import AMBIGUOUS, PLAIN, path_for, sha  # noqa: E402
from final_audit.manifest.run import PUBLIC  # noqa: E402
from followup.timing import worker  # noqa: E402

FOLDER = "sub-6197-20190718-daijobuDiscD4"
ALLOW = "--allow-archive-lookup"
FORCE = "--force-latest"
SERIES = {
    "prior-copy": [],
    "prior-lookup": ["--archive-lookup"],
    "prior-git": [],
    "default": [],
    "permission": [ALLOW],
    "refresh": [FORCE],
    "saved": [],
    "fallback": [ALLOW],
    "offline-git": [],
    "failure-git": [ALLOW],
}
WEEKS = 52


def public_metadata(capture, identifier="001203"):
    md = json.loads((capture / "info.json").read_bytes())["metadata"]
    keys = ["identifier", "id", "version", "access", "url", "manifestLocation"]
    return json.dumps({k: md[k] for k in keys}).replace("001203", identifier)


class Service:
    """Replay the public 001203 bodies. Controls explicitly modify the replies."""

    def __init__(self, capture, git=False):
        def header(name):
            return json.loads((capture / f"{name}.headers.json").read_bytes())

        self.headers = {
            name: header(name) for name in ("manifest", "conditional", "subject")
        }
        self.s3 = self.headers["manifest"]["url"]
        self.api = self.headers["subject"]["url"]
        if git:
            self.s3 = self.s3.replace("001203", "000001")
        self.etag = self.headers["manifest"]["headers"]["etag"]
        self.manifest = (capture / "manifest.json").read_bytes()
        self.subject = (capture / "subject.json.gz").read_bytes()
        self.down = git
        self.api_down = False
        self.next_body = None
        self.calls = Counter()
        self.unexpected = []
        self.attempts = Counter()

    def send(self, request, **kwargs):
        import requests
        from urllib3.response import HTTPResponse

        if (
            self.down
            and request.url == self.s3
            and request.method == "GET"
            and request.body is None
            and not {"authorization", "cookie"}.intersection(
                k.lower() for k in request.headers
            )
        ):
            self.calls["failure"] += 1
            self.attempts["failure"] += 1
            raise requests.ConnectionError("Unavailable in this test")
        try:
            assert request.method == "GET" and request.body is None
            assert not {"authorization", "cookie"}.intersection(
                k.lower() for k in request.headers
            )
            if request.url == self.s3:
                tag = request.headers.get("If-None-Match")
                if tag == self.etag:
                    name, status, body = "conditional", 304, b""
                    headers = {"ETag": self.etag}
                else:
                    name, status, body = "manifest", 200, self.manifest
                    headers = {"ETag": self.etag, "Content-Type": "application/ld+json"}
            elif request.url in (self.api, self.api + "&page=2"):
                body = self.subject if request.url == self.api else self.next_body
                assert body
                name, status = "subject", 200
                headers = {
                    "Content-Type": "application/json",
                    "Content-Encoding": "gzip",
                }
                if self.api_down:
                    status, body, headers = 403, b"", {}
            else:
                raise AssertionError(request.url)
            self.calls[name] += 1
            self.attempts[name] += 1
            self.calls["bytes"] += len(body)
            headers["Content-Length"] = str(len(body))
            response = requests.Response()
            response.request = request
            response.url = request.url
            response.headers.update(headers)
            response.status_code = status
            response.raw = HTTPResponse(
                body=BytesIO(body),
                headers=headers,
                status=status,
                preload_content=False,
            )
            return response
        except Exception as exc:
            self.unexpected.append(str(exc))
            raise


def target(root, file, git):
    if git:
        return path_for(root, AMBIGUOUS, file.stem)
    return root / FOLDER / f"{FOLDER}_ses-{file.stem}.nwb"


def snapshot(root):
    return {
        p: str(p.readlink()) if p.is_symlink() else sha(p)
        for p in root.rglob("*")
        if (p.is_file() or p.is_symlink()) and ".git" not in p.relative_to(root).parts
    }


def command(server, root, file, flags):
    from requests.adapters import HTTPAdapter

    worker.old.clear()
    worker.old.update(str(p) for p in root.glob("sub-*/*.nwb") if p.is_file())
    worker.metrics.clear()
    server.calls.clear()
    with patch.object(HTTPAdapter, "send", server.send):
        start = perf_counter_ns()
        result = organize(root, [file], extra=flags)
        elapsed = perf_counter_ns() - start
    worker.old.clear()
    assert not server.unexpected, server.unexpected
    msg = result.output + str(result.exception)
    tags = re.findall(
        r"\[(?:ambiguous|plain|archive) (conflict|unverified|inventory)\]", msg
    )
    if result.exit_code:
        assert result.exit_code == 1 and tags, (file, flags, msg[-1200:])
    return dict(
        outcome="+".join(sorted(set(tags))) if result.exit_code else "copied",
        **{
            k: server.calls[k]
            for k in ("manifest", "conditional", "failure", "subject", "bytes")
        },
        git=worker.metrics["git"],
        earlier_ids=worker.metrics["calls"],
        opens=worker.metrics["opens"] + worker.metrics["hdf5"],
        elapsed_ns=elapsed,
    )


def series(case, capture, base):
    from dandi.metadata.nwb import get_metadata

    git = case.endswith("-git")
    server = Service(capture, git)
    if case in ("fallback", "saved"):
        server.down = True
    root = Path.cwd() / "dataset"
    if git:
        shutil.copytree(base / "fixture", root)
        assert (
            get_metadata(path_for(root, AMBIGUOUS, "w000"))["subject_id"] == AMBIGUOUS
        )
    elif not root.exists():
        root.mkdir()
        (root / "dandiset.yaml").write_text(public_metadata(capture))
    folder = base / "inputs" / (AMBIGUOUS if git else PUBLIC)
    before = snapshot(root)
    rows = []
    for n in range(1, WEEKS + 1):
        incoming = folder / f"w{n:03}.nwb"
        observation = command(server, root, incoming, SERIES[case])
        if observation["outcome"] == "copied":
            path = target(root, incoming, git)
            assert path not in before and path.is_file(), (
                case,
                path,
                list(root.glob("sub-*/*.nwb")),
            )
            before[path] = sha(incoming)
        rows.append(dict(case=case, step=n, **observation))
    assert snapshot(root) == before
    return rows


def seed(capture, base):
    # A separate process establishes the cached manifest before the offline run.
    root = Path.cwd() / "seed"
    root.mkdir()
    (root / "dandiset.yaml").write_text(public_metadata(capture))
    file = base / "inputs" / PUBLIC / "w000.nwb"
    result = command(Service(capture), root, file, [])
    assert sha(target(root, file, False)) == sha(file)
    return [dict(case="seed", step=0, **result)]


def main(case, capture, base):
    network = []

    def audit(event, args):
        if event == "subprocess.Popen" and Path(args[0]).name == "git":
            worker.metrics["git"] += 1
        if event in {"socket.getaddrinfo", "socket.connect", "socket.sendto"}:
            network.append(event)
            raise RuntimeError("No network in audit")
        worker.audit(event, args)

    sys.addaudithook(audit)
    worker.observe()
    # Load Click, HDF5 and the CLI before measuring command time.
    preload = base / "inputs" / PLAIN / "w000.nwb"
    assert organize(Path.cwd() / ("preload-" + case), [preload]).exit_code == 0
    if case == "upload-setup":
        from requests.adapters import HTTPAdapter
        from final_audit.upload import run as upload

        service = Service(capture, True)
        with patch.object(HTTPAdapter, "send", service.send):
            upload.setup(base)
        assert not service.unexpected
        results = dict(organized=len(upload.INCOMING), requests=service.attempts)
    elif case == "seed":
        results = seed(capture, base)
    elif case in SERIES:
        results = series(case, capture, base)
    else:
        from final_audit.manifest_cli.controls import trial

        results = trial(case, capture, base)
    assert not network
    print(json.dumps(results))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main(sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]))
