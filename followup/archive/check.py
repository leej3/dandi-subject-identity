"""Validate saved CLI evidence and rebuild the summary without network access."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[2]
DEFAULT = ROOT / "followup/results/archive"


def write(path, rows):
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def read(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def render(out):
    rows = read(out / "trials.csv")
    calls = read(out / "requests.csv")
    public = [r for r in rows if r["case"] != "synthetic" and int(r["flag"])]
    synthetic = [r for r in rows if r["case"] == "synthetic" and int(r["flag"])]
    lines = ["# Can the revised command verify dropped recordings?", ""]
    if public:
        arm = public[0]["arm"]
        pairs = {r["case"]: r for r in rows if not int(r["flag"])}
        evidence = [q for q in calls if q["arm"] == arm]
        positives = sum(int(r["should_match"]) for r in public)
        successful = sum(int(r["added"]) for r in public if int(r["should_match"]))
        refused = sum(int(r["exit"]) == 1 for r in public if not int(r["should_match"]))
        lines += [
            "## "
            + (
                "Live public draft metadata"
                if arm == "live"
                else "Offline manifest replay"
            ),
            "",
            f"Without `--archive-lookup`, the command refused all {len(public)} additions without a request.",
            f"With the flag, it accepted {successful} of {positives} matching repeats and refused {refused} of {len(public) - positives} conflicting additions.",
            "All existing links retained their exact paths and targets.",
            "Each successful copy matched its incoming file byte for byte in the expected folder.",
            "No refusal wrote a new NWB file.",
            "",
            "| Case | Earlier links | Default exit | Flag exit | Requests | Default ms | Flag ms | Request ms |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
        for r in public:
            default = pairs[r["case"]]
            lines.append(
                f"| {r['case']} | {r['priors']} | {default['exit']} | {r['exit']} | {r['requests']} | {float(default['wall_ms']):.1f} | {float(r['net_of_pause_ms']):.1f} | {float(r['request_ms']):.1f} |"
            )
        lines += [
            "",
            "In the two different-subject cases, we kept one recording from a shared folder and supplied the other ID.",
            "The mixed case uses two recordings with different IDs and stops at the first contradiction.",
            "The session cases use one earlier recording and a different filename for the incoming file.",
            "Every earlier recording in each fixture is a dropped link.",
            "",
            "We derived these annex keys from the recorded manifests.",
            "The keys do not independently establish the content of public NWB files.",
            "These tests cannot establish when users uploaded the recordings or how often the archive can help them.",
            "",
        ]
        if arm == "live":
            ok = sum(
                all(
                    q[k] == "1"
                    for k in ("path_match", "digest_match", "participant_match")
                )
                for q in evidence
            )
            ses = [q for q in evidence if q["session_match"]]
            times = [float(q["elapsed_ms"]) for q in evidence]
            lines += [
                f"The archive agreed with the exact path, SHA-256 and participant in {ok} of {len(evidence)} responses.",
                f"Of {len(ses)} requests with a recorded session ID, {sum(q['session_match'] == '1' for q in ses)} returned the same session ID.",
                f"Median GET time was {median(times):.1f} ms, ranging from {min(times):.1f} to {max(times):.1f} ms.",
                f"The requests transferred {sum(int(q['wire_body_bytes']) for q in evidence):,} response body bytes.",
                "The flag times exclude deliberate rate limiting.",
                "These are individual Click invocations within one running process, with a fresh input path for each invocation.",
                "A successful addition includes copying the file while a refusal can stop earlier.",
                "",
            ]
    lines += [
        "## Independent synthetic content check",
        "",
        "We hashed a synthetic NWB file, verified its annex key and dropped its content.",
        "The command accepted a matching simulated response.",
        f"It stopped on {sum(int(r['exit']) == 1 for r in synthetic)} of {len(synthetic) - 1} negative controls, including offline, missing, conflicting and changed assets.",
        "This test made no network requests.",
        "",
        "See [trials](trials.csv), [requests](requests.csv), [methods](../../archive/README.md) and [provenance](provenance.json).",
    ]
    return "\n".join(lines) + "\n"


def report(out):
    (out / "README.md").write_text(render(out))


def replay(total, queries):
    """Require one usable exact response per earlier recording."""
    return len(queries) == total and all(
        q["status"] == "200"
        and q["more"] == "0"
        and q["path_match"] == q["digest_match"] == q["incoming_match"] == "1"
        for q in queries
    )


def check(out=DEFAULT):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    meta = json.loads((out / "provenance.json").read_bytes())
    for file, ref in meta["outputs"].items():
        assert sha(out / file) == ref, file
    for file, ref in meta["code"].items():
        assert sha(ROOT / file) == ref, file
    index = ROOT / "data/index.json"
    assert sha(index) == meta["index_sha256"]
    assert meta["manifests"].items() <= json.loads(index.read_bytes()).items()
    assert render(out) == (out / "README.md").read_text()
    rows = read(out / "trials.csv")
    calls = read(out / "requests.csv")
    assert len(rows) == (31 if meta["manifests"] else 15)
    n_live = sum(int(c["live"]) for c in calls)
    assert n_live in ((12, 13) if meta["live"] else (0,))
    assert all(int(c["retries"]) == 0 for c in calls)
    assert len({(r["case"], r["arm"]) for r in rows}) == len(rows)
    assert sum(int(r["requests"]) for r in rows) == len(calls)
    for row in rows:
        flag = int(row["flag"])
        queries = [
            q for q in calls if q["case"] == row["case"] and q["arm"] == row["arm"]
        ]
        assert int(row["requests"]) == len(queries) <= int(row["priors"])
        assert int(row["earlier_preserved"]) == 1
        success = flag and int(row["should_match"])
        assert replay(int(row["priors"]), queries) == bool(success)
        assert int(row["exit"]) == 1 - success and int(row["added"]) == success
        assert row["decision"] == ("reuse" if success else row["needed"])
        assert bool(flag) == bool(queries)
        if row["arm"] != "live":
            assert not int(row["connections"])
        if success:
            assert len(queries) == int(row["priors"])
            assert all(q["incoming_match"] == "1" and q["more"] == "0" for q in queries)
        if row["arm"] in ("live", "manifest"):
            for q in queries:
                assert q["status"] == "200" and q["path_match"] == "1"
                assert q["digest_match"] == q["participant_match"] == "1"
                assert q["session_match"] in ("", "1")
                if row["needed"] == "session_id":
                    assert q["session_match"] == "1"
            assert bool(success) == all(int(q["incoming_match"]) for q in queries)
    print("Verified", len(rows), "Click trials and", len(calls), "request records")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=DEFAULT)
    check(p.parse_args().output)
