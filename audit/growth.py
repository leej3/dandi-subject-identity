"""Start with no labels, add recordings separately and compare one batch."""

from .model import Label, Layout, POLICIES, batch
from .new import Tree
from .prepare import Tokens

COLUMNS = "dandiset scenario order policy files subjects folders rejected subject_clashes grouped_folders incremental_folders written consistent"


def sequence(i, case, labels, ids, sessions, tally):
    stages = ("first", "repeat", "session")
    if not ids or not any(
        tally.include(case + "-" + stage) for stage in (*stages, "batch")
    ):
        return
    for order, subjects in (("primary", ids), ("reverse", ids[::-1])):
        trees = [Tree(policy, Layout(labels), {}) for policy in POLICIES]
        stream = []
        for n, stage in enumerate(stages):
            for j, sub in enumerate(subjects):
                session = sessions[int(n == 2)]
                stream.append((sub, session))
                old = labels[sub].legacy
                layout = trees[0].layout
                risk = bool(layout.folded.get((0, labels[old].fold), set()) - {old})
                results = [tree.put(sub, session, (n, j), bool(n)) for tree in trees]
                if tally.include(case + "-" + stage):
                    tally.trial(
                        i, case + "-" + stage, order, sub, results, case_risk=risk
                    )
        if not tally.include(case + "-batch"):
            continue
        for tree in trees:
            written = len(tree.records)
            decisions, errors, clashes, _ = batch(Layout(labels), stream, tree.policy)
            together = {d.folder for d in decisions}
            incremental = {r.folder for r in tree.records.values()}
            consistent = (
                not errors
                and written == len(stream)
                and all(
                    r.folder == d.folder
                    for r, d in zip(tree.records.values(), decisions)
                )
            )
            if any(
                (tree.records[k].folder, tree.records[k].ses_label) != address[:2]
                for address, k in tree.generated.items()
            ):
                raise AssertionError("Earlier placement changed")
            tally.details.append(
                [
                    i,
                    case + "-batch",
                    order,
                    tree.policy,
                    len(stream),
                    len(ids),
                    0 if errors else len(together),
                    int(bool(errors)),
                    clashes,
                    0 if errors else clashes,
                    len(incremental),
                    written,
                    int(consistent),
                ]
            )


def run(i, draft, tally):
    labels = [Label(*item) for item in draft["labels"]]
    ids = list(dict.fromkeys(r[0] for r in draft["records"] if r[0]))
    # Ordinary sequences exclude *both* members of any normalized conflict.
    from collections import Counter

    def keys(s):
        return [labels[v].fold for v in (labels[s].legacy, labels[s].plus)]

    totals = Counter(k for s in ids for k in set(keys(s)))
    ordinary = [s for s in ids if all(totals[k] == 1 for k in keys(s))]
    sequence(i, "ordinary", labels, ordinary, draft["sessions"], tally)


def synthetic(cases, tally):
    for case, values in cases.items():
        if (
            not values
            or len(set(values)) != len(values)
            or not all(isinstance(v, str) and v for v in values)
        ):
            raise ValueError("Each case needs distinct, nonempty invented IDs")
        token = Tokens()
        ids = [token(v) for v in values]
        sessions = [token("Day1"), token("Day2")]
        sequence(
            "synthetic",
            "test-" + case,
            [Label(*v) for v in token.labels()],
            ids,
            sessions,
            tally,
        )
