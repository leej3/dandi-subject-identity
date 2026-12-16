"""Verify recorded outcomes and compare them with the previous synthetic trials."""

import argparse
from collections import Counter
import csv
import io
import json
from pathlib import Path
import re

from experiments.support import ROOT, digest

HERE = Path(__file__).resolve().parent
OLD = ROOT / "followup/results/trials"
KEYS = {
    "cli": ["case"],
    "defaults": ["kind", "plan"],
    "cache": ["state", "mode"],
    "scenarios": ["workflow", "case", "step"],
    "partial": ["case"],
}
ARMS = ("default", "opt-in")


def rows(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def check_invocation(record, ids):
    before, after = record["before"], record["after"]
    incoming, supplied = record["incoming"], record["supplied"]
    assert record["connections"] == 0
    assert before.items() <= after.items()
    assert set(incoming + supplied) <= ids.keys()
    assert set(record["hidden"].values()) <= ids.keys()
    if record["exit"] == 1:
        assert before == after and record["placement"] == "reject"
        assert record["reason"] != "ok"
    else:
        assert record["exit"] == 0 and record["reason"] == "ok"
        added = {sha: p for p, sha in after.items() if p not in before}
        assert len(added) == len(after) - len(before)
        assert set(incoming) <= set(added) <= set(incoming + supplied)
        assert record["placement"] == ",".join(
            added[sha].split("/")[0][4:] for sha in incoming
        )
    # Derive expected requests from the original IDs independently of the CLI.
    expected = set()
    if record["policy"] == "opt-in" and record["reason"] != "git":
        for sha in incoming + supplied:
            subject, session = ids[sha]
            if not (subject.isalnum() and session.isalnum()):
                pattern = re.sub("[^a-z0-9]+", "*", subject.lower())
                expected.add(f"sub-{pattern}/*.nwb")
    assert {q["glob"] for q in record["queries"]} == expected, record["key"]
    if not expected:
        assert not record["warning"]
    for pattern in expected:
        pages = [q for q in record["queries"] if q["glob"] == pattern]
        assert [q["page"] for q in pages] == list(range(1, len(pages) + 1))
        if record["reason"] != "draft":
            assert sum(q["returned"] for q in pages) == pages[0]["total"]


def omission(record, ids):
    """Compare the addition against the tree with all omitted recordings restored."""
    complete = record["before"] | record["hidden"]
    (sha,) = record["incoming"]
    subject = ids[sha][0]
    (path,) = record["hidden"]
    folder = path.split("/")[0]
    original = {ids[h][0] for p, h in complete.items() if p.split("/")[0] == folder}
    if record["exit"]:
        effect = "refused"
    elif record["placement"] != folder[4:]:
        effect = "split" if subject in original else "separate"
    elif len(original) > 1:
        effect = "already mixed"
    elif subject not in original:
        effect = "first false reuse"
    else:
        effect = "same subject"
    return dict(
        case=Path(record["root"]).name,
        arm=record["policy"],
        prior_ids=",".join(sorted(original)),
        incoming=subject,
        placement=record["placement"],
        reason=record["reason"],
        complete_tree=effect,
        requests=len(record["queries"]),
        warning=record["warning"],
        proof=record["key"],
    )


def compare(current, proof):
    old = {name: rows(OLD / f"{name}.csv") for name in KEYS if name != "partial"}
    prior = {}
    for name, table in old.items():
        for r in table:
            prior[name, r.get("arm", r.get("policy")), *(r[k] for k in KEYS[name])] = r
    observed = set()
    for name, table in current.items():
        for r in table:
            assert r["connections"] == "0" and r["preserved"] == "1"
            if r["proof"]:
                p = proof[r["proof"]]
                assert p["policy"] == r["arm"]
                assert all(r[k] == str(p[k]) for k in ("reason", "exit", "placement"))
                assert int(r["requests"]) == len(p["queries"])
                assert int(r["missing_warning"]) == p["warning"]
                assert int(r["added"]) == len(p["after"]) - len(p["before"])
                assert int(r["files"]) == len(p["after"])
            else:
                assert r["step"] == "inspect" and r["exit"] == ""
            if name == "partial":
                continue
            key = (name, r["arm"], *(r[k] for k in KEYS[name]))
            assert key not in observed
            observed.add(key)
            before = prior[key]
            if name == "cli":
                assert r["added"] == before["new_files"]
            if name == "cache":
                if r["state"] not in ("annex", "partial", "empty"):
                    assert (int(r["old_opens"]) == 0) == (r["hit"] == "1")
                    assert (int(r["old_hdf5"]) == 0) == (r["hit"] == "1")
                if r["state"] == "normal":
                    assert r["hit"] == "1"
                if r["state"] == "changed":
                    assert r["hit"] == "0" and r["exit"] == "1"
            if name == "scenarios":
                assert r["session_clash"] == r["wrong_folder"] == "0"
                if r["case"] == "different-session-legacy":
                    assert (
                        before["session_clash"] == "1" and r["reason"] == "session_id"
                    )
                assert (
                    r["hints"] == before["hints"]
                    and r["warnings"] == before["warnings"]
                )
            changed = any(r[k] != before[k] for k in ("exit", "reason", "placement"))
            if changed or r.get("hit") != before.get("hit"):
                yield dict(
                    section=name,
                    arm=r["arm"],
                    case="/".join(key[2:]),
                    prior_result=before["reason"],
                    result=r["reason"],
                    prior_placement=before["placement"],
                    placement=r["placement"],
                    prior_hit=before.get("hit", ""),
                    hit=r.get("hit", ""),
                    prior_opens=before["old_opens"],
                    opens=r["old_opens"],
                    proof=r["proof"],
                )
    assert observed == {k for k in prior if k[1] in ARMS}


def verify_partial(table, proof):
    expected = {
        "git-folder": "git",
        "git-omission": "git",
        "matching-paged": "ok",
        "unknown": "subject_id",
        "multiple": "subject_id",
        "wrong-path": "path",
        "incomplete": "draft",
        "offline": "draft",
        "no-record": "ok",
        "link-match": "ok",
        "link-digest": "subject_id",
        "link-unknown": "subject_id",
        "session-match": "ok",
        "session-conflict": "session_id",
        "session-unknown": "session_id",
    }
    assert Counter((r["arm"], r["case"]) for r in table) == Counter(
        (a, k) for a in ARMS for k in expected
    )
    for row in table:
        name = row["case"]
        if row["arm"] == "opt-in":
            assert row["reason"] == expected[name], row
            if name in ("matching-paged", "session-match"):
                assert row["placement"] == "A-B"
            if name == "no-record":
                assert (
                    row["placement"] == "A+B"
                    and proof[row["proof"]]["queries"][0]["total"] == 0
                )
        elif name.startswith("git-"):
            assert row["reason"] == "git"
        elif name.startswith("link-"):
            assert row["reason"] == "subject_id"
        else:
            assert row["placement"] == "A+B"


def verify(out=HERE / "results", write=False):
    if not __debug__:
        raise ValueError("Enable assertions")
    meta = json.loads((out / "provenance.json").read_text())
    assert meta["proposal"] == json.loads((HERE.parent / "revision.json").read_text())
    for root, files in [(ROOT, meta["code_and_references"]), (out, meta["outputs"])]:
        for name, sha in files.items():
            if digest(root / name) != sha:
                raise ValueError(f"Source or evidence changed: {name}")
    ids = meta["identities"]
    assert set(meta["inputs"].values()) == set(ids)
    proof = {
        r["key"]: r
        for r in map(json.loads, (out / "proof.jsonl").read_text().splitlines())
    }
    assert Counter(p["policy"] for p in proof.values()) == {
        "release": 8,
        "default": 146,
        "opt-in": 146,
    }
    for p in proof.values():
        check_invocation(p, ids)
    current = {name: rows(out / f"{name}.csv") for name in KEYS}
    scopes = {r["case"]: r["scope"] for r in rows(OLD / "paired.csv")}
    for arm in ARMS:
        prior_cases = [r for r in current["cli"] if r["arm"] == arm]
        assert Counter(
            (scopes[r["case"]], r["reason"])
            for r in prior_cases
            if scopes[r["case"]] not in ("deferred", "control")
        ) == {
            ("repeat", "ok"): 9,
            ("distinct", "subject_id"): 11,
            ("mixed", "subject_id"): 2,
        }
        for r in prior_cases:
            if scopes[r["case"]] == "repeat":
                p = proof[r["proof"]]
                originals = {
                    ids[h][0]
                    for path, h in p["before"].items()
                    if path.split("/")[0] == "sub-" + r["placement"]
                }
                assert originals == {ids[p["incoming"][0]][0]}
    changes = list(compare(current, proof))
    verify_partial(current["partial"], proof)
    for arm in ARMS:
        modified = [r for r in changes if r["arm"] == arm]
        assert {r["case"] for r in modified if r["section"] == "cache"} == {
            "normal/copy",
            "normal/hardlink",
            "normal/move",
        }
        decisions = [r for r in modified if r["section"] != "cache"]
        cases = ["different-session-legacy"]
        if arm == "opt-in":
            cases += ["partial-omission", "absent-folder"]
        assert [r["case"] for r in decisions] == [
            f"returning-subjects/{name}/incoming" for name in cases
        ]
        assert [r["result"] for r in decisions] == ["session_id"] + ["subject_id"] * (
            len(cases) - 1
        )
    omissions = [omission(p, ids) for p in proof.values() if p["hidden"]]
    for r in omissions:
        if r["case"] in ("partial-omission", "absent-folder", "matching-paged"):
            if r["arm"] == "opt-in":
                assert r["requests"] == 2 and r["warning"] == 1
                assert [q["page"] for q in proof[r["proof"]]["queries"]] == [1, 2]
            elif r["case"] == "partial-omission":
                assert r["complete_tree"] == "already mixed"
            elif r["case"] == "absent-folder":
                assert r["complete_tree"] == "first false reuse"
    for name, records in [("changes", changes), ("omissions", omissions)]:
        buffer = io.StringIO()
        writer = csv.DictWriter(
            buffer, fieldnames=list(records[0]), lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(records)
        path = out / f"{name}.csv"
        if write:
            path.write_text(buffer.getvalue())
        assert path.read_text() == buffer.getvalue()
    return {
        "click_calls": len(proof),
        "tables": {k: len(v) for k, v in current.items()},
        "synthetic_requests": sum(len(p["queries"]) for p in proof.values()),
        "refusals": sum(p["exit"] for p in proof.values()),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "results")
    parser.add_argument("--write", action="store_true")
    opts = parser.parse_args()
    print(verify(opts.out, opts.write))
