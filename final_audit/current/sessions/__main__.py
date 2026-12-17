"""Check session names against recorded IDs without publishing names or paths."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import re

from audit.common import FIXTURE, record, sha
from audit.model import Label, Row
from precision.capture import read_draft, require
from scripts.prepare import plus

HERE = Path("final_audit/current/sessions")
INDEX = Path("data/index.json")


def check_names(directory, draft, expected, data, labels):
    """Confirm which punctuation occurs. The frozen equality tokens hide it."""
    _, rows = read_draft(directory / f"{draft}.json", expected, data)
    for (path, _, session, *_), fields in zip(rows, data["records"], strict=True):
        row = Row(*fields)
        if not row.folder or session:
            continue
        # Strip only the NWB extension so a dot in an old label stays visible.
        parts = path.rsplit("/", 1)[-1].removesuffix(".nwb").split("_")
        label = next((s[4:] for s in parts if s.startswith("ses-") and s[4:]), "")
        require(bool(label) == bool(row.ses_label), "Session label presence changed")
        ambiguous = "+" in plus(label)
        require(
            ambiguous == bool(labels[labels[row.ses_label].plus].ambiguous),
            "Session label ambiguity changed",
        )
        if ambiguous:
            require(
                "-" in label and re.fullmatch("[a-zA-Z0-9-]+", label),
                "Unexpected punctuation in missing-ID group",
            )


def census(manifests):
    index = json.loads(INDEX.read_bytes())
    counts = Counter()
    with gzip.open(FIXTURE) as stream:
        for draft, data in map(json.loads, stream):
            expected = index.pop(draft)
            labels = [Label(*item) for item in data["labels"]]
            if manifests:
                check_names(manifests, draft, expected, data, labels)
            by_id, by_label = defaultdict(Counter), defaultdict(set)
            names, starts = set(), set()
            for fields in data["records"]:
                row = Row(*fields)
                name = labels[row.ses_label].plus
                if row.folder:
                    counts["direct"] += 1
                    if not row.session:
                        counts["direct_missing_id"] += 1
                        if not name:
                            counts["direct_missing_both"] += 1
                        elif labels[name].ambiguous:
                            counts["direct_ambiguous_missing_id"] += 1
                            require(
                                row.status not in ("bids", "outside"),
                                "Ambiguous missing-ID path outside comparison scope",
                            )
                            require(
                                row.subject and row.rank, "Unknown participant or time"
                            )
                            names.add((row.subject, row.ses_label))
                            starts.add((row.subject, row.rank))
                        else:
                            counts["direct_plain_missing_id"] += 1
                if row.status in ("outside", "bids"):
                    counts[row.status] += 1
                    continue
                counts["organized"] += 1
                if not name or not row.session:
                    key = (
                        "missing_both"
                        if not name and not row.session
                        else ("missing_id_only" if name else "missing_label_only")
                    )
                    counts[key] += 1
                    continue
                require(row.subject, "Missing participant in comparable group")
                counts["comparable"] += 1
                if row.ses_label == row.session:
                    counts["literal_match"] += 1
                elif name == labels[row.session].plus:
                    counts["match_after_normalization"] += 1
                else:
                    counts["different"] += 1
                folded = labels[name].fold
                by_id[row.subject, row.session][folded] += 1
                by_label[row.subject, folded].add(row.session)
            counts["drafts"] += 1
            counts["ambiguous_missing_id_drafts"] += bool(names)
            counts["participant_label_pairs"] += len(names)
            counts["participant_time_pairs"] += len(starts)
            counts["session_groups"] += len(by_id)
            counts["label_groups"] += len(by_label)
            counts["labels_with_multiple_ids"] += sum(
                len(v) > 1 for v in by_label.values()
            )
            splits = {k: v for k, v in by_id.items() if len(v) > 1}
            counts["sessions_with_multiple_labels"] += len(splits)
            counts["split_files"] += sum(v.total() for v in splits.values())
            counts["split_drafts"] += bool(splits)
            counts["split_participants_within_drafts"] += len({s for s, _ in splits})
    require(not index, "Missing drafts")
    return dict(counts)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--manifests", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.out and (args.out.exists() or not args.manifests):
        parser.error("To regenerate, use --manifests DIR and a fresh --out directory")
    out = args.out or HERE / "results"
    result = out / "counts.json"
    summary = census(args.manifests)
    if args.out:
        out.mkdir(parents=True)
        result.write_text(json.dumps(summary, sort_keys=True, indent=2) + "\n")
        record(
            out,
            "python -m final_audit.current.sessions --manifests DIR --out OUT",
            [INDEX, FIXTURE],
            [result],
            [
                HERE / "__main__.py",
                "audit/model.py",
                "audit/prepare.py",
                "precision/capture.py",
                "scripts/prepare.py",
            ],
            checked_missing_id_punctuation="All ambiguous labels contain a hyphen",
        )
    proof = json.loads((out / "provenance.json").read_bytes())
    for group in ("inputs", "implementation", "outputs"):
        for path, expected in proof[group].items():
            item = out / path if group == "outputs" else Path(path)
            require(sha(item) == expected, f"Hash changed for {item}")
    require(summary == json.loads(result.read_bytes()), "Session counts changed")
    print(
        "Verified",
        summary["comparable"],
        "comparable filenames in",
        summary["drafts"],
        "indexed drafts",
    )
