"""Recreate timing tables from measured CLI invocations. No experiment packages needed."""

from argparse import ArgumentParser
from collections import defaultdict
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from statistics import median, quantiles

DEFAULT = Path("followup/results/timing")
ARMS = ("pr", "default", "enabled")
KEY = ("scenario", "prior", "total", "cache", "engine")
COUNTERS = ("exit", "outcome", "calls", "hits", "misses", "opens", "hdf5", "network")


def summarize(records):
    groups = defaultdict(lambda: defaultdict(dict))
    for row in records:
        key = tuple(row[field] for field in KEY)
        rep = int(row["rep"])
        trials = groups[key][row["arm"]]
        if rep in trials:
            raise ValueError("Duplicate measurement")
        trials[rep] = row
    for key, sets in groups.items():
        if set(sets) != set(ARMS) or any(
            sets[a].keys() != sets["pr"].keys() for a in ARMS
        ):
            raise ValueError(f"Unpaired trials for {key}")
        for arm in ARMS:
            trials = sets[arm]
            data = dict(zip(KEY, key), arm=arm, n=len(trials))
            for name in COUNTERS:
                unique = {r[name] for r in trials.values()}
                if len(unique) != 1:
                    raise ValueError(f"Inconsistent {name} in {key}")
                data[name] = unique.pop()
            if (
                int(data["network"])
                or int(data["calls"]) != int(data["hits"]) + int(data["misses"])
                or (int(data["opens"]) > 0) != (int(data["misses"]) > 0)
            ):
                raise ValueError("Unexpected I/O")
            for timer in ("wall", "labels", "getter"):
                times = [int(r[timer + "_ns"]) / 1e6 for r in trials.values()]
                data[timer + "_ms"] = round(median(times), 5)
                data[timer + "_p95_ms"] = (
                    round(quantiles(times, n=100, method="inclusive")[94], 5)
                    if len(times) >= 20
                    else ""
                )
            # Two distinct contrasts. Never pool a refusal with a successful copy.
            for reference in ("pr", "default"):
                pairs = [
                    (int(r["wall_ns"]), int(sets[reference][rep]["wall_ns"]))
                    for rep, r in trials.items()
                ]
                data[f"{reference}_outcome"] = next(iter(sets[reference].values()))[
                    "outcome"
                ]
                data[f"vs_{reference}_ms"] = round(
                    median((a - b) / 1e6 for a, b in pairs), 5
                )
                data[f"vs_{reference}_pct"] = round(
                    median(100 * (a - b) / b for a, b in pairs), 3
                )
            yield data


