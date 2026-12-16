"""Compare archived identifiers on NWBs with the same recorded SHA-256."""

from collections import Counter, defaultdict


def state(values):
    """Count a known conflict even when another copy lacks an ID."""
    known = {v for v in values if v}
    if not known:
        return "missing"
    if len(known) > 1:
        return "conflict"
    return "agree" if all(values) else "partial"


def summarize(groups):
    """Count each digest once globally and once per draft with local repeats."""
    counts = Counter()
    files = Counter()
    drafts = defaultdict(set)

    def add(scope, copies):
        subject = state([p for _, p, _ in copies])
        session = state([s for _, _, s in copies])
        for key in [(scope, "all", "all"), (scope, subject, session)]:
            counts[key] += 1
            files[key] += len(copies)
            drafts[key].update(d for d, _, _ in copies)

    for copies in groups:
        if len(copies) < 2:
            continue
        add("repeated", copies)
        by_draft = defaultdict(list)
        for row in copies:
            by_draft[row[0]].append(row)
        add("across" if len(by_draft) > 1 else "one-draft", copies)
        for local in by_draft.values():
            if len(local) > 1:
                add("within", local)
        if len(by_draft) > 1 and any(len(v) > 1 for v in by_draft.values()):
            add("overlap", copies)
    return [(*key, counts[key], files[key], len(drafts[key])) for key in sorted(counts)]
