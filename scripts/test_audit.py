import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from analyze import analyze
from prepare import extract


class TestIdentity(unittest.TestCase):
    def trial(self, label, *ids):
        rows = [
            {
                "path": f"sub-{label}/sub-{label}_ses-{i}.nwb",
                "wasAttributedTo": [{"schemaKey": "Participant", "identifier": v}],
            }
            for i, v in enumerate(ids)
        ]
        with TemporaryDirectory() as d:
            file = Path(d) / "manifest.json"
            file.write_text(json.dumps(rows))
            return analyze("example", extract(file))

    def test_distinct(self):
        for pair in [("A_B", "A-B"), ("A-B", "A_B")]:
            r = self.trial("A-B", *pair)
            self.assertEqual(r["root_batch_reject"], 1)
            self.assertEqual(r["collision_orders"], 2)
            self.assertEqual(r["repeat_folder"], 0)

    def test_repeat(self):
        r = self.trial("A-B", "A_B", "A_B")
        self.assertEqual(r["collision_orders"], 0)
        self.assertEqual(r["followup_files"], 1)
        self.assertEqual(r["hint_sub"], 2)

    def test_plus_already_checked(self):
        r = self.trial("A+B", "A_B", "A_B")
        self.assertEqual(r["stricter"], 0)
        self.assertEqual(r["hint"], 0)

    def test_case_only(self):
        r = self.trial("S1", "S1", "s1")
        self.assertEqual(r["root_batch_reject"], 1)
        self.assertEqual(r["collision_orders"], 0)
