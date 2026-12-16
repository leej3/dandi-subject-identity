"""Bounded public HTTP measurements for the 001203 draft."""

from collections import Counter
from datetime import datetime, timezone
import gzip
from hashlib import sha256
from http.client import HTTPSConnection
import json
import re
import ssl
from time import perf_counter_ns
from urllib.parse import urlencode, urlsplit

S3 = "https://dandiarchive.s3.amazonaws.com/dandisets/001203/draft/assets.jsonld"
API = "https://api.dandiarchive.org/api/dandisets/001203/versions/draft/"
HEADERS = (
    "date",
    "content-type",
    "content-encoding",
    "content-length",
    "etag",
    "last-modified",
    "cache-control",
    "vary",
    "x-amz-version-id",
    "age",
)
LIMIT = 16 * 1024 * 1024


def stamp():
    return datetime.now(timezone.utc).isoformat()


def request(directory, name, url, *, etag=None):
    """Make exactly one HTTPS request without credentials, retries or redirects."""
    if not (url == S3 or url.startswith(API)):
        raise ValueError("Only Dandiset 001203 draft endpoints are allowed")
    parsed = urlsplit(url)
    headers = {
        "Accept-Encoding": "gzip",
        "User-Agent": "DANDI-subject-identity-audit/1",
    }
    if etag:
        headers["If-None-Match"] = etag
    client = HTTPSConnection(
        parsed.hostname, timeout=30, context=ssl.create_default_context()
    )
    started = stamp()
    before = perf_counter_ns()
    try:
        client.request(
            "GET", url.removeprefix(f"https://{parsed.hostname}"), headers=headers
        )
        response = client.getresponse()
        first = perf_counter_ns()
        body = response.read(LIMIT + 1)
        end = perf_counter_ns()
        if len(body) > LIMIT:
            raise ValueError("Large response, stopping")
        if response.status != 200 and not (etag and response.status == 304):
            raise ValueError(f"HTTP {response.status} for {name}")
        h = {
            key: response.getheader(key)
            for key in HEADERS
            if response.getheader(key) is not None
        }
    finally:
        client.close()
    encoding = h.get("content-encoding", "identity")
    if encoding not in ("gzip", "identity"):
        raise ValueError(f"Unexpected encoding: {encoding}")
    if response.status == 200 and "content-length" in h:
        if int(h["content-length"]) != len(body):
            raise ValueError("Unexpected body size")
    decoded = gzip.decompress(body) if encoding == "gzip" else body
    data = json.loads(decoded) if decoded else None
    stats = dict(
        url=url,
        started=started,
        status=response.status,
        time_to_headers_ns=first - before,
        elapsed_ns=end - before,
        sent_if_none_match=etag,
        headers=h,
        bytes_received=len(body),
        decoded_bytes=len(decoded),
        gzip_local_bytes=len(gzip.compress(decoded, compresslevel=9, mtime=0))
        if decoded
        else 0,
        body_sha256=sha256(body).hexdigest(),
        decoded_sha256=sha256(decoded).hexdigest(),
    )
    (directory / f"{name}.headers.json").write_text(
        json.dumps(stats, sort_keys=True, indent=2) + "\n"
    )
    if decoded:
        (directory / f"{name}.json").write_bytes(decoded)
    if body and body != decoded:
        (directory / f"{name}.json.gz").write_bytes(body)
    print(
        name,
        response.status,
        len(body),
        len(decoded),
        round((end - before) / 1e6, 2),
        flush=True,
    )
    return data, stats


def listing(metadata=True, **params):
    if metadata:
        params["metadata"] = "true"
    return API + "assets/?" + urlencode(dict(params, order="path", page_size="1000"))


def acquire(directory):
    directory.mkdir(parents=True)
    _, stats = request(directory, "manifest", S3)
    data, _ = request(directory, "complete", listing())
    if data["next"] is not None:
        raise ValueError("The draft no longer fits in a single page")
    etag = stats["headers"].get("etag")
    if not etag:
        raise ValueError("Missing manifest ETag")
    request(directory, "conditional", S3, etag=etag)
    pattern = subject_glob(data["results"])
    request(directory, "subject", listing(glob=pattern))
    request(directory, "subject_minimal", listing(False, glob=pattern))
    request(directory, "minimal", listing(False))
    request(directory, "info", API + "info/")


def subject_glob(rows):
    candidates = Counter(
        r["path"].split("/")[0][4:]
        for r in rows
        if re.fullmatch(r"sub-[^/]+/[^/]+[.]nwb", r["path"])
    )
    subject = min(candidates, key=lambda s: (-candidates[s], s))
    # Use the spelling pattern sent by CLI 7f05857b.
    return "sub-" + re.sub("[^a-z0-9]+", "*", subject.lower()) + "/*.nwb"
