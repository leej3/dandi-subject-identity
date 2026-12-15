"""Replay sanitized response bodies without network access."""

import hashlib
import json

from . import Asset, CONFLICT, archive_id, resolve


def check(asset, query):
    if not query:
        return None
    pages = query["pages"]
    rows = [row for page in pages for row in page["results"]]
    if (
        not pages
        or pages[-1]["more"]
        or any(not p["more"] for p in pages[:-1])
        or len(rows) != pages[0]["count"]
    ):
        return None
    return archive_id(asset, tuple(query["scope"]), rows)


def replay(path):
    payload = json.loads(path.read_bytes())
    cases = payload["cases"]
    digest = hashlib.sha256(
        json.dumps(cases, sort_keys=True, separators=(",", ":")).encode()
    )
    if payload["provenance"]["output_sha256"]["cases"] != digest.hexdigest():
        raise ValueError("Recorded API sample changed")
    for i, case in enumerate(cases, 1):
        assets = [
            Asset(
                case["dandiset"],
                case["version"],
                target["path"],
                target["metadata"]["digest"]["dandi:sha2-256"],
            )
            for target in case["expected"]
        ]
        truth = [
            target["metadata"]["wasAttributedTo"][0]["identifier"]
            for target in case["expected"]
        ]
        for request, queries in (
            ("single", case["single"]),
            ("batch", [case["batch"]]),
        ):
            pages = [p for q in queries for p in q["pages"]]
            ids = [
                check(a, queries[k] if request == "single" else queries[0])
                for k, a in enumerate(assets)
            ]
            decision = resolve(
                truth[0],
                range(len(assets)),
                "archive",
                lambda source, k: ids[k] if source == "archive" else None,
            )
            yield dict(
                case=i,
                dandiset=case["dandiset"],
                mixed=int(case["mixed"]),
                request=request,
                targets=len(assets),
                matching_targets=sum(a == b for a, b in zip(ids, truth, strict=True)),
                expected="conflict" if case["mixed"] else "match",
                observed=decision,
                calls=len(pages),
                pages=len(pages),
                retries=payload["provenance"]["parameters"]["retries"],
                assets_returned=sum(len(p["results"]) for p in pages),
                body_bytes=sum(p["bytes"] for p in pages),
                live_ms=round(sum(p["ms"] for p in pages), 3),
                fastest_page_ms=min(p["ms"] for p in pages),
                slowest_page_ms=max(p["ms"] for p in pages),
            )


def session_id(asset, scope, rows, subject):
    """A matching Participant alone cannot establish the session ID."""
    current = archive_id(asset, scope, rows)
    if current is None or not subject:
        return None
    if current != subject:
        return CONFLICT
    md = next(row["metadata"] for row in rows if row["path"] == asset.path)
    ids = [
        entry.get("identifier")
        for entry in md.get("wasGeneratedBy") or ()
        if entry.get("schemaKey") == "Session"
    ]
    if len(ids) > 1:
        return CONFLICT
    if ids and isinstance(ids[0], str) and ids[0].strip():
        return ids[0]
    return None
