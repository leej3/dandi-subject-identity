"""Reduce exactly the indexed manifests to local equality tokens. Never fetch."""

import argparse
from datetime import datetime, timezone
import gzip
import json
from pathlib import Path
import re

import ijson

from scripts.prepare import plus, dash, hint
from .common import FIXTURE, record, sha


class Tokens:
    """Token 0 denotes absence. No dictionary of source strings leaves this class."""

    def __init__(self):
        self.ids = {}

    def __call__(self, value):
        return self.ids.setdefault(value, len(self.ids) + 1) if value else 0

    def labels(self):
        # Include every output of the transforms (also for generated cases).
        for value in list(self.ids):
            self(plus(value))
            self(dash(value))
        folds = {}
        return [[0, 0, 0, 0]] + [
            [
                self(plus(v)),
                self(dash(v)),
                folds.setdefault(v.lower(), len(folds) + 1),
                int("+" in v),
            ]
            for v in list(self.ids)
        ]


def entities(path):
    found = {}
    for part in path.split("/")[-1].split(".")[0].split("_"):
        if m := re.fullmatch(r"([a-z]+)-(.+)", part):
            found.setdefault(m[1], m[2])
    return found.get("sub"), found.get("ses")


def unique(items, key):
    values = [v for v in items or [] if v.get("schemaKey") == key]
    return values[0] if len(values) == 1 else {}


def extract_asset(asset):
    parts = asset["path"].split("/")
    root = parts[0][4:] if len(parts) == 2 and parts[0].startswith("sub-") else ""
    sub, ses = entities(parts[-1])
    people = asset.get("wasAttributedTo") or []
    ids = [
        str(p["identifier"])
        for p in people
        if p.get("schemaKey") == "Participant" and p.get("identifier")
    ]
    sid = ids[0] if len(ids) == 1 else None
    session = unique(asset.get("wasGeneratedBy"), "Session")
    when = None
    if start := session.get("startDate"):
        try:
            stamp = datetime.fromisoformat(start)
            if stamp.tzinfo:
                when = stamp.astimezone(timezone.utc)
        except ValueError:
            pass
    person = unique(people, "Participant").get("identifier")
    digest = (asset.get("digest") or {}).get("dandi:sha2-256")
    verified_fields = bool(
        isinstance(person, str)
        and person.strip()
        and re.fullmatch("[0-9a-f]{64}", digest or "")
    )
    return (
        sid,
        str(session.get("identifier") or ""),
        root,
        sub,
        ses,
        asset["path"],
        when,
        int(verified_fields),
    )


def additions(rows, token, roots):
    # One template per draft. Select by manifest order, without inspecting outcomes.
    ids = dict.fromkeys(r[0] for r in rows if r[0])
    labels = roots | {r[3] for r in rows if r[2] and r[3]}
    used = {plus(x).lower() for x in labels | set(ids)}
    cases = {}
    if ids:
        template = next(iter(ids))
        ordinary = template + "2"
        while plus(ordinary).lower() in used:
            ordinary += "2"
        cases["ordinary"] = token(ordinary)
    for sid, _, folder, *_ in rows:
        if not sid or not folder:
            continue
        # Anchor each challenge to an actual occupied folder, avoiding known IDs.
        case = folder.swapcase()
        if case != folder and case not in ids and dash(case) == case:
            cases.setdefault("case", case)
        if "+" in plus(folder):
            for char in "_- ,.+!":
                i = plus(folder).index("+")
                other = folder[:i] + char + folder[i + 1 :]
                if other in ids:
                    continue
                if dash(other) == folder:
                    cases.setdefault("legacy", other)
                if plus(other) == plus(folder) and dash(other) != folder:
                    cases.setdefault("plus", other)
        if len(cases) == 4:
            break
    return {k: v if k == "ordinary" else token(v) for k, v in cases.items()}


def reduce_draft(path, expected):
    if sha(path) != expected[1]:
        raise ValueError(f"Snapshot hash mismatch at {path.stem}")
    rows, bids, roots = [], set(), {}
    count = 0
    with path.open("rb") as f:
        for asset in ijson.items(f, "item"):
            count += 1
            p = asset["path"]
            if p.split("/")[-1] == "dataset_description.json":
                bids.add(p[: -len("dataset_description.json")])
            if p.startswith("sub-") and "/" in p:
                roots[p.split("/")[0][4:]] = None
            if p.endswith(".nwb"):
                rows.append(extract_asset(asset))
    if count != expected[0]:
        raise ValueError(f"Snapshot asset count mismatch at {path.stem}")
    token = Tokens()
    times = sorted({r[6] for r in rows if r[6]})
    ranks = {t: i + 1 for i, t in enumerate(times)}
    packed = []
    for sid, ses, folder, sub, label, p, t, fields in rows:
        status = "bids" if any(p.startswith(d) for d in bids) else hint(p, bids)
        packed.append(
            [
                *map(token, (sid, ses, folder, sub, label)),
                status,
                ranks.get(t, 0),
                fields,
            ]
        )
    folders = [token(k) for k in roots if k]
    cases = additions(rows, token, set(roots))
    fresh = []
    while len(fresh) < 3:
        name = "TrialSession" + str(len(fresh))
        while name.lower() in {plus(v).lower() for v in token.ids}:
            name += "X"
        fresh.append(token(name))
    return dict(
        records=packed,
        roots=folders,
        cases=cases,
        sessions=fresh,
        labels=token.labels(),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--manifests",
        type=Path,
        help="Private retained directory. Omit to verify the frozen reduction.",
    )
    parser.add_argument("--output", type=Path, default=Path("scratch/prepared"))
    args = parser.parse_args()
    index = json.loads(Path("data/index.json").read_text())
    if not args.manifests:
        provenance = json.loads(Path("data/provenance.json").read_text())
        if sha(FIXTURE) != provenance["outputs"][FIXTURE.name]:
            raise ValueError("Layout fixture changed")
        with gzip.open(FIXTURE) as f:
            counts = {i: len(d["records"]) for i, d in map(json.loads, f)}
        baseline = json.loads(
            gzip.decompress(Path("data/features.json.gz").read_bytes())
        )
        if counts != {i: sum(baseline[i]["paths"].values()) for i in index}:
            raise ValueError("Layout fixture differs from baseline")
        print(len(counts), "frozen drafts verified")
        return
    files = {p.stem for p in args.manifests.glob("*.json")}
    if missing := index.keys() - files:
        raise ValueError(
            f"Missing {len(missing)} indexed manifests. No network fallback."
        )
    args.output.mkdir(exist_ok=True, parents=True)
    out = args.output / FIXTURE.name
    with (
        out.open("wb") as raw,
        gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as f,
    ):
        for i, expected in sorted(index.items()):
            draft = reduce_draft(args.manifests / (i + ".json"), expected)
            f.write((json.dumps([i, draft], separators=(",", ":")) + "\n").encode())
    extra = len(files - index.keys())
    record(
        args.output,
        "prepare --manifests MANIFESTS --output OUTPUT",
        ["data/index.json"],
        [out],
        ["audit/prepare.py", "scripts/prepare.py"],
        indexed=len(index),
        extras_excluded=extra,
        manifests="Per-draft asset counts and SHA-256 in data/index.json",
    )
    print(len(index), "verified;", extra, "unlisted files ignored")
    if FIXTURE.exists() and sha(out) != sha(FIXTURE):
        raise ValueError("Regenerated fixture differs from reference")


if __name__ == "__main__":
    main()
