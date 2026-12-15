# What does it cost to check an earlier recording?

In the running interpreter, a direct read of the NWB subject field gave the lowest median command time in 15 of 15 configurations where a local check could verify a repeat.
These trials used small files on fast local storage.
A plain folder name can still conceal a mismatched recording if an earlier file was misplaced.
Skipping that check saves time but leaves this error undetected.

We measured 3,149 invocations in 13 synthetic scenarios.
The control runs the proposal with input metadata alone.
The comparison uses `cache-local-archive`, which checks the cache, then the local file, then a simulated Archive response.
Each row reports median milliseconds for the Click command in an already running interpreter.
The control can refuse a repeat before copying anything, so the difference includes work needed to finish the addition.

| Scenario | Cache | Scope | Control result | Checked result | Control | With check | Lookup | Paired change |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| from-scratch | empty | all | new | new | 2.228 | 2.232 | 0.000 | +0.000 |
| in-place | warm | all | unchanged | unchanged | 1.532 | 1.496 | 0.008 | -0.017 |
| grown | cold | ambiguous | blocked | reuse | 0.840 | 2.940 | 1.832 | +2.057 |
| initial | empty | all | new | new | 0.694 | 0.698 | 0.000 | +0.008 |
| second | cold | ambiguous | blocked | reuse | 0.480 | 1.041 | 0.376 | +0.564 |
| collision | cold | ambiguous | refused | refused | 0.839 | 1.217 | 0.401 | +0.381 |
| unseen | empty | all | new | new | 1.118 | 1.114 | 0.000 | +0.001 |
| batch | cold | ambiguous | blocked | reuse | 1.524 | 4.414 | 1.864 | +2.927 |
| dense | cold | ambiguous | blocked | reuse | 0.760 | 16.523 | 15.286 | +15.798 |
| large-tree | cold | ambiguous | blocked | reuse | 10.470 | 12.957 | 2.118 | +2.534 |
| legacy | cold | ambiguous | blocked | reuse | 0.880 | 2.971 | 1.859 | +2.090 |
| legacy | partial | ambiguous | blocked | reuse | 0.838 | 2.836 | 1.736 | +2.008 |
| legacy | warm | ambiguous | blocked | reuse | 0.854 | 2.573 | 1.494 | +1.714 |
| plain | cold | all | reuse | reuse | 1.042 | 2.905 | 1.840 | +1.877 |
| plain | cold | ambiguous | reuse | reuse | 1.042 | 1.057 | 0.000 | +0.008 |
| unavailable | cold | ambiguous | blocked | reuse | 0.912 | 3.031 | 1.853 | +2.133 |

The ambiguity-only check skips a plain label.
Checking all candidates also tests a plain label against every recording that uses it.
A warm cache contains metadata for all earlier recordings at their organized paths.
Cold means none are cached.

With one dangling link, four local reads succeeded and a single simulated Archive lookup supplied the fifth ID.
Only the response processing time is included here.

For five earlier files, reading the NWB subject field directly took 0.78 ms (57,000 logical bytes).
Checking five warm cache entries took 1.50 ms.
With an empty cache, all five probes missed and the fallback took 1.86 ms in total.
With two cache entries out of five, three local reads were needed.
Repeated access to these tiny NWBs may benefit from the filesystem cache.
Full PyNWB extraction, remote storage and absent content can change that comparison.

## Fresh CLI processes

These medians include interpreter startup, the top-level CLI, the measurement harness and shutdown.
With only 3 runs per arm, small differences can reflect startup noise.

The `input` control can block repeats that another strategy finishes.
Paired percentage changes are medians of within-pair changes and can differ in sign from differences between medians.

| Scenario | Cache | Scope | Strategy | Input result | Checked result | Input (ms) | With check (ms) | Paired change |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: |
| from-scratch | cold | ambiguous | `cache-local-archive` | new | new | 914.3 | 936.6 | +2.7% |
| grown | cold | ambiguous | `cache` | blocked | blocked | 846.9 | 843.3 | -0.9% |
| grown | cold | ambiguous | `cache-local-archive` | blocked | reuse | 846.9 | 874.8 | +1.0% |
| grown | cold | ambiguous | `local` | blocked | reuse | 846.9 | 878.4 | +1.4% |
| unseen | cold | ambiguous | `cache-local-archive` | new | new | 854.9 | 864.0 | -0.2% |
| dense | cold | ambiguous | `cache` | blocked | blocked | 870.9 | 879.9 | +1.2% |
| dense | cold | ambiguous | `cache-local-archive` | blocked | reuse | 870.9 | 897.8 | +3.5% |
| dense | cold | ambiguous | `local` | blocked | reuse | 870.9 | 869.4 | -0.2% |
| legacy | cold | ambiguous | `cache` | blocked | blocked | 881.1 | 847.6 | -4.4% |
| legacy | cold | ambiguous | `cache-local-archive` | blocked | reuse | 881.1 | 877.4 | -2.2% |
| legacy | cold | ambiguous | `local` | blocked | reuse | 881.1 | 869.6 | -2.5% |
| legacy | warm | ambiguous | `cache` | blocked | reuse | 694.6 | 673.5 | -2.4% |
| legacy | warm | ambiguous | `cache-local-archive` | blocked | reuse | 694.6 | 692.4 | -0.3% |
| legacy | warm | ambiguous | `local` | blocked | reuse | 694.6 | 685.3 | -1.6% |
| plain | cold | all | `cache-local-archive` | reuse | reuse | 863.7 | 864.1 | +0.5% |
| plain | cold | ambiguous | `cache-local-archive` | reuse | reuse | 863.7 | 865.1 | +0.0% |

## When would users notice?

The separate Archive sample in `results/lookup/README.md` measured 13 GET requests at 78–127 ms each (median 86.2 ms).
The projections below add one median delay per replayed page, serially.
They assume the Archive already has matching metadata and a trusted content digest is available locally.
Larger responses, connection reuse and latency variation could change the result.

For 5 recordings, 5 separate requests would add roughly 431 ms.
A folder query would need 1 page, about 86 ms.
For 43 recordings, 43 separate requests would add roughly 3,707 ms.
A folder query would need 3 pages, about 259 ms.

Among 22 successful cache → local → Archive configurations, the following counts exceeded each budget.
These are configuration counts, with no weighting by real-world frequency.

| Budget | Measured paired median | Projected with network |
| ---: | ---: | ---: |
| 1 ms | 14 | 14 |
| 10 ms | 2 | 3 |
| 100 ms | 0 | 0 |
| 500 ms | 0 | 0 |
| 1000 ms | 0 | 0 |

For a trusted tree, checking ambiguous candidates limits added work.
Check plain labels too if mismatched paths are a concern.
Use a folder query if several files still need Archive evidence.
Revisit caching if repeated measurements on representative storage show that local reads exceed the chosen time budget.

## Inspect the evidence

- [Per-trial measurements](samples.csv) and [run conditions](run.json)
- [Paired medians, p95, budget counts and requests](summary.csv)
- [Lowest median per outcome](cheapest.csv), excluding the complete-information upper bound.
  Each row separates measured local cost from projections that allow network access.
- Simulation and timing methods in `bench/README.md`
