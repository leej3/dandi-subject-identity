"""Exercise distinct ID, pair, group, placement and file counts on invented cases."""

import unittest

from audit.prepare import Tokens
from precision.spelling import compare


def example(*rows):
    token = Tokens()
    records = [(token(subject), 0, token(folder)) for subject, folder in rows]
    return compare(dict(labels=token.labels(), records=records))


class SpellingTests(unittest.TestCase):
    def test_three_way_collision(self):
        counts, summary, detail = example(
            ("A_1", "one"), ("A-1", "one"), ("A_1", "one"), ("A+1", "two")
        )
        self.assertEqual(counts["possible_pairs"], 3)
        self.assertEqual(counts["plus_lower_groups"], 1)
        self.assertEqual(counts["mixed_folder_nwbs"], 3)
        self.assertEqual(summary["exact", "plus"]["pairs"], 3)
        self.assertEqual(summary["exact", "plus"]["nwbs"], 4)
        self.assertEqual(summary["exact", "both"]["pairs"], 1)
        self.assertEqual(summary["exact", "only_plus"]["pairs"], 2)
        self.assertEqual(detail["exact", "exact", "shared"]["shared_pairs"], 1)
        self.assertEqual(detail["distinct", "exact", "separate"]["one_literal_plus"], 2)

    def test_distinguish_case_from_punctuation(self):
        _, summary, detail = example(("A_1", "one"), ("a-1", "two"))
        self.assertEqual(summary["exact", "plus"]["pairs"], 0)
        self.assertEqual(summary["lower", "both"]["pairs"], 1)
        self.assertEqual(detail["case_only", "case_only", "separate"]["pairs"], 1)

    def test_pair_count_once_across_multiple_shared_folders(self):
        counts, summary, detail = example(
            ("X", "one"), ("Y", "one"), ("X", "two"), ("Y", "two"), ("X", "three")
        )
        self.assertEqual(counts["shared_pairs"], 1)
        self.assertEqual(counts["mixed_folders"], 2)
        self.assertEqual(counts["mixed_folder_nwbs"], 4)
        self.assertEqual(summary["observed", "same_folder"]["nwbs"], 5)
        self.assertEqual(detail["distinct", "distinct", "shared"]["pairs"], 1)

    def test_exclude_unknown_and_nonroot(self):
        counts, summary, detail = example(("A+B", "one"), (None, "one"), ("A_B", None))
        self.assertEqual(counts["ids"], 1)
        self.assertEqual(counts["nwbs"], 1)
        self.assertEqual(counts["possible_pairs"], 0)
        self.assertEqual(summary["lower", "plus"]["pairs"], 0)
        self.assertFalse(detail)
