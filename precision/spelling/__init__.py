"""Count when two IDs share a label, independently of the folder they occupy."""

from collections import Counter, defaultdict
from itertools import combinations
from math import comb
from typing import NamedTuple


class Label(NamedTuple):
    plus: int
    legacy: int
    lower: int
    literal_plus: int


def pairs(groups):
    return {p for g in groups.values() for p in combinations(sorted(g), 2)}


def compare(draft):
    """Compare one draft. Tokens, pair keys and sets never cross draft boundaries."""
    labels = [Label(*row) for row in draft["labels"]]
    files, locations = Counter(), Counter()
    occupants = defaultdict(set)
    for subject, _, folder, *_ in draft["records"]:
        if subject and folder:
            occupants[folder].add(subject)
            locations[folder] += 1
            files[subject] += 1

    shared = pairs(occupants)
    mixed = [f for f in occupants if len(occupants[f]) > 1]
    inventory = dict(
        ids=len(files),
        nwbs=files.total(),
        possible_pairs=comb(len(files), 2),
        mixed_folders=len(mixed),
        mixed_folder_nwbs=sum(locations[f] for f in mixed),
        shared_pairs=len(shared),
    )

    def conflicts(rule):
        exact, lower = defaultdict(set), defaultdict(set)
        for subject in files:
            label = getattr(labels[subject], rule)
            exact[label].add(subject)
            lower[labels[label].lower].add(subject)
        exact_pairs = pairs(exact)
        inventory[rule + "_exact_pairs"] = len(exact_pairs)
        inventory[rule + "_lower_groups"] = sum(len(g) > 1 for g in lower.values())
        return exact_pairs, pairs(lower)

    legacy = conflicts("legacy")
    plus = conflicts("plus")

    def count(group):
        ids = {subject for pair in group for subject in pair}
        return Counter(
            pairs=len(group),
            ids=len(ids),
            nwbs=sum(files[k] for k in ids),
            shared_pairs=len(group & shared),
            separate_pairs=len(group - shared),
            one_literal_plus=sum(
                labels[a].literal_plus != labels[b].literal_plus for a, b in group
            ),
        )

    summary = {("observed", "same_folder"): count(shared)}
    for mode, old, new in zip(("exact", "lower"), legacy, plus, strict=True):
        for outcome, group in (
            ("legacy", old),
            ("plus", new),
            ("both", old & new),
            ("only_legacy", old - new),
            ("only_plus", new - old),
        ):
            summary[mode, outcome] = count(group)

    def relation(pair, groups):
        if pair in groups[0]:
            return "exact"
        return "case_only" if pair in groups[1] else "distinct"

    # Pairs outside this union have distinct labels and no shared folder.
    transitions = defaultdict(set)
    for pair in shared | legacy[1] | plus[1]:
        placement = "shared" if pair in shared else "separate"
        transitions[relation(pair, legacy), relation(pair, plus), placement].add(pair)
    return inventory, summary, {k: count(g) for k, g in transitions.items()}
