"""Regenerate benchmark summaries from recorded, de-identified measurements."""

from argparse import ArgumentParser
from collections import defaultdict
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from statistics import median, quantiles

API = Path("lookup/sample.json")
BUDGETS = (1, 10, 100, 500, 1000)
CONDITIONS = ("workflow", "scenario", "total", "prior", "incoming", "engine", "cache")
DETAILS = ("scope", "strategy")
METRICS = (
    "cache_hits",
    "cache_misses",
    "opens",
    "unavailable",
    "read_bytes",
    "queries",
    "pages",
    "replay_bytes",
    "api_calls",
    "retries",
    "network_bytes",
    "fallbacks",
)


def standard(rows):
    buffer = StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def live():
    return [
        page["ms"]
        for case in json.loads(API.read_bytes())["cases"]
        for query in case["single"] + [case["batch"]]
        for page in query["pages"]
    ]


def summarize(samples, page_ms):
    groups = defaultdict(dict)
    for row in samples:
        key = tuple(row[k] for k in CONDITIONS + DETAILS)
        rep = int(row["rep"])
        if rep in groups[key]:
            raise ValueError(f"Duplicate trial in {key}")
        groups[key][rep] = row
    for key, trials in sorted(groups.items()):
        baseline = groups[key[:-2] + ("ambiguous", "input")]
        if trials.keys() != baseline.keys():
            raise ValueError(f"Missing paired control for {key}")
        fields = dict(zip(CONDITIONS + DETAILS, key))
        for field in ("decision", "outcome", "exit_code", *METRICS):
            vals = {r[field] for r in trials.values()}
            if len(vals) != 1:
                raise ValueError(f"Inconsistent {field} for {key}")
            fields[field] = vals.pop()
        if any(int(fields[m]) for m in ("api_calls", "retries", "network_bytes")):
            raise ValueError("Replay should never make live requests")
        times = [int(r["wall_ns"]) / 1e6 for r in trials.values()]
        work = [int(r["resolver_ns"]) / 1e6 for r in trials.values()]
        matched = [int(baseline[r]["wall_ns"]) / 1e6 for r in trials]
        delta = [t - b for t, b in zip(times, matched)]
        pct = [100 * d / b for d, b in zip(delta, matched) if b]

        def tail(values):
            return (
                round(quantiles(values, n=100, method="inclusive")[94], 6)
                if len(values) >= 20
                else ""
            )

        extra = int(fields["pages"]) * page_ms
        yield dict(
            **fields,
            n=len(trials),
            baseline_outcome=next(iter(baseline.values()))["outcome"],
            baseline_ms=round(median(matched), 6),
            wall_ms=round(median(times), 6),
            wall_p95_ms=tail(times),
            resolver_ms=round(median(work), 6),
            resolver_p95_ms=tail(work),
            delta_ms=round(median(delta), 6),
            delta_pct=round(median(pct), 3) if len(pct) == len(times) else "",
            projected_wall_ms=round(median(times) + extra, 6),
            projected_delta_ms=round(median(delta) + extra, 6),
            **{f"over_{b}ms": sum(d > b for d in delta) for b in BUDGETS},
        )


def cheapest(summary):
    outcomes = defaultdict(list)
    for row in summary:
        if row["strategy"] != "complete":
            key = tuple(row[k] for k in CONDITIONS + ("outcome", "decision"))
            outcomes[key].append(row)
    for key, rows in sorted(outcomes.items()):
        best = min(rows, key=lambda r: r["projected_wall_ms"])
        local = [r for r in rows if not int(r["pages"])]
        local = min(local, key=lambda r: r["wall_ms"]) if local else {}
        yield dict(
            **dict(zip(CONDITIONS + ("outcome", "decision"), key)),
            local_strategy=local.get("strategy", ""),
            local_scope=local.get("scope", ""),
            local_wall_ms=local.get("wall_ms", ""),
            projected_strategy=best["strategy"],
            projected_scope=best["scope"],
            projected_wall_ms=best["projected_wall_ms"],
            fallbacks=best["fallbacks"],
            pages=best["pages"],
        )


