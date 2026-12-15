# How much time does the revised organizer spend checking local recordings?

With five prior recordings under a hyphenated label, DANDI took 40.4 ms to read their metadata on a cold cache and 0.64 ms to retrieve it from a primed cache.
The cold run made 20 open attempts on the five earlier files.
The warm run made none.

With 43 earlier files, the same calls took 432.1 ms cold and 5.9 ms warm.
In fresh processes, a successful addition with a cold cache took 1.28 s, a paired change of +396 ms (+44.8%) from the unchanged PR.

The revised CLI reused the expected folder in 676 of 676 trials, including 338 with `--archive-lookup`.
All prior recordings were present locally.
Enabling the flag made no network requests.
These repeated synthetic trials measure cost under controlled conditions.
They do not estimate the frequency of cache hits or user disruption.

The plain label needed no metadata from the old recordings in 92 trials.
This control assumes the folder is consistent.
These runs leave detection of misplaced recordings under plain labels for a separate evaluation.

## In a running interpreter

All times are medians in milliseconds.
Old metadata measures just the calls to retrieve earlier records under the revised default.
The PR column uses the unchanged `7ef60307` control.
A refusal ends before copying and cannot serve as a successful addition.
The final columns compare the revised CLI with and without `--archive-lookup` on paired inputs.

| Folder and prior count | Cache | Runs per arm | PR outcome | PR | Revised | Old metadata | Flag on | Flag change |
| --- | --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| plain-5 | cold | 20 | reuse | 11.32 | 11.43 | 0.00 | 11.36 | +0.02 |
| plain-5 | warm | 20 | reuse | 1.55 | 1.41 | 0.00 | 1.38 | -0.04 |
| legacy-1 | cold | 20 | reuse | 11.65 | 19.97 | 9.13 | 20.67 | +0.10 |
| legacy-1 | warm | 20 | reuse | 1.17 | 1.25 | 0.14 | 1.28 | +0.01 |
| plus-1 | cold | 20 | refusal | 10.56 | 19.22 | 8.44 | 19.12 | +0.10 |
| plus-1 | warm | 20 | refusal | 1.07 | 1.36 | 0.15 | 1.33 | -0.05 |
| legacy-5 | cold | 20 | reuse | 11.00 | 51.19 | 40.35 | 50.85 | +0.36 |
| legacy-5 | warm | 20 | reuse | 1.18 | 1.77 | 0.64 | 1.72 | -0.01 |
| plus-5 | cold | 20 | refusal | 10.59 | 50.70 | 40.27 | 50.28 | -0.37 |
| plus-5 | warm | 20 | refusal | 1.20 | 1.91 | 0.68 | 1.93 | +0.02 |
| legacy-43 | cold | 20 | reuse | 12.60 | 446.23 | 432.08 | 440.48 | -13.93 |
| legacy-43 | warm | 20 | reuse | 1.46 | 7.51 | 5.91 | 7.54 | +0.06 |
| plus-43 | cold | 20 | refusal | 10.71 | 374.90 | 363.27 | 373.79 | -0.59 |
| plus-43 | warm | 20 | refusal | 1.06 | 6.79 | 5.44 | 6.71 | -0.01 |
| legacy-100 | cold | 3 | reuse | 12.11 | 876.86 | 864.09 | 897.51 | -39.30 |
| legacy-100 | warm | 3 | reuse | 1.69 | 14.97 | 12.96 | 15.44 | +0.26 |
| plus-100 | cold | 3 | refusal | 16.00 | 1252.54 | 1232.62 | 1322.99 | +70.45 |
| plus-100 | warm | 3 | refusal | 1.81 | 21.70 | 18.71 | 22.09 | -0.12 |

## Fresh CLI processes

All times are medians in milliseconds.
Old metadata measures just the calls to retrieve earlier records under the revised default.
The PR column uses the unchanged `7ef60307` control.
A refusal ends before copying and cannot serve as a successful addition.
The final columns compare the revised CLI with and without `--archive-lookup` on paired inputs.

