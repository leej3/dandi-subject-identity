"""Hand-specified synthetic controls. Placements are in incoming order."""

from typing import NamedTuple


class Case(NamedTuple):
    prior: tuple[tuple[str, str, str], ...]  # folder label, subject ID, session
    incoming: tuple[tuple[str, str], ...]  # subject ID, session
    expected: tuple[str, str, str]  # released, PR, proposal
    include_prior: bool = False


def later(label, original, incoming, outcomes, full=False):
    return Case(((label, original, "1"),), ((incoming, "2"),), outcomes, full)


def batch(first, second, outcomes):
    return Case((), ((first, "1"), (second, "2")), outcomes)


STOP = "reject"
HYPHEN = ("A-B", "A-B", STOP)
PLUS = ("A-B", STOP, STOP)
CASES = {
    "plain-repeat": later("A", "A", "A", ("A",) * 3),
    "plain-new": later("A", "A", "B", ("B",) * 3),
    "plain-mismatch": later("A", "B", "A", ("A",) * 3),
    "hyphen-repeat": later("A-B", "A_B", "A_B", HYPHEN),
    "hyphen-repeat-full": later("A-B", "A_B", "A_B", ("A-B",) * 3, True),
    "hyphen-different": later("A-B", "A_B", "A-B", HYPHEN),
    "hyphen-reverse": later("A-B", "A-B", "A_B", HYPHEN),
    "hyphen-different-full": later("A-B", "A_B", "A-B", PLUS, True),
    "plus-repeat": later("A+B", "A_B", "A_B", PLUS),
    "plus-repeat-full": later("A+B", "A_B", "A_B", ("A-B", "A+B", "A+B"), True),
    "plus-different": later("A+B", "A_B", "A-B", PLUS),
    "literal-plus": later("A+B", "A_B", "A+B", ("A+B", STOP, STOP)),
    "literal-underscore": later("A+B", "A+B", "A_B", PLUS),
    "literal-dot": later("A-B", "A.B", "A.B", HYPHEN),
    "literal-comma": later("A,B", "A,B", "A,B", ("A-B", "A,B", STOP)),
    "space": later("A B", "A B", "A B", ("A-B", "A B", STOP)),
    "alias-conflict": Case(
        (("A B", "A B", "1"), ("A,B", "A,B", "2")), (("A_B", "3"),), PLUS
    ),
    "both-spellings": Case(
        (("A-B", "A_B", "1"), ("A+B", "A_B", "2")), (("A_B", "3"),), PLUS
    ),
    "case": later("Mice", "Mice", "mice", ("mice", STOP, STOP)),
    "case-batch": batch("Mice", "mice", ("Mice,mice", STOP, STOP)),
    "mixed-unrelated": Case(
        (("A-B", "A_B", "1"), ("A-B", "A-B", "2")), (("C", "3"),), ("C",) * 3
    ),
    "mixed-related": Case(
        (("A-B", "A_B", "1"), ("A-B", "A-B", "2")), (("A_B", "3"),), HYPHEN
    ),
    "mixed-full": Case(
        (("A-B", "A_B", "1"), ("A-B", "A-B", "2")), (("A_B", "3"),), PLUS, True
    ),
    "shared-session": Case((), (("A", "D_1"), ("B", "D-1")), ("A,B",) * 3),
    "shared-session-exact": Case((), (("A", "D_1"), ("B", "D_1")), ("A,B",) * 3),
    "same-session": Case((), (("A", "1"), ("A", "1")), ("A,A",) * 3),
    "session-batch": Case((), (("A", "D_1"), ("A", "D-1")), ("A,A", STOP, STOP)),
    "session-plus": Case((("A", "A", "D+1"),), (("A", "D_1"),), ("A", STOP, STOP)),
    "same-session-modality": Case((("A", "A", "1"),), (("A", "1"),), ("A",) * 3),
    "hyphen-same-session-modality": Case(
        (("A-B", "A_B", "1"),), (("A_B", "1"),), HYPHEN
    ),
    "path-conflict": Case((("A", "A", "1"),), (("A", "1"),), (STOP,) * 3),
}

# Substitute invented strings with the same spacing and punctuation patterns.
for name, a, b, label in [
    ("000246", "XYZ W22 T9", "XYZ W22-T9", "XYZ-W22-T9"),
    ("001250", "abcd-efghijk-lmnop", "abcd_efghijk_lmnop", "abcd-efghijk-lmnop"),
]:
    CASES[name + "-pattern"] = later(label, a, b, (label, label, STOP))
    CASES[name + "-reverse"] = later(label, b, a, (label, label, STOP))
    CASES[name + "-batch"] = batch(a, b, (f"{label},{label}", STOP, STOP))
