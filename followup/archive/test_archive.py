"""Re-score the saved CLI decisions including unavailable or contradictory evidence."""

from unittest import TestCase

from followup.archive.check import DEFAULT, read, replay


class Evidence(TestCase):
    def test_each_prior_required(self):
        requests = read(DEFAULT / "requests.csv")
        group = [q for q in requests if q["case"] == "repeat-001092"]
        self.assertTrue(replay(3, group))
        self.assertFalse(replay(3, group[:-1]))
        for key in ("digest_match", "path_match", "incoming_match"):
            self.assertFalse(replay(3, [*group[:2], dict(group[-1], **{key: "0"})]))

    def test_distinct_session(self):
        requests = read(DEFAULT / "requests.csv")
        matched = [r for r in requests if r["case"] == "session-match"]
        conflict = [r for r in requests if r["case"] == "session-conflict"]
        self.assertTrue(replay(1, matched))
        self.assertEqual(conflict[0]["participant_match"], "1")
        self.assertFalse(replay(1, conflict))

    def test_synthetic_negatives(self):
        queries = [
            r for r in read(DEFAULT / "requests.csv") if r["case"] == "synthetic"
        ]
        self.assertEqual(len(queries), 14)
        for q in queries:
            self.assertEqual(replay(1, [q]), q["arm"] == "positive", q["arm"])