def narrative(summary, samples):
    indexed = {(r["scenario"], r["cache"], r["engine"], r["arm"]): r for r in summary}
    scenarios = list(dict.fromkeys(r["scenario"] for r in summary))
    lines = [
        "# How much time does the revised organizer spend checking local recordings?",
        "",
    ]
    if "legacy-5" in scenarios:
        a, b = (
            indexed["legacy-5", state, "click", "default"] for state in ("cold", "warm")
        )
        lines += [
            f"With five prior recordings under a hyphenated label, DANDI took {a['getter_ms']:.1f} ms to read their metadata on a cold cache and {b['getter_ms']:.2f} ms to retrieve it from a primed cache.",
            f"The cold run made {a['opens']} open attempts on the five earlier files.",
            "The warm run made none.",
            "",
        ]
    if "legacy-43" in scenarios:
        a, b = (
            indexed["legacy-43", cache, "click", "default"]
            for cache in ("cold", "warm")
        )
        lines += [
            f"With 43 earlier files, the same calls took {a['getter_ms']:.1f} ms cold and {b['getter_ms']:.1f} ms warm.",
        ]
        fresh = indexed.get(("legacy-43", "cold", "process", "default"))
        if fresh:
            lines.append(
                f"In fresh processes, a successful addition with a cold cache took {fresh['wall_ms'] / 1000:.2f} s, a paired change of {fresh['vs_pr_ms']:+.0f} ms ({fresh['vs_pr_pct']:+.1f}%) from the unchanged PR."
            )
        lines.append("")
    enabled = [r for r in summary if r["arm"] == "enabled"]
    revised = [r for r in summary if r["arm"] != "pr"]
    successes = sum(r["n"] for r in revised if r["outcome"] == "reuse")
    lines += [
        f"The revised CLI reused the expected folder in {successes:,} of {sum(r['n'] for r in revised):,} trials, including {sum(r['n'] for r in enabled):,} with `--archive-lookup`.",
        "All prior recordings were present locally.",
        "Enabling the flag made no network requests.",
        "These repeated synthetic trials measure cost under controlled conditions.",
        "They do not estimate the frequency of cache hits or user disruption.",
        "",
    ]
    if "plain-5" in scenarios:
        plain = [r for r in revised if r["scenario"] == "plain-5"]
        lines += [
            f"The plain label needed no metadata from the old recordings in {sum(r['n'] for r in plain)} trials.",
            "This control assumes the folder is consistent.",
            "These runs leave detection of misplaced recordings under plain labels for a separate evaluation.",
            "",
        ]
    for engine, title in (
        ("click", "In a running interpreter"),
        ("process", "Fresh CLI processes"),
    ):
        rows = [r for r in revised if r["engine"] == engine and r["arm"] == "default"]
        if not rows:
            continue
        lines += [
            f"## {title}",
            "",
            "All times are medians in milliseconds.",
            "Old metadata measures just the calls to retrieve earlier records under the revised default.",
            "The PR column uses the unchanged `7ef60307` control.",
            "A refusal ends before copying and cannot serve as a successful addition.",
            "The final columns compare the revised CLI with and without `--archive-lookup` on paired inputs.",
            "",
            "| Folder and prior count | Cache | Runs per arm | PR outcome | PR | Revised | Old metadata | Flag on | Flag change |",
            "| --- | --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |",
        ]
        for r in rows:
            ref = indexed[r["scenario"], r["cache"], engine, "pr"]
            flag = indexed[r["scenario"], r["cache"], engine, "enabled"]
            lines.append(
                f"| {r['scenario']} | {r['cache']} | {r['n']} | {ref['outcome']} | "
                f"{ref['wall_ms']:.2f} | {r['wall_ms']:.2f} | {r['getter_ms']:.2f} | "
                f"{flag['wall_ms']:.2f} | {flag['vs_default_ms']:+.2f} |"
            )
        lines.append("")

    ambiguous = [
        r
        for r in summary
        if r["engine"] == "click" and r["arm"] == "default" and int(r["calls"])
    ]
    if ambiguous:
        lines += [
            "## When is the local work noticeable?",
            "",
            "These budgets apply to median time spent retrieving earlier metadata in the running interpreter, using the default settings.",
            "Each combination of ambiguous spelling and folder size counts once.",
            "Startup and the incoming file are excluded.",
            "",
            "| Budget | Cold | Warm |",
            "| ---: | ---: | ---: |",
        ]
        for budget in (1, 10, 100, 500, 1000):
            counts = []
            for cache in ("cold", "warm"):
                rows = [r for r in ambiguous if r["cache"] == cache]
                counts.append(
                    f"{sum(r['getter_ms'] > budget for r in rows)} / {len(rows)}"
                )
            lines.append(f"| {budget:,} ms | {counts[0]} | {counts[1]} |")
        lines.append("")
    lines += [
        "For an ambiguous label, a cold miss uses the CLI’s full NWB metadata reader.",
        "The earlier experiment timed a selective HDF5 read on a synthetic file.",
        "Those timings cannot substitute for measurements of this implementation.",
        "If cold reads exceed the budget, test populating the cache at organized paths or reading fewer fields.",
        "Any faster reader would need to agree with DANDI on original identifiers, including files with BIDS metadata.",
        "",
        "## Design and limits",
        "",
        f"We measured {samples:,} invocations across {len(scenarios)} synthetic layout{'s' if len(scenarios) != 1 else ''}.",
        "One recording with a new session arrives per invocation.",
        "Legacy and plus use the same ID pattern, with a hyphen or a plus in the existing folder.",
        "The plain control uses an alphanumeric ID.",
        "Five and 43 match the median and rounded 95th percentile of repeated legacy matches from the original audit.",
        "The 100-recording case is a stress test.",
        "Each layout contains at least 50 NWB paths, with empty stubs only for unrelated files.",
        "The candidate and input files are real, small synthetic NWBs.",
        "",
        "The harness exports the pinned PR and the revised runtime files to isolated directories.",
        "It warms up each persistent worker before measuring the Click subcommand.",
        "Fresh runs launch a new interpreter and the full CLI entry point and include harness setup and shutdown.",
        "The command uses one job, copy mode and a required session field.",
        "Within each repetition, the three arms use identical files in shuffled order.",
        "The harness checks exit status, placement and the new file’s SHA-256 before restoring the starting tree.",
        "It checks prior paths and hashes after each layout.",
        "",
        "The cold condition clears the isolated metadata cache or starts a fresh one.",
        "The warm condition primes the organized files and the incoming file, then checks that each cache entry exists.",
        "The same persisted entries serve fresh warm processes.",
        "The operating system’s page cache was left alone.",
        "Cold precedes warm, so time trends can affect the comparison.",
        "Other machine activity and startup noise limit inference from small differences.",
        "The 100-file stress test allows at most one fresh launch per arm, so it illustrates scale only.",
        "",
        "The counters wrap the original label assignment, metadata getter and HDF5 constructor without changing their decisions.",
        "An old-file getter call counts as a cache hit only when it opens no old NWB and constructs no HDF5 reader for one.",
        "Open attempts and HDF5 constructions are two views of the same activity and should not be added together.",
        "A Python audit hook blocks socket connections and hostname lookups.",
        "The command timer includes instrumentation.",
        "",
        "The [summary](summary.csv) gives medians, linearly interpolated p95 for at least 20 trials, and paired absolute and percentage changes.",
        "Each paired change is the median of changes within repetitions and can differ from the change between medians.",
        "The labels timer includes old-file metadata calls.",
        "The [samples](samples.csv) record nanoseconds and per-invocation counts.",
        "The [run record](run.json) includes the CLI hashes, temporary fixture hashes, environment and measurement command.",
        "The earlier-files digest hashes their concatenated SHA-256 hex digests in creation order.",
        "New NWBs contain generated object IDs, so the fixture hashes identify this run only.",
    ]
    return "\n".join(lines) + "\n"


