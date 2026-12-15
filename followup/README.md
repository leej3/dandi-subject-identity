# Can the revised organizer safely reuse an ambiguous folder?

**Keep the local check and leave archive lookup opt-in.** The revised CLI reused the correct folder in all nine repeat tests, including seven the earlier proposal refused.
It stopped all eleven different-ID tests, including eight that CLI 0.85.0 grouped incorrectly.
The remaining risks are incomplete checkouts and the cost of reading many earlier files on a cache miss.

This December 15 follow-up evaluates the [pinned local revision](pin.py) of #1981.
The [earlier audit](../REVIEW.md) remains a separate comparison.
Plain subject labels are outside this change and deferred to Kata v1cm.
All identity claims concern recorded IDs.
Different IDs alone cannot establish whether two recordings came from different animals.

## What changed in the four workflows?

| Workflow | Actual CLI on synthetic NWB files | Actual label routine with modeled metadata |
| --- | --- | --- |
| [Existing layouts](results/trials/README.md#existing-layouts) | The validators gave four hints and one warning for five files. A conflicting batch stopped. | [Five of 618 root-level batches](results/native/native.csv) stopped, the same five as before. The original 357 drafts with hints still have no required moves from those hints. |
| [Returning subjects](results/trials/README.md#returning-subjects) | Six recording, whole-session and new-session cases reused the intended folder with only incoming files supplied. | [All 3,402 previously blocked single-recording cases](results/comparison.csv) that the release handled correctly recovered with readable metadata. |
| [New subjects](results/arrivals/README.md) | Two collisions stopped. Unrelated problems elsewhere did not block ordinary additions. | All 637 ordinary first additions succeeded without lookup. Correct later reuse rose from 430 to 637. Deliberate collisions stopped in 231 legacy and 237 plus cases. |
| [New Dandisets](results/growth/README.md) | Five ordinary additions matched a single batch in either order. A conflicting addition stopped before writing. | Incremental placement matched batch placement in 637 of 637 ordinary sequences, up from 395. Both the repeat and the new-session step recovered 9,447 of 21,337 additions for the same subjects. |

The [paired CLI controls](results/trials/paired.csv) also include two already mixed folders.
Both revised modes refused to add to them.
When the same ID already occupied both spellings, the CLI chose the plus folder and left the earlier split in place.
In the [mixed-folder replay](results/native/decisions.csv), the release grouped distinct IDs in five of 281 alternative histories across three drafts.
Both evidence conditions prevented all five, including the two directions of the shared-folder cases in 000246 and 001250.
These constructed tests cannot estimate how often users encounter those conditions.

**A successful exit does not guarantee a consistent layout.** If a conflicting recording or the entire folder was absent from the checkout, both modes accepted both additions.
Restoring the omitted files would reveal two ID conflicts.
The CLI also accepted distinct session IDs under the same legacy hyphenated session label, while the plus spelling stopped the conflict.
Correct subject placement can still end in a [filename collision](results/trials/defaults.csv) with default naming.

## How many repeat additions remain blocked?

The table isolates trials where the release reused the correct folder but the earlier proposal blocked the addition.
It counts each scenario in the primary order only.

| Trial | Eligible | Release correct | Earlier proposal newly blocked | Readable prior IDs restored | Optimistic archive restored | Still blocked with readable IDs / archive |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| One recording | 10,538 | 10,456 | 3,402 | 3,402 | 3,392 | 0 / 10 |
| Whole session | 7,420 | 7,391 | 2,454 | 2,454 | 2,453 | 0 / 1 |
| New session | 20,651 | 20,314 | 9,379 | 9,377 | 9,352 | 2 / 27 |

Two new-session blocks in 001428 concern capitalization.
Of the 3,402 recording blocks, 3,366 required subject evidence and 36 required only session evidence.
[Across all eligible trials](results/comparison.csv), including pre-existing conflicts and release splits, readable evidence still leaves 4, 1 and 9 blocked additions respectively, plus 43, 3 and 282 splits.
For one recording, correct reuse rises to 10,491 because 35 cases the release split also recover.

The CLI’s label routine reproduced the earlier no-evidence and complete-evidence model in all 56,848 comparisons across both orders.
The revision changes what evidence the CLI can obtain.
The archive column assumes every needed path is visible as a suitable dropped link and every eligible snapshot record was already available.
It describes an optimistic recovery scenario.
The snapshot cannot tell us how often a user has those links, has uploaded the files or has a usable cache.

## What did the public API verify?

In [ten paired live tests](results/live.csv) across seven public drafts, default mode made zero requests and refused every addition with dropped content.
With `--archive-lookup`, the CLI accepted **four matching subjects and one matching session** and rejected **all five conflicts**.
The 15 GETs covered 12 distinct paths.
Median request time was 91.8 ms, with a range of 82.6–148.3 ms.
Successful commands with one, two and three prior links took 119–168, 199–225 and 341 ms respectively, excluding deliberate rate limiting and interpreter startup.

Eight pairs used [links built from manifests](results/archive/README.md).
[Public Git trees](results/keys.json) corroborated all eleven sampled keys.
The other two pairs used a [pre-existing link from 001203](results/independent.json) whose target was committed on November 3.
These Git records could share an upstream source with the archive.
We never downloaded or independently hashed the public NWB payloads.

In a [separate offline test](results/mixed/README.md), the CLI combined two cache hits, two local reads and one simulated GET.
Fully dropped folders needed 5, 43 and 100 simulated GETs to succeed.
At the live median, serial requests alone would take about 0.46, 3.95 and 9.18 seconds.
These are projections.
A conflict on the first request stopped further work.

## What does the local check cost?

[Measured medians](results/timing/README.md) for a hyphenated subject label, in milliseconds.
Getter time covers prior files in a running interpreter.
Fresh processes include startup and copying.
The paired change uses successful additions on the unchanged PR at `7ef60307` as the control.

| Prior files | Getter cold / primed | Fresh default cold / primed | Fresh flag cold / primed | Cold default change |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 9.13 / 0.14 | 960 / 759 | 935 / 740 | +39 ms (+4.2%) |
| 5 | 40.35 / 0.64 | 942 / 701 | 937 / 721 | +57 ms (+6.4%) |
| 43 | 432.08 / 5.91 | 1,279 / 798 | 1,288 / 796 | +396 ms (+44.8%) |
| 100 | 864.09 / 12.96 | 2,026 / 797 | 1,955 / 709 | +1,034 ms (+104%) |

Five and 43 approximate the median and 95th percentile of the earlier repeat-folder sample.
Fresh runs had three repetitions per arm, and only one at 100 files.
Small differences can reflect startup noise.
The unchanged PR refused the plus cases, so the [complete timing table](results/timing/summary.csv) labels that comparison separately.
No readable-file trial needed a network request.

The [earlier selective reader](../results/benchmark/README.md) took 0.78 ms for five files.
The revised getter extracts full metadata on a miss.
The [read counters](results/reads.csv) measured 20 opens and 335,040 logical bytes for five files, versus zero earlier-file opens when primed.
Of [four explicit file modes](results/trials/cache.csv), only symlink mode hit the cache after normal organization.
Priming the destination worked for all four.
Among 22 cache test conditions, 14 previous refusals turned into successful reuses.
Six came from cache hits and eight required reading local NWBs.

**Next steps.** Warn users that the checkout must expose every relevant path.
Test populating the cache at the organized destination first, especially for copy and move.
Consider reading fewer fields only after checking agreement on real NWB and BIDS inputs.
If many users have dozens of dropped recordings per folder, evaluate a batched archive query that still checks every path, digest and required ID and handles pagination safely.

## Reproduce

From the worktree root, run the checks or rebuild the comparison separately.

```sh
pixi run --locked python -m followup.verify --clean
pixi run --locked python -m followup.report --out scratch/comparison
```

The [methods and commands](METHODS.md) distinguish saved observations, private inputs and optional live acquisition.
The [run record](results/provenance.json) pins inputs, code and output hashes.
