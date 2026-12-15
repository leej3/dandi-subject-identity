"""Regression checks for evidence replay, pairing and output verification."""

import csv
from pathlib import Path
import unittest

from bench.cases import Case
from bench.evidence import Check, payloads
from bench.report import cheapest, summarize


class Benchmark(unittest.TestCase):
    def test_batched_and_individual_replay(self):
        case = Case("returning-subjects", "many", 50, 43, 1)
        root = Path("test")
        digests = {root / str(i): f"{i:064x}" for i in range(43)}
        pages = payloads(case, root, digests)
        for strategy, queries, pages_needed in (
            ("archive", 43, 43),
            ("archive-pages", 1, 3),
        ):
            check = Check(case, root, [], digests, pages, "ambiguous", strategy)
            check.run(case.added, digests)
            self.assertEqual(check.decision, "match")
            self.assertEqual(check.count["queries"], queries)
            self.assertEqual(check.count["pages"], pages_needed)
        # An archived row with a different digest anywhere in the folder prevents reuse.
        check = Check(
            case,
            root,
            [],
            {**digests, max(digests): "a" * 64},
            pages,
            "ambiguous",
            "archive-pages",
        )
        check.run(case.added, digests)
        self.assertEqual(check.decision, "conflict")

    def test_unrelated_candidates_use_no_lookups(self):
        case = Case(
            "returning-subjects",
            "plain",
            50,
            5,
            1,
            label="Test1",
            original="Test1",
            added="Test1",
        )
        check = Check(case, Path("test"), [], {}, {}, "ambiguous", "archive")
        check.run(case.added, [Path("absent")])
        self.assertEqual(check.decision, "skip")
        self.assertFalse(check.count)

    def test_plain_folder_can_hide_a_mismatch(self):
        case = Case(
            "returning-subjects",
            "plain",
            1,
            1,
            1,
            label="Test1",
            original="Other",
            added="Test1",
        )
        digests = {Path("test/old"): "a" * 64}
        for scope, expected in (("ambiguous", "skip"), ("all", "conflict")):
            check = Check(case, Path("test"), [], digests, {}, scope, "complete")
            check.run(case.added, digests)
            self.assertEqual(check.decision, expected)

    def test_pairing_and_fallback(self):
        with open("results/benchmark/samples.csv") as f:
            rows = [
                r
                for r in csv.DictReader(f)
                if r["scenario"] == "unavailable"
                and r["engine"] == "click"
                and r["cache"] == "cold"
            ]
        summary = list(summarize(rows, 100))
        best = list(cheapest(summary))
        recovered = next(row for row in best if row["outcome"] == "reuse")
        self.assertFalse(recovered["local_strategy"])
        chain = next(r for r in summary if r["strategy"] == "cache-local-archive")
        self.assertEqual(chain["decision"], "match")
        self.assertEqual(
            (chain["opens"], chain["unavailable"], chain["pages"]), ("4", "1", "1")
        )
        self.assertAlmostEqual(chain["projected_wall_ms"] - chain["wall_ms"], 100)
        with self.assertRaisesRegex(ValueError, "Duplicate trial"):
            list(summarize([*rows, rows[0]], 100))
        with self.assertRaisesRegex(ValueError, "Missing paired control"):
            list(summarize(rows[1:], 100))


if __name__ == "__main__":
    unittest.main()
