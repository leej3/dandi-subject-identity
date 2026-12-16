"""Check frozen manifest structure and quantify the existing workflow decisions."""

from argparse import ArgumentParser
from collections import Counter
import csv
import json
from pathlib import Path

from audit.common import record, sha, write_csv

HERE = Path("final_audit/manifest")
INDEX = Path("data/index.json")
PAIRS = Path("final_audit/inventory_workflows/results/paired.csv")
CONFIRM = Path("final_audit/local_inventory/replay/workflows.json")
COLS = (
    "draft bytes assets bad_paths duplicate_paths missing_uuids repeated_uuids "
    "nwb direct participants sessions sha256"
)
TRIALS = (
    "kind scenario trials supplied_reuse supplied_separate supplied_split "
    "supplied_stops offline_reuse offline_separate offline_split offline_stops "
    "new_reuse new_separate new_split wrong_supplied wrong_offline"
)


def usable(record, relation, kind):
    ids = [
        item.get("identifier")
        for item in record.get(relation) or []
        if isinstance(item, dict) and item.get("schemaKey") == kind
    ]
    return len(ids) == 1 and isinstance(ids[0], str) and bool(ids[0].strip())


def manifest(root, draft, size, digest):
    import ijson

    file = root / (draft + ".json")
    assert sha(file) == digest
    c = Counter()
    paths, ids = set(), set()
    with file.open("rb") as f:
        for row in ijson.items(f, "item"):
            c["assets"] += 1
            p, uid = row.get("path"), row.get("identifier")
            if not uid:
                c["missing_uuids"] += 1
            elif uid in ids:
                c["repeated_uuids"] += 1
            else:
                ids.add(uid)
            if not p or any(part in ("", ".", "..") for part in p.split("/")):
                c["bad_paths"] += 1
                continue
            c["duplicate_paths"] += p in paths
            paths.add(p)
            if not p.endswith(".nwb"):
                continue
            c["nwb"] += 1
            if p.count("/") != 1 or not p.startswith("sub-"):
                continue
            c["direct"] += 1
            c["participants"] += usable(row, "wasAttributedTo", "Participant")
            c["sessions"] += usable(row, "wasGeneratedBy", "Session")
            c["sha256"] += bool((row.get("digest") or {}).get("dandi:sha2-256"))
    assert c["assets"] == size
    return [draft, file.stat().st_size, *(c[k] for k in COLS.split()[2:])]


def placement():
    """Counterfactual with trusted paths and recorded IDs, using paired primary rows."""
    summary = {}
    with PAIRS.open() as fp:
        for r in csv.DictReader(fp):
            if r["order"] != "primary" or r["evidence"] != "readable":
                continue
            if r["kind"] not in ("subject", "arrival", "growth"):
                continue
            if r["kind"] == "arrival" and not r["scenario"].startswith("ordinary"):
                continue
            if r["scenario"] == "batch":
                continue
            c = summary.setdefault((r["kind"], r["scenario"]), Counter())
            n = int(r["trials"])
            c["trials"] += n
            for key, tag in (("assigned", "supplied"), ("offline", "offline")):
                decision = r[key]
                if decision in ("blocked", "refused", "skipped"):
                    c[tag + "_stops"] += n
                elif decision in ("mixed", "grouped"):
                    c["wrong_" + tag] += n
                else:
                    assert decision in ("reuse", "split", "separate")
                    c[tag + "_" + decision] += n
            if (
                r["assigned"] in ("reuse", "split", "separate")
                and r["offline"] != r["assigned"]
            ):
                c["new_" + r["assigned"]] += n
    for key, c in sorted(summary.items()):
        for tag in ("supplied", "offline"):
            assert (
                sum(c[tag + "_" + k] for k in ("reuse", "separate", "split", "stops"))
                + c["wrong_" + tag]
                == c["trials"]
            )
        yield [*key, *(c[k] for k in TRIALS.split()[2:])]


def verify(out):
    saved = json.loads((out / "provenance.json").read_bytes())
    for group in ("inputs", "implementation", "outputs"):
        for name, digest in saved[group].items():
            assert sha(out / name if group == "outputs" else name) == digest
    index = json.loads(INDEX.read_bytes())
    assert sha(PAIRS) == json.loads(CONFIRM.read_bytes())["outputs"]["paired.csv"]
    with (out / "drafts.csv").open() as f:
        drafts = list(csv.DictReader(f))
    assert len(drafts) == len(index) == 982
    for d, k in zip(drafts, sorted(index), strict=True):
        assert d["draft"] == k and int(d["assets"]) == index[k][0]
    with (out / "workflows.csv").open() as f:
        assert list(csv.reader(f)) == [
            TRIALS.split(),
            *[list(map(str, r)) for r in placement()],
        ]
    totals = {k: sum(int(r[k]) for r in drafts) for k in COLS.split()[1:]}
    assert totals["nwb"] == 240172 and totals["direct"] == 235581
    print("Verified 982 manifests and final paired workflow decisions", totals)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--manifests", type=Path)
    p.add_argument("--out", type=Path, default=HERE / "census")
    args = p.parse_args()
    if not __debug__:
        p.error("Enable assertions")
    out = args.out
    if args.manifests:
        if out.exists():
            p.error("Choose a new output directory")
        index = json.loads(INDEX.read_bytes())
        rows = [manifest(args.manifests, k, *index[k]) for k in sorted(index)]
        out.mkdir(parents=True)
        drafts = out / "drafts.csv"
        workflows = out / "workflows.csv"
        write_csv(drafts, COLS, rows)
        write_csv(workflows, TRIALS, placement())
        record(
            out,
            "python -m final_audit.manifest.census --manifests DIR --out OUT",
            [INDEX, PAIRS, CONFIRM],
            [drafts, workflows],
            [HERE / "census.py"],
        )
    verify(out)
