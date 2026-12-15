"""Evidence decisions, response pairing and coverage math. No live requests."""

from collections import Counter
from itertools import product
from pathlib import Path
from unittest import TestCase

from lookup import Asset, CONFLICT, STRATEGIES, archive_id, resolve, restore
from lookup.analysis import optimistic, required
from lookup.replay import check, replay, session_id


class Evidence(TestCase):
    def test_nothing_verifiable(self):
        for strategy in STRATEGIES:
            for keys in ([], ["absent"]):
                self.assertEqual(
                    resolve("A", keys, strategy, lambda *_: None), "missing"
                )

    def test_all_files_and_fallback_order(self):
        seen = []

        def get(source, key):
            seen.append((source, key))
            return "A" if source == key else None

        sources = ["input", "cache", "local", "archive"]
        self.assertEqual(resolve("A", sources, "cache-local-archive", get), "match")
        self.assertEqual(
            seen, [(s, k) for i, k in enumerate(sources) for s in sources[: i + 1]]
        )
        self.assertEqual(resolve("A", sources, "cache-archive", get), "missing")

    def test_contradiction_does_not_trigger_fallback(self):
        for disagree in ["a", CONFLICT]:

            def get(source, key):
                self.assertIn(source, ["input", "cache"])
                if source == "cache":
                    return "A" if key == 1 else disagree

            self.assertEqual(resolve("A", [1, 2], "cache-archive", get), "conflict")

    def test_coverage_against_all_three_file_patterns(self):
        # Each of the six cache/archive availability bits has probability 1/2.
        for k in ("cache", "archive", "cache-archive"):
            results = Counter()
            for bits in product((False, True), repeat=6):

                def get(source, file):
                    if source == "input":
                        return None
                    offset = 3 if source == "archive" else 0
                    return "A" if bits[offset + file] else None

                results[resolve("A", range(3), k, get)] += 1
            self.assertEqual(restore(3, k), results["match"] / 64)

    def test_correlated_availability(self):
        self.assertEqual(restore(7, "cache-archive", clustered=True), 0.75)
        self.assertEqual(restore(7, "cache-archive", overlap=0), 1)
        self.assertEqual(restore(7, "cache-archive", overlap=0.5), 0.5**7)
        with self.assertRaises(ValueError):
            restore(1, "cache-archive", cache=0.9, archive=0.9, overlap=0.5)

    def test_denominator_and_missing_sessions(self):
        hist = {
            (1, 1, 1, "session"): 2,
            (2, 1, 1, "subject"): 2,
            (1, 0, 1, "subject"): 1,
        }
        row = next(r for r in optimistic("recording", hist) if r["cache"] == 0.5)
        self.assertEqual(row["blocked"], 5)
        self.assertEqual(row["participant_only"], 0)
        self.assertEqual(row["archive_alone"], 2)
        self.assertEqual(row["cache_then_archive"], 3)
        limits = list(required("recording", hist))
        self.assertIsNone(limits[1]["required_coverage"])
        self.assertAlmostEqual(limits[4]["required_coverage"], 0.625)


class Archive(TestCase):
    def setUp(self):
        self.asset = Asset("000000", "draft", "x.nwb", "a" * 64)
        self.scope = ("000000", "draft")
        self.md = {
            "digest": {"dandi:sha2-256": "a" * 64},
            "path": "x.nwb",
            "wasAttributedTo": [{"schemaKey": "Participant", "identifier": "A-B"}],
        }
        self.rows = [{"path": "x.nwb", "metadata": self.md}]

    def id(self):
        return archive_id(self.asset, self.scope, self.rows)

    def test_literal_id_and_unique_path(self):
        self.rows.append({"path": "x.nwb.bak"})
        self.assertEqual(self.id(), "A-B")
        self.rows.append(self.rows[0])
        self.assertIs(self.id(), CONFLICT)

    def test_wrong_version_or_dandiset(self):
        for scope in (("000001", "draft"), ("000000", "0.1.0")):
            self.assertIsNone(archive_id(self.asset, scope, self.rows))

    def test_offline_unpublished_changed_or_missing(self):
        self.assertIsNone(check(self.asset, None))
        self.assertIsNone(archive_id(self.asset, self.scope, []))
        self.assertIsNone(
            archive_id(Asset(*self.scope, "x.nwb", ""), self.scope, self.rows)
        )
        self.md["digest"]["dandi:sha2-256"] = "b" * 64
        self.assertIs(self.id(), CONFLICT)
        del self.md["digest"]
        self.assertIsNone(self.id())

    def test_incomplete_page_and_path_disagreement(self):
        page = dict(more=True, results=self.rows, count=2)
        query = dict(scope=self.scope, pages=[page])
        self.assertIsNone(check(self.asset, query))
        page["more"] = False
        self.assertIsNone(check(self.asset, query))
        self.md["path"] = "X.nwb"
        self.assertIs(self.id(), CONFLICT)

    def test_multiple_or_missing_participants(self):
        people = self.md["wasAttributedTo"]
        people.append({"schemaKey": "Participant", "identifier": "A+B"})
        self.assertIs(self.id(), CONFLICT)
        people.clear()
        people.append({"schemaKey": "Equipment", "identifier": "A-B"})
        self.assertIsNone(self.id())

    def test_session_requires_separate_evidence(self):
        def ses(subject):
            return session_id(self.asset, self.scope, self.rows, subject)

        self.assertIsNone(ses("A-B"))
        self.md["wasGeneratedBy"] = [{"schemaKey": "Session", "identifier": "X+Y"}]
        self.assertEqual(ses("A-B"), "X+Y")
        self.assertIs(ses("a-b"), CONFLICT)

    def test_replay(self):
        rows = list(replay(Path("lookup/sample.json")))
        self.assertEqual(len(rows), 8)
        for row in rows:
            self.assertEqual(row["matching_targets"], 2)
            self.assertEqual(row["observed"], row["expected"])