| Folder and prior count | Cache | Runs per arm | PR outcome | PR | Revised | Old metadata | Flag on | Flag change |
| --- | --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| plain-5 | cold | 3 | reuse | 953.64 | 1012.46 | 0.00 | 929.94 | -90.38 |
| plain-5 | warm | 3 | reuse | 875.08 | 819.89 | 0.00 | 844.81 | +8.09 |
| legacy-1 | cold | 3 | reuse | 921.37 | 960.21 | 9.68 | 934.71 | -21.97 |
| legacy-1 | warm | 3 | reuse | 730.03 | 758.71 | 0.28 | 740.32 | -16.95 |
| plus-1 | cold | 3 | refusal | 998.85 | 942.16 | 9.07 | 995.95 | +49.27 |
| plus-1 | warm | 3 | refusal | 770.25 | 784.82 | 0.29 | 781.27 | -7.65 |
| legacy-5 | cold | 3 | reuse | 885.63 | 942.05 | 44.90 | 937.44 | -3.11 |
| legacy-5 | warm | 3 | reuse | 702.47 | 700.63 | 1.06 | 720.87 | +24.64 |
| plus-5 | cold | 3 | refusal | 915.34 | 950.09 | 43.51 | 937.95 | -11.09 |
| plus-5 | warm | 3 | refusal | 703.07 | 755.90 | 1.09 | 727.88 | -7.29 |
| legacy-43 | cold | 3 | reuse | 894.80 | 1279.25 | 390.03 | 1287.56 | -4.90 |
| legacy-43 | warm | 3 | reuse | 797.53 | 798.17 | 8.75 | 795.97 | -24.68 |
| plus-43 | cold | 3 | refusal | 893.76 | 1291.20 | 376.46 | 1329.64 | +42.85 |
| plus-43 | warm | 3 | refusal | 953.47 | 939.59 | 10.98 | 870.09 | -69.50 |
| legacy-100 | cold | 1 | reuse | 992.44 | 2026.37 | 1025.03 | 1954.58 | -71.79 |
| legacy-100 | warm | 1 | reuse | 887.28 | 796.98 | 20.47 | 800.06 | +3.08 |
| plus-100 | cold | 1 | refusal | 1211.74 | 2616.37 | 1332.78 | 2745.35 | +128.98 |
| plus-100 | warm | 1 | refusal | 1083.71 | 1116.26 | 32.37 | 1106.52 | -9.74 |

## When is the local work noticeable?

These budgets apply to median time spent retrieving earlier metadata in the running interpreter, using the default settings.
Each combination of ambiguous spelling and folder size counts once.
Startup and the incoming file are excluded.

| Budget | Cold | Warm |
| ---: | ---: | ---: |
| 1 ms | 8 / 8 | 4 / 8 |
| 10 ms | 6 / 8 | 2 / 8 |
| 100 ms | 4 / 8 | 0 / 8 |
| 500 ms | 2 / 8 | 0 / 8 |
| 1,000 ms | 1 / 8 | 0 / 8 |

For an ambiguous label, a cold miss uses the CLI’s full NWB metadata reader.
The earlier experiment timed a selective HDF5 read on a synthetic file.
Those timings cannot substitute for measurements of this implementation.
If cold reads exceed the budget, test populating the cache at organized paths or reading fewer fields.
Any faster reader would need to agree with DANDI on original identifiers, including files with BIDS metadata.

## Design and limits

We measured 1,014 invocations across 9 synthetic layouts.
One recording with a new session arrives per invocation.
Legacy and plus use the same ID pattern, with a hyphen or a plus in the existing folder.
The plain control uses an alphanumeric ID.
Five and 43 match the median and rounded 95th percentile of repeated legacy matches from the original audit.
The 100-recording case is a stress test.
Each layout contains at least 50 NWB paths, with empty stubs only for unrelated files.
The candidate and input files are real, small synthetic NWBs.

The harness exports the pinned PR and the revised runtime files to isolated directories.
It warms up each persistent worker before measuring the Click subcommand.
Fresh runs launch a new interpreter and the full CLI entry point and include harness setup and shutdown.
The command uses one job, copy mode and a required session field.
Within each repetition, the three arms use identical files in shuffled order.
The harness checks exit status, placement and the new file’s SHA-256 before restoring the starting tree.
It checks prior paths and hashes after each layout.

The cold condition clears the isolated metadata cache or starts a fresh one.
The warm condition primes the organized files and the incoming file, then checks that each cache entry exists.
The same persisted entries serve fresh warm processes.
The operating system’s page cache was left alone.
Cold precedes warm, so time trends can affect the comparison.
Other machine activity and startup noise limit inference from small differences.
The 100-file stress test allows at most one fresh launch per arm, so it illustrates scale only.

The counters wrap the original label assignment, metadata getter and HDF5 constructor without changing their decisions.
An old-file getter call counts as a cache hit only when it opens no old NWB and constructs no HDF5 reader for one.
Open attempts and HDF5 constructions are two views of the same activity and should not be added together.
A Python audit hook blocks socket connections and hostname lookups.
The command timer includes instrumentation.

The [summary](summary.csv) gives medians, linearly interpolated p95 for at least 20 trials, and paired absolute and percentage changes.
Each paired change is the median of changes within repetitions and can differ from the change between medians.
The labels timer includes old-file metadata calls.
The [samples](samples.csv) record nanoseconds and per-invocation counts.
The [run record](run.json) includes the CLI hashes, temporary fixture hashes, environment and measurement command.
The earlier-files digest hashes their concatenated SHA-256 hex digests in creation order.
New NWBs contain generated object IDs, so the fixture hashes identify this run only.
