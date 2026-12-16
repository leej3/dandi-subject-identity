"""Count direct folder membership independently of filename validation."""

from collections import Counter, defaultdict
import gzip
from itertools import combinations
from dataclasses import dataclass
import json
from pathlib import Path

from audit.common import FIXTURE, sha, write_csv
from audit.model import Label, Row
from .capture import CLI, require

ROOT = Path("precision")
SUPPLEMENT = ROOT / "supplement.json.gz"
INDEX = Path("data/index.json")
LAYER = (
    "plain_difference",
    "mixed",
    "folder_difference",
    "missing_participant",
    "subject_warning",
    "session_warning",
    "any_warning",
    "missing_session",
    "hint",
    "path_error",
    "bids",
)


def compare(labels, folder, participant):
    """Compare the two strings first, then apply the audit's spelling rules."""
    if not participant:
        return "missing"
    if folder == participant:
        return "literal"
    f, p = labels[folder], labels[participant]
    if f.plus != p.plus:
        if f.fold == p.fold:
            return "case_only"
        if labels[f.plus].fold == labels[p.plus].fold:
            return "case_after_plus"
        return "different"
    if folder == p.legacy:
        return "legacy"
    if folder == p.plus:
        return "plus"
    return "compatible_alias" if f.legacy == p.legacy else "plus_only_alias"


DIFFERENT = {"case_only", "case_after_plus", "different"}


def warnings(row, labels):
    if row.status in ("outside", "bids"):
        return "excluded", "excluded"

    def assess(value, entity):
        if not value:
            return "missing_id" if entity else "missing_both"
        if not entity:
            return "missing_label"
        return "agree" if labels[value].plus == labels[entity].plus else "warn"

    return assess(row.subject, row.named), assess(row.session, row.ses_label)


@dataclass
class FolderCounts:
    folders: int = 0
    nwbs: int = 0
    differing: int = 0

    def add(self, members, diff):
        self.folders += 1
        self.nwbs += len(members)
        self.differing += diff


def file_class(tags):
    """One mutually exclusive review category per asset, before nested sensitivity."""
    if "subject_review" in tags:
        return "subject_and_session" if "session_warning" in tags else "subject_only"
    if "session_warning" in tags:
        return "session_only"
    for finding in ("missing_participant", "path_error", "bids", "hint", "standard"):
        if finding in tags:
            return finding
    raise ValueError("Unclassified file")


