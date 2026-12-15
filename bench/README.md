# Measuring subject checks, version 2

How much time does checking an older file add to an ordinary invocation?
We expect no earlier-file reads for a new label, work proportional to the candidate count otherwise, and stop at the first disagreement or missing record.
The [results](../results/benchmark/README.md) report measured times, projected network costs and which additions succeeded.

## Run the benchmark

From the repository root, the following commands use only the locked experiment environment, synthetic files and the recorded API sample.
Results go into a fresh timestamped directory under `scratch/benchmark/`.

```sh
pixi run --locked benchmark
pixi run --locked benchmark --workflow returning-subjects --scenario dense
```

Without a CLI checkout, the task exercises just the shared resolver with the released CLI's cache.
To time the actual proposal, pass the private checkout that matches the [pinned hashes](../experiments/support.py).
The benchmark checks the source before staging an isolated copy.
It does not edit the CLI.

```sh
pixi run --locked benchmark --cli "$PROPOSAL" --repetitions 20 --launches 3
pixi run --locked benchmark --cli "$PROPOSAL" --workflow new-dandisets
```

Use `--output DIR` to choose a fresh destination.
The task will not replace saved measurements.
Rebuild and check the summaries from `run.json`, `samples.csv` and the [sanitized API timings](../lookup/sample.json) without the CLI.

```sh
pixi run --locked python bench/report.py
pixi run --locked python bench/report.py --verify
pixi run --locked python -m unittest bench.test_benchmark
```

Both report commands accept `--output DIR` to read and summarize a different run.
To add a synthetic case, add one `Case` to [cases.py](cases.py), select it with `--scenario`, and use a fresh output directory.
The four workflow analyses do not depend on these synthetic timings.

## What runs in each trial?

[The fixture generator](cases.py) takes the median and rounded 95th percentile of NWB counts among the 639 nonempty NWB drafts.
It uses 50 and 1,224 prior files.
It uses five and 43 candidate recordings from the same percentiles among the 3,404 repeated legacy matches in the compact groups, counting a matching subject in a mixed folder separately.
These dimensions vary independently.
A five-file incoming batch uses the typical candidate count for scale because the snapshot contains no history of batch sizes.

| Workflow | Cases |
| --- | --- |
| Existing layouts | Supply all five files already in place, or organize five into an empty destination. |
| Returning subjects | Start with a plain or hyphenated label. Change the tree size, number of earlier files, batch size or local availability one at a time. |
| New subjects | Add a new label or deliberately collide with an earlier hyphenated spelling. |
| New Dandisets | Compare independent checkpoints at zero, one and 50 existing files, using the proposed plus spelling for the later additions. |

The candidate and incoming files are small synthetic PyNWB recordings with distinct session IDs.
Each invocation adds recordings of a single subject.
Unrelated `.nwb` entries are empty files for directory traversal only.
The unavailable case replaces one earlier file with a dangling symlink after recording its trusted digest.
No patient or animal observations are involved.
The generated checkpoints estimate the cost of a step in a sequence.
The growth workflow separately tests whole sequences.

Within each repetition, strategies run in shuffled order using seed 1981 and the scenario name.
They use the same incoming bytes, earlier files and cache state.
After every CLI invocation the harness checks exit status, placement and the hashes of copied files, then removes those copies.
It checks the original paths and candidate contents again after the scenario.
A collision refusal is safe even if the evidence was just missing.
The decision column distinguishes that case from a verified contradiction.
A blocked repeat is never scored as successful reuse.

## What the timers include

- `click` measures the real `organize` subcommand in an already running Python process, including argument parsing, cached incoming metadata, directory scans, naming and any copies.
  Each arm has 20 repetitions in the recorded run.
- `process` measures startup through shutdown of a fresh interpreter running the full Click entry point, including the measurement harness.
  Representative scenarios have three repetitions per arm.
  A cold process gets a new cache for both incoming and earlier files.
  A warm process reuses primed entries.
- `resolver` measures only the [evidence check](evidence.py) and never invokes the CLI.
  The resolver timer in the other trials covers the additional check, including sorting candidate paths, and excludes label assignment.
  It is zero for the unmodified CLI control.

Both CLI paths use copy mode, one job and a required session field.
The control runs the pinned proposal unchanged.
The experimental adapter finds an exact proposed or legacy spelling, then checks the requested sources through [the common resolver](../lookup/__init__.py).
It supplies matching subject rows only to the CLI's label assignment function.
The incoming list alone proceeds to file operations.
This adapter is specific to the synthetic cases and does not implement general alias resolution.
The upper bound uses the known synthetic ID.
An all-candidate check and an ambiguity-only check are equivalent when the only candidate is ambiguous, so those runs are shared.

The plain-label trial measures a correct repeat in a consistent folder.
A misplaced recording with a different ID can also sit under a plain label.
Skipping checks there would miss that conflict.
Checking all matching candidates would refuse on conflicting evidence and could also block a correct repeat when evidence is missing.
Neither scope can check a recording whose path is entirely absent from the checkout.

For the in-process timings, cold and warm refer to the earlier recordings' persistent metadata entries.
Incoming metadata is primed separately.
No operating-system caches were flushed.
The [run record](../results/benchmark/run.json) describes the CPU, memory, external storage, package versions and source hashes.
Background activity and repeated access to tiny files limit how well these timings predict other machines or storage.
The cache conditions run from cold to warm, so differences between those conditions may include time trends.
The evidence adapter adds Python calls, checks the expected fixture paths and passes extra metadata rows to label assignment.
These costs are part of total CLI time.
They can matter when the measured lookup itself takes only microseconds.

## Reading the tables

- `wall_ms` and `resolver_ms` are medians.
  The p95 columns use linear interpolation and require 20 samples.
  `delta_ms` and `delta_pct` are medians of differences and percentages calculated within each pair against the input-only control.
  Their signs can differ from the difference between two medians.
  A fast refusal omits copies, so check `baseline_outcome` before interpreting overhead.
- Cache hits use the pinned joblib probe without executing an NWB reader on misses.
  `opens` counts old NWB files actually opened by the resolver.
  `read_bytes` counts logical HDF5 reads through a file object, including repeated reads.
  We read only `general/subject/subject_id` on these known NWB files.
  General-purpose PyNWB metadata extraction, files with external links and BIDS metadata precedence require separate validation.
- `fallbacks` counts attempts after a cache probe.
  A cache miss followed by a missing local file and then a successful Archive check counts twice.
  `queries`, `pages` and `replay_bytes` describe synthetic JSON replay, using one request per asset or a folder prefix with 20 results per page.
  The latter reads all pages before accepting a match.
  These compact bodies omit unrelated fields.
  They assume prior upload and a trusted SHA-256 digest for each asset.
  No hashing of full NWB payloads is included in the lookup time.
  The harness blocks socket connections.
  Actual network calls, retries and transferred bytes are zero during these trials.
- For projections, we add the [live sample](../results/lookup/README.md)'s median GET latency per page to replay times.
  The sample uses new HTTPS connections.
  It does not establish historical availability or measure a 43-file response.
  Budget columns count individual paired differences over each limit.
  `cheapest.csv` compares the lowest medians within each outcome and decision, with separate rankings for network-free runs and network projections.
  The theoretical upper bound is excluded.
