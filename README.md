# When can `dandi organize` reuse a subject folder?

**Keep existing folder names.** When a label could stand for more than one ID, compare the incoming ID with the original IDs on every recording that uses that label.
If the IDs conflict or the evidence is incomplete, stop and explain what needs checking.

In our replay, the proposed checks prevented all five wrong matches in 281 simulated additions to previously mixed folders.
For returning subjects, looking up earlier IDs reduced blocked additions from **4,037 to four** across 10,538 single-recording trials.

[Latest results](regression/README.md) · [Guide to the investigation](#guide-to-the-investigation) · [Reproduce the results](#reproduce-the-results)

## Why the folder name can be misleading

In [Dandiset 001250](https://dandiarchive.org/dandiset/001250/draft), two subject IDs that differ only in their separators shared a folder.
Consider two shorter, invented IDs.
Both `Mouse-7` and `Mouse_7` can produce the older folder name `sub-Mouse-7`.
[DANDI CLI #1981](https://github.com/dandi/dandi-cli/pull/1981) proposes using `+` for punctuation in new labels while preserving existing names.
Both IDs would still produce `sub-Mouse+7`.

When both recordings arrive together, the organizer can compare their original IDs.
When one arrives later, the folder name alone cannot tell us which ID was used for the first recording.
Only the data owner can say whether two spellings refer to the same animal.

## What did we find?

We examined [982 public draft Dandisets on December 15, 2026](METHODS-v2.md#scope-and-provenance), including 639 with 240,172 NWB files.
Where the [archive metadata](METHODS-v2.md#frozen-inputs) listed a single participant ID, we used it as a proxy for the subject ID in the file.
We simulated additions to those layouts because the archive cannot tell us how people originally organized their files.

**Existing layouts.** The proposed validator would suggest different spellings for [175,305 paths in 357 drafts](results/existing-layouts/README.md).
None of those suggestions requires a move.
Organizing from scratch would expose collisions in 5 of 618 drafts with known IDs in top-level subject folders.

**Folders that already held different IDs.** We set aside the recordings for one ID at a time and simulated its first arrival.
In [281 trials](recheck/results/native/decisions.csv), CLI 0.85.0 grouped different IDs five times across three drafts.
The [latest revision](https://github.com/dandi/dandi-cli/commit/89499b0c30ce25110b466f7b860583a5282d48b5) kept 204 additions separate and refused 77, including all five wrong matches.

### How often could a returning subject reuse the right folder?

We set aside one recording or a whole session and tried to add it back.
We also simulated a new session for an existing subject.
The [latest replay](regression/manifest/README.md) ran the CLI’s label assignment code with and without access to IDs from earlier recordings.

| What we added | Trials | Correct reuse without earlier IDs | Correct reuse with earlier IDs | Splits with IDs | Blocks with IDs |
| --- | ---: | ---: | ---: | ---: | ---: |
| One recording | 10,538 | 6,458 | **10,491** | 43 | 4 |
| A whole session | 7,420 | 4,937 | **7,416** | 3 | 1 |
| A new session | 20,651 | 10,935 | **20,360** | 282 | 9 |

A split puts the same ID in another folder.
A block leaves the addition unplaced.
No addition in these three scenarios joined a different ID.
The scenarios overlap, so the rows should be read separately.
The [full table](recheck/results/summary/outcomes.csv) also shows the results of reversing the order of the recording and session trials.

<details>
<summary>Why did earlier reports count 3,402 blocked repeats?</summary>

The [initial checks](followup/README.md#how-many-repeat-additions-remain-blocked) blocked 3,402 single recordings that CLI 0.85.0 would have placed correctly.
Checking [older session labels](recheck/README.md#remaining-blocks-and-splits) added 596 such cases when earlier IDs were unavailable.
Together these account for 3,998 of the [4,037 total blocks](recheck/results/native/decisions.csv).
With earlier IDs available, the organizer accepted all 3,998.
It also correctly placed 35 recordings that 0.85.0 would have split across folders, leaving four blocks.

</details>

### What happens as a Dandiset grows?

- **A new subject in an existing Dandiset.** All 637 ordinary first additions got separate folders.
  With earlier IDs available, [correct reuse on the next recording](followup/results/arrivals/README.md) rose from 430 to 637.
- **A new Dandiset.** We compared adding recordings in stages with organizing them all at once.
  The layouts matched in [637 of 637 ordinary sequences](followup/results/growth/README.md) with earlier IDs available, up from 395 without them.
  The [latest replay](regression/manifest/results/summary/paired.csv) confirmed both results.

## What does verification cost?

We timed actual commands on small synthetic NWB files.
Caching metadata at the destination during import [cut total time for 52 additions by 38%](recheck/README.md#repeated-additions), from 1.21 seconds to 0.75 seconds in one running Python process.
After an initial import of 100 files, the time to add one recording in a fresh process fell from 1.70 seconds to 0.83 seconds.

The [latest fixes](regression/README.md#direct-tests-of-both-failures) catch stale IDs in JSON exports and session conflicts hidden by dots in filenames.
In a separate comparison before and after those fixes, median time for the same 52 additions [changed from 754 to 755 ms](regression/README.md#repeated-additions-and-json-verification), with **no earlier files reopened**.

The CLI now verifies the IDs in a JSON export against the current NWB files.
It uses cached metadata when available and reads each file on a cache miss.
[Checking 101 records](regression/results/summary/evidence.csv) added 15 ms with a warm cache and 833 ms with an empty cache.

## What if the checkout is incomplete?

**Use a complete local copy when possible.**
The organizer stops if a relevant path tracked by Git is missing.
A git-annex link can remain in place even when the file contents are unavailable locally.

Archive lookup is **opt-in**.
With `--archive-lookup`, the CLI searches the public draft by subject.
For a file whose content is missing, it checks the draft path and SHA-256 digest against the local git-annex link.
In [ten live tests across seven drafts](regression/results/live/trials.csv), it accepted five matches and rejected five conflicts, using one request per test.
With lookup off, the command made no requests and refused all ten additions.

The [snapshot replay](recheck/results/summary/outcomes.csv) suggests archive metadata could resolve **4,023 of the 4,037** blocked single-recording trials if the earlier files had already been uploaded and could be verified.
We cannot tell how often those conditions held in practice.

In [five tests with incomplete checkouts](regression/results/edge/cases.csv), the default command grouped different IDs.
Lookup still missed two conflicts because the draft lacked the recording or contained another version.
A [misfiled recording under a plain alphanumeric label](results/new-subjects/README.md) can also escape checks limited to ambiguous labels.
These deliberately constructed cases illustrate risks without estimating their frequency.

## Guide to the investigation

Each report describes the revision tested at that stage.

| Question | Results | Methods and evidence |
| --- | --- | --- |
| Did the fixes change other decisions? | [Latest regression report](regression/README.md) | [Manifest replay](regression/manifest/README.md) · [Cases that changed](regression/results/summary/resolved.csv) |
| Did caching help? What if files are missing? | [Cache and checkout study](recheck/README.md) | [CLI controls](recheck/controls/README.md) · [Timing and I/O](recheck/METHODS.md#timing-and-io) |
| Which repeats can a lookup restore? | [First lookup study](followup/README.md) | [CLI experiments](followup/METHODS.md) · [Archive evidence](followup/archive/README.md) |
| What would change from CLI 0.85.0? | [Initial comparison](REVIEW.md) | [Trial definitions](METHODS-v2.md) · [Coverage estimates](results/lookup/README.md) · [Benchmarks](bench/README.md) |
| What was in the public archive? | [Original audit](https://github.com/leej3/dandi-subject-identity/tree/v1.0.0) | [Snapshot methods](METHODS.md) · [Inventory](data/index.json) · [Citation](CITATION.cff) |

## Reproduce the results

Run these checks from the repository root with Pixi.
The first run may download packages.
The checks use saved observations and make no live archive requests.
The [revision guide](CLI-REVISIONS.md) shows how to reconstruct each CLI version for fresh measurements.

```sh
pixi run --locked baseline
pixi run --locked prepare
pixi run --locked verify --clean
pixi run --locked python -m followup.verify --clean
pixi run --locked python -m recheck.report
pixi run --locked python -m regression.report
```

### Run one part of the original study

| Pixi task | Implementation | Saved results |
| --- | --- | --- |
| `existing-layouts` | [Validation and batch placement](audit/existing.py) | [Existing layouts](results/existing-layouts/README.md) |
| `returning-subjects` | [Recording and session trials](audit/returning.py) | [Returning subjects](results/returning-subjects/README.md) |
| `new-subjects` | [New IDs and spelling conflicts](audit/new.py) | [New subjects](results/new-subjects/README.md) |
| `new-dandisets` | [Growth sequences](audit/growth.py) | [New Dandisets](results/new-dandisets/README.md) |
| `lookup` | [Availability estimates](lookup/analysis.py) | [Metadata coverage](results/lookup/README.md) |
| `benchmark` | [Timing harness](bench/run.py) | [Offline benchmarks](results/benchmark/README.md) |

Run `pixi run --locked <task>` for a full workflow.

<details>
<summary>Rebuild one result or add a case</summary>

These examples write to a fresh directory under `scratch`.
The first reproduces 92 trials in Dandiset 001538, including 36 that needed session IDs.
The second tests an invented spelling collision in both orders.

```sh
mkdir -p scratch
out=$(mktemp -d scratch/example.XXXXXXXX)
pixi run --locked returning-subjects --dandiset 001538 --scenario recording \
  --output "$out/returning-subjects"
pixi run --locked report --root "$out" --workflow returning-subjects

printf '%s\n' '{"separator":["F_1","F-1"]}' > "$out/cases.json"
pixi run --locked new-dandisets --cases "$out/cases.json" \
  --scenario test-separator-first --output "$out/new-dandisets"
```

All four workflows accept repeated `--dandiset` flags and one `--scenario` from the corresponding summary table.

</details>
