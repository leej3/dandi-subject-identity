"""Record only equality outcomes, timings, status and sizes for the CLI's GETs."""

from contextlib import contextmanager
from copy import deepcopy
import hashlib
import json
from time import monotonic
from urllib.parse import urlsplit

import requests

from .fixtures import SHA, identifier, session


def subject(md):
    return identifier(md, "wasAttributedTo", "Participant")


def mock(case, prior):
    """Vary only transport or recorded metadata. Use the CLI's real resolver."""
    if case == "offline":
        raise requests.Timeout()
    md = deepcopy(prior)
    md.pop("local", None)
    if case == "digest":
        md["digest"][SHA] = "0" * 64
    if case == "ambiguous":
        md["wasAttributedTo"] *= 2
    if case == "conflict":
        md["wasAttributedTo"][0]["identifier"] = "A-B"
    if case == "unknown":
        md.pop("wasAttributedTo")
    if case == "wrong-metadata-path":
        md["path"] += ".tmp"
    row = dict(path=prior["path"], metadata=md)
    if case == "prefix":
        row["path"] += ".tmp"
    results = [] if case == "unuploaded" else [row]
    if case == "duplicate":
        results *= 2
    response = requests.Response()
    response.status_code = {"unpublished": 404, "redirect": 302, "forbidden": 403}.get(
        case, 200
    )
    response._content = json.dumps(
        dict(next="next" if case == "paged" else None, results=results)
    ).encode()
    return response


class Monitor:
    def __init__(self):
        self.live = 0
        self.last = 0
        self.allowed = False
        self.calls = []
        self.denied = 0
        self.connections = 0

    def hook(self, event, args):
        if event in ("socket.connect", "socket.getaddrinfo"):
            if not self.allowed:
                self.denied += 1
                raise RuntimeError("No network in this trial")
            if event == "socket.connect":
                self.connections += 1

    @contextmanager
    def observe(self, case, arm, flag, rows):
        original = requests.get
        approved = {a["path"]: a for a in case.assets}
        expected_url = f"https://api.dandiarchive.org/api/dandisets/{case.draft}/versions/draft/assets/"

        def get(url, **kwargs):
            i = len(rows)
            path = kwargs["params"]["path"]
            if not (
                flag
                and path in approved
                and url == expected_url
                and kwargs
                == dict(
                    params={"path": path, "metadata": "true"},
                    allow_redirects=False,
                    timeout=10,
                )
            ):
                self.denied += 1
                raise ValueError("Unexpected request")
            prior = approved[path]
            real = arm == "live"
            pause = 0
            if real:
                if self.live >= 13 or case.name == "synthetic":
                    self.denied += 1
                    raise ValueError("Request outside the sample")
                self.live += 1
                from time import sleep

                before = monotonic()
                sleep(max(0, 1.01 - (before - self.last)))
                pause = monotonic() - before
                self.last = monotonic()
            stats = dict(
                case=case.name,
                arm=arm,
                sequence=i + 1,
                live=int(real),
                status=0,
                retries=0,
                page=0,
                more=0,
                response_sha256="",
                digest_match=0,
                path_match=0,
                participant_match=0,
                session_match="",
                incoming_match=0,
                body_bytes=0,
                wire_body_bytes=0,
                throttle_ms=round(pause * 1000, 3),
            )
            rows.append(stats)
            start = monotonic()
            self.allowed = real
            try:
                res = original(url, **kwargs) if real else mock(arm, prior)
            finally:
                self.allowed = False
                stats["elapsed_ms"] = round((monotonic() - start) * 1000, 3)
            stats.update(
                status=res.status_code,
                body_bytes=len(res.content),
                response_sha256=hashlib.sha256(res.content).hexdigest(),
            )
            if real:
                stats["wire_body_bytes"] = res.raw.tell()
                stats["retries"] = len(getattr(res.raw.retries, "history", ()))
                assert (
                    urlsplit(res.url).path == urlsplit(expected_url).path
                    and not res.history
                )
            if res.status_code == 200:
                page = res.json()
                stats["page"] = 1
                stats["more"] = int(page["next"] is not None)
                exact = [r for r in page["results"] if r["path"] == path]
                if len(exact) == 1:
                    md = exact[0]["metadata"]
                    stats.update(
                        path_match=int(md.get("path") == path),
                        digest_match=int(
                            md.get("digest", {}).get(SHA) == prior["digest"][SHA]
                        ),
                        participant_match=int(subject(md) == subject(prior)),
                        session_match=(
                            int(session(md) == session(prior)) if session(prior) else ""
                        ),
                        incoming_match=int(
                            (session(md) == case.session)
                            if case.field == "session_id"
                            else subject(md) == case.subject
                        ),
                    )
            return res

        requests.get = get
        try:
            yield
        finally:
            requests.get = original
            self.calls.extend(rows)
            assert not self.denied
