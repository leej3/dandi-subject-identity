"""Incremental state shared by the two simulated growth workflows."""

from .model import POLICIES, Row, decide, score, observed
from .tally import Result


class Tree:
    def __init__(self, policy, layout, records):
        self.policy = policy
        self.layout = layout
        self.records = records
        self.added = set()
        self.generated = {}

    def put(self, sub, ses, suffix, repeat):
        if repeat and sub not in self.added:
            return Result("skipped")
        plan = decide(
            self.layout,
            sub,
            ses,
            self.policy,
            self.records if self.policy in ("complete", "check-all") else None,
        )
        outcome = score(self.layout, self.records, sub, plan, repeat)
        if not plan.reason:
            # Generated paths reserve distinct suffixes across invocations.
            address = (plan.folder, plan.session, suffix)
            if address in self.generated:
                return Result("blocked" if repeat else "refused", "unrelated")
            key = len(self.records)
            if key in self.records:
                raise AssertionError("Attempt to replace an earlier file")
            row = Row(sub, ses, plan.folder, plan.folder, plan.session)
            self.records[key] = row
            self.generated[address] = key
            self.layout.update(key, row)
            self.added.add(sub)
        return Result(
            outcome,
            plan.reason,
            len(plan.files),
            sum(self.records[k].archive for k in plan.files),
            plan.folder,
            plan.check,
        )


def run(i, draft, tally):
    first, second, _ = draft["sessions"]
    layout, records = observed(draft)
    previous = tuple(records.items())
    mixed = any(
        len({records[k].subject for k in v} - {0}) > 1
        for v in layout.occupants.values()
    )
    # Use the literal spelling as a new ID when it is absent from the entire
    # draft but conflicts with a known occupant of an alphanumeric folder.
    ids = {r.subject for r in records.values()}
    occupied = {r.folder for r in records.values() if r.folder and r.subject}
    plain = [
        ("plain", f)
        for f in sorted(occupied - ids)
        if layout.labels[f].plus == f and not layout.labels[f].ambiguous
    ]
    for case, sub in [*draft["cases"].items(), *plain]:
        if not any(tally.include(case + "-" + stage) for stage in ("first", "later")):
            continue
        for order, sessions in (
            ("primary", (first, second)),
            ("reverse", (second, first)),
        ):
            # Reuse one immutable base. Roll back just the synthetic rows.
            paired = [[], []]
            label = layout.labels[sub].legacy
            risk = bool(
                layout.folded.get((0, layout.labels[label].fold), set()) - {label}
            )
            for policy in POLICIES:
                trial = Tree(policy, layout, records)
                for n, ses in enumerate(sessions):
                    paired[n].append(trial.put(sub, ses, n, bool(n)))
                for k in reversed(trial.generated.values()):
                    layout.update(k, records.pop(k), remove=True)
                if tuple(records.items()) != previous:
                    raise AssertionError("Prior recordings changed")
            for stage, results in zip(("first", "later"), paired):
                name = case + "-" + stage
                if tally.include(name):
                    tally.trial(
                        i, name, order, sub, results, mixed=mixed, case_risk=risk
                    )
