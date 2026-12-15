"""Build tables and interpretations without running organization or reading manifests."""

import argparse
from collections import Counter, defaultdict
import csv
from pathlib import Path

from .common import WORKFLOWS, record, write_csv


def read(path):
    with path.open(newline="") as file:
        yield from csv.DictReader(file)


def summarize(files):
    grouped = defaultdict(Counter)
    for path in files:
        for row in read(path):
            key = (row.pop("scenario"), row.pop("order", "primary"), row.pop("policy"))
            bucket = grouped[key]
            bucket["units"] += 1
            bucket["drafts"] += row.pop("dandiset") != "synthetic"
            for metric, raw in row.items():
                bucket[metric] += int(raw)
                bucket["with_" + metric] += int(raw) != 0
    return grouped


TEXT = {
    "existing-layouts": (
        "Can existing data stay where they are?",
        "A hint should leave a file in place. A fresh batch should stop when labels would hide different IDs.",
        "Observed paths use the same grammar in both versions. A warning compares explicit manifest metadata with a label. A batch rejection stops the entire draft. Moves count changes of subject directory in accepted scratch batches only. Nested collections in the all-file sensitivity check may belong apart.",
    ),
    "returning-subjects": (
        "Can another recording reuse the right folder?",
        "A repeat should enter a folder holding only the same recorded ID. A different ID should stay separate or trigger a refusal.",
        "Recording holds out one file per repeated subject and folder. Session requires at least two explicit sessions with the whole subject in one folder. New-session adds one invented session per known subject and folder. Mixed-arrival instead removes one ID from a mixed layout and models its first appearance. It tests grouping risk, outside the repeat denominator.",
    ),
    "new-subjects": (
        "Will a new subject get a separate folder?",
        "An unseen ID with an unused spelling should enter a new folder and reuse it later. A collision should stop before any incorrect write.",
        "Ordinary IDs extend one recorded pattern per eligible draft. The other scenarios deliberately target occupied labels. Plain uses the literal spelling of an alphanumeric folder when its occupants have different recorded IDs. A later attempt is skipped if the first addition failed. Each successful addition uses a fresh session. Existing irregular paths remain in the model.",
    ),
    "new-dandisets": (
        "Do incremental additions agree with organizing everything together?",
        "After first arrivals, a repeat in the same session and a new session should use the original folder. Different IDs must stay distinguishable.",
        "Ordinary sequences use distinct recorded IDs with no label conflict under either convention. Test sequences use invented IDs. Batch agreement requires every addition to succeed with the same placement. Agreement can still hide a grouping error. A refused first addition has no repeat.",
    ),
}


def interpret(name, out, tables=None):
    files = [
        out / t
        for t in ("layouts.csv", "counts.csv", "batches.csv")
        if (t in tables if tables is not None else (out / t).exists())
    ]
    if not files:
        raise ValueError(f"No saved tables under {out}")
    stats = summarize(files)
    keys = sorted({key for bucket in stats.values() for key in bucket})
    write_csv(
        out / "summary.csv",
        "scenario order policy " + " ".join(keys),
        ([*k, *(v[key] for key in keys)] for k, v in sorted(stats.items())),
    )
    question, expected, limits = TEXT[name]
    lines = ["# " + question, "", expected, ""]

    def table(title, labels, fields, accept, keep_test=False):
        included = [
            (k, v)
            for k, v in stats.items()
            if k[1] == "primary"
            and accept(k[0])
            and k[2] != "pr"
            and (
                k[2] != "check-all"
                or k[0] in ("plain-first", "recording", "mixed-arrival")
            )
            and (keep_test or not k[0].startswith("test-"))
        ]
        if not included:
            return
        lines.extend(
            [
                "## " + title,
                "",
                "| Scenario | Policy | " + " | ".join(labels.split("_")) + " |",
                "| --- | --- |" + " ---: |" * len(fields.split()),
            ]
        )
        for (scenario, _, policy), v in sorted(included):
            lines.append(
                f"| {scenario} | {policy} | "
                + " | ".join(f"{v[m]:,}" for m in fields.split())
                + " |"
            )
        lines.append("")

    if name == "existing-layouts":
        table(
            "Validation without organizing",
            "Drafts_Files_BIDS_Path errors_Hints_Warnings_Mixed folders_Required moves",
            "drafts files bids path_error hints warnings mixed required_moves",
            lambda s: s == "observed",
        )
        table(
            "Organization from scratch",
            "Drafts_Files_Subject clashes_Session clashes_Drafts stopped_Folders merging IDs_Moves",
            "drafts files subject_clashes session_clashes rejected grouped_folders moves",
            lambda s: s != "observed",
        )
    else:
        table(
            "Primary order",
            "Drafts_Trials_Reuse_Separate_Refused_Grouped_Split_Mixed_Blocked_Unknown_Skipped_New blocks",
            "drafts trials reuse separate refused grouped split mixed blocked unknown skipped newly_blocked",
            lambda s: not s.endswith("-batch"),
        )
        if name == "returning-subjects" and any(k[0] != "mixed-arrival" for k in stats):
            lines.extend(
                [
                    "## How many earlier files would we need to verify?",
                    "",
                    "For correctly reused folders, the table counts every required earlier file once per trial under complete evidence. Repeated checks of one file in different trials count separately.",
                    "",
                    "| Scenario | Scope | Reuses | Reuses needing evidence | Earlier files |",
                    "| --- | --- | ---: | ---: | ---: |",
                ]
            )
            for (scenario, order, policy), v in sorted(stats.items()):
                if (
                    policy in ("check-all", "complete")
                    and order == "primary"
                    and scenario != "mixed-arrival"
                ):
                    lines.append(
                        f"| {scenario} | {policy} | {v['reuse']:,} | {v['checked']:,} | {v['file_checks']:,} |"
                    )
            lines.append("")
        table(
            "Agreement with a fresh batch",
            "Drafts_Files_Written separately_Batches stopped_Full agreement",
            "drafts files written rejected consistent",
            lambda s: s.endswith("-batch"),
        )
        table(
            "Constructed first arrivals",
            "Trials_Separate_Refused_Grouped_Case risk",
            "trials separate refused grouped case_risk",
            lambda s: s.startswith("test-") and s.endswith("-first"),
            True,
        )
        table(
            "Constructed repeats and new sessions",
            "Trials_Reuse_Blocked_Mixed_Skipped",
            "trials reuse blocked mixed skipped",
            lambda s: s.startswith("test-") and s.endswith(("-repeat", "-session")),
            True,
        )
        table(
            "Constructed batches",
            "Files_Written separately_Batches stopped_Grouped folders_Full agreement",
            "files written rejected grouped_folders consistent",
            lambda s: s.startswith("test-") and s.endswith("-batch"),
            True,
        )
        lines.extend(
            [
                "New blocks count only trials in which the release reused the right folder. Grouped means adding a different ID to an occupied folder. Mixed means the folder already contained both the incoming ID and another ID.",
                "",
                "Complete supplies all recorded evidence that the proposal requests. Check-all also verifies plain subject labels. It cannot repair absent metadata or resolve every conflict. The [availability estimates](availability.csv) assume independent per-file coverage of 50% for cache and Archive and 90% for local reads. They describe one decision at a time.",
                "",
            ]
        )
    lines.extend(
        [
            limits,
            "",
            "Scores concern subject assignment under distinct destination filenames. The manifests cannot reproduce all CLI inputs. Counts of constructed cases do not estimate frequency. Reversed orders in the tables test sensitivity and do not add incidents.",
            "",
            "The [summary](summary.csv) includes the pinned PR control. Each `with_` column counts rows with a nonzero value in that scenario and order. A row represents one draft or one constructed sequence.",
            "",
        ]
    )
    # Match Snapper's semantic line breaks without a formatter dependency at replay.
    import re

    lines = [
        re.sub(r"\. (?=[A-Z])", ".\n", line) if not line.startswith("|") else line
        for line in lines
    ]
    (out / "README.md").write_text("\n".join(lines))


