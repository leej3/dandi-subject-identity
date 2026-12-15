"""Check complete pairs, the observable I/O and the outcome split."""

from pathlib import Path
import csv
import unittest

from .report import summarize


class Timing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with Path("followup/results/timing/samples.csv").open() as f:
            cls.rows = list(csv.DictReader(f))
        cls.summary = list(summarize(cls.rows))

    def test_local_only(self):
        for r in self.summary:
            with self.subTest(scenario=r["scenario"], arm=r["arm"]):
                self.assertEqual(int(r["network"]), 0)
                if r["arm"] == "pr":
                    self.assertEqual(
                        r["outcome"],
                        "refusal" if r["scenario"].startswith("plus-") else "reuse",
                    )
                    self.assertEqual(int(r["calls"]), 0)
                    continue
                self.assertEqual(r["outcome"], "reuse")
                count = 0 if r["scenario"] == "plain-5" else int(r["prior"])
                self.assertEqual(int(r["calls"]), count)
                if r["cache"] == "cold":
                    self.assertEqual(int(r["misses"]), count)
                    self.assertGreaterEqual(int(r["opens"]), count)
                else:
                    self.assertEqual(int(r["hits"]), count)
                    self.assertEqual(int(r["opens"]), 0)

    def test_reject_unpaired_or_duplicated_trials(self):
        with self.assertRaisesRegex(ValueError, "Unpaired trials"):
            list(summarize(self.rows[1:]))
        with self.assertRaisesRegex(ValueError, "Duplicate measurement"):
            list(summarize([*self.rows, self.rows[0]]))
