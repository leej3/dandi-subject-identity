"""Check local trial outputs and rebuild a paired comparison from saved CSVs."""

import argparse
from collections import Counter
import csv
import io
import json
from pathlib import Path

from experiments.cases import CASES
from experiments.support import ROOT, RELEASE, BASE, digest
from followup.pin import DIFF
from . import WORKFLOWS, ARMS

RESULTS = ROOT / "followup/results/trials"
PREVIOUS = ROOT / "results/experiments"


def read(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def classify(name):
    case = CASES[name]
    if name == "plain-mismatch":
        return "deferred"
    if not case.prior or not any(
        any(not x.isalnum() for x in folder) for folder, _, _ in case.prior
    ):
        return "control"
    if name == "mixed-unrelated":
        return "control"
    if any(
        len({sub for f, sub, _ in case.prior if f == folder}) > 1
        for folder, _, _ in case.prior
    ):
        return "mixed"
    return "repeat" if case.prior[0][1] == case.incoming[0][0] else "distinct"


def paired(rows):
    prior = {
        r["case"]: r for r in read(PREVIOUS / "cli.csv") if r["policy"] == "proposal"
    }
    current = {(r["policy"], r["case"]): r for r in rows["cli"]}
    for name, case in CASES.items():
        scope = classify(name)

        def decision(r):
            if r["exit"] == "1":
                return r["reason"]
            if scope in ("repeat", "distinct", "mixed"):
                matched = {
                    sub for folder, sub, _ in case.prior if folder == r["placement"]
                }
                if not matched:
                    return "split" if scope == "repeat" else "separate"
                if len(matched) > 1:
                    return "mixed"
                return "reuse" if case.incoming[0][0] in matched else "wrong"
            return "accepted"

        yield dict(
            case=name,
            scope=scope,
            previous=decision(prior[name]),
            **{arm: decision(current[arm, name]) for arm in ARMS},
        )


def paired_csv(rows):
    buf = io.StringIO()
    items = list(paired(rows))
    w = csv.DictWriter(buf, fieldnames=list(items[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(items)
    return buf.getvalue()


def verify_controls(rows):
    cli = rows["cli"]
    assert Counter((r["policy"], r["case"]) for r in cli) == Counter(
        (p, k) for p in ARMS for k in CASES
    )
    baseline = {(r["policy"], r["case"]): r for r in read(PREVIOUS / "cli.csv")}
    for r in cli:
        assert r["connections"] == "0" and r["priors_preserved"] == "1"
        old = baseline["release" if r["policy"] == "release" else "proposal", r["case"]]
        if r["policy"] != "release" and classify(r["case"]) == "repeat":
            assert r["exit"] == "0" and r["new_files"] == "1"
        else:
            assert all(
                r[k] == old[k] for k in ("reason", "exit", "placement", "new_files")
            ), r
    for row in paired(rows):
        assert row["default"] == row["opt-in"]
        if row["scope"] == "repeat":
            assert row["default"] == "reuse", row
        if row["scope"] in ("distinct", "mixed"):
            assert row["default"] == "subject_id", row
    previous_names = {
        (r["kind"], r["plan"]): r
        for r in read(PREVIOUS / "defaults.csv")
        if r["policy"] == "proposal"
    }
    assert len(rows["defaults"]) == 12
    assert previous_names["ambiguous", "separate"]["reason"] == "subject_id"
    for r in rows["defaults"]:
        assert (r["exit"], r["reason"], r["files"]) == (
            ("1", "already exist", "1") if r["plan"] == "separate" else ("0", "ok", "2")
        )
    old = {
        (r["state"], r["mode"]): r
        for r in read(PREVIOUS / "cache.csv")
        if r["policy"] == "proposal"
    }
    for arm in ("default", "opt-in"):
        current = [r for r in rows["cache"] if r["arm"] == arm]
        assert Counter((r["state"], r["mode"]) for r in current) == Counter(old.keys())
        for r in current:
            state = r["state"]
            assert r["hit"] == old[state, r["mode"]]["hit"]
            assert int(r["attempts"]) == int(arm == "opt-in" and state == "annex")
            assert int(r["exit"]) == int(
                state in ("changed", "different", "empty", "annex")
            )
            if state not in ("annex", "partial", "empty"):
                assert (r["old_opens"] == "0") == bool(int(r["hit"]))
    rows["previous_cache"] = old


def check(tables=RESULTS):
    meta = json.loads((tables / "provenance.json").read_text())
    assert meta["release"] == RELEASE and meta["proposal"]["base"] == BASE
    assert meta["proposal"]["diff_sha256"] == DIFF
    for name, sha in meta["code_and_references"].items():
        if digest(ROOT / name) != sha:
            raise ValueError(f"Source or reference changed: {name}")
    rows = {}
    for name, sha in meta["output_sha256"].items():
        if digest(tables / name) != sha:
            raise ValueError(f"Trial table changed: {name}")
        rows[Path(name).stem] = read(tables / name)
    for name in ("cache", "scenarios", "defaults"):
        for r in rows.get(name, []):
            assert r["connections"] == "0" and r["preserved"] == "1"
            if r["exit"] == "1":
                assert r["added"] == "0"
            if name != "cache":
                assert r["attempts"] == "0"
    if tuple(meta["workflows"]) == WORKFLOWS:
        verify_controls(rows)
    for workflow in meta["workflows"]:
        selected = [r for r in rows["scenarios"] if r["workflow"] == workflow]
        assert {r["arm"] for r in selected} == set(ARMS)
        by_arm = {
            arm: {(r["case"], r["step"]): r for r in selected if r["arm"] == arm}
            for arm in ARMS
        }
        revised = by_arm["default"]
        assert revised.keys() == by_arm["opt-in"].keys()
        for key, r in revised.items():
            assert all(
                r[k] == by_arm["opt-in"][key][k]
                for k in ("exit", "reason", "placement", "files")
            )
            assert r["wrong_folder"] == "0" and r["split"] == "0"
        if workflow == "existing-layouts":
            assert revised["legacy", "inspect"]["hints"] == "2"
            assert revised["mismatch", "inspect"]["warnings"] == "1"
            assert revised["mixed", "scratch"]["exit"] == "1"
        if workflow == "returning-subjects":
            for label in ("legacy", "plus"):
                for kind in ("recording", "session", "new-session"):
                    key = f"{kind}-{label}"
                    trial = revised[key, "incoming"]
                    assert trial["exit"] == "0" and trial["added"] == trial["incoming"]
                    assert trial["placement"] == revised[key, "full"]["placement"]
            for name in (
                "mixed-priors",
                "partial-visible",
                "unreadable",
                "conflicting-batch",
                "different-session",
            ):
                assert revised[name, "incoming"]["exit"] == "1"
            assert (
                revised["different-session-legacy", "incoming"]["session_clash"] == "1"
            )
            assert revised["ambiguous-session", "incoming"]["exit"] == "0"
            for name in ("partial-omission", "absent-folder"):
                assert revised[name, "incoming"]["hidden_conflict"] == "1"
        if workflow == "new-subjects":
            for name in ("legacy-collision", "plus-collision"):
                assert revised[name, "first"]["exit"] == "1"
            for name in ("unrelated-mixed", "unrelated-unreadable"):
                assert all(revised[name, k]["exit"] == "0" for k in ("first", "later"))
        if workflow == "new-dandisets":
            for suffix in ("", "-reverse"):
                seq = "ordinary" + suffix
                assert (
                    ",".join(revised[seq, str(i)]["placement"] for i in range(1, 6))
                    == revised[seq, "batch"]["placement"]
                )
                assert revised["collision" + suffix, "batch"]["exit"] == "1"
                assert all(row["mixed"] == "0" for row in revised.values())
    return rows


def summary(rows):
    lines = [
        "# Does the revised organizer verify ambiguous labels?",
        "",
        "These are synthetic CLI trials.\nEach comparison uses the same inputs across policies.",
        "The default and offline `--archive-lookup` runs agreed on placement and refusal.",
        "No successful addition changed an earlier recording.\nNo refusal wrote a new one.",
        "",
    ]
    if "cli" in rows:
        pairs = list(paired(rows))
        lines += [
            "## Which earlier decisions changed?",
            "",
            "The [paired cases](paired.csv) compare earlier and revised outcomes for the same [37 controls](cli.csv).",
            "The table counts ambiguous labels only.\nIt distinguishes newly grouping different IDs from adding to an already mixed folder.",
            "",
            "| Input | Trials | Released CLI | Previous proposal | Revised default | Revised opt-in |",
            "| --- | ---: | --- | --- | --- | --- |",
        ]
        for label, scope in [
            ("Same ID", "repeat"),
            ("Different ID", "distinct"),
            ("Already mixed", "mixed"),
        ]:
            group = [r for r in pairs if r["scope"] == scope]

            def describe(key):
                return ", ".join(
                    f"{n} {k.replace('subject_id', 'refused')}"
                    for k, n in sorted(Counter(r[key] for r in group).items())
                )

            lines.append(
                "| "
                + " | ".join(
                    [
                        label,
                        str(len(group)),
                        *(
                            describe(k)
                            for k in ("release", "previous", "default", "opt-in")
                        ),
                    ]
                )
                + " |"
            )
        trials = [r for r in rows["cache"] if r["arm"] == "default"]
        recovered = [
            r
            for r in trials
            if r["exit"] == "0"
            and rows["previous_cache"][r["state"], r["mode"]]["exit"] == "1"
        ]
        hits = sum(int(r["hit"]) for r in recovered)
        lines += [
            "",
            "The revised code accepted seven previously refused repeats and kept all earlier successes.",
            "The plain-label mismatch remains a regression control outside this comparison.",
            "In [default naming trials](defaults.csv), a second session still failed when the first and second files targeted the same name.",
            "The failure for an ambiguous ID changed from a subject refusal to a destination conflict.",
            "",
            "## Where did the evidence come from?",
            "",
            f"In the [fresh-process trials](cache.csv), {len(recovered)} of {len(trials)} conditions changed from refusal to successful reuse.",
            f"The cache supplied {hits} of these matches without reopening the NWB.\nThe other {len(recovered) - hits} required local reads.",
            "Changed files and a contradictory cached ID led to refusals.",
            "Only the opt-in run attempted a request for the dropped annex object.\nWe intercepted it before transmission, and the organizer refused the addition.",
            "",
        ]
    lines += [
        "## What happened in each workflow?",
        "",
        "[Detailed trials](scenarios.csv) include forward and reverse orders where relevant.",
        "",
    ]
    messages = {
        "existing-layouts": "Inspecting the five existing files left them in place. Four received naming hints and one received a mismatch warning. A fresh batch stopped on the two mixed IDs.",
        "returning-subjects": "All six recording, session and new-session trials reused the intended folder when given only the incoming files. Supplying the earlier file gave the same placement. A visible broken link, an unreadable recording and conflicting evidence each stopped the addition. Hiding a conflicting file or its entire folder let both additions proceed. Each would overlap a different recorded ID in the complete tree. The same subject also had two session IDs that differed by punctuation. The organizer refused the second session under the plus spelling and accepted it under the older hyphen spelling. This session conflict did not mix subjects.",
        "new-subjects": "Both deliberate collisions stopped. The unrelated additions and their repeats succeeded despite a pre-existing mixed folder or an unreadable file elsewhere.",
        "new-dandisets": "The five ordinary additions agreed with a fresh batch in both orders. A different ID colliding with the first stopped before writing in either order. The combined conflicting batch also failed.",
    }
    for w in dict.fromkeys(r["workflow"] for r in rows["scenarios"]):
        title = w.replace("-", " ").capitalize().replace("dandisets", "Dandisets")
        lines.extend(
            ["### " + title, "", *messages[w].replace(". ", ".\n").splitlines(), ""]
        )
    lines += [
        "These are tests of specific failure modes.\nRates across the constructed cases do not estimate user impact.",
        "See the [methods](../../trials/README.md) and [run record](provenance.json).",
        "",
    ]
    return "\n".join(lines)


def write_reports(out, rows):
    if "cli" in rows:
        (out / "paired.csv").write_text(paired_csv(rows))
    (out / "README.md").write_text(summary(rows))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--tables", type=Path, default=RESULTS)
    p.add_argument("--report", action="store_true")
    args = p.parse_args()
    rows = check(args.tables)
    if args.report:
        write_reports(args.tables, rows)
    assert (args.tables / "README.md").read_text() == summary(rows)
    if "cli" in rows:
        assert (args.tables / "paired.csv").read_text() == paired_csv(rows)
    print("Verified follow-up trials and interpretation")


if __name__ == "__main__":
    main()
