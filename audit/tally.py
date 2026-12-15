"""Paired per-draft counts. No path or participant keys are exported."""

from collections import Counter, defaultdict
from typing import NamedTuple

from .model import POLICIES
from lookup import STRATEGIES, restore


class Result(NamedTuple):
    outcome: str
    reason: str = ""
    files: int = 0
    available: int = 0
    folder: int = 0
    check: str = ""


OUTCOMES = "reuse separate refused grouped split mixed blocked unknown skipped"
COUNTS = (
    "trials incoming folders "
    + OUTCOMES
    + " evidence alias case missing conflict newly_blocked prevent_group unresolved"
    " blocked_folders grouped_folders reuse_folders prior_mixed ranked tied case_risk"
    " unrelated_block attempted checked file_checks"
).split()


class Tally:
    def __init__(self, scenario=None):
        self.scenario = scenario
        self.counts = defaultdict(Counter)
        self.folders = defaultdict(set)
        self.transitions = Counter()
        self.snapshot = Counter()
        self.lookup = defaultdict(Counter)
        self.details = []

    def include(self, name):
        return not self.scenario or name == self.scenario

    def trial(
        self,
        i,
        name,
        order,
        anchor,
        results,
        *,
        incoming=1,
        mixed=False,
        ranked=False,
        tied=False,
        case_risk=False,
    ):
        release, _, proposal, full, _ = results
        self.transitions[(i, name, order, *(r.outcome for r in results))] += 1
        for policy, result in zip(POLICIES, results, strict=True):
            key = i, name, order, policy
            count = self.counts[key]
            count["trials"] += 1
            count["incoming"] += incoming
            count[result.outcome] += 1
            if result.reason:
                count[result.reason] += 1
            count["newly_blocked"] += (
                release.outcome == "reuse" and result.outcome == "blocked"
            )
            count["prevent_group"] += (
                release.outcome == "grouped"
                and result.outcome in ("refused", "separate", "blocked")
            )
            count["unresolved"] += result.outcome in (
                "mixed",
                "unknown",
            ) or result.reason in ("evidence", "missing", "alias")
            count["prior_mixed"] += mixed
            count["ranked"] += ranked
            count["tied"] += tied
            count["case_risk"] += case_risk and policy == "release"
            count["unrelated_block"] += result.reason == "unrelated"
            count["attempted"] += result.outcome != "skipped"
            if policy in ("complete", "check-all") and result.outcome == "reuse":
                count["checked"] += bool(result.files)
                count["file_checks"] += result.files
            self.folders[key, "folders"].add(anchor)
            self.folders[key, result.outcome + "_folders"].add(result.folder or anchor)
        if release.outcome == "reuse" and proposal.reason == "evidence":
            eligible = int(full.outcome == "reuse")
            self.snapshot[
                i,
                name,
                order,
                proposal.files,
                eligible,
                proposal.available,
                proposal.check,
            ] += 1
            for strategy in STRATEGIES:
                counts = self.lookup[name, order, strategy]
                counts["blocked"] += 1
                counts["recovered"] += eligible * restore(proposal.files, strategy)

    def rows(self):
        for key, c in sorted(self.counts.items()):
            yield [
                *key,
                *(
                    len(self.folders[key, k]) if k.endswith("folders") else c[k]
                    for k in COUNTS
                ),
            ]