def narrative(summary, samples, delays, winners):
    verified = [
        r
        for r in winners
        if r["engine"] == "click"
        and r["decision"] == "match"
        and r["outcome"] == "reuse"
        and r["local_strategy"]
    ]
    fast = sum(r["local_strategy"] == "local" for r in verified)
    lines = [
        "# What does it cost to check an earlier recording?",
        "",
    ]
    if verified:
        lines += [
            f"In the running interpreter, a direct read of the NWB subject field gave the lowest median command time in {fast} of {len(verified)} configurations where a local check could verify a repeat.",
            "These trials used small files on fast local storage.",
            "A plain folder name can still conceal a mismatched recording if an earlier file was misplaced.",
            "Skipping that check saves time but leaves this error undetected.",
            "",
        ]
    n = len(set(r["scenario"] for r in summary))
    lines.append(
        f"We measured {samples:,} invocations in {n} synthetic scenario{'s' if n != 1 else ''}."
    )
    engine = "click" if any(r["engine"] == "click" for r in summary) else "resolver"
    if engine == "click":
        lines += [
            "The control runs the proposal with input metadata alone.",
            "The comparison uses `cache-local-archive`, which checks the cache, then the local file, then a simulated Archive response.",
            "Each row reports median milliseconds for the Click command in an already running interpreter.",
            "The control can refuse a repeat before copying anything, so the difference includes work needed to finish the addition.",
        ]
    else:
        lines += [
            "This run times the resolver alone.",
            "It measures neither CLI execution nor placement.",
            "The table reports median milliseconds per decision.",
        ]
    lines += [
        "",
        "| Scenario | Cache | Scope | Control result | Checked result | Control | With check | Lookup | Paired change |",
        "| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |",
    ]

    def get(scenario, strategy, cache="cold", scope="ambiguous", kind=engine):
        return next(
            (
                r
                for r in summary
                if (r["scenario"], r["strategy"], r["cache"], r["scope"], r["engine"])
                == (scenario, strategy, cache, scope, kind)
            ),
            None,
        )

    for r in summary:
        if (
            r["engine"] != engine
            or r["strategy"] != "cache-local-archive"
            or (r["cache"] == "warm" and r["scenario"] not in ("legacy", "in-place"))
        ):
            continue
        lines.append(
            f"| {r['scenario']} | {r['cache']} | {r['scope']} | {r['baseline_outcome']} | {r['outcome']} | "
            f"{r['baseline_ms']:.3f} | {r['wall_ms']:.3f} | {r['resolver_ms']:.3f} | {r['delta_ms']:+.3f} |"
        )
    lines += [
        "",
        "The ambiguity-only check skips a plain label.",
        "Checking all candidates also tests a plain label against every recording that uses it.",
        "A warm cache contains metadata for all earlier recordings at their organized paths.",
        "Cold means none are cached.",
        "",
    ]
    if get("unavailable", "cache-local-archive"):
        lines += [
            "With one dangling link, four local reads succeeded and a single simulated Archive lookup supplied the fifth ID.",
            "Only the response processing time is included here.",
            "",
        ]
    local = get("legacy", "local")
    cache = get("legacy", "cache", "warm")
    cold = get("legacy", "cache-local-archive")
    if local and cache and cold:
        lines += [
            f"For five earlier files, reading the NWB subject field directly took {local['resolver_ms']:.2f} ms "
            f"({int(local['read_bytes']):,} logical bytes).",
            f"Checking five warm cache entries took {cache['resolver_ms']:.2f} ms.",
            f"With an empty cache, all five probes missed and the fallback took {cold['resolver_ms']:.2f} ms in total.",
            "With two cache entries out of five, three local reads were needed.",
            "Repeated access to these tiny NWBs may benefit from the filesystem cache.",
            "Full PyNWB extraction, remote storage and absent content can change that comparison.",
            "",
        ]
    processes = [r for r in summary if r["engine"] == "process"]
    if processes:
        lines += [
            "## Fresh CLI processes",
            "",
            "These medians include interpreter startup, the top-level CLI, the measurement harness and shutdown.",
            f"With only {processes[0]['n']} runs per arm, small differences can reflect startup noise.",
            "",
            "The `input` control can block repeats that another strategy finishes.",
            "Paired percentage changes are medians of within-pair changes and can differ in sign from differences between medians.",
            "",
            "| Scenario | Cache | Scope | Strategy | Input result | Checked result | Input (ms) | With check (ms) | Paired change |",
            "| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: |",
        ]
        for r in processes:
            if r["strategy"] != "input":
                lines.append(
                    f"| {r['scenario']} | {r['cache']} | {r['scope']} | `{r['strategy']}` | {r['baseline_outcome']} | {r['outcome']} | "
                    f"{r['baseline_ms']:.1f} | {r['wall_ms']:.1f} | {r['delta_pct']:+.1f}% |"
                )
        lines.append("")
    lines += [
        "## When would users notice?",
        "",
        f"The separate Archive sample in `results/lookup/README.md` measured {len(delays)} GET requests at "
        f"{min(delays):.0f}–{max(delays):.0f} ms each (median {median(delays):.1f} ms).",
        "The projections below add one median delay per replayed page, serially.",
        "They assume the Archive already has matching metadata and a trusted content digest is available locally.",
        "Larger responses, connection reuse and latency variation could change the result.",
        "",
    ]
    for scenario in ("legacy", "dense"):
        one, batch = get(scenario, "archive"), get(scenario, "archive-pages")
        if one and batch:
            lines.append(
                f"For {one['prior']} recordings, {one['pages']} separate requests would add roughly "
                f"{median(delays) * int(one['pages']):,.0f} ms.\nA folder query would need {batch['pages']} "
                f"page{'s' if int(batch['pages']) != 1 else ''}, about {median(delays) * int(batch['pages']):,.0f} ms."
            )
    ok = [
        r
        for r in summary
        if r["engine"] == engine
        and r["strategy"] == "cache-local-archive"
        and r["outcome"] not in ("blocked", "refused", "missing", "conflict")
    ]
    if ok:
        lines += [
            "",
            f"Among {len(ok)} successful cache → local → Archive configurations, the following counts exceeded each budget.",
            "These are configuration counts, with no weighting by real-world frequency.",
            "",
            "| Budget | Measured paired median | Projected with network |",
            "| ---: | ---: | ---: |",
        ]
        for b in BUDGETS:
            lines.append(
                f"| {b} ms | {sum(r['delta_ms'] > b for r in ok)} | {sum(r['projected_delta_ms'] > b for r in ok)} |"
            )
    lines += [
        "",
        "For a trusted tree, checking ambiguous candidates limits added work.",
        "Check plain labels too if mismatched paths are a concern.",
        "Use a folder query if several files still need Archive evidence.",
        "Revisit caching if repeated measurements on representative storage show that local reads exceed the chosen time budget.",
        "",
        "## Inspect the evidence",
        "",
        "- [Per-trial measurements](samples.csv) and [run conditions](run.json)",
        "- [Paired medians, p95, budget counts and requests](summary.csv)",
        "- [Lowest median per outcome](cheapest.csv), excluding the complete-information upper bound.",
        "  Each row separates measured local cost from projections that allow network access.",
        "- Simulation and timing methods in `bench/README.md`",
    ]
    return "\n".join(lines) + "\n"


