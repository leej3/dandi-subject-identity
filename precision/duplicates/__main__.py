"""Measure duplicate NWB metadata locally or check the saved aggregates offline."""

from argparse import ArgumentParser
from collections import defaultdict
import csv
import json
from pathlib import Path
import re

import ijson

from audit.common import record, sha, write_csv
from audit.prepare import extract_asset
from . import summarize

HERE = Path("precision/duplicates")
INDEX = Path("data/index.json")
TOTALS = Path("results/public-drafts.csv")


def inventory():
    with TOTALS.open(newline="") as f:
        return {r["dandiset"]: int(r["nwb"]) for r in csv.DictReader(f)}


def measure(directory, out):
    index = json.loads(INDEX.read_bytes())
    totals = inventory()
    if index.keys() != totals.keys():
        raise ValueError("Manifest and inventory membership differ")
    groups = defaultdict(list)
    missing = 0
    for draft, (expected, digest) in index.items():
        source = directory / (draft + ".json")
        if sha(source) != digest:
            raise ValueError("Manifest hash differs from the retained snapshot")
        assets = nwbs = 0
        with source.open("rb") as f:
            for row in ijson.items(f, "item"):
                assets += 1
                if not row["path"].endswith(".nwb"):
                    continue
                nwbs += 1
                key = (row.get("digest") or {}).get("dandi:sha2-256")
                if not isinstance(key, str) or not re.fullmatch("[0-9a-fA-F]{64}", key):
                    missing += 1
                    continue
                subject, session = extract_asset(row)[:2]
                groups[key.lower()].append((draft, subject, session))
        if assets != expected or nwbs != totals[draft]:
            raise ValueError("Manifest asset count or NWB count differs")

    table = out / "summary.csv"
    out.mkdir(parents=True, exist_ok=False)
    write_csv(
        table,
        "scope participant session groups nwbs drafts",
        summarize(groups.values()),
    )
    record(
        out,
        "python -m precision.duplicates --manifests DIR --out OUT",
        [INDEX, TOTALS],
        [table],
        [HERE / name for name in ("__init__.py", "__main__.py", "test_duplicates.py")]
        + ["audit/prepare.py", "scripts/prepare.py"],
        audit_revision="5d4f73ea289786aa437cefcecdcb9770a6c3a90f",
        indexed_drafts=len(index),
        nwbs=sum(totals.values()),
        without_sha256=missing,
        distinct_sha256=len(groups),
        singletons=sum(len(v) == 1 for v in groups.values()),
    )


def verify(out):
    doc = json.loads((out / "provenance.json").read_bytes())
    for name, value in (doc["inputs"] | doc["implementation"]).items():
        if sha(name) != value:
            raise ValueError("An input or implementation hash changed")
    table = out / "summary.csv"
    if {"summary.csv": sha(table)} != doc["outputs"]:
        raise ValueError("Duplicate counts changed")
    with table.open(newline="") as f:
        rows = list(csv.reader(f))[1:]
    totals = {s: (int(g), int(n)) for s, p, t, g, n, _ in rows if p == t == "all"}
    for scope, total in totals.items():
        parts = [
            (int(g), int(n)) for s, p, _, g, n, _ in rows if s == scope and p != "all"
        ]
        if tuple(map(sum, zip(*parts))) != total:
            raise ValueError("Inconsistent metadata counts")
    if (
        tuple(map(sum, zip(totals["one-draft"], totals["across"])))
        != totals["repeated"]
    ):
        raise ValueError("Inconsistent within-draft and across-draft counts")
    p = doc["parameters"]
    drafts = inventory()
    repeated, nwbs = totals["repeated"]
    if (
        p["indexed_drafts"] != len(drafts)
        or sum(drafts.values()) != p["nwbs"]
        or p["nwbs"] != p["without_sha256"] + p["singletons"] + nwbs
        or p["distinct_sha256"] != p["singletons"] + repeated
    ):
        raise ValueError("Digest coverage does not reconcile with the NWB inventory")
    print(
        f"Verified duplicate metadata totals for {repeated:,} groups and {nwbs:,} NWBs."
    )


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "results")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--manifests", type=Path)
    mode.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.manifests:
        if args.out.exists():
            parser.error("Choose an unused output directory")
        measure(args.manifests, args.out)
    verify(args.out)