def overview(root):
    out = root / "overview"
    out.mkdir(exist_ok=True, parents=True)
    base = root / "public-drafts.csv"
    returns = root / "returning-subjects"
    reconcile = returns / "reconciliation.csv"
    counts = returns / "counts.csv"
    rows = {r["dandiset"]: r for r in read(reconcile)}
    trials = {
        r["dandiset"]: r
        for r in read(counts)
        if r["scenario"] == "recording"
        and r["order"] == "primary"
        and r["policy"] == "proposal"
    }
    groups = defaultdict(Counter)
    membership = []
    for r in read(base):
        i = r["dandiset"]
        flags = tuple(
            int(int(r[k]) > 0)
            for k in (
                "nwb",
                "hint",
                "root_batch_reject",
                "collision_orders",
                "repeat_folder",
            )
        )
        a = rows.get(i, {})
        if int(a.get("candidates", 0)) != int(r["repeat_folder"]):
            raise ValueError(f"Candidate mismatch in {i}")
        values = [
            1,
            int(r["multiple_ids"]),
            int(r["repeat_folder"]),
            int(a.get("trials", 0)),
            int(a.get("candidate_new_blocks", 0)),
            int(a.get("candidate_splits", 0)),
            int(a.get("session_blocks", 0)),
            int(trials.get(i, {}).get("newly_blocked", 0)),
        ]
        membership.append([i, *flags, *values])
        groups[flags].update(dict(enumerate(values)))
    columns = "has_nwb hint root_collision shared_collision repeat drafts mixed_folders candidates trials candidate_blocked candidate_split session_blocked newly_blocked"
    write_csv(out / "membership.csv", "dandiset " + columns, membership)
    write_csv(
        out / "overlap.csv",
        columns,
        ([*k, *(v[j] for j in range(len(values)))] for k, v in sorted(groups.items())),
    )
    record(
        out,
        "report",
        [base, counts, reconcile],
        [out / "overlap.csv", out / "membership.csv"],
        ["audit/report.py"],
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path("results"))
    p.add_argument("--workflow", choices=WORKFLOWS)
    args = p.parse_args()
    for name in [args.workflow] if args.workflow else WORKFLOWS:
        interpret(name, args.root / name)
    if not args.workflow:
        overview(args.root)
        from lookup.report import report as lookups
        from bench.report import report as benchmark
        from experiments.check import check, summary

        lookups(args.root / "lookup")
        benchmark(args.root / "benchmark")
        controls = args.root / "experiments"
        (controls / "README.md").write_text(summary(check(controls)))
    print("Rebuilt reports from tables under", args.root)


if __name__ == "__main__":
    main()
