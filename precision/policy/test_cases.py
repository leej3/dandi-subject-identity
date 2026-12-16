"""Boundary checks for the selection used in the plain-folder replay."""

import unittest

from audit.prepare import Tokens

from .__main__ import cases


class TestCases(unittest.TestCase):
    def test_full_selection(self):
        # Distinguish the two groups excluded by the earlier unseen-ID test.
        rows = [
            ("Here", "Here"),
            ("Here", "Other"),
            ("Here", None),
            ("Elsewhere", "Other"),
            (None, "Elsewhere"),
            ("42", "Y"),
            ("X", "x"),
            ("X", "y"),
            ("Matched", "Matched"),
            ("Matched", None),
            ("Unknown", None),
            ("A+B", "Y"),
            ("C-D", "Y"),
            ("M.1", "Y"),
            ("Ω", "Y"),
        ]
        t = Tokens()
        records = [(t(person), 0, t(folder)) for folder, person in rows]
        draft = dict(labels=t.labels(), records=records)
        names = ["", *t.ids]
        actual = list(cases(draft, names))
        self.assertEqual(actual, list(cases(draft)))
        self.assertCountEqual(
            [(names[key], *rest) for key, *rest in actual],
            [
                ("Here", "here", "multiple", 3),
                ("Elsewhere", "elsewhere", "single", 1),
                ("42", "absent", "single", 1),
                ("X", "absent", "multiple", 2),
            ],
        )
