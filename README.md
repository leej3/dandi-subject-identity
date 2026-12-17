# Checking subject IDs when organizing and uploading DANDI recordings

This audit examines how DANDI can keep recordings for different subjects apart when people add files over time.
We used public records from DANDI datasets, called Dandisets, to test folder choices.
With synthetic NWB files, we also tested what `dandi organize` copies and when `dandi upload` would start a transfer.

**For a new Dandiset without Git, one initialization let us [add 52 sessions offline](final_audit/current/offline/README.md).** The organizer made no archive requests and checked earlier IDs 1,326 times through the metadata cache without reopening a recording.
Without initialization, it accepted the first recording and stopped the second because it could not establish which files should be present.

**For a registered draft, the organizer placed [all 52 new sessions](final_audit/current/README.md#how-much-work-did-repeated-additions-take) in the right folder, even when the local copy contained only a Dandiset description.** The earlier default stopped all 52 additions.
The new version uses the public draft's file list, called a manifest, to find earlier recordings and recover the original folder spelling.
In our replay of Dandiset 001203, each request for the manifest included the Dandiset ID and omitted the incoming subject label.

**A manifest can miss a recent change.** We simulated a draft edit that changed the participant ID of an earlier recording.
Both the default command and `--allow-archive-lookup` grouped different IDs because the manifest still appeared complete.
`--force-latest` checked the current draft and stopped the addition.

**The uploader checks the draft again.** It [caught all six conflicts](final_audit/manifest_cli/README.md#what-does-the-uploader-catch) when the simulated draft stayed stable and returned every page.
It missed a change made while it was reading the next page.
We intercepted transfers before any files left the machine.

**A folder name can be misleading even when it contains only letters and digits.** The organizer stopped all 101 simulated additions where the incoming ID matched the folder name but differed from every recorded subject ID inside.
The separate validator already warned about the earlier files.

[Latest tests](final_audit/current/README.md) · [CLI changes](final_audit/README.md#guide-to-the-command-line-changes) · [Snapshot findings](precision/README.md) · [Guide to the investigation](#guide-to-the-investigation) · [Reproduce the results](#reproduce-the-results)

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

The [session census](final_audit/current/sessions/README.md) found 3,140 files whose session label differed from the recorded session ID.
Of these, 53 also had a subject warning.
The remaining 3,087 bring the [review table](precision/results/review_by_draft.csv) to 3,748 distinct files.
We found 133 recorded sessions with multiple filename spellings.
Within each draft and participant, no label grouped multiple known session IDs after we accounted for case and punctuation.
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

**Knowing which recordings were already present allowed 5,977 more correct returns in 10,538 simulations.** We supplied the same recorded IDs in both [workflow tests](final_audit/manifest_cli/README.md#what-could-full-coverage-change-in-the-four-workflows).
In the first, we gave the organizer the list of earlier paths.
In the second, we asked it to establish whether the list was complete in a nonempty offline copy without Git, a manifest or a saved search.
Supplying the paths also led to 27 more cases where one ID ended up in two folders.
Neither test grouped a returning subject with another ID.
These results show what a complete list can enable.
They do not measure how often a public manifest is current.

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

**The proposed CLI can keep a local inventory from the first recording onward.** In the [offline experiment](final_audit/current/offline/README.md), it caught a conflicting participant ID and detected the removal of an earlier session.
The following simulations describe what happens without that initialization.

**Starting with all the recordings in one batch avoided the inventory problem in all 637 growth simulations.** The same subjects arrived one recording at a time in a second test without Git or a saved inventory.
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

- **For a new, unregistered Dandiset, run `dandi organize -d study --init-inventory` before the first addition.** Keep the `.dandi/organize-id` marker and the saved inventory in your DANDI cache.
  If one project sits inside another, [specify the destination with `-d`](final_audit/current/README.md#starting-a-new-dandiset) on every addition.
  Losing the inner project's only marker can otherwise send files to the parent.
- **Keep the Dandiset description with the files.** For a public draft, even a minimal `dandiset.yaml` containing its identifier enables a best-effort manifest request.
  The organizer also tries this in a Git checkout and on a dry run.
  Set `DANDI_INSTANCE` when using another archive so the organizer skips the production manifest.
  A saved manifest, a saved search for the subject or a [complete Git checkout](final_audit/local_inventory/README.md) can support offline additions if the request fails.
- **Keep earlier IDs available.** A git-annex link counts as a path even when its content is dropped.
  Reading the locked link while the content is present lets the [local caches](final_audit/lifecycle/README.md) retain verified IDs after a drop.
  A matching path and SHA-256 checksum can also connect a dropped link with archive metadata.
  Someone can edit those IDs independently of the NWB file.
- **Choose when to search the draft.** `dandi organize --allow-archive-lookup` permits a search when paths or IDs are missing or saved records disagree.
  Use `--force-latest` to require a current check even if the manifest looks complete.
  Both options let the organizer send a pattern derived from the incoming subject ID.
  Restore missing local additions separately, since an archive search cannot recover unpublished work.
  For a deliberate removal, use `--acknowledge-removal` with the exact untracked path relative to the Dandiset root when adding a recording for that subject.
- **Upload the new files together when possible.** The uploader checks the current draft on the chosen archive and reuses each subject listing to check the proposed filenames.
  It warns once per participant when it finds [two folder spellings](final_audit/current/README.md#what-still-gets-through) among proposed files or matching draft records, even when the draft is empty.
  The draft can still change after the check.

The [three independent controls](final_audit/README.md) distinguish conflicting IDs, unverifiable IDs and a potentially incomplete list of paths.
In [41 tests without a manifest](final_audit/local_inventory/README.md), the organizer allowed one incorrect grouping, involving entirely plain labels.
It stopped all six earlier cases where a missing folder hid a conflicting ID behind an ambiguous label.
Lowering only the inventory error to a warning let all six through.

**The public draft helped when a matching link was present.** In [ten live tests across seven public drafts](final_audit/public/README.md) with no local IDs, the organizer accepted five matches and stopped five conflicts, using one request per test.
Only two tests used an independently sourced checksum.
The [upload revision reproduced those decisions offline](final_audit/local_inventory/README.md#did-the-upload-changes-affect-offline-placement) with saved metadata.

## How much does the organizer download?

**In [52 separate additions](final_audit/manifest_cli/README.md), the organizer downloaded the manifest once and checked for changes 51 times.** Each later request returned no body.
For this subject in Dandiset 001203, downloading all 706 asset records once took 1,148,808 bytes.
Forcing a search on each addition took 105,976 bytes in total because each response contained only two earlier recordings and used compression.
These counts come from replaying [saved public responses](final_audit/manifest_live/README.md).
They exclude HTTP headers.

**If the manifest was unavailable and the user allowed searches, one search was enough for all 52 additions.** The organizer reused the saved answer for the next 51 commands.
It still tried to refresh the manifest each time.
The [prototype study](final_audit/manifest/README.md) compares saving a subject search with downloading and checking the entire draft.

**In [four live previews](final_audit/manifest_check/README.md), the CLI made one anonymous request per command.** The initial manifest request took 734 ms and the next check took 247 ms, even though the response contained no body.
A forced search for the public subject took 304 ms.
The fourth preview stopped on a conflict we introduced locally.
All four used Dandiset 001203, and the earlier participant IDs on the archive agreed with the incoming ID.

## What does verification cost?

Checking every occupied subject folder [roughly tripled the number of earlier recordings checked](final_audit/workflows/README.md), from 71,439 to 214,788 across the single-recording trials.
In [tests with small synthetic NWB files](final_audit/annex/README.md), the extra command time to check a plain folder with 100 recordings was 1.397 seconds with an empty cache, 80 ms with a warm cache and 47 ms after dropping the content.
Verifying a link's checksum initially can require reading the entire file.

In the [registered Git checkout replay](final_audit/current/README.md#how-much-work-did-repeated-additions-take), the organizer made 1,378 cached ID checks and placed all 52 recordings without reopening earlier files.
In the same run, the earlier CLI took 1.687 seconds across 52 commands and the proposed CLI took 2.011 seconds, about 6.2 ms more per addition.
The revised organizer made a second Git query to distinguish staged additions from committed paths.
Both measurements exclude interpreter startup and network latency.
Each simulated network failure returned immediately.
Actual connection delays can add to the local cost of every command.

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
| How does a new Dandiset work without Git? | [52 additions and a deliberate removal](final_audit/current/offline/README.md) | [Command outcomes and timings](final_audit/current/offline/results/commands.csv) |
| What if local and archived files differ at the same path? | [Replacement checks and remaining risks](final_audit/current/README.md) | [Side-by-side tests](final_audit/current/changes/decisions.csv) · [Replayed cases](final_audit/current/replay/controls.csv) |
| Which session labels need review? | [Missing IDs and inconsistent names](final_audit/current/sessions/README.md) | [Counts and denominators](final_audit/current/sessions/results/counts.json) |
| What does the organizer send to the public archive? | [Four live previews](final_audit/manifest_check/README.md) | [Request details and timings](final_audit/manifest_check/results.json) |
| How does the organizer use a public manifest? | [Repeated additions, conflicts and upload checks](final_audit/manifest_cli/README.md) | [Recorded commands](final_audit/manifest_cli/results/commands.csv) · [Missing and changing evidence](final_audit/manifest_cli/results/controls.csv) |
| Can I organize offline in a registered checkout? | [What Git establishes](final_audit/local_inventory/README.md) | [52 separate additions](final_audit/local_cost/README.md) |
| Which alternatives did the prototype compare? | [What a saved subject listing can do](final_audit/manifest/README.md) | [Public comparison](final_audit/manifest_live/README.md) · [Trust and freshness](final_audit/manifest_authority/README.md) · [Missing and changed files](final_audit/manifest/controls/README.md) |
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
pixi run --locked python -m final_audit.manifest_cli.run
pixi run --locked python -m final_audit.manifest_cli.cache
pixi run --locked python -m final_audit.manifest_cli.workflows
pixi run --locked python -B final_audit/manifest_check/run.py
pixi run --locked python -m final_audit.current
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
