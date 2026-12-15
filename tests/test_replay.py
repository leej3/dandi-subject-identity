"""Compare independent placement predictions to saved invocations on actual NWBs."""

import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from audit.common import sha
from audit.model import Layout, Label, Row, batch, decide, score
from audit.prepare import Tokens, reduce_draft
from audit.returning import run
from audit.growth import synthetic
from audit.tally import Tally
from experiments.cases import CASES


def predict(case, policy, modality):
    token = Tokens()
    prior = {}
    for k, (label, identity, session) in enumerate(case.prior):
        prior[k] = Row(
            token(identity), token(session), token(label), token(label), token(session)
        )
    incoming = [(token(s), token(t)) for s, t in case.incoming]
    layout = Layout([Label(*item) for item in token.labels()])
    names = {v: k for k, v in token.ids.items()}
    for k, r in prior.items():
        layout.update(k, r)
    inputs = (
        [r[:2] for r in prior.values()] + incoming if case.include_prior else incoming
    )
    dest, errors, _, _ = batch(
        layout, inputs, policy, prior if case.include_prior else None
    )
    new = dest[-len(incoming) :]
    occupied = {(r.folder, r.ses_label, False) for r in prior.values()}
    if errors or any((d.folder, d.session, modality) in occupied for d in new):
        return "reject"
    return ",".join(names[d.folder] for d in new)


class Regression(unittest.TestCase):
    def test_predictions_against_cli(self):
        with open("results/experiments/cli.csv") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), len(CASES) * 3)
        for saved in rows:
            name = saved["case"]
            with self.subTest(case=name, policy=saved["policy"]):
                placement = predict(
                    CASES[name], saved["policy"], name.endswith("-modality")
                )
                self.assertEqual(placement, saved["placement"])
                self.assertEqual(int(saved["exit"]), int(placement == "reject"))

    def test_holdout_is_not_a_source(self):
        t = Tokens()
        sid, folder, session = map(t, ("One_A", "One-A", "1"))
        draft = dict(
            labels=t.labels(),
            roots=[folder],
            sessions=[session],
            records=[
                [sid, session, folder, folder, session, "subject", rank, 1]
                for rank in [1, 2]
            ],
        )
        outcomes = Tally("recording")
        run("test", draft, outcomes)
        for order in ("primary", "reverse"):
            self.assertEqual(
                outcomes.transitions[
                    "test",
                    "recording",
                    order,
                    "reuse",
                    "reuse",
                    "blocked",
                    "reuse",
                    "reuse",
                ],
                1,
            )
            self.assertEqual(
                outcomes.snapshot["test", "recording", order, 1, 1, 1, "subject"], 1
            )

    def test_hidden_unknown_and_conflicting_occupants(self):
        t = Tokens()
        sid, other, folder = map(t, ("One_A", "One-A", "One+A"))
        layout = Layout([Label(*v) for v in t.labels()])
        rows = {0: Row(sid, 0, folder, folder, 0), 1: Row(0, 0, folder, folder, 0)}
        for k, r in rows.items():
            layout.update(k, r)
        self.assertEqual(decide(layout, sid, 0, "complete", rows).reason, "missing")
        rows[1] = rows[1]._replace(subject=other)
        self.assertEqual(decide(layout, sid, 0, "complete", rows).reason, "conflict")
        self.assertEqual(decide(layout, sid, 0, "proposal").reason, "evidence")

    def test_plain_labels_do_not_prove_identity(self):
        t = Tokens()
        actual, folder = map(t, ("Other", "Plain"))
        layout = Layout([Label(*v) for v in t.labels()])
        rows = {0: Row(actual, 0, folder, folder, 0)}
        layout.update(0, rows[0])
        self.assertEqual(
            score(layout, rows, folder, decide(layout, folder, 0, "proposal"), False),
            "grouped",
        )
        self.assertEqual(
            decide(layout, folder, 0, "check-all", rows).reason, "conflict"
        )

    def test_new_sequence_without_changing_a_workflow(self):
        tally = Tally()
        synthetic({"extension": ["Bee-B", "Bee_B"]}, tally)
        self.assertEqual(
            tally.counts["synthetic", "test-extension-first", "primary", "proposal"][
                "refused"
            ],
            1,
        )
        self.assertEqual(
            tally.counts["synthetic", "test-extension-first", "reverse", "release"][
                "grouped"
            ],
            1,
        )

    def test_manifest_integrity_and_privacy(self):
        with TemporaryDirectory(dir=".") as tmp:
            path = Path(tmp) / "manifest.json"
            path.write_text(
                json.dumps(
                    [
                        {
                            "path": "sub-Raw/SubSecret.nwb",
                            "wasAttributedTo": [
                                {
                                    "schemaKey": "Participant",
                                    "identifier": "aPrivateString",
                                }
                            ],
                        }
                    ]
                )
            )
            digest = sha(path)
            data = reduce_draft(path, [1, digest])
            for literal in ("aPrivateString", "Raw", "SubSecret", ".nwb"):
                self.assertNotIn(literal, json.dumps(data))
            with self.assertRaisesRegex(ValueError, "asset count"):
                reduce_draft(path, [2, digest])
            path.write_text("[]")
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                reduce_draft(path, [1, digest])
