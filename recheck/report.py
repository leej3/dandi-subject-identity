"""Regenerate the comparison without a CLI checkout, manifests or service calls."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
import csv
import gzip
import json
from pathlib import Path
from statistics import median, quantiles
import subprocess
import sys
from tempfile import TemporaryDirectory
from audit.common import sha, write_csv

ROOT = Path("recheck")
OBS = ROOT / "results"
OLD = Path("followup/results")
SUMMARY = OBS / "summary"


def read(path):
    with (
        gzip.open(path, "rt", newline="")
        if path.suffix == ".gz"
        else path.open(newline="")
    ) as f:
        return list(csv.DictReader(f))


def number(items, k):
    return sum(int(x[k]) for x in items)


def save(out, name, rows):
    write_csv(out / (name + ".csv"), " ".join(rows[0]), [r.values() for r in rows])


def ms(n):
    return round(n / 1e6, 3)


def md(rows, key):
    return median(int(r[key]) for r in rows)


def decisions(out):
    for path in ("arrivals/arrivals.csv", "growth/paired.csv", "growth/batches.csv"):
        assert sha(OBS / path) == sha(OLD / path)
    for name in ["decisions.csv", "native.csv"]:
        assert sha(OBS / "prior" / name) == sha(OLD / "native" / name)
    for sub in ("prior", "native"):
        detail = read(OBS / sub / "ordered.csv.gz")
        group = read(OBS / sub / "decisions.csv")
        assert Counter(tuple(r.values())[:7] for r in detail) == Counter(
            {tuple(r.values())[:7]: int(r["trials"]) for r in group}
        )
    rows = defaultdict(list)
    for a, b in zip(
        read(OBS / "prior/ordered.csv.gz"),
        read(OBS / "native/ordered.csv.gz"),
        strict=True,
    ):
        assert all(
            a[k] == b[k]
            for k in (
                "dandiset",
                "scenario",
                "order",
                "release",
                "readable",
                "session_readable",
            )
        )
        rows[a["scenario"], a["order"]].append((a, b))
    table = []
    for (scenario, order), pairs in sorted(rows.items()):
        for evidence in ["none", "readable", "optimistic"]:
            stat = Counter(b[evidence] for a, b in pairs)
            table.append(
                dict(
                    test=scenario,
                    order=order,
                    evidence=evidence,
                    eligible=len(pairs),
                    prior_reuse=sum(a[evidence] == "reuse" for a, b in pairs),
                    **{
                        k: stat[k]
                        for k in [
                            "reuse",
                            "split",
                            "blocked",
                            "mixed",
                            "grouped",
                            "separate",
                            "refused",
                            "unknown",
                        ]
                    },
                    newly_blocked=sum(
                        a[evidence] == "reuse" and b[evidence] == "blocked"
                        for a, b in pairs
                    ),
                    drafts_changed=len(
                        {b["dandiset"] for a, b in pairs if a[evidence] != b[evidence]}
                    ),
                    wrong_session=sum(
                        b["session_" + evidence] in ("wrong", "mixed") for a, b in pairs
                    ),
                )
            )
    save(out, "outcomes", table)
    assert sum(x["eligible"] for x in table if x["evidence"] == "readable") == 56848
    assert all(not (x["grouped"] + x["mixed"] + x["wrong_session"]) for x in table)
    native = read(OBS / "native/native.csv")
    batch = [x for x in native if x["scenario"] == "root-batch"]
    assert len(batch) == 618 and sum(x["outcome"] == "refused" for x in batch) == 5
    checks = read(OBS / "sessions/coverage.csv")
    assert len(checks) == 982 and number(checks, "nwb") == 240172
    assert number(checks, "both") == 0
    base = read(OBS / "sessions/prior.csv")
    new = read(OBS / "sessions/proposal.csv")
    assert sum(int(x["trials"]) for x in new) == 596
    assert len(base) == len(new) == 23
    for a, b in zip(base, new, strict=True):
        assert (a["dandiset"], a["trials"]) == (b["dandiset"], b["trials"])
        assert (a["outcome"], b["outcome"]) == ("wrong-session", "refused")
    extras = []
    for label, path, field in [
        ("arrival", "arrivals/arrivals.csv", "actual"),
        ("growth", "growth/paired.csv", "readable"),
    ]:
        groups = defaultdict(Counter)
        for r in read(OBS / path):
            if r["order"] == "primary" and r.get("evidence", "readable") == "readable":
                groups[r["scenario"]][r[field]] += int(r.get("trials", 1))
        for scenario, counts in sorted(groups.items()):
            assert not counts["grouped"] and not counts["mixed"]
            extras.extend(
                dict(test=label, scenario=scenario, outcome=k, trials=n)
                for k, n in sorted(counts.items())
            )
    save(out, "additions", extras)


def performance(out):
    fresh = defaultdict(dict)
    sequences = defaultdict(list)
    for r in read(OBS / "weekly/additions.csv"):
        n, step = int(r["prior"]), int(r["step"])
        key = (r["arm"], int(r["rep"]))
        count = n if r["group"] == "plus" else 0
        misses = (n if step == 1 else min(n, 1)) if r["arm"] == "prior" and count else 0
        assert int(r["hits"]) == count - misses and int(r["misses"]) == misses
        assert int(r["opens"]) == int(r["hdf5"]) == 4 * misses and not int(r["network"])
        if r["kind"] == "fresh":
            initial = n - step + 1 if step else int(r["incoming"])
            assert int(r["process_ns"]) > 0
            fresh[r["group"], initial, step][key] = r
        else:
            assert not int(r["process_ns"]) and n == step
            if step:
                sequences[key].append(r)
    assert len(fresh) == 15 and len(sequences) == 10
    rows = []
    for (group, n, step), tests in sorted(fresh.items()):
        assert len(tests) == 6
        for arm in ("prior", "proposal"):
            trials = [tests[arm, j] for j in range(3)]
            r = dict(label=group, initial=n, step=step, arm=arm, replicates=len(trials))
            for k in ("command", "process", "getter", "prime"):
                r[k + "_ms"] = ms(md(trials, k + "_ns"))
            for k in ("hits", "misses", "opens", "logical_bytes"):
                r[k] = md(trials, k)
            for k in ("command", "process"):
                deltas = [
                    int(t[k + "_ns"]) - int(tests["prior", j][k + "_ns"])
                    for j, t in enumerate(trials)
                ]
                r[k + "_paired_delta_ms"] = ms(median(deltas))
            rows.append(r)
    save(out, "fresh", rows)
    weekly = []
    for arm in ("prior", "proposal"):
        chains = [sequences[arm, j] for j in range(5)]
        assert all([int(t["step"]) for t in s] == list(range(1, 53)) for s in chains)
        times = [int(t["command_ns"]) for s in chains for t in s]
        totals = [number(s, "command_ns") for s in chains]
        row = dict(
            arm=arm,
            chains=len(chains),
            repeats=52,
            median_chain_ms=ms(median(totals)),
            min_chain_ms=ms(min(totals)),
            max_chain_ms=ms(max(totals)),
            median_step_ms=ms(median(times)),
            p95_step_ms=ms(quantiles(times, n=100, method="inclusive")[94]),
            week53_ms=ms(md([s[-1] for s in chains], "command_ns")),
        )
        for k in ("hits", "misses", "opens", "logical_bytes", "getter_ns", "prime_ns"):
            row[k] = median(number(s, k) for s in chains)
        weekly.append(row)
    save(out, "weekly", weekly)
    groups = defaultdict(list)
    for r in read(OBS / "cold.csv"):
        assert r["exit"] == r["network"] == "0"
        assert int(r["gets"]) == int(r["arm"] == "proposal" and r["flag"] == "enabled")
        assert int(r["misses"]) == (int(r["prior"]) if r["cache"] == "cold" else 0)
        groups[int(r["prior"]), r["arm"], r["cache"], r["flag"]].append(r)
    assert len(groups) == 32 and all(len(v) == 3 for v in groups.values())
    save(
        out,
        "legacy",
        [
            dict(
                priors=n,
                arm=arm,
                cache=c,
                flag=f,
                wall_ms=ms(md(v, "wall_ns")),
                getter_ms=ms(md(v, "getter_ns")),
                opens=md(v, "opens"),
                mock_gets=md(v, "gets"),
            )
            for (n, arm, c, f), v in sorted(groups.items())
        ],
    )


def archive(out):
    reference = read(OLD / "live.csv")
    saved = read(OBS / "replay/trials.csv")
    counted = read(OBS / "live/trials.csv")
    assert len(counted) == len(saved) == 2 * len(reference) == 20
    for a, b in zip(saved, counted, strict=True):
        assert all(
            a[k] == b[k]
            for k in "case links should_reuse exit added warn gets assets matched_links".split()
        )
        assert int(b["gets"]) == int(b["mode"] == "live")
        assert int(b["added"]) == int(b["mode"] == "live" and b["should_reuse"] == "1")
        assert int(b["retries"]) == 0
    prev = Counter()
    for r in read(OLD / "archive/requests.csv"):
        if int(r["live"]):
            prev[r["case"]] += int(r["body_bytes"])
    for r in json.loads((OLD / "independent.json").read_bytes())["trials"]:
        if r["archive"]:
            prev["001203-" + r["case"]] = r["calls"][0]["bytes"]
    rows = []
    for a, b in zip(reference, counted[1::2], strict=True):
        assert (
            a["case"] == b["case"]
            and a["flag_exit"] == b["exit"]
            and a["match"] == b["should_reuse"]
        )
        assert a["priors"] == b["links"] == b["matched_links"]
        rows.append(
            dict(
                case=a["case"],
                exit=b["exit"],
                old_calls=a["gets"],
                calls=b["gets"],
                assets=b["assets"],
                old_ms=a["flag_ms"],
                ms=b["elapsed_ms"],
                old_body_bytes=prev[a["case"]],
                body_bytes=b["body_bytes"],
            )
        )
    assert sum(prev.values()) > 0 and all(r["old_body_bytes"] for r in rows)
    save(out, "live", rows)
    mixed = read(OBS / "mixed/trials.csv")
    assert len(mixed) == 15
    for r in mixed:
        assert int(r["gets"]) == int(r["mode"] != "off")
        assert int(r["added"]) == int(r["mode"] == "match") == 1 - int(r["exit"])


def build(dest):
    dest.mkdir(parents=True)
    decisions(dest)
    performance(dest)
    archive(dest)
    print("Rebuilt tables from recorded observations")


def main():
    p = ArgumentParser()
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    if args.out:
        build(args.out)
        return
    assert __debug__
    record = json.loads((ROOT / "provenance.json").read_bytes())
    for name, value in record["hashes"].items():
        assert sha(name) == value, name
    subprocess.run([sys.executable, "-m", "recheck.controls.check"], check=True)
    subprocess.run([sys.executable, "-m", "recheck.edge", "--verify"], check=True)
    Path("scratch").mkdir(exist_ok=True)
    with TemporaryDirectory(dir="scratch") as tmp:
        regenerated = Path(tmp) / "summary"
        build(regenerated)
        assert {p.name: sha(p) for p in regenerated.iterdir()} == {
            p.name: sha(p) for p in SUMMARY.iterdir()
        }
    print("Verified all recorded checksums and rebuilt the summaries byte for byte")


if __name__ == "__main__":
    main()
