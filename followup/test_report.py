import unittest

from .report import availability
from .keys import compare


class TestAvailability(unittest.TestCase):
    def test_one_file_missing_digest(self):
        rows = [dict(scenario="repeat", count=16, files=2, archive_files=1)]
        values = {
            (unit, local, link): (default, flag, extra)
            for _, unit, local, link, _, default, flag, extra in availability(rows)
        }
        # One file must be local, even if every other link can be resolved.
        self.assertEqual(values["file", 0.5, 1], (4, 8, 4))
        self.assertEqual(values["file", 0.5, 0.5], (4, 6, 2))
        self.assertEqual(values["folder", 0.5, 1], (8, 8, 0))
        self.assertEqual(values["file", 0, 1], (0, 0, 0))

    def test_no_upload_or_all_readable(self):
        rows = [dict(scenario="repeat", count=8, files=3, archive_files=3)]
        for _, unit, local, link, _, before, after, extra in availability(rows):
            if local == 1 or link == 0:
                self.assertEqual(before, after)
                self.assertEqual(extra, 0)
            if link == 1:
                self.assertEqual(after, 8)


class TestKeys(unittest.TestCase):
    def test_link_does_not_prove_a_payload_match(self):
        asset = dict(path="a/b.nwb", contentSize=3, digest={"dandi:sha2-256": "a" * 64})
        key = "SHA256E-s3--" + "a" * 64 + ".nwb"
        links = {"a/b.nwb": f"../.git/annex/objects/ab/cd/{key}/{key}"}

        def check(**kw):
            return compare([dict(asset, **kw)], links)

        self.assertEqual(check()["verified"], 1)
        self.assertEqual(check(digest={})["digest_missing"], 1)
        self.assertEqual(check(contentSize=4)["mismatch"], 1)
        self.assertEqual(check(digest={"dandi:sha2-256": "b" * 64})["mismatch"], 1)
        self.assertEqual(check(path="a/c.nwb")["missing_path"], 1)
        self.assertEqual(
            compare([asset], {"a/b.nwb": f"../other/{key}/{key}"})["other_layout"], 1
        )