def digest(data):
    return sha256(data).hexdigest()


def report(out, verify=False):
    out = Path(out)
    samples = (out / "samples.csv").read_bytes()
    run = json.loads((out / "run.json").read_bytes())
    if digest(samples) != run["outputs"]["samples.csv"]:
        raise ValueError("Benchmark samples differ from the measured run")
    if verify:
        for name, wanted in run["inputs"].items():
            if digest(Path(name).read_bytes()) != wanted:
                raise ValueError(f"Benchmark input changed since measurement: {name}")
    delays = live()
    raw = list(csv.DictReader(StringIO(samples.decode())))
    summary = list(summarize(raw, median(delays)))
    winners = list(cheapest(summary))
    outputs = {
        "summary.csv": standard(summary),
        "cheapest.csv": standard(winners),
        "README.md": narrative(summary, len(raw), delays, winners),
    }
    outputs["provenance.json"] = (
        json.dumps(
            {
                "command": "python bench/report.py --output <output>",
                "inputs": {
                    name: digest(data)
                    for name, data in {
                        "samples.csv": samples,
                        "run.json": (out / "run.json").read_bytes(),
                        "bench/report.py": Path(__file__).read_bytes(),
                        str(API): API.read_bytes(),
                        "pixi.lock": Path("pixi.lock").read_bytes(),
                    }.items()
                },
                "outputs": {
                    name: digest(data.encode()) for name, data in outputs.items()
                },
                "environment": "Python standard library, root pixi.lock",
                "budgets_ms": BUDGETS,
            },
            sort_keys=True,
            indent=2,
        )
        + "\n"
    )
    for name, data in outputs.items():
        if verify:
            if (out / name).read_bytes() != data.encode():
                raise ValueError(f"Different benchmark summary {name}")
        else:
            (out / name).write_bytes(data.encode())
    return list(outputs)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("results/benchmark"))
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    report(args.output, args.verify)