class Inventory:
    def __init__(self):
        self.totals = Counter()
        self.folders = defaultdict(set)
        self.drafts = defaultdict(set)
        self.pairs = Counter()
        self.partition = Counter()
        self.folder_groups = defaultdict(FolderCounts)
        self.review_folders = {}
        self.review = Counter()
        self.outside = Counter()
        self.nested = defaultdict(FolderCounts)
        self.by_draft = {}
        self.errors = Counter()
        self.metadata = Counter()

    def file(self, draft, folder, tags):
        self.totals.update(tags)
        for tag in tags:
            self.drafts[tag].add(draft)
            if folder:
                self.folders[tag].add((draft, folder))
        self.pairs.update(combinations(sorted(tags.intersection(LAYER)), 2))

    def describe_folders(self, rows, labels):
        known = {r.subject for r in rows if r.subject}
        members = defaultdict(list)
        for r in rows:
            if r.folder:
                members[r.folder].append(r)
        groups = {}
        for f, group in members.items():
            ids = {r.subject for r in group if r.subject}
            plain = labels[f].plus == f and not labels[f].ambiguous
            mixed = len(ids) > 1
            missing = any(not r.subject for r in group)
            literal = "here" if f in ids else "elsewhere" if f in known else "absent"
            diff = sum(compare(labels, f, r.subject) in DIFFERENT for r in group)
            sizes = "mixed" if mixed else "single" if ids else "unknown"
            key = (
                "plain" if plain else "other",
                sizes,
                int(missing),
                int(diff > 0),
                literal,
            )
            self.folder_groups[key].add(group, diff)
            groups[f] = (plain, mixed, missing, bool(diff), literal)
        return groups

    def add(self, draft, data, supplement):
        rows = [Row(*x) for x in data["records"]]
        labels = [Label(*x) for x in data["labels"]]
        groups = self.describe_folders(rows, labels)
        folder_counts = defaultdict(Counter)
        folder_ids = defaultdict(set)
        self.metadata.update(supplement.get("metadata", {}))
        self.errors.update(supplement.get("errors", {}))
        outside = iter(supplement.get("outside", []))
        nested = defaultdict(list)
        before = self.totals.copy()
        for r in rows:
            f = r.folder
            tags = {"all"}
            if not r.subject:
                tags.add("missing_participant")
            if not r.session:
                tags.add("missing_session")
            plain = mixed = False
            relation = "unassessed"
            if f:
                tags.add("root")
                plain, mixed, missing, diff, literal = groups[f]
                tags.add("plain" if plain else "other")
                relation = compare(labels, f, r.subject)
                tags.add("root_" + relation)
                if r.subject:
                    tags.add("root_known")
                    if plain:
                        tags.add("plain_known")

                if missing:
                    tags.add("folder_missing_id")
                if mixed:
                    tags.add("mixed")
                if diff:
                    tags.add("in_different_folder")
                if relation in DIFFERENT:
                    tags.add("folder_difference")
                    if plain:
                        tags.add("plain_difference")
                        tags.add("plain_" + literal)
                        tags.add("plain_mixed" if mixed else "plain_unmixed")
                if mixed or diff:
                    tags.add("in_mixed_or_different_folder")
                if mixed or (plain and diff):
                    tags.add("in_mixed_or_plain_difference")
                if mixed and not diff:
                    tags.add("mixed_compatible")
            else:
                item = next(outside)
                tags.add("outside_root")
                scope = item[0]
                if len(item) == 1:
                    self.outside[scope, "unassessed", "unassessed", r.status] += 1
                else:
                    _, key, alpha, result = item
                    nested[key].append((scope, alpha, result, r.subject))
                    self.outside[
                        scope, "plain" if alpha else "other", result, r.status
                    ] += 1
            subject, session = warnings(r, labels)
            if r.status in ("outside", "bids"):
                layout = "path_error" if r.status == "outside" else "bids"
            else:
                layout = "standard" if r.status == "ok" else "hint"
                tags.add("eligible")
                for field, value in (("subject", subject), ("session", session)):
                    if value in ("agree", "warn"):
                        tags.add(field + "_comparable")
                    if value == "warn":
                        tags.update([field + "_warning", "any_warning"])
                if subject == session == "warn":
                    tags.add("both_warnings")
            tags.add(layout)
            if tags.intersection({"folder_difference", "mixed", "any_warning"}):
                tags.add("identity_review")
            elif layout == "hint":
                tags.add("hint_without_identity_signal")
                if r.subject:
                    tags.add("hint_without_identity_signal_known")
            if tags.intersection({"folder_difference", "mixed"}):
                tags.add("subject_review")
            self.partition[
                layout,
                ("plain" if plain else "other") if f else "outside",
                relation,
                int(mixed),
                subject,
                session,
                bool(r.subject),
                bool(r.session),
            ] += 1
            self.review[file_class(tags)] += 1
            if f:
                folder_counts[f].update(tags)
                if r.subject:
                    folder_ids[f].add(r.subject)
            self.file(draft, f, tags)
        for f, c in folder_counts.items():
            if c["identity_review"] or c["missing_participant"]:
                self.review_folders[draft, f] = (len(folder_ids[f]), c)
        require(next(outside, None) is None, "Unexpected path supplement")
        for group in nested.values():
            scope, alpha, _, _ = group[0]
            ids = {r[3] for r in group if r[3]}
            kind = "mixed" if len(ids) > 1 else "single" if ids else "unknown"
            diff = sum(r[2] == "different" for r in group)
            key = (draft, scope, "plain" if alpha else "other", kind, int(diff > 0))
            self.nested[key].add(group, diff)
        count = self.totals - before
        require(
            count["all"] == len(rows)
            and count["root"] + count["outside_root"] == len(rows),
            "Unexpected row count",
        )
        meta = supplement.get("metadata", {})
        require(
            meta.get("Participant_usable", 0)
            == len(rows) - count["missing_participant"]
            and meta.get("Session_usable", 0) == len(rows) - count["missing_session"]
            and sum(supplement.get("errors", {}).values()) == count["path_error"],
            f"Supplement disagrees in {draft}",
        )
        self.by_draft[draft] = count

    def save(self, out):
        out.mkdir(parents=True, exist_ok=False)
        names = sorted(self.totals)
        write_csv(
            out / "counts.csv",
            "finding drafts direct_folders nwbs",
            (
                (k, len(self.drafts[k]), len(self.folders[k]), self.totals[k])
                for k in names
            ),
        )
        write_csv(
            out / "overlaps.csv",
            "a b drafts_with_both direct_folders_with_both same_nwbs",
            (
                (
                    a,
                    b,
                    len(self.drafts[a] & self.drafts[b]),
                    len(self.folders[a] & self.folders[b]),
                    self.pairs[a, b],
                )
                for a, b in combinations(sorted(LAYER), 2)
            ),
        )
        by_folder = (
            "root",
            "plain",
            "plain_known",
            "plain_difference",
            "plain_mixed",
            "mixed",
            "folder_difference",
            "root_missing",
            "subject_review",
            "in_mixed_or_plain_difference",
            "identity_review",
        )
        address = defaultdict(Counter)
        for k in by_folder:
            for draft, _ in self.folders[k]:
                address[draft][k] += 1
        write_csv(
            out / "by_draft.csv",
            "dandiset "
            + " ".join("folders_" + k for k in by_folder)
            + " "
            + " ".join("files_" + k for k in names),
            (
                (i, *(address[i][k] for k in by_folder), *(c[k] for k in names))
                for i, c in self.by_draft.items()
            ),
        )
        write_csv(
            out / "file_groups.csv",
            "layout folder comparison mixed subject_check session_check participant_known session_known nwbs",
            ((*k, n) for k, n in sorted(self.partition.items())),
        )
        for counts, filename, columns in [
            (
                self.folder_groups,
                "folder_groups",
                "label occupants missing_participant any_difference literal_id",
            ),
            (
                self.nested,
                "nested_folders",
                "dandiset scope label occupants any_difference",
            ),
        ]:
            write_csv(
                out / (filename + ".csv"),
                columns + " folders nwbs differing_nwbs",
                (
                    (*k, n.folders, n.nwbs, n.differing)
                    for k, n in sorted(counts.items())
                ),
            )
        write_csv(
            out / "partition.csv", "primary_finding nwbs", sorted(self.review.items())
        )
        write_csv(
            out / "review_by_folder.csv",
            "dandiset folder_token label known_ids nwbs missing_participant "
            "folder_differences subject_warnings session_warnings path_errors "
            "subject_review subject_or_session_review",
            (
                (
                    i,
                    f,
                    "plain" if c["plain"] else "other",
                    n,
                    c["all"],
                    c["missing_participant"],
                    c["folder_difference"],
                    c["subject_warning"],
                    c["session_warning"],
                    c["path_error"],
                    c["subject_review"],
                    c["identity_review"],
                )
                for (i, f), (n, c) in sorted(
                    self.review_folders.items(),
                    key=lambda x: (
                        -x[1][1]["subject_review"],
                        -x[1][1]["identity_review"],
                        x[0],
                    ),
                )
            ),
        )
        write_csv(
            out / "review_by_draft.csv",
            "dandiset mixed_folders plain_disagreements subject_folders subject_nwbs session_warnings subject_or_session_nwbs missing_participant_nwbs",
            (
                (
                    i,
                    address[i]["mixed"],
                    address[i]["plain_difference"],
                    address[i]["subject_review"],
                    c["subject_review"],
                    c["session_warning"],
                    c["identity_review"],
                    c["missing_participant"],
                )
                for i, c in sorted(
                    self.by_draft.items(), key=lambda t: -t[1]["identity_review"]
                )
                if c["identity_review"] or c["missing_participant"]
            ),
        )
        write_csv(
            out / "outside_root.csv",
            "scope label comparison layout nwbs",
            ((*k, n) for k, n in sorted(self.outside.items())),
        )
        write_csv(
            out / "metadata.csv", "field_state nwbs", sorted(self.metadata.items())
        )
        write_csv(
            out / "path_errors.csv", "combination nwbs", sorted(self.errors.items())
        )


def inventory():
    index = json.loads(INDEX.read_bytes())
    capture = json.loads(gzip.decompress(SUPPLEMENT.read_bytes()))
    require(
        capture["cli"] == CLI
        and capture["fixture"] == sha(FIXTURE)
        and capture["index"] == sha(INDEX),
        "Wrong capture or snapshot",
    )
    result = Inventory()
    supplements = capture["drafts"]
    with gzip.open(FIXTURE) as stream:
        for (i, data), expected in zip(
            map(json.loads, stream), sorted(index), strict=True
        ):
            require(
                i == expected and bool(data["records"]) == (i in supplements),
                "Draft membership differs",
            )
            result.add(i, data, supplements.pop(i, {}))
    require(not supplements, "Unexpected draft")
    return result
