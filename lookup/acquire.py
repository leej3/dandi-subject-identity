"""Bounded read-only public API sample. No unredacted responses are written."""

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import http.client
import json
from pathlib import Path
import platform
import ssl
import time
from urllib.parse import urlencode

from .provenance import record, sha

HOST = "api.dandiarchive.org"
# Two recordings in each test. The mixed case deliberately includes two IDs.
PLAN = (
    ("001460", False, 20),
    ("001706", False, 1),
    ("001250", False, 20),
    ("001250", True, 20),
)


def participant(md):
    ids = [
        p["identifier"]
        for p in md["wasAttributedTo"]
        if p["schemaKey"] == "Participant"
    ]
    if len(ids) != 1:
        raise ValueError("Unexpected number of participants in selected manifest")
    return ids[0]


def select(directory, index, dandiset, mixed):
    filename = directory / f"{dandiset}.json"
    count, digest = index[dandiset]
    if sha(filename) != digest:
        raise ValueError(f"{dandiset} differs from the recorded input")
    objects = json.loads(filename.read_bytes())
    if len(objects) != count:
        raise ValueError("Inventory count changed")
    groups = defaultdict(list)
    for a in objects:
        groups[a["path"].split("/")[0]].append(a)
    for group in groups.values():
        if not all(a["path"].endswith(".nwb") for a in group):
            continue
        if (
            not mixed
            and len(group) == 2
            and participant(group[0]) == participant(group[1])
        ):
            return group
        if mixed:
            for other in group[1:]:
                if participant(group[0]) != participant(other):
                    return [group[0], other]
    raise ValueError("No matching sample")


class Tokens:
    """Preserve equality within a case, including disagreement after upload."""

    def __init__(self):
        self.tokens = defaultdict(dict)

    def token(self, category, value):
        if not isinstance(value, str) or not value.strip():
            return None
        values = self.tokens[category]
        number = values.setdefault(value, len(values) + 1)
        return f"{number:064x}" if category == "sha" else f"{category}{number}"

    def row(self, r):
        md = r.get("metadata") or {}
        return dict(
            path=self.token("file", r.get("path")),
            metadata=dict(
                path=self.token("file", md.get("path")),
                digest={
                    "dandi:sha2-256": self.token(
                        "sha", (md.get("digest") or {}).get("dandi:sha2-256")
                    )
                },
                wasAttributedTo=[
                    dict(
                        schemaKey="Participant",
                        identifier=self.token("p", p.get("identifier")),
                    )
                    for p in md.get("wasAttributedTo") or []
                    if p.get("schemaKey") == "Participant"
                ],
            ),
        )


def query(dandiset, prefix, size, tokens):
    pages = []
    for page in (1, 2):
        time.sleep(1)
        endpoint = f"/api/dandisets/{dandiset}/versions/draft/assets/"
        params = urlencode(
            dict(path=prefix, metadata="true", page_size=size, page=page, order="path")
        )
        client = http.client.HTTPSConnection(HOST, timeout=12)
        start = time.perf_counter()
        try:
            client.request(
                "GET",
                endpoint + "?" + params,
                headers={
                    "User-Agent": "subject-identity-audit/2.0",
                    "Accept": "application/json",
                },
            )
            response = client.getresponse()
            body = response.read(1_048_577)
            elapsed = time.perf_counter() - start
        finally:
            client.close()
        if response.status != 200 or len(body) > 1_048_576:
            raise ValueError(f"Stopped at HTTP {response.status}, {len(body)} B")
        data = json.loads(body)
        pages.append(
            dict(
                response_sha256=hashlib.sha256(body).hexdigest(),
                bytes=len(body),
                ms=round(elapsed * 1000, 3),
                count=data["count"],
                more=bool(data["next"]),
                results=[tokens.row(r) for r in data["results"]],
            )
        )
        if not data["next"]:
            return dict(scope=[dandiset, "draft"], pages=pages, page_size=size)
    raise ValueError("More than two pages required")


def sample(directory, index, dandiset, mixed, size):
    assets = select(directory, index, dandiset, mixed)
    tokens = Tokens()
    expected = [tokens.row(dict(path=md["path"], metadata=md)) for md in assets]
    folder = assets[0]["path"].split("/")[0] + "/"
    single = [query(dandiset, a["path"], 20, tokens) for a in assets]
    batch = query(dandiset, folder, size, tokens)
    return dict(
        dandiset=dandiset,
        version="draft",
        mixed=mixed,
        expected=expected,
        single=single,
        batch=batch,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifests", type=Path, required=True)
    p.add_argument("--output", type=Path, default=Path("scratch/archive-sample.json"))
    args = p.parse_args()
    if args.output.exists():
        p.error("Choose a fresh output file")
    inventory = Path("data/index.json")
    index = json.loads(inventory.read_bytes())
    meta = record(
        "pixi run --locked archive-sample --manifests DIR --output FILE",
        ["acquire.py"],
        [inventory],
        [],
        dict(
            host=HOST,
            plan=PLAN,
            ssl=ssl.OPENSSL_VERSION,
            system=platform.system(),
            machine=platform.machine(),
            started=datetime.now(timezone.utc).isoformat(),
            manifest_sha256={i: index[i][1] for i, _, _ in PLAN},
            timeout_seconds=12,
            pause_seconds=1,
            retries=0,
            pages_per_query_limit=2,
        ),
    )
    cases = [sample(args.manifests, index, *task) for task in PLAN]
    blob = json.dumps(cases, sort_keys=True, separators=(",", ":")).encode()
    meta["output_sha256"]["cases"] = hashlib.sha256(blob).hexdigest()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x") as f:
        json.dump(dict(provenance=meta, cases=cases), f, indent=2)
        f.write("\n")
    print("Saved", len(cases), "sanitized cases")


if __name__ == "__main__":
    main()
