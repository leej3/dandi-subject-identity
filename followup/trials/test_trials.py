"""Regression checks against captured outcomes. Require no CLI checkout."""

import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from experiments.support import SCRATCH
from .check import RESULTS, check, paired, write_reports


class LocalTrials(unittest.TestCase):
    def test_repeats_and_conflicts(self):
        by_case = {r["case"]: r for r in paired(check())}
        for name in ("hyphen-repeat", "plus-repeat", "hyphen-same-session-modality"):
            row = by_case[name]
            self.assertEqual((row["previous"], row["default"]), ("subject_id", "reuse"))
        for name in ("000246-pattern", "001250-reverse"):
            row = by_case[name]
            self.assertEqual((row["release"], row["default"]), ("wrong", "subject_id"))
        self.assertEqual(by_case["alias-conflict"]["scope"], "distinct")
        self.assertEqual(by_case["mixed-related"]["scope"], "mixed")
        self.assertEqual(by_case["plain-mismatch"]["scope"], "deferred")

    def test_visible_and_omitted_files(self):
        rows = check()["scenarios"]
        for arm in ("default", "opt-in"):
            trials = {r["case"]: r for r in rows if r["arm"] == arm}
            self.assertEqual(trials["partial-visible"]["exit"], "1")
            for case in ("partial-omission", "absent-folder"):
                self.assertEqual(trials[case]["exit"], "0")
                self.assertEqual(trials[case]["hidden_conflict"], "1")
            self.assertEqual(trials["different-session-legacy"]["session_clash"], "1")
            self.assertEqual(trials["different-session"]["reason"], "session_id")

    def test_rebuild_and_reject_changed_measurement(self):
        SCRATCH.mkdir(exist_ok=True)
        with TemporaryDirectory(dir=SCRATCH) as d:
            out = Path(d)
            meta = json.loads((RESULTS / "provenance.json").read_text())
            for name in ("provenance.json", *meta["output_sha256"]):
                shutil.copyfile(RESULTS / name, out / name)
            write_reports(out, check(out))
            for name in ("paired.csv", "README.md"):
                self.assertEqual(
                    (out / name).read_bytes(), (RESULTS / name).read_bytes()
                )
            (out / "cache.csv").write_text("truncated\n")
            with self.assertRaisesRegex(ValueError, "cache.csv"):
                check(out)
