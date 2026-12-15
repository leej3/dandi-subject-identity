"""Static validation and separate full-batch counterfactuals."""

from collections import defaultdict
from .model import POLICIES, Label, Row, Layout, batch

COLUMNS = (
    "dandiset scenario policy nwb files folders excluded unknown_id missing_session bids "
    "path_error hints warnings mixed required_moves subject_clashes session_clashes "
    "rejected affected_files grouped_folders grouped_files would_relocate moves"
)


def run(i, draft, tally):
    labels = [Label(*item) for item in draft["labels"]]
    records = [Row(*r) for r in draft["records"]]
    members = defaultdict(set)
    errors = hints = warnings = bids = 0
    for r in records:
        if r.folder and r.subject:
            members[r.folder].add(r.subject)
        if r.status == "bids":
            bids += 1
        elif r.status == "outside":
            errors += 1
        else:
            hints += r.status != "ok"
            warnings += any(
                a and b and labels[a].plus != labels[b].plus
                for a, b in ((r.subject, r.named), (r.session, r.ses_label))
            )
    mixed = sum(len(v) > 1 for v in members.values())
    for scenario in ("observed", "root-batch", "all-batch"):
        if not tally.include(scenario):
            continue
        static = scenario == "observed"
        rows = (
            records
            if static
            else [
                r
                for r in records
                if r.subject and (r.folder or scenario == "all-batch")
            ]
        )
        if not rows:
            continue
        for policy in POLICIES[:3]:
            common = [
                i,
                scenario,
                policy,
                len(records),
                len(rows),
                len({r.folder for r in rows if r.folder}),
                len(records) - len(rows),
                sum(not r.subject for r in records),
                sum(not r.session for r in rows),
            ]
            if static:
                tally.details.append(
                    common
                    + [
                        bids,
                        errors,
                        0 if policy == "release" else hints,
                        0 if policy == "release" else warnings,
                        mixed,
                        0,
                    ]
                    + [0] * 8
                )
                continue
            decisions, failures, collisions, sessions = batch(
                Layout(labels), ((r.subject, r.session) for r in rows), policy
            )
            occupants = defaultdict(set)
            relocate = 0
            for r, d in zip(rows, decisions, strict=True):
                occupants[d.folder].add(r.subject)
                relocate += r.folder != d.folder
            grouped = (
                set() if failures else {f for f, s in occupants.items() if len(s) > 1}
            )
            tally.details.append(
                common
                + [0] * 6
                + [
                    collisions,
                    sessions,
                    int(bool(failures)),
                    len(rows) if failures else 0,
                    len(grouped),
                    sum(d.folder in grouped for d in decisions),
                    relocate,
                    0 if failures else relocate,
                ]
            )
