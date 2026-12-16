"""Boundary cases for the snapshot audit, using only invented identifiers."""

from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from audit.common import sha
from audit.model import Label, Row
from audit.prepare import Tokens
from .capture import beyond_root, identifier_state, read_draft
from .inventory import Inventory, compare, warnings


def fixture(rows):
    tokens = Tokens()
    records = []
    for subject, folder, session, label, status in rows:
        records.append(
            [
                tokens(subject),
                tokens(session),
                tokens(folder),
                tokens(folder),
                tokens(label),
                status,
                0,
                0,
            ]
        )
    return dict(records=records, labels=tokens.labels())


class InventoryTests(unittest.TestCase):
    def test_disagreeing_members_vs_folder_totals(self):
        data = fixture(
            [
                ("X", "X", "Day", "Day", "ok"),
                ("Y", "X", "One", "Two", "ok"),
                (None, "X", None, "Two", "ok"),
                ("A", "B", "One", "Two", "outside"),
                ("B", "C", "One", "One", "ok"),
            ]
        )
        s = Inventory()
        s.add(
            "test",
            data,
            dict(
                metadata={"Participant_usable": 4, "Session_usable": 4},
                errors={"test": 1},
            ),
        )
        self.assertEqual(s.totals["mixed"], 3)
        self.assertEqual(s.totals["plain_here"], 1)
        self.assertEqual(s.totals["plain_elsewhere"], 1)
        self.assertEqual(s.totals["plain_absent"], 1)
        self.assertEqual(s.totals["folder_difference"], 3)
        self.assertEqual(s.totals["in_different_folder"], 5)
        self.assertEqual(s.totals["both_warnings"], 1)
        self.assertEqual(s.totals["subject_warning"], 2)
        self.assertEqual(s.totals["session_warning"], 1)
        self.assertEqual(s.totals["folder_missing_id"], 3)
        self.assertEqual(s.totals["missing_participant"], 1)
        self.assertEqual(s.review.total(), 5)
        self.assertEqual(len(s.review_folders), 3)
        ids, counts = s.review_folders["test", data["records"][0][2]]
        self.assertEqual(ids, 2)
        self.assertEqual(counts["missing_participant"], 1)
        self.assertEqual(counts["folder_difference"], 1)
        self.assertEqual(counts["subject_review"], 3)
        self.assertEqual(counts["identity_review"], 3)

    def test_compatible_mixed_folder_and_missing_id(self):
        data = fixture(
            [
                ("A_B", "A-B", None, None, "subject"),
                ("A-B", "A-B", None, None, "subject"),
                (None, "X", None, None, "ok"),
            ]
        )
        s = Inventory()
        s.add("test", data, dict(metadata={"Participant_usable": 2}))
        self.assertEqual(s.totals["folder_difference"], 0)
        self.assertEqual(s.totals["plain_known"], 0)
        self.assertEqual(s.totals["mixed_compatible"], 2)
        self.assertEqual(s.totals["hint_without_identity_signal"], 0)
        self.assertEqual(s.review, {"subject_only": 2, "missing_participant": 1})

    def test_case_and_punctuation(self):
        for folder, person, expected in [
            ("Day-1", "Day_1", "legacy"),
            ("Day+1", "Day_1", "plus"),
            ("Day.1", "Day_1", "compatible_alias"),
            ("Day.1", "Day+1", "plus_only_alias"),
            ("x", "X", "case_only"),
            ("X-1", "x_1", "case_after_plus"),
            ("X", "X", "literal"),
            ("X", "Y", "different"),
            ("X", None, "missing"),
        ]:
            with self.subTest(folder=folder, person=person):
                t = Tokens()
                f, p = t(folder), t(person)
                self.assertEqual(
                    compare([Label(*v) for v in t.labels()], f, p), expected
                )

    def test_missing_fields_never_establish_agreement(self):
        labels = [Label(0, 0, 0, 0), Label(1, 1, 1, 0)]
        self.assertEqual(
            warnings(Row(1, 0, 1, 1, 1, "ok"), labels), ("agree", "missing_id")
        )
        self.assertEqual(
            warnings(Row(0, 1, 1, 1, 0, "ok"), labels), ("missing_id", "missing_label")
        )
        self.assertEqual(
            warnings(Row(1, 0, 1, 1, 0, "bids"), labels), ("excluded", "excluded")
        )
        self.assertEqual(
            warnings(Row(1, 0, 1, 1, 0, "ok"), labels), ("agree", "missing_both")
        )
        obj = dict(schemaKey="Participant", identifier="X")
        for source, outcome in [
            (None, "absent"),
            ([obj, obj], "multiple"),
            ([dict(obj, identifier=" ")], "empty"),
            ([obj], "usable"),
        ]:
            self.assertEqual(identifier_state(source, "Participant"), outcome)

    def test_unknown_ancestry_and_repeated_labels(self):
        folders = {}
        self.assertEqual(beyond_root("sub-X/sub-Y/f.nwb", "Y", folders), ["multiple"])
        self.assertEqual(beyond_root("sub-X.nwb", "X", folders), ["none"])
        a = beyond_root("a/sub-X/x.nwb", "X", folders)
        b = beyond_root("b/sub-X/y.nwb", "Y", folders)
        self.assertNotEqual(a[1], b[1])
        self.assertEqual(a[-1], "exact")
        self.assertEqual(b[-1], "different")
        self.assertEqual(
            beyond_root("sub-Z/task/file.nwb", None, folders)[-1], "unknown"
        )

    def test_changed_manifest_fails_closed(self):
        Path("scratch").mkdir(exist_ok=True)
        with TemporaryDirectory(dir="scratch") as tmp:
            p = Path(tmp) / "sample.json"
            p.write_text(json.dumps([{"path": "sub-X/sub-X.nwb"}]))
            data = fixture([(None, "X", None, None, "ok")])
            expected = (1, sha(p))
            self.assertEqual(
                read_draft(p, expected, data)[0]["metadata"]["Participant_absent"], 1
            )
            with self.assertRaisesRegex(ValueError, "Count mismatch"):
                read_draft(p, (2, expected[1]), data)
            p.write_text("[]")
            with self.assertRaisesRegex(ValueError, "hash"):
                read_draft(p, expected, data)
