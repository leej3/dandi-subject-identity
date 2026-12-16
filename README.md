# Checking subject IDs when organizing and uploading DANDI recordings

This audit examines how DANDI can keep recordings for different subjects apart when people add files over time.
We used public records from DANDI datasets, called Dandisets, to test folder choices.
With synthetic NWB files, we also tested what `dandi organize` copies and when `dandi upload` would start a transfer.

**A complete Git checkout let the organizer add [52 sessions in a row](final_audit/local_cost/README.md) without contacting the archive.** The Dandiset was registered and the subject label could represent more than one ID.
Every addition went to the right folder.
The 52 commands took a median of 1.301 seconds in one Python process.
The organizer never reopened an earlier recording.

**The uploader caught a conflict that appeared after organization.** When we added a recording for another ID to the simulated draft, [the uploader stopped the entire selection](final_audit/upload/README.md) before the first transfer.
Checking one new recording still took one asset request.
For 52 recordings of one subject in a single command, the number of asset requests dropped from 52 to one.

**A folder name can be misleading even when it contains only letters and digits.** The organizer stopped all 101 simulated additions where the incoming ID matched the folder name but differed from every recorded subject ID inside.
The separate validator already warned about the earlier files.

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
The [proposed organizer](final_audit/inventory_workflows/README.md) checked the earlier IDs and stopped all 101 additions.

**In 281 simulated arrivals in folders that had held multiple IDs, CLI 0.85.0 grouped different IDs five times.** With the list of earlier paths supplied, the proposed organizer kept 204 arrivals separate and stopped 77.
When we required the organizer to establish that list offline in a copy without Git, it kept 152 separate and stopped 129.

### How often could a returning subject reuse the right folder?

**In a copy without Git or a draft search, the organizer stopped 5,977 otherwise correct returns in 10,538 simulations.** We supplied the same recorded IDs in both [workflow tests](final_audit/inventory_workflows/README.md).
In the first, we gave the organizer the list of earlier paths.
In the second, we asked it to establish whether the list was complete in a nonempty copy without Git or a draft search.
Neither test grouped a returning subject with another ID.

| What we added | Trials | Correct reuse with paths supplied | Correct reuse in the offline copy | Split in the offline copy | Stopped in the offline copy |
| --- | ---: | ---: | ---: | ---: | ---: |
| One recording | 10,538 | 10,491 | 4,514 | 16 | 6,008 |
| A whole session | 7,420 | 7,416 | 2,545 | 3 | 4,872 |
| A new session | 20,651 | 20,360 | 10,935 | 167 | 9,549 |

A split puts the same ID in another folder.
The scenarios overlap, so read each row separately.
These tests measure folder choices using subject and session IDs.
They cannot establish whether any files were actually missing.
The [comparison with earlier IDs withheld](final_audit/workflows/README.md) shows why the organizer also needs the IDs of known recordings.

### What happens as a Dandiset grows?

**Starting with all the recordings in one batch avoided the inventory problem in all 637 growth simulations.** The same subjects arrived one recording at a time in a second test.
The organizer assigned every recording to the same folder as the batch in 395 simulations.
It could not establish a complete inventory after the first addition in the other 242.
In a separate test of a new subject in each of 637 existing drafts, 430 got a new folder offline and reused it on the next addition.
The remaining 207 stopped at the first attempt.

## What can uploaders do?

**Check which paths should be present.** A list of earlier recording paths is called an *inventory*.
An ambiguous label such as `Mouse+7` can represent more than one ID.
If any incoming subject, session, tissue sample, slice or cell label is ambiguous, the organizer requires evidence of a complete inventory for that subject.
If all labels are plain, containing only letters and digits, a missing folder can still hide a conflict.
Use `--identity-check plain inventory error` to extend the requirement to those labels.

- **Organize offline in a [complete Git checkout](final_audit/local_inventory/README.md).** The organizer checks the last commit, the index and visible recordings, including new ones.
  A git-annex link counts as a path even when its content is dropped.
  Restore missing tracked paths before adding recordings.
- **Keep earlier IDs available.** Read each locked git-annex link while the content is present.
  The [local caches](final_audit/lifecycle/README.md) can then verify a known recording after its content is dropped.
  Neither cache can reveal a missing folder.
- **In a copy without Git**, use `dandi organize --archive-lookup` to check a public draft.
  The organizer makes no draft requests by default.
  Keep unpublished additions together, since a draft search cannot find a recording held only in someone else's copy.
- **Upload the new files together when possible.** The uploader checks the current draft on the chosen archive and reuses each subject listing to check the proposed filenames.
  It can warn about a possible split if the subject ID agrees but an existing folder has a different spelling.
  The draft can still change after the check.

The [three independent controls](final_audit/README.md) distinguish conflicting IDs, unverifiable IDs and a potentially incomplete list of paths.
In [41 tests of the organizer](final_audit/local_inventory/README.md), the proposed default allowed one incorrect grouping, involving entirely plain labels.
It stopped all six earlier cases where a missing folder hid a conflicting ID behind an ambiguous label.
Lowering only the inventory error to a warning let all six through.

