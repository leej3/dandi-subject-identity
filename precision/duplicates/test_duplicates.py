"""Synthetic groups contain no archive identifiers."""

from unittest import TestCase

from . import summarize


class DuplicateTests(TestCase):
    def test_overlapping_scopes(self):
        rows = summarize(
            [
                [(1, "X", "A"), (1, "X", "A"), (2, "Y", "A")],
                [(1, "Z", None), (1, "Z", "")],
                [(1, "X", "A")],
            ]
        )
        self.assertIn(("repeated", "all", "all", 2, 5, 2), rows)
        self.assertIn(("across", "conflict", "agree", 1, 3, 2), rows)
        self.assertIn(("overlap", "all", "all", 1, 3, 2), rows)
        self.assertIn(("within", "agree", "agree", 1, 2, 1), rows)
        self.assertIn(("one-draft", "agree", "missing", 1, 2, 1), rows)
        self.assertIn(("within", "all", "all", 2, 4, 1), rows)

    def test_partial_evidence_is_not_agreement(self):
        rows = summarize([[(1, "X", "A"), (1, "X", "B"), (1, None, None)]])
        self.assertIn(("within", "partial", "conflict", 1, 3, 1), rows)
