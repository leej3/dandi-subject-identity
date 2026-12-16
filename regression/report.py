"""Compare the pre-fix and post-fix results, without access to private data."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import median, quantiles
import subprocess
import sys
from tempfile import TemporaryDirectory

from audit.common import sha
from recheck.controls import check
from recheck.report import read, save, number, ms

ROOT = Path("regression")
OUT = ROOT / "results"
OLD = Path("recheck/results")


def consistency(out):
    check.HERE = OUT
    print(check.verify(OUT / "controls"))
    prior = Path("recheck/controls/results")
    extra = []
    for name in [
        "cli",
        "scenarios",
        "defaults",
        "cache",
        "partial",
        "omissions",
        "changes",
    ]:
        a = read(prior / (name + ".csv"))
        b = read(OUT / "controls" / (name + ".csv"))
        for r, s in zip(a, b, strict=True):
            diff = {k for k in r if r[k] != s[k]}
            if diff:
                assert diff == {"old_opens", "old_hdf5"} and r["exit"] == "1"
                assert abs(int(r["old_opens"]) - int(s["old_opens"])) == 4
                extra.append(
                    dict(
                        table=name,
                        case=r["case"],
                        arm=r["arm"],
                        before=r["old_opens"],
                        after=s["old_opens"],
                        exit=r["exit"],
                    )
                )
    changed = []
    for a, b in zip(
        read(Path("recheck/edge/cases.csv")), read(OUT / "edge/cases.csv"), strict=True
    ):
        assert all(
            a[k] == b[k]
            for k in (
                "case",
                "prior",
                "incoming",
                "local",
                "draft",
                "flag",
                "prior_preserved",
            )
        )
        if a != b:
            assert b["case"] in ("json-stale", "dotted-prefix")
            assert a["exit"] == "0" and b["exit"] == "1" and b["added"] == "0"
            if b["case"] == "json-stale":
                assert b["outcome"] == "stale-subject_id" and b["mock_gets"] == "0"
            else:
                assert b["outcome"] == "session_id"
            changed.append(
                dict(
                    case=b["case"],
                    flag=b["flag"],
                    before=a["outcome"],
                    after=b["outcome"],
                    requests=b["mock_gets"],
                )
            )
    assert len(changed) == 4
    save(out, "resolved", changed)
    if extra:
        save(out, "refusal_order", extra)


def paired(arms):
    a, b = arms["prior"], arms["proposal"]
    assert a.keys() == b.keys()
    result = {"pairs": len(a)}
    for name in next(iter(a.values())):
        old = [a[k][name] for k in sorted(a)]
        new = [b[k][name] for k in sorted(b)]
        diffs = [v - u for u, v in zip(old, new, strict=True)]
        result.update(
            {
                name + "_before_ms": ms(median(old)),
                name + "_after_ms": ms(median(new)),
                name + "_paired_delta_ms": ms(median(diffs)),
                name + "_median_change_pct": round(
                    100 * (median(new) / median(old) - 1), 2
                ),
                name + "_min_delta_ms": ms(min(diffs)),
                name + "_max_delta_ms": ms(max(diffs)),
            }
        )
    return result


def perf(out):
    fresh = defaultdict(lambda: defaultdict(dict))
    weeks = defaultdict(list)
    for r in read(OUT / "weekly/additions.csv"):
        n, step, rep = map(int, (r["prior"], r["step"], r["rep"]))
        assert all(
            r[k] == "0" for k in ["network", "misses", "opens", "hdf5", "logical_bytes"]
        )
        assert int(r["hits"]) == (n if r["group"] == "plus" else 0)
        if r["kind"] == "sequence":
            if step:
                weeks[r["arm"], rep].append(r)
        else:
            initial = n - step + 1 if step else int(r["incoming"])
            fresh[r["group"], initial, step][r["arm"]][rep] = dict(
                command=int(r["command_ns"]), process=int(r["process_ns"])
            )
    assert len(fresh) == 15 and all(
        len(g[arm]) == 5 for g in fresh.values() for arm in ("prior", "proposal")
    )
    save(
        out,
        "fresh",
        [
            dict(group=g, initial=n, step=s, **paired(v))
            for (g, n, s), v in sorted(fresh.items())
        ],
    )
    weekly = []
    totals = defaultdict(dict)
    for arm in ("prior", "proposal"):
        pooled = []
        for rep in range(5):
            runs = weeks[arm, rep]
            assert [int(x["step"]) for x in runs] == list(range(1, 53))
            assert number(runs, "hits") == 1378
            totals[arm][rep] = dict(
                total=number(runs, "command_ns"), final=int(runs[-1]["command_ns"])
            )
            pooled.extend(int(x["command_ns"]) for x in runs)
        weekly.append(
            dict(
                arm=arm,
                chains=5,
                repeats=52,
                median_total_ms=ms(median(v["total"] for v in totals[arm].values())),
                median_step_ms=ms(median(pooled)),
                p95_ms=ms(quantiles(pooled, n=100, method="inclusive")[94]),
                median_final_ms=ms(median(v["final"] for v in totals[arm].values())),
                hits_per_chain=1378,
                misses=0,
                old_opens=0,
            )
        )
    save(out, "weekly", weekly)
    save(out, "paired_chains", [paired(totals)])
    tests = defaultdict(lambda: defaultdict(dict))
    for r in read(OUT / "evidence/cost.csv"):
        n = int(r["prior"])
        assert r["network"] == "0"
        reads = n if r["kind"] == "nwb" else (n + 1 if r["arm"] == "proposal" else 0)
        assert int(r["hits"]) + int(r["misses"]) == reads
        assert int(r["misses"]) == (reads if r["cache"] == "cold" else 0)
        assert int(r["hdf5"]) == 4 * int(r["misses"])
        assert int(r["gets"]) == int(r["flag"] == "enabled")
        tests[r["kind"], n, r["cache"], r["flag"]][r["arm"]][int(r["rep"])] = dict(
            command=int(r["wall_ns"])
        )
    assert len(tests) == 24 and all(
        len(g[arm]) == 3 for g in tests.values() for arm in ("prior", "proposal")
    )
    save(
        out,
        "evidence",
        [
            dict(kind=k, prior=n, cache=c, flag=f, **paired(v))
            for (k, n, c, f), v in sorted(tests.items())
        ],
    )


def archive(out):
    for sub in ["mixed", "replay", "live"]:
        a, b = [read(base / sub / "trials.csv") for base in (OLD, OUT)]
        assert len(a) == len(b) == (15 if sub == "mixed" else 20)
        for old, new in zip(a, b, strict=True):
            assert all(
                old[k] == new[k]
                for k in "case mode links should_reuse exit added warn gets assets matched_links".split()
            )
            assert new["retries"] == "0"
            if new["mode"] == "match":
                assert new["hits"] == old["hits"] and new["misses"] == old["misses"]
        if sub == "live":
            assert number(b, "gets") == 10 and number(b, "added") == 5
            save(
                out,
                "live",
                [
                    dict(
                        case=x["case"],
                        exit=x["exit"],
                        gets=x["gets"],
                        assets=x["assets"],
                        old_ms=x["elapsed_ms"],
                        new_ms=y["elapsed_ms"],
                        old_bytes=x["body_bytes"],
                        new_bytes=y["body_bytes"],
                    )
                    for x, y in zip(a, b)
                    if y["mode"] == "live"
                ],
            )


def build(dest):
    dest.mkdir(parents=True)
    consistency(dest)
    perf(dest)
    archive(dest)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    assert __debug__
    if args.out:
        build(args.out)
    else:
        hashes = json.loads((ROOT / "provenance.json").read_bytes())["hashes"]
        for path, value in hashes.items():
            assert sha(path) == value, path
        subprocess.run(
            [sys.executable, "-m", "regression.manifest", "--verify"], check=True
        )
        Path("scratch").mkdir(exist_ok=True)
        with TemporaryDirectory(dir="scratch") as tmp:
            build(Path(tmp) / "summary")

            def files(path):
                return {f.name: sha(f) for f in path.iterdir()}

            assert files(Path(tmp) / "summary") == files(OUT / "summary")
        print(len(hashes), "hashes and all comparison tables verified")