def hash_of(data):
    return sha256(data).hexdigest()


def report(out=DEFAULT, verify=False):
    out = Path(out)
    inputs = {name: (out / name).read_bytes() for name in ("run.json", "samples.csv")}
    meta = json.loads(inputs["run.json"])
    if meta["samples_sha256"] != hash_of(inputs["samples.csv"]):
        raise ValueError("Timing measurements differ from the original run")
    if verify:
        for name, expected in meta["inputs"].items():
            if hash_of(Path(name).read_bytes()) != expected:
                raise ValueError(f"Timing measurement code changed: {name}")
    raw = list(csv.DictReader(StringIO(inputs["samples.csv"].decode())))
    summary = list(summarize(raw))
    if set(meta["fixtures"]) != {row["scenario"] for row in summary}:
        raise ValueError("Fixture inventory differs")
    table = StringIO()
    writer = csv.DictWriter(table, fieldnames=list(summary[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(summary)
    outputs = {
        "summary.csv": table.getvalue(),
        "README.md": narrative(summary, len(raw)),
    }
    inputs["followup/timing/report.py"] = Path(__file__).read_bytes()
    inputs["pixi.lock"] = Path("pixi.lock").read_bytes()
    outputs["provenance.json"] = (
        json.dumps(
            dict(
                command="python -m followup.timing.report --output <directory>",
                inputs={k: hash_of(v) for k, v in inputs.items()},
                outputs={k: hash_of(v.encode()) for k, v in outputs.items()},
            ),
            indent=2,
            sort_keys=True,
        )
        + "\n"
    )
    for name, text in outputs.items():
        if verify:
            if (out / name).read_bytes() != text.encode():
                raise ValueError(f"Timing report differs at {name}")
        else:
            (out / name).write_bytes(text.encode())
    return list(outputs)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    report(args.output, args.verify)
