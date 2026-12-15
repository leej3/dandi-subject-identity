"""Render the lookup interpretation using saved aggregate tables alone."""

import argparse
import csv
from pathlib import Path
from statistics import median

LABEL = {
    "recording": "One recording",
    "session": "Whole session",
    "new-session": "New session",
}


def report(directory):
    def read(table):
        with (directory / (table + ".csv")).open(newline="") as f:
            return list(csv.DictReader(f))

    scenarios = {}
    for row in read("sensitivity"):
        if (float(row["cache"]), float(row["archive"]), float(row["local"])) == (
            0.5,
            0.5,
            0.9,
        ):
            if row["unit"] == "recording" and float(row["overlap"]) == 0.25:
                scenarios.setdefault(row["scenario"], {})[row["strategy"]] = row
    snapshot = {
        row["scenario"]: row
        for row in read("snapshot")
        if row["unit"] == "recording" and float(row["cache"]) == 0.5
    }
    thresholds = {
        (r["scenario"], r["unit"]): r["required_coverage"]
        for r in read("thresholds")
        if float(r["target"]) == 0.9
    }
    drafts = read("drafts")
    lines = [
        "# How many repeat additions could a lookup restore?",
        "",
        "Every relevant recording must have a matching subject ID, session ID or both, depending on which labels the proposal needs to verify.",
        "A single unresolved recording stops the addition.",
        "These are cases where the release reused the right folder and the proposal blocked reuse for lack of evidence.",
        "Each row uses one ordering of a separate scenario.",
        "The same folder can contribute to several rows.",
        "",
        "## How much evidence exists in the snapshot?",
        "",
        "This optimistic calculation assumes the earlier files had already been uploaded, their metadata was reliable and the user could verify each digest independently.",
        "The snapshot cannot establish any of those conditions at the time of an addition.",
        "We require one participant identifier and a SHA-256 digest for every earlier file.",
        "When the organizer also needs a session check, the archive must supply the matching session identifier.",
        "",
        "| Input | Blocked for evidence | Earlier files with both fields | Restored using participant IDs | Restored including session checks | Still blocked | Complete evidence restores |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for name, s in snapshot.items():
        n = int(s["blocked"])
        m = int(s["archive_alone"])
        eligible = int(scenarios[name]["complete"]["eligible"])
        lines.append(
            f'| {LABEL[name]} | {n:,} | {int(s["archive_fields"]):,} / {int(s["earlier_files"]):,} | {int(s["participant_only"]):,} | {m:,} | {n-m:,} | {eligible:,} |'
        )
    for name, s in snapshot.items():
        excluded = sum(int(r["excluded"]) for r in drafts if r["scenario"] == name)
        if excluded:
            total = int(s["blocked"]) + excluded
            lines.extend(
                [
                    "",
                    f"The “{LABEL[name]}” scenario has {total:,} new blocks in all.",
                    f"The table excludes {excluded:,} where the organizer refused for a reason other than missing evidence.",
                    f"Even with complete metadata, those {excluded:,} additions would still be blocked.",
                ]
            )
        if int(s["needs_session"]):
            lines.extend(
                [
                    "",
                    f'In the “{LABEL[name]}” scenario, {int(s["needs_session"]):,} additions need session evidence.',
                    f'With a cache that independently covers half the files and this optimistic archive, the expected count for that scenario rises from {float(s["cache_alone"]):,.1f} with the cache alone to {float(s["cache_then_archive"]):,.1f}.',
                    "The archive cannot help if the files had yet to be uploaded or their content cannot be verified.",
                ]
            )
    lines += [
        "",
        "The [per-Dandiset comparison](drafts.csv) counts each draft once per scenario.",
        "It uses the same optimistic archive assumption, including session checks.",
        "",
        "| Input | Drafts with blocks | At least one restored | All restored | At least one still blocked |",
        "| --- | --- | --- | --- | --- |",
    ]
    for name in scenarios:
        selected = [r for r in drafts if r["scenario"] == name and int(r["blocked"])]
        some = sum(int(r["archive"]) > 0 for r in selected)
        all_restored = sum(int(r["still_blocked"]) == 0 for r in selected)
        lines.append(
            f"| {LABEL[name]} | {len(selected):,} | {some:,} | {all_restored:,} | {len(selected)-all_restored:,} |"
        )
    lines.extend(
        [
            "",
            "## What if only some recordings have evidence?",
            "",
            "Suppose the cache covers 50% of earlier files, the archive covers 50% and direct local reads cover 90%, all independently.",
            "The table gives expected correct reuses to one decimal place, using the same newly blocked cases as above.",
            "The cache and archive each cover the same fraction in this example, so either one alone gives the same expectation.",
            "These assumptions illustrate sensitivity and do not estimate real hit rates.",
            "",
            "| Input | Input alone | Cache alone | Local alone | Archive alone | Cache then archive | Extra from archive after cache | Cache then local then archive |",
            "| --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
    )
    for name, group in scenarios.items():

        def value(strategy, key="expected_reuse"):
            return float(group[strategy][key])

        row = [
            value(k) for k in ("input", "cache", "local", "archive", "cache-archive")
        ]
        row += [
            value("cache-archive", "archive_increment"),
            value("cache-local-archive"),
        ]
        lines.append(
            "| " + LABEL[name] + " | " + " | ".join(f"{v:,.1f}" for v in row) + " |"
        )
    lines += [
        "",
        "When the cache and archive cover exactly the same files, a second lookup restores zero additional cases.",
        "If their halves never overlap, using both reaches the complete evidence ceiling.",
        "If each source covers half the folders in full, independently, the two together recover 75% of eligible cases regardless of folder size.",
        "",
        "## What would it take to restore 90%?",
        "",
        "| Input | Independent file coverage required | Whole folder coverage required |",
        "| --- | --- | --- |",
    ]
    for name in scenarios:
        row = []
        for unit in ("recording", "folder"):
            ratio = thresholds[name, unit]
            row.append(f"{float(ratio):.2%}" if ratio else "Unavailable")
        lines.append(f"| {LABEL[name]} | {row[0]} | {row[1]} |")

    api = read("api")
    calls = sum(int(r["calls"]) for r in api)
    paired = sum(r["observed"] == r["expected"] for r in api)
    low = min(float(r["fastest_page_ms"]) for r in api)
    high = max(float(r["slowest_page_ms"]) for r in api)
    lines.extend(
        [
            "",
            "## How much did the live sample cost?",
            "",
            f"Replaying a separate metadata probe reproduced the expected identity decisions for {paired} of {len(api)} query plans.",
            "Each plan checked two target recordings.",
            "We selected three pairs that shared an ID and one pair with different IDs.",
            f"The {calls} live requests took {low:.0f}–{high:.0f} ms each with fresh HTTPS connections.",
            "The recorded times exclude the one-second pauses between calls.",
            "",
            "| Request plan | Pairs | Correct target IDs | Calls | Body bytes | Median live time per pair |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
    )
    for kind, label in [
        ("single", "One query per path"),
        ("batch", "One query per folder"),
    ]:
        rows = [r for r in api if r["request"] == kind]

        def total(key):
            return sum(int(r[key]) for r in rows)

        ms = median(float(r["live_ms"]) for r in rows)
        lines.append(
            f'| {label} | {len(rows)} | {total("matching_targets")} / {total("targets")} | {total("calls")} | {total("body_bytes"):,} | {ms:.1f} ms |'
        )
    lines.extend(
        [
            "",
            "We forced pagination on one folder query and tested another on a mixed folder containing more than the two target assets.",
            "This small fixed-order sample does not estimate tail latency or archive coverage.",
            "An archive lookup also needs a trusted local digest, which can be expensive to compute from scratch.",
            "",
            "Start with verified local evidence.",
            "If the cache getter opens an old file on a miss, count that operation as a local read.",
            "Ask the user for the missing originals or clarification if evidence runs out or conflicts.",
            "Use a matching archive record only when the earlier upload and content can be verified.",
            "",
            "See the [methods](../../lookup/README.md), [coverage scenarios](sensitivity.csv), [coverage thresholds](thresholds.csv), [snapshot estimates](snapshot.csv) and [API measurements](api.csv).",
        ]
    )
    (directory / "README.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path, nargs="?", default=Path("results/lookup"))
    report(p.parse_args().directory)
