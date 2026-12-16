# When can `dandi organize` reuse a subject folder?

This audit examines how `dandi organize` decides whether a new recording belongs in an existing subject folder.
We used public DANDI archive records to test where the released and proposed versions of the CLI would put the same recordings.

**The [revised organizer](final_audit/README.md) stopped all 101 simulated additions that would have mixed IDs in folders whose subject labels contain only letters and digits.** When earlier IDs were available, it also kept all 10,491 correct placements in 10,538 tests of returning recordings.

**The tradeoff is clearest when earlier IDs are unavailable.** The revised organizer stops on both a confirmed conflict and insufficient evidence.
Allowing a warning for missing IDs let all 101 conflicting additions proceed when we withheld the earlier IDs.
Keeping IDs available locally lets the organizer verify more additions without contacting the archive.

[Latest CLI results and commits](final_audit/README.md) · [Snapshot findings](precision/README.md) · [Guide to the investigation](#guide-to-the-investigation) · [Reproduce the results](#reproduce-the-results)

## Why the folder name can be misleading

In [Dandiset 001250](https://dandiarchive.org/dandiset/001250/draft), two subject IDs that differ only in their separators shared a folder.
Consider two shorter, invented IDs.
Both `Mouse-7` and `Mouse_7` can produce the older folder name `sub-Mouse-7`.
[DANDI CLI #1981](https://github.com/dandi/dandi-cli/pull/1981) proposes using `+` for punctuation in new labels while preserving existing names.
Both IDs would still produce `sub-Mouse+7`.

When both recordings arrive together, the organizer can compare their original IDs.
When one arrives later, the folder name alone cannot tell us which ID was used for the first recording.
Even a folder like `sub-Mouse7` could already contain a recording for `Mouse8`.
Checking the original IDs catches both problems.
Only the data owner can say whether two spellings refer to the same animal.

## What did we find?

**In [171 of 20,424 subject folders](precision/README.md), the folder name alone could mislead someone adding a recording.** Some files had an ID that differed from the folder name even after allowing for punctuation.
Some folders held recordings with different IDs.
The 171 folders held 661 NWB files across 16 drafts.

The [review table](precision/results/review_by_draft.csv) also includes 3,087 files flagged only because the session label in the filename differed from the recorded session ID.
That brings the total to 3,748 files.
The archive records alone cannot tell us which files, if any, were misfiled.

**Spelling suggestions alone require no moves.** The proposed validator would suggest different spellings for [175,305 paths in 357 drafts](results/existing-layouts/README.md).
Organizing from scratch would stop in 5 of 618 drafts where different IDs would produce the same folder name or names that differ only in case.
In one draft, [15 pairs of IDs that currently have separate folders](precision/spelling/README.md) would produce identical labels under the proposed spelling rule.

**A folder and filename can agree with each other and still disagree with the recorded participant ID.** In [101 of 11,035 assessable folders](precision/policy/README.md) with alphanumeric subject labels, every recorded ID differed from the folder label.
The 101 are part of the 171 above.
The earlier organizer (`89499b0c`) would have used all 101 folders when the incoming ID matched the label.
The separate validator warned on all 496 existing files, but those warnings did not affect placement.
The revised organizer (`756c0685`) checked the earlier IDs and stopped all 101 additions.

**In 281 simulated arrivals in folders that had held multiple IDs, CLI 0.85.0 grouped different IDs five times.** The revised organizer kept 204 additions separate and stopped 77.
Five stopped because IDs conflicted.
In the other 72, the candidate folder was empty after we set aside the incoming recordings, so there was no earlier ID to check against its ambiguous name.

### How often could a returning subject reuse the right folder?

**With the earlier IDs available, the organizer never grouped a returning recording with a different participant ID.** The [workflow comparison](final_audit/workflows/README.md) also shows the cost of requiring evidence in every occupied subject folder.

| What we added | Trials | Correct reuse with IDs | Split across folders | Stopped with IDs | Stopped without IDs |
| --- | ---: | ---: | ---: | ---: | ---: |
| One recording | 10,538 | **10,491** | 43 | 4 | 10,495 |
| A whole session | 7,420 | **7,416** | 3 | 1 | 7,417 |
| A new session | 20,651 | **20,360** | 283 | 8 | 20,368 |

A split puts the same ID in another folder.
The scenarios overlap, so the rows should be read separately.
For a single recording, the four stops with IDs available comprised three ID conflicts and one naming collision.
Without earlier IDs the organizer could no longer confirm any of the 6,458 correct placements the earlier version made by relying on the label.

### What happens as a Dandiset grows?

All 637 new subjects with distinct labels got separate folders and reused them on their next addition when earlier IDs were available.
In 637 simulations starting from an empty Dandiset, incremental and batch placement agreed for all 21,337 subjects.
These trials test folder assignments.
The [command tests](final_audit/controls/README.md) separately show that a later session can receive a distinct filename when the first recording already occupies the default name.

## What does verification cost?

Checking every occupied subject folder [roughly tripled the number of earlier recordings checked](final_audit/workflows/README.md), from 71,439 to 214,788 across the single-recording trials.
A cache hit usually avoids opening the earlier recording.
For a locked git-annex link, initially verifying the checksum can require reading the entire file.

In [tests with small synthetic NWB files](final_audit/annex/README.md), the extra command time to check a plain folder with 100 recordings was 1.397 seconds with an empty cache, 80 ms with a warm cache and 47 ms after dropping the content.
In a growing folder, 52 additions took a median of 1.952 seconds in one Python process.
No earlier recording was reopened and the CLI made no archive requests.

## What if the checkout is incomplete?

**A link with missing content and a missing path have different consequences.**

- **The git-annex link is still present.** Read the metadata once through the locked link while its content is available.
  The [two local caches](final_audit/lifecycle/README.md) let the CLI reuse verified IDs later, even after the content is dropped.
- **Git lists a path that is missing.** The CLI stops before adding files.
  It also stops if Git cannot read the index.
- **Neither the checkout nor Git shows the path.** A conflicting recording can be invisible.
  In [six simulated cases](final_audit/checkout/README.md), all six additions would have grouped different IDs by default.
  Optional draft lookup still missed three because the draft omitted the recording or listed another version.

Archive lookup stays **opt-in**.
In [ten live tests across seven public drafts](final_audit/public/README.md) with no local IDs, `--archive-lookup` accepted five matches and stopped five conflicts, using one request per test.
Only two tests used an independently sourced checksum.
In an optimistic [snapshot simulation](final_audit/workflows/README.md), 37 single-recording additions still stopped when we assumed a usable archived checksum always matched the earlier local file.
We cannot tell how often that assumption holds in practice.

## What does the audit cover?

We examined [982 public draft Dandisets on December 15, 2026](METHODS-v2.md#scope-and-provenance), including 639 with 240,172 NWB files.
Where the [archive metadata](METHODS-v2.md#frozen-inputs) listed a single participant ID, we used it as a proxy for the subject ID in the file.
We simulated additions because the archive cannot tell us how people originally organized their files.

For the 281 trials, we set aside the recordings for one ID at a time in folders that had held multiple IDs and simulated that subject’s first arrival.
For returning subjects, we set aside one recording or a whole session and tried to add it back.
We also simulated a new session for an existing subject.
The [latest comparison](final_audit/workflows/METHODS.md) tested the CLI with and without access to earlier IDs.
The [folder audit](precision/METHODS.md#how-did-we-test-whether-the-organizer-checked-earlier-ids) separately tested new recordings whose IDs matched existing folder names.

## Guide to the investigation

Each report describes the revision tested at that stage.

| Question | Results | Methods and evidence |
| --- | --- | --- |
| What does the current CLI proposal change? | [Key results and commit guide](final_audit/README.md) | [Four workflows](final_audit/workflows/README.md) · [Error and warning controls](final_audit/controls/README.md) |
| Which checks work without earlier file contents? | [Cache preparation](final_audit/lifecycle/README.md) · [Performance](final_audit/annex/README.md) | [Incomplete checkouts](final_audit/checkout/README.md) · [Live archive tests](final_audit/public/README.md) |
| Which folders and files merit review? | [Folder names and participant IDs](precision/README.md) | [Counting rules](precision/METHODS.md) · [All drafts](precision/results/by_draft.csv) · [Copies of recordings](precision/duplicates/README.md) |
| Did stale exports or dotted names affect placement? | [Regression report](regression/README.md) | [Manifest replay](regression/manifest/README.md) · [Cases that changed](regression/results/summary/resolved.csv) |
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
pixi run --locked python -m precision --clean
pixi run --locked python -m final_audit.workflows --verify
pixi run --locked python final_audit/lifecycle/run.py --verify
pixi run --locked python final_audit/controls/run.py --verify
pixi run --locked python final_audit/annex/verify.py
pixi run --locked python -m final_audit.checkout.run
pixi run --locked python -m final_audit.public.run
pixi run --locked python -m final_audit.public.replay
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

<details> <summary>Rebuild one result or add a case</summary>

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
