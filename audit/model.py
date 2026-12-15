"""Subject and explicit-session decisions, separated from scoring and availability.

Label precedence and collision scopes adapted from dandi-cli 7ef60307
(Copyright 2019-2026 DANDI developers, Apache-2.0).
"""

from collections import defaultdict
from dataclasses import dataclass
from typing import NamedTuple

from lookup import resolve

POLICIES = ("release", "pr", "proposal", "complete", "check-all")


class Row(NamedTuple):
    subject: int
    session: int
    folder: int
    named: int
    ses_label: int
    status: str = "generated"
    rank: int = 0
    archive: int = 0


class Label(NamedTuple):
    plus: int
    legacy: int
    fold: int
    ambiguous: int


class Layout:
    """Path index only. All IDs stay outside the decision procedure."""

    def __init__(self, labels, roots=()):
        self.labels = labels
        self.paths = defaultdict(set)
        self.aliases = defaultdict(set)
        self.folded = defaultdict(set)
        self.roots = set(roots)
        self.occupants = defaultdict(set)
        for root in self.roots:
            self.register(0, root)

    def register(self, scope, label):
        info = self.labels[label]
        self.aliases[scope, info.plus].add(label)
        self.folded[scope, info.fold].add(label)
        self.paths.setdefault((scope, label), set())

    def update(self, key, row, *, remove=False):
        if not row.folder:
            return
        members = self.occupants[row.folder]
        if remove:
            members.remove(key)
        else:
            members.add(key)
        for scope, label in {
            (0, row.folder),
            (0, row.named),
            (row.folder, row.ses_label),
        }:
            if not label:
                continue
            if not remove:
                self.register(scope, label)
                self.paths[scope, label].add(key)
            else:
                ids = self.paths[scope, label]
                ids.remove(key)
                if not ids and (scope or label not in self.roots):
                    del self.paths[scope, label]
                    info = self.labels[label]
                    self.aliases[scope, info.plus].remove(label)
                    self.folded[scope, info.fold].remove(label)

    def choose(self, scope, value, policy):
        plus, old, *_ = self.labels[value]
        if policy == "release":
            return old, "", ()
        if (scope, plus) in self.paths:
            label = plus
        elif (scope, old) in self.paths:
            label = old
        elif candidates := self.aliases.get((scope, plus)):
            matches = [k for k in candidates if self.labels[k].legacy == old]
            if len(matches) != 1:
                return 0, "alias", ()
            label = matches[0]
        else:
            label = plus
        if self.folded.get((scope, self.labels[label].fold), set()) - {label}:
            return 0, "case", ()
        needed = (label == plus and self.labels[label].ambiguous) or (
            not scope and ((label != plus and policy != "pr") or policy == "check-all")
        )
        if needed and (scope, label) in self.paths:
            return label, "", ((int(bool(scope)), value, self.paths[scope, label]),)
        return label, "", ()


@dataclass
class Decision:
    folder: int
    session: int
    reason: str = ""
    files: frozenset = frozenset()
    check: str = ""


def decide(layout, subject, session, policy, evidence=None):
    """evidence is absent for every input-only trial, including held-out trials."""
    if not subject:
        return Decision(0, 0, "unknown")
    label, error, checks = layout.choose(0, subject, policy)
    if error:
        return Decision(0, 0, error)
    ses = 0
    if session:
        ses, error, additional = layout.choose(label, session, policy)
        checks += additional
    required = frozenset(k for _, _, paths in checks for k in paths)
    for field, expected, keys in checks:
        if evidence is None:
            return Decision(
                0,
                0,
                "evidence",
                required,
                "both" if len(checks) > 1 else ("session" if field else "subject"),
            )
        result = resolve(
            expected,
            keys,
            "complete",
            lambda source, k: (evidence[k][field] or None)
            if source == "complete"
            else None,
        )
        if result != "match":
            return Decision(0, 0, result, required)
    return Decision(0 if error else label, ses, error, required)


def batch(layout, pairs, policy, evidence=None):
    """Atomic invocation. Return the destinations, plus all collision classes."""
    destinations = []
    subjects, sessions = defaultdict(set), defaultdict(set)
    errors = set()
    for sub, ses in pairs:
        d = decide(layout, sub, ses, policy, evidence)
        destinations.append(d)
        if d.reason:
            errors.add(d.reason)
            continue
        key = layout.labels[d.folder].fold if policy != "release" else d.folder
        subjects[key].add(sub)
        if ses:
            ses_key = (
                layout.labels[d.session].fold if policy != "release" else d.session
            )
            sessions[d.folder, ses_key].add(ses)
    grouped = sum(len(v) > 1 for v in subjects.values())
    clashes = sum(len(v) > 1 for v in sessions.values())
    if policy != "release":
        if grouped:
            errors.add("subject")
        if clashes:
            errors.add("session")
    return destinations, errors, grouped, clashes


def score(layout, records, subject, d, returning):
    if d.reason:
        return "blocked" if returning else "refused"
    prior = {records[k].subject for k in layout.occupants.get(d.folder, ())}
    if prior - {0, subject}:
        return "mixed" if subject in prior else "grouped"
    if 0 in prior:
        return "unknown"
    if subject in prior:
        return "reuse"
    return "split" if returning else "separate"


def observed(draft):
    records = {i: Row(*r) for i, r in enumerate(draft["records"])}
    layout = Layout([Label(*v) for v in draft["labels"]], draft["roots"])
    for k, r in records.items():
        layout.update(k, r)
    return layout, records
