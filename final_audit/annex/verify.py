"""Check saved measurements and print elapsed times. No CLI or network required."""

from collections import defaultdict
import csv
import json
from pathlib import Path
from statistics import median
import sys
from types import SimpleNamespace

from growth import check_growth
from measure import BASE, CACHE, HERE, ROOT, sha

STATES = ("cold", "warm", "dropped")


def read(capture):
    proof = json.loads((capture / "capture.json").read_text())
    path = capture / "observations.csv"
    assert proof["observations"] == sha(path)
    assert proof["annex_lock"] == sha(ROOT / "experiments/annex/pixi.lock")
    for script, digest in proof["scripts"].items():
        assert sha(ROOT / script) == digest, script
    with path.open(newline="") as fp:
        rows = [
            SimpleNamespace(
                **{
                    k: v if k in ("test", "label") else int(v or 0)
                    for k, v in row.items()
                }
            )
            for row in csv.DictReader(fp)
        ]
    for row in rows:
        assert not row.network
        assert row.command_ns > 0
        assert (
            (row.process_ns > row.command_ns)
            if row.test != "growth"
            else not row.process_ns
        )
        assert (
            proof["min_bytes"] * row.sha256_reads
            <= row.sha256_bytes
            <= proof["max_bytes"] * row.sha256_reads
        )
    print(capture.name, proof["cli"][:8], len(rows), "calls")
    return proof, rows


def check(capture):
    proof, rows = read(capture)
    base = proof["cli"] == BASE
    groups = defaultdict(list)
    controls, growth = {}, []
    for r in rows:
        if r.test == "growth":
            growth.append(r)
        elif r.test not in STATES:
            assert r.test not in controls
            controls[r.test] = r
        else:
            n = r.prior
            assert r.step == 1 and r.mock_gets == 0
            checked = not (r.label == "plain" and proof["cli"] in {BASE, CACHE})
            assert r.exit == int(base and checked and r.test == "dropped")
            assert r.stat_hits == n * (checked and r.test == "warm")
            assert r.annex_hits == n * (checked and r.test == "dropped" and not base)
            assert r.metadata_reads == n * (checked and r.test == "cold")
            assert r.sha256_reads == r.metadata_reads * (not base)
            assert r.payload_opens == r.hdf5_opens + r.sha256_reads
            assert r.hdf5_opens == 4 * r.metadata_reads
            groups[r.label, n, r.test].append(r)
    labels = ["plus", "plain"] if proof["plain"] else ["plus"]
    assert len(groups) == len(labels) * len(proof["sizes"]) * len(STATES)
    print("  label   size    cold    warm dropped  (median ms, process / command)")
    for label in labels:
        for n in proof["sizes"]:
            data = []
            for state in STATES:
                sample = groups[label, n, state]
                assert [r.rep for r in sample] == list(range(1, proof["reps"] + 1))
                data.append(
                    " / ".join(
                        f"{median(getattr(r, k) for r in sample) / 1e6:.1f}"
                        for k in ("process_ns", "command_ns")
                    )
                )
            print(f"  {label:5s} {n:6d}", "    ".join(data))
    if not proof["controls"]:
        assert not growth and not controls
        return proof, groups, rows
    accepted = {"cached-and-listed", "draft-match", "locked-session", "dropped-session"}
    refused = {
        "locked-conflict",
        "dropped-conflict",
        "disabled",
        "no-cache",
        "draft-conflict",
        "draft-digest",
        "after-draft",
        "dropped-session-conflict",
    }
    (accepted if proof["cli"] == CACHE else refused).add("disagreement")
    assert controls.keys() == accepted | refused
    for name, r in controls.items():
        assert r.exit == int(name in refused)
        assert r.mock_gets == int(
            name
            in {
                "cached-and-listed",
                "disagreement",
                "draft-match",
                "draft-conflict",
                "draft-digest",
            }
        )
        assert r.prior == 1
        assert r.annex_hits == int(
            name
            in {
                "cached-and-listed",
                "disagreement",
                "dropped-conflict",
                "dropped-session",
                "dropped-session-conflict",
            }
        )
        if not name.startswith("locked-"):
            assert (
                r.payload_opens
                == r.metadata_reads
                == r.hdf5_opens
                == r.sha256_reads
                == 0
            )
    print(
        "  controls:",
        len(accepted),
        "accepted,",
        len(refused),
        "refused,",
        sum(r.mock_gets for r in controls.values()),
        "simulated GETs",
    )
    assert len(growth) == 52
    for i, r in enumerate(growth, 1):
        assert (
            r.exit
            == r.payload_opens
            == r.hdf5_opens
            == r.metadata_reads
            == r.sha256_reads
            == r.mock_gets
            == 0
        )
        assert r.prior == r.step == i and r.stat_hits == i - 1 and r.annex_hits == 1
    print(
        "  growing folder:",
        sum(r.annex_hits for r in growth),
        "annex hits,",
        sum(r.stat_hits for r in growth),
        "stat hits,",
        f"{sum(r.command_ns for r in growth) / 1e9:.3f} s",
    )

    return proof, groups, rows


def compare(first, second):
    old, baseline, _ = first
    new, revised, _ = second
    assert old["paired_cli"] == new["cli"] and new["paired_cli"] == BASE
    for field in (
        "generator_cli",
        "versions",
        "min_bytes",
        "max_bytes",
        "sizes",
        "reps",
        "plain",
    ):
        assert old[field] == new[field]
    assert baseline.keys() == revised.keys()
    print("Paired command differences in ms (revised minus baseline, median)")
    for label, n, state in revised:
        if state != "cold":
            continue
        deltas = []
        for test in STATES:
            key = label, n, test
            if baseline[key][0].exit != revised[key][0].exit:
                deltas.append("baseline refused")
            else:
                times = [
                    b.command_ns - a.command_ns
                    for a, b in zip(baseline[key], revised[key], strict=True)
                ]
                deltas.append(f"{median(times) / 1e6:+.1f}")
        print(f"  {label:5s} {n:6d}", "    ".join(deltas))


def outcomes(rows):
    return [
        {k: v for k, v in vars(row).items() if k not in {"command_ns", "process_ns"}}
        for row in rows
        if row.rep == 1
    ]


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable Python assertions")
    folders = sys.argv[1:] or [
        HERE / s for s in ("baseline", "cache", "final", "regression")
    ]
    results = [check(Path(folder)) for folder in folders]
    baseline = next((r for r in results if r[0]["cli"] == BASE), None)
    revised = next((r for r in results if r[0]["paired_cli"] == BASE), None)
    if revised and baseline:
        compare(baseline, revised)
    if revised:
        for proof, _, rows in results:
            if proof["plain"] and proof["controls"] and proof["paired_cli"] is None:
                assert outcomes(rows) == outcomes(revised[2])
                print("Matched", len(outcomes(rows)), "calls, excluding times")
    if not sys.argv[1:]:
        check_growth(HERE / "growth.json")
