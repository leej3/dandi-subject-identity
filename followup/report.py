"""Rebuild and cross-check the revised proposal comparison offline."""

import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
import tempfile

from audit.common import record, sha, write_csv

ROOT = Path("followup/results")
PRIOR = Path("results/returning-subjects")
REFERENCE = [
    PRIOR / "paired.csv",
    PRIOR / "snapshot.csv",
    Path("results/existing-layouts/layouts.csv"),
    Path("results/experiments/provenance.json"),
]


def read(p):
    with p.open(newline="") as f:
        return list(csv.DictReader(f))


def metadata(name):
    return json.loads((ROOT / name).read_text())


def validate():
    pin = metadata("native/provenance.json")["pin"]
    for name in (
        "native/provenance.json",
        "io/provenance.json",
        "independent.json",
        "layouts.json",
        "keys.json",
    ):
        m = metadata(name)
        for key, value in m["inputs"].items():
            assert sha(key) == value, key
        for key, value in m.get("outputs", {}).items():
            assert sha(ROOT / Path(name).parent / key) == value, key
        if name != "keys.json":
            assert m["pin"] == pin
    for name, field in (
        ("archive/provenance.json", "pin"),
        ("timing/run.json", "cli"),
        ("trials/provenance.json", "proposal"),
        ("growth/provenance.json", "pin"),
        ("mixed/provenance.json", "pin"),
        ("arrivals/provenance.json", "pin"),
    ):
        assert metadata(name)[field] == pin, name
    for command in (
        "trials.check",
        "timing.report --verify",
        "archive.check",
        "growth --verify",
        "mixed --verify --out followup/results/mixed",
        "arrivals --verify --out followup/results/arrivals",
    ):
        subprocess.run(
            [sys.executable, "-m", *("followup." + command).split()], check=True
        )
    return pin


def paired(rows, arms):
    pairs = Counter()
    for r in rows:
        pairs[
            tuple(r[k] for k in ("dandiset", "scenario", "order", "release", *arms))
        ] += int(r["trials"])
    return pairs


def compare(out):
    decisions = read(ROOT / "native/decisions.csv")
    assert paired(decisions, ("none", "readable")) == paired(
        read(PRIOR / "paired.csv"), ("proposal", "complete")
    )
    totals = defaultdict(Counter)
    drafts = defaultdict(set)
    for r in decisions:
        for arm in ("release", "none", "readable", "optimistic"):
            key = r["scenario"], r["order"], arm
            drafts[key].add(r["dandiset"])
            t = totals[key]
            n = int(r["trials"])
            t["trials"] += n
            t[r[arm]] += n
            if r["release"] == "reuse" and r["none"] == "blocked":
                t["previous_new_blocks"] += n
                t["restored"] += n * (r[arm] == "reuse")
                t["remaining"] += n * (r[arm] == "blocked")
    columns = "trials reuse split blocked mixed grouped refused separate unknown previous_new_blocks restored remaining"
    write_csv(
        out / "comparison.csv",
        "scenario order arm drafts " + columns,
        (
            (*key, len(drafts[key]), *(t[c] for c in columns.split()))
            for key, t in sorted(totals.items())
        ),
    )

    # Reconcile the exact earlier cohort by draft, scenario and folder size.
    actual, expected, batch = Counter(), Counter(), {}
    for r in read(ROOT / "native/native.csv"):
        if r["scenario"] == "root-batch":
            assert r["trials"] == "1" and r["dandiset"] not in batch
            batch[r["dandiset"]] = int(r["outcome"] == "refused")
            continue
        if r["outcome"] == "reuse":
            assert r["required"] == r["calls"]
        actual[
            r["dandiset"], r["scenario"], r["required"], r["evidence"], r["outcome"]
        ] += int(r["trials"])
    assert batch == {
        r["dandiset"]: int(r["rejected"])
        for r in read(REFERENCE[2])
        if r["scenario"] == "root-batch"
        and r["policy"] == "proposal"
        and int(r["files"])
    }
    snapshot = [r for r in read(PRIOR / "snapshot.csv") if r["order"] == "primary"]
    for r in snapshot:
        assert r["eligible"] == "1"
        for arm, ok in (
            ("none", False),
            ("readable", True),
            ("optimistic", r["files"] == r["archive_files"]),
        ):
            expected[
                r["dandiset"],
                r["scenario"],
                r["files"],
                arm,
                "reuse" if ok else "blocked",
            ] += int(r["count"])
    assert expected == actual
    write_csv(
        out / "availability.csv",
        "scenario unit local_fraction dropped_link_fraction trials default_reuse opt_in_reuse additional_reuse",
        availability(snapshot),
    )
    return dict(
        label_calls=3 * sum(int(r["trials"]) for r in decisions) + len(batch),
        batch_drafts=len(batch),
        batch_refused=sum(batch.values()),
    )


def availability(rows):
    """All paths visible. Vary local availability and the fraction of eligible drops."""
    for name in sorted({r["scenario"] for r in rows}):
        groups = [
            (int(r["count"]), int(r["files"]), int(r["archive_files"]))
            for r in rows
            if r["scenario"] == name
        ]
        for unit in ("file", "folder"):
            for local in (0, 0.5, 0.9, 0.99, 1):
                for link in (0, 0.5, 1):
                    before, extra = 0, 0
                    for count, n, a in groups:
                        if unit == "file":
                            p = local**n
                            q = local ** (n - a) * (local + (1 - local) * link) ** a
                        else:
                            p = local
                            q = local + (1 - local) * link * (n == a)
                        before += count * p
                        extra += count * max(0, q - p)
                    yield (
                        name,
                        unit,
                        local,
                        link,
                        sum(v[0] for v in groups),
                        round(before, 2),
                        round(before + extra, 2),
                        round(extra, 2),
                    )


