"""Build or check the spelling comparison offline from frozen layout tokens."""

import argparse
from collections import Counter, defaultdict
import csv
import gzip
import io
import json
from pathlib import Path

from audit.common import FIXTURE, record, sha
from . import compare

HERE = Path("precision/spelling")
OUT = HERE / "results"
COUNTS = "pairs ids nwbs shared_pairs separate_pairs one_literal_plus".split()
DRAFT = (
    "ids nwbs possible_pairs mixed_folders mixed_folder_nwbs shared_pairs "
    "legacy_exact_pairs legacy_lower_groups plus_exact_pairs plus_lower_groups"
).split()


def table(columns, rows):
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(columns.split())
    writer.writerows(rows)
    return stream.getvalue().encode()


def build():
    expected = json.loads(Path("data/provenance.json").read_bytes())["outputs"]
    if sha(FIXTURE) != expected[FIXTURE.name]:
        raise ValueError("The frozen layout hash changed")
    drafts, transitions = [], []
    totals = defaultdict(Counter)
    with gzip.open(FIXTURE) as source:
        for line in source:
            draft, data = json.loads(line)
            inventory, summary, detail = compare(data)
            if not inventory["ids"]:
                continue
            drafts.append([draft, *(inventory[c] for c in DRAFT)])
            for k, counts in summary.items():
                totals[k].update(counts)
                totals[k]["drafts"] += int(counts["pairs"] > 0)
            for key, value in sorted(detail.items()):
                transitions.append([draft, *key, *(value[c] for c in COUNTS)])
    return {
        "drafts.csv": table("dandiset " + " ".join(DRAFT), drafts),
        "transitions.csv": table(
            "dandiset legacy plus location " + " ".join(COUNTS), transitions
        ),
        "summary.csv": table(
            "comparison outcome drafts " + " ".join(COUNTS),
            (
                [*key, row["drafts"], *(row[c] for c in COUNTS)]
                for key, row in totals.items()
            ),
        ),
    }


def verify():
    document = json.loads((OUT / "provenance.json").read_bytes())
    for name, digest in (document["implementation"] | document["inputs"]).items():
        if sha(name) != digest:
            raise ValueError(f"Input changed: {name}")
    tables = build()
    if set(tables) != set(document["outputs"]):
        raise ValueError("Unexpected spelling tables")
    for name, data in tables.items():
        path = OUT / name
        if path.read_bytes() != data or sha(path) != document["outputs"][name]:
            raise ValueError(f"Table differs: {name}")
    print("Verified spelling inputs, implementation and all three tables.")


def save(dest):
    tables = build()
    dest.mkdir(exist_ok=False, parents=True)
    for name, data in tables.items():
        (dest / name).write_bytes(data)
    record(
        dest,
        "python -m precision.spelling --out OUT",
        [FIXTURE, "data/provenance.json"],
        [dest / name for name in tables],
        [
            HERE / "__init__.py",
            HERE / "__main__.py",
            HERE / "test_spelling.py",
            "audit/prepare.py",
            "scripts/prepare.py",
        ],
        scope="Every pair of known participant IDs on direct root subject NWBs per draft",
        audit_revision="5d4f73ea289786aa437cefcecdcb9770a6c3a90f",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--verify", action="store_true")
    group.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.verify:
        verify()
    else:
        save(args.out)