**The public draft helped when a matching link was present.** In [ten live tests across seven public drafts](final_audit/public/README.md) with no local IDs, the organizer accepted five matches and stopped five conflicts, using one request per test.
Only two tests used an independently sourced checksum.
The [current revision reproduced those decisions offline](final_audit/local_inventory/README.md#did-the-upload-changes-affect-offline-placement) with saved metadata.

## Could a saved list of recordings help without Git?

**A [prototype that saved one subject search](final_audit/manifest/README.md) placed 52 new sessions offline.** The proposed CLI currently repeats the search each time a user selects `--archive-lookup`.
Saving that response would avoid 51 requests for a subject whose earlier recordings fit on one page.
Checking the saved list added about 90 ms of local work across the 52 commands in the replay.

DANDI also provides a downloadable list of files and metadata called `assets.jsonld`.
In [Dandiset 001203](final_audit/manifest_live/README.md), it agreed with the draft on all 706 paths and the recorded IDs.
The list can lag behind draft edits.
In [tests with simulated drafts](final_audit/manifest_upload/README.md), relying on that list alone at upload would have missed five of six conflicts.
The proposed CLI caught all six in stable, complete listings.
It missed an edit made to an earlier page while it read the next page.

## What does verification cost?

Checking every occupied subject folder [roughly tripled the number of earlier recordings checked](final_audit/workflows/README.md), from 71,439 to 214,788 across the single-recording trials.
In [tests with small synthetic NWB files](final_audit/annex/README.md), the extra command time to check a plain folder with 100 recordings was 1.397 seconds with an empty cache, 80 ms with a warm cache and 47 ms after dropping the content.
Verifying a link's checksum initially can require reading the entire file.

In the [52-session test](final_audit/local_cost/README.md), the organizer made 1,378 cached ID checks in a registered Git checkout.
In a copy without Git, all 52 ambiguous additions stopped offline.
With simulated draft lookup in that copy, separate additions took a median of 0.782 seconds and one batch took 0.493 seconds.
These timings exclude interpreter startup and network delays.

[Uploading each file separately](final_audit/upload/README.md) used 52 asset requests in both versions of the uploader.
The revised uploader received 1,378 earlier metadata records as the simulated draft grew.
One batch needed only the initial record.
A subject listing long enough to need a second page cost one additional request in our test.
We intercepted every transfer and made no writes to the archive.

## What does the audit cover?

We examined [982 public draft Dandisets on December 15, 2026](METHODS-v2.md#scope-and-provenance), including 639 with 240,172 NWB files.
Where the [archive metadata](METHODS-v2.md#frozen-inputs) listed a single participant ID, we used it as a proxy for the subject ID in the file.
We simulated additions because the archive cannot tell us how people originally organized their files.

For the 281 trials, we set aside the recordings for one ID at a time in folders that had held multiple IDs and simulated that subject’s first arrival.
For returning subjects, we set aside one recording or a whole session and tried to add it back.
We also simulated a new session for an existing subject.
The [ID comparison](final_audit/workflows/METHODS.md) tested the CLI with and without access to earlier IDs.
The [folder audit](precision/METHODS.md#how-did-we-test-whether-the-organizer-checked-earlier-ids) separately tested new recordings whose IDs matched existing folder names.

## Guide to the investigation

Each report describes the revision tested at that stage.

| Question | Results | Methods and evidence |
| --- | --- | --- |
| Can I organize offline in a registered checkout? | [What Git establishes](final_audit/local_inventory/README.md) | [52 separate additions](final_audit/local_cost/README.md) |
| Could a saved manifest support offline additions? | [What a saved subject listing can do](final_audit/manifest/README.md) | [Public comparison](final_audit/manifest_live/README.md) · [Trust and freshness](final_audit/manifest_authority/README.md) · [Missing and changed files](final_audit/manifest/controls/README.md) |
| How much of an earlier search can the uploader reuse? | [Changes since organization](final_audit/manifest_upload/README.md) | [Observed checks](final_audit/manifest_upload/results/observations.csv) · [Modeled shortcuts](final_audit/manifest_upload/results/models.csv) |
| What if the draft changes before upload? | [Conflicts and request counts](final_audit/upload/README.md) | [Decisions before transfer](final_audit/upload/results/trials.csv) |
| What does the current CLI proposal change? | [Key results and commit guide](final_audit/README.md) | [Four workflows](final_audit/workflows/README.md) · [Error and warning controls](final_audit/controls/README.md) |
| How often would a copy without Git stop a correct addition? | [Four workflows with inventory checks](final_audit/inventory_workflows/README.md) | [Incomplete local copies](final_audit/inventory/README.md) · [Requiring draft checks for all registered copies](final_audit/inventory_cost/README.md) |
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
pixi run --locked python -m final_audit.inventory.run
pixi run --locked python final_audit/inventory_cost/run.py
pixi run --locked python -m final_audit.inventory_workflows.run
pixi run --locked python -m final_audit.inventory_workflows.public
pixi run --locked python -m final_audit.local_inventory.run
pixi run --locked python -m final_audit.local_inventory.replay
pixi run --locked python final_audit/local_cost/run.py
pixi run --locked python -m final_audit.upload.run
pixi run --locked python -m final_audit.manifest_live.run
pixi run --locked python -m final_audit.manifest.census
pixi run --locked python -m final_audit.manifest.replay
pixi run --locked python -m final_audit.manifest.coverage
pixi run --locked python -m final_audit.manifest.cases
pixi run --locked python -m final_audit.manifest.run
pixi run --locked python -m final_audit.manifest_upload.run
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
