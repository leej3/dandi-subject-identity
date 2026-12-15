"""Verify the saved CLI evidence and rebuild its short interpretation offline."""

import argparse
from collections import Counter
import csv
import json
from pathlib import Path

from .cases import CASES
from .support import BASE, DIFF, ORGANIZE, RELEASE, ROOT, UNTRACKED, digest

RESULTS = ROOT / "results/experiments"
POLICIES = ("release", "pr", "proposal")


def check(tables=RESULTS):
    meta = json.loads((tables / "provenance.json").read_text())
    assert meta["pr"] == meta["proposal_base"] == meta["refs"]["pr_head"] == BASE
    assert meta["refs"]["release_commit"] == RELEASE
    assert meta["release_revision"] == RELEASE and meta["diff_sha256"] == DIFF
    assert meta["cli_sha256"]["proposal"] == ORGANIZE
    assert meta["untracked_sha256"] == UNTRACKED
    for name, sha in meta["code_sha256"].items():
        if digest(ROOT / name) != sha:
            raise ValueError(f"Validation source changed since capture: {name}")
    rows = {}
    for name, sha in meta["output_sha256"].items():
        path = tables / name
        if digest(path) != sha:
            raise ValueError(f"Saved measurements changed: {path}")
        with path.open(newline="") as f:
            rows[path.stem] = list(csv.DictReader(f))

    cases = set(meta["cases"])
    if tables.resolve() == RESULTS:
        assert cases == set(CASES)
    assert Counter((r["policy"], r["case"]) for r in rows["cli"]) == Counter(
        (p, name) for p in POLICIES for name in cases
    )
    for r in rows["cli"]:
        case = CASES[r["case"]]
        expected = case.expected[POLICIES.index(r["policy"])]
        if not meta["case_sensitive"] and r["policy"] == "release":
            expected = expected.replace("mice", "Mice")
        assert r["placement"] == expected, r
        assert int(r["exit"]) == (expected == "reject")
        assert r["priors_preserved"] == "1" and r["connections"] == "0"
        if expected == "reject":
            assert r["new_files"] == "0" and r["reason"] != "ok"
        else:
            assert int(r["new_files"]) >= len(case.incoming)
        if not case.include_prior:
            assert not int(r["old_hdf5"])

    assert len(rows["cache"]) == 58
    for r in rows["cache"]:
        assert all(
            r[k] == "0"
            for k in (
                "peek_opens",
                "cli_old_opens",
                "cli_old_hdf5",
                "cli_connections",
                "getter_connections",
            )
        )
        assert (r["hit"] == "1") == (r["getter_opens"] == r["getter_hdf5"] == "0")
        if r["state"] == "different":
            assert r["cache_resolution"] == "conflict"
        if r["state"] in ("partial", "annex", "empty", "changed", "cold"):
            assert r["cache_resolution"] == "missing"
        if r["policy"] == "proposal" and r["state"] != "partial":
            assert r["exit"] == "1" and r["folder"] == "reject"
    assert len(rows["defaults"]) == len(POLICIES) * 4
    for r in rows["defaults"]:
        assert (r["exit"], r["files"], r["session_labels"]) == (
            ("0", "2", "2") if r["plan"] == "batch" else ("1", "1", "0")
        )
    return rows


def summary(rows):
    decisions = [
        "| Control | Accepted | Subject refusal | Session refusal | File already exists |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for policy, label in zip(
        POLICIES, ("0.85.0", "PR at `7ef60307`", "Local proposal")
    ):
        counts = Counter(r["reason"] for r in rows["cli"] if r["policy"] == policy)
        values = [
            str(counts[k]) for k in ("ok", "subject_id", "session_id", "already exist")
        ]
        decisions.append("| " + " | ".join([label, *values]) + " |")
    if {r["case"] for r in rows["cli"]} == set(CASES):
        decisions.extend(
            [
                "",
                "In both synthetic Dandiset patterns, the released CLI grouped distinct IDs in either arrival order.",
                "The proposal stopped all four additions before writing.",
                "It also blocked a genuine repeat under a hyphenated label until we supplied the earlier file.",
                "An ordinary alphanumeric label hid a conflicting ID from all three controls.",
            ]
        )
    proposal = [r for r in rows["cache"] if r["policy"] == "proposal"]

    def hit_rate(state):
        subset = [r for r in proposal if r["state"] == state]
        assert len(subset) == 4
        return f"{sum(int(r['hit']) for r in subset)}/{len(subset)}"

    hits = (
        ", ".join(
            r["mode"] for r in proposal if r["state"] == "normal" and int(r["hit"])
        )
        or "none"
    )
    (auto,) = [r for r in proposal if r["state"] == "default"]
    rates = [hit_rate(k) for k in ("normal", "primed", "changed", "transfer")]
    opens = sorted(
        {
            int(r["getter_opens"])
            for r in proposal
            if r["getter"] == "correct" and not int(r["hit"])
        }
    )
    return f"""# What the CLI actually did

The [CLI trials](cli.csv) compare {len(rows["cli"]) // 3} synthetic cases per control.
Each passed its expected exit and placement checks.
No trial changed an earlier NWB file or added one after a refusal.
These deliberately selected cases test behavior and cannot estimate prevalence.

{chr(10).join(decisions)}

The [default naming trials](defaults.csv) explain why these counts depend on the command.
When we added two sessions for the same ordinary ID one at a time, every control omitted the session label and refused the second copy because the path existed.
Together the same inputs produced two files with session labels.
The main trials explicitly require the session field.

## Does normal organization populate a useful cache?

The [cache trials](cache.csv) used a new process for the second invocation.
- A separate probe found cached metadata for the proposal in {rates[0]} explicit modes after ordinary organization ({hits}).
- Automatic mode selected {auto["effective_mode"]} here and {"found" if int(auto["hit"]) else "missed"} the cached record.
- After deliberate priming at the organized path, {rates[1]} modes gave hits, yet the CLI still refused all four repeats.
- After changing the content, {rates[2]} modes gave hits.

A primed conflicting ID was detectable, so a hit alone cannot authorize reuse.

A separate version-change test recovered {rates[3]} primed release entries with the staged proposal.
These builds have different cache tokens.
On readable misses the ordinary metadata getter made {" or ".join(map(str, opens))} NWB open attempts per file.
The cache-only probe made none.
A visible unavailable annex link blocked reuse, while omitting the folder entirely left nothing for the proposal to check.

See the [methods](../../experiments/README.md) and [run record](provenance.json).
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tables", type=Path, default=RESULTS)
    parser.add_argument("--report", action="store_true")
    args = parser.parse_args()
    rows = check(args.tables)
    path = args.tables / "README.md"
    if args.report:
        path.write_text(summary(rows))
    elif path.read_text() != summary(rows):
        raise ValueError("CLI summary differs from saved tables")
    print(
        "Verified",
        len(rows["cli"]),
        "CLI trials,",
        len(rows["defaults"]),
        "default naming plans and",
        len(rows["cache"]),
        "cache trials",
    )


if __name__ == "__main__":
    main()