def live(out):
    rows = read(ROOT / "archive/trials.csv")
    controls = {r["case"]: r for r in rows if r["arm"] == "disabled"}
    calls = [
        float(r["elapsed_ms"])
        for r in read(ROOT / "archive/requests.csv")
        if r["live"] == "1"
    ]
    observations = []
    for r in rows:
        if r["arm"] != "live":
            continue
        base = controls[r["case"]]
        assert base["requests"] == "0" and base["exit"] == "1"
        observations.append(
            (
                r["case"],
                "manifest",
                int(r["priors"]),
                int(r["should_match"]),
                int(r["exit"]),
                int(r["requests"]),
                float(base["wall_ms"]),
                float(r["net_of_pause_ms"]),
                float(r["request_ms"]),
            )
        )
    independent = metadata("independent.json")
    for case in ("same", "different"):
        a, b = [r for r in independent["trials"] if r["case"] == case]
        assert not a["archive"] and not a["calls"] and a["exit"] == 1
        assert a["old_preserved"] and b["old_preserved"] and b["archive"]
        assert a["synthetic_sha256"] == b["synthetic_sha256"]
        (call,) = b["calls"]
        assert call["status"] == 200 and call["exact_path"] and call["digest_match"]
        assert call["participant_agrees"] == b["placed"] == (case == "same")
        calls.append(call["ms"])
        observations.append(
            (
                "001203-" + case,
                "checkout",
                1,
                int(case == "same"),
                b["exit"],
                1,
                a["wall_ms"],
                b["wall_ms"],
                call["ms"],
            )
        )
    for _, _, n, match, code, gets, *_ in observations:
        assert match == 1 - code and 0 < gets <= n and (not match or gets == n)
    assert sum(r[5] for r in observations) == len(calls)
    write_csv(
        out / "live.csv",
        "case key_source priors match flag_exit gets default_ms flag_ms request_ms delta_ms",
        ((*r, round(r[7] - r[6], 3)) for r in observations),
    )
    return dict(
        pairs=len(observations),
        matches=sum(r[3] for r in observations),
        gets=len(calls),
        median_ms=median(calls),
        range_ms=[min(calls), max(calls)],
        checkout_links=independent["observed_dropped_sha256e"],
    )


def annex():
    layouts = metadata("layouts.json")["trials"]
    assert len({(r["backend"], r["directory"], r["flag"]) for r in layouts}) == 16
    for r in layouts:
        ok = r["flag"] and r["backend"] in ("SHA256", "SHA256E")
        assert r["inside"] and r["mock_gets"] == int(ok) == 1 - r["exit"]
    trees = metadata("keys.json")["results"]
    totals = Counter()
    for r in trees.values():
        totals.update({k: v for k, v in r.items() if k != "commit"})
        assert r["sampled"] == r["sampled_match"]
        assert (
            r["verified"] + r.get("digest_missing", 0) == r["SHA256E"] == r["git_links"]
        )
        assert r["git_links"] + r.get("missing_path", 0) == r["nwb"]
    return dict(trees=len(trees), **totals)


def reads(out):
    grouped = defaultdict(list)
    for r in read(ROOT / "io/reads.csv"):
        assert r["network"] == "0"
        assert r["opens"] == r["hdf5"]
        assert int(r["hits"]) + int(r["misses"]) == int(r["calls"])
        key = tuple(
            r[k]
            for k in "workflow scenario prior total incoming cache flag outcome".split()
        )
        grouped[key].append(r)
    results = []
    for key, rows in sorted(grouped.items()):
        assert sorted(int(r["rep"]) for r in rows) == [1, 2, 3, 4, 5]
        metrics = [
            median(int(r[k]) for r in rows)
            for k in "calls hits misses opens logical_bytes wall_ns getter_ns".split()
        ]
        results.append(
            [*key, *metrics[:-2], *(round(v / 1e6, 3) for v in metrics[-2:])]
        )
    write_csv(
        out / "reads.csv",
        "workflow scenario prior total incoming cache flag outcome calls hits misses opens logical_bytes command_ms getter_ms",
        results,
    )


def build(out):
    pin = validate()
    out.mkdir(parents=True, exist_ok=True)
    reads(out)
    stats = dict(native=compare(out), live=live(out), keys=annex())
    (out / "summary.json").write_text(
        json.dumps(stats, sort_keys=True, indent=2) + "\n"
    )
    products = [
        "comparison.csv",
        "reads.csv",
        "live.csv",
        "availability.csv",
        "summary.json",
    ]
    captures = sorted(
        p
        for p in ROOT.rglob("*")
        if p.is_file()
        and (
            p.parent != ROOT
            or p.name in ("layouts.json", "keys.json", "independent.json")
        )
    )
    record(
        out,
        "python -m followup.report --out followup/results",
        REFERENCE + captures,
        [out / p for p in products],
        ["followup/report.py"],
        previous_diff=json.loads(REFERENCE[3].read_text())["diff_sha256"],
        proposal=pin,
        live=False,
    )
    return [*products, "provenance.json"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--out", type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run with assertions enabled")
    if args.verify:
        Path("scratch").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir="scratch") as tmp:
            for name in build(Path(tmp)):
                if sha(Path(tmp) / name) != sha(ROOT / name):
                    raise ValueError(f"Different follow-up output: {name}")
        print(
            "Verified revised CLI capture, comparison and availability tables offline"
        )
    else:
        build(args.out)


if __name__ == "__main__":
    main()
