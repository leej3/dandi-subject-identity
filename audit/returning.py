"""Leave-one-out and leave-session-out replay on a fixed observed tree."""

from collections import Counter, defaultdict
from .model import POLICIES, decide, observed, score
from .tally import Result


def paired(layout, records, sub, session, returning):
    results = []
    for policy in POLICIES:
        d = decide(
            layout,
            sub,
            session,
            policy,
            records if policy in ("complete", "check-all") else None,
        )
        outcome = score(layout, records, sub, d, returning)
        results.append(
            Result(
                outcome,
                d.reason,
                len(d.files),
                sum(records[k].archive for k in d.files),
                d.folder,
                d.check,
            )
        )
    return results


def run(i, draft, tally):
    layout, records = observed(draft)
    pairs, people, ids = defaultdict(list), defaultdict(list), defaultdict(set)
    for key, row in records.items():
        if row.subject:
            people[row.subject].append(key)
            if row.folder:
                pairs[row.folder, row.subject].append(key)
                ids[row.folder].add(row.subject)

    reconcile = Counter()
    for (folder, sub), keys in pairs.items():
        mixed = len(ids[folder]) > 1

        def trial(name, held, session, order="primary", ranked=False, returning=True):
            if not tally.include(name):
                return
            for k in held:
                layout.update(k, records[k], remove=True)
            results = paired(layout, records, sub, session, returning)
            if name == "recording" and order == "primary":
                current, original = layout.labels[folder], layout.labels[sub]
                candidate = (
                    not mixed
                    and current.plus == original.plus
                    and current.legacy == original.legacy
                    and folder != original.plus
                )
                released, _, proposal, _, _ = results
                newly = released.outcome == "reuse" and proposal.outcome == "blocked"
                reconcile["trials"] += 1
                reconcile["candidates"] += candidate
                reconcile["candidate_new_blocks"] += candidate and newly
                reconcile["candidate_splits"] += (
                    candidate and released.outcome == "split"
                )
                reconcile["outside_new_blocks"] += not candidate and newly
                reconcile["session_blocks"] += newly and proposal.check == "session"
            risk = layout.folded.get(
                (0, layout.labels[results[0].folder].fold), set()
            ) - {results[0].folder}
            tied = False
            if ranked:
                rank = records[ordered[-1 if order == "primary" else 0]].rank
                tied = any(records[k].rank == rank for k in set(keys) - set(held))
            tally.trial(
                i,
                name,
                order,
                folder,
                results,
                incoming=len(held) or 1,
                mixed=mixed,
                ranked=ranked,
                tied=tied,
                case_risk=bool(risk),
            )
            for k in held:
                layout.update(k, records[k])

        trial("new-session", [], draft["sessions"][0])
        if mixed:
            # Remove *all* occurrences of that ID, including in other folders.
            # Withhold session evidence here to isolate the subject contrast.
            trial("mixed-arrival", people[sub], 0, returning=False)
        if len(keys) < 2:
            continue
        ranked = all(records[k].rank for k in keys)
        ordered = sorted(keys, key=lambda k: records[k].rank) if ranked else keys
        same_scope = len(people[sub]) == len(keys)
        sessions = {records[k].session for k in keys}
        for order, k in (("primary", ordered[-1]), ("reverse", ordered[0])):
            ses = records[k].session
            trial("recording", [k], ses, order, ranked)
            if same_scope and 0 not in sessions and len(sessions) > 1:
                held = [j for j in keys if records[j].session == ses]
                trial("session", held, ses, order, ranked)

    if tally.include("recording"):
        tally.details.append([i, *[reconcile[k] for k in COLUMNS.split()[1:]]])


COLUMNS = "dandiset trials candidates candidate_new_blocks candidate_splits outside_new_blocks session_blocks"
