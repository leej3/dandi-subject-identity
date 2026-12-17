# Can the organizer find a subject folder missing from a local copy?

This report tests whether `dandi organize` can put new NWB recordings in the right subject folder when a local copy of a DANDI dataset (Dandiset) is incomplete.
We measured the cost of adding 52 sessions one at a time, checked what happens when local and archive records disagree, and tested whether `dandi upload` catches changes in the draft before transfer.

**In replay, the organizer recreated the missing folder using its earlier spelling and placed all 52 recordings there.** With just a Dandiset description on disk, the earlier CLI stopped all 52 additions by default because it had no way to tell which files were missing.
The revised CLI requested the draft’s `assets.jsonld` manifest from Amazon S3.
This file lists the recording paths and the participant IDs attached to them.
We call the list of paths the inventory.
Each S3 request included the Dandiset ID and omitted the incoming subject label.
A subject search sends a pattern derived from that label to the draft API.

**A manifest can miss a conflict.** When we changed a participant ID in the simulated draft, the organizer still used the folder for the old ID.
`--allow-archive-lookup` permits a subject search to fill gaps, so it skipped the search when the manifest appeared complete.
`--force-latest` required a current search and found the conflict.
The earlier option `--archive-lookup` is an alias for `--force-latest`.
The uploader performed its own draft search and caught all six conflicts in our tests with complete, stable listings.

We ran both versions of the CLI offline.
We replayed [saved public responses](../manifest_live/README.md) and simulated changes without contacting the archive or transferring recordings.

## What do 52 additions cost?

**Checking for a changed manifest saved 51 repeat downloads but still required 52 requests.** The first request returned the full manifest for Dandiset 001203.
For each later request the organizer sent the manifest’s ETag, a value that identifies the stored object.
S3 replied `304 Not Modified` with an empty body.
That answer says the S3 object is unchanged.
The archive [generates the manifest separately](../manifest_authority/README.md), so edits to the draft may still be missing.

| Local copy without Git | Correct placements | S3 attempts | Subject searches | Response bytes | First command | Last command | All 52 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Earlier default | 0 | 0 | 0 | 0 | 11.6 ms | 8.7 ms | 464 ms |
| Earlier `--archive-lookup` | 52 | 0 | 52 | 105,976 | 17.0 ms | 18.7 ms | 823 ms |
| Revised default | 52 | 52 | 0 | 1,148,808 | 19.1 ms | 20.9 ms | 869 ms |
| `--allow-archive-lookup` | 52 | 52 | 0 | 1,148,808 | 20.0 ms | 20.8 ms | 858 ms |
| `--force-latest` | 52 | 0 | 52 | 105,976 | 18.4 ms | 20.6 ms | 881 ms |
| Saved manifest, S3 unavailable | 52 | 52 failed | 0 | 0 | 15.4 ms | 22.2 ms | 916 ms |
| `--allow-archive-lookup`, S3 unavailable | 52 | 52 failed | 1 | 2,038 | 17.9 ms | 20.6 ms | 854 ms |

Each time is the median of three runs, excluding network latency and interpreter startup.
Compared with the earlier CLI’s subject search, the revised default added 46 ms of local work across 52 placements.
Body sizes exclude headers and transport overhead.
We simulated connection failures immediately.
An unavailable service can add a delay to **each** command.
For the saved manifest, a separate process had already fetched 1,148,808 bytes and placed one recording in 19 ms of local time.

**For this subject with two recordings, one manifest contained 10.8 times as many bytes as 52 separate searches.** Each subject search returned 2,038 compressed bytes.
S3 returned all 706 assets uncompressed.
The [public reads on December 16](../manifest_live/README.md#how-much-a-lookup-transferred) took 265 ms for the download, 118 ms to check an unchanged manifest and 99 ms for one subject search.
If those times held across 52 commands, network waits would add about 6.3 seconds for S3 or 5.1 seconds for forced searches.
In [separate live CLI previews on December 17](../manifest_check/README.md), the same three request types took 734, 247 and 304 ms.
Neither set of single observations measures the network time for 52 additions.

**A saved manifest or a complete Git checkout let all 52 additions proceed offline.** The organizer used that local inventory after the attempt to refresh it failed.
When neither was available but the draft API remained reachable, `--allow-archive-lookup` made one subject search and reused its answer for the other 51 commands.
It did not extend that answer to a different subject.
Without a reliable list of paths or permission to search, the organizer stopped.
The folder label was ambiguous because different IDs could produce the same spelling.

| Complete registered Git checkout | Correct placements | S3 attempts | Subject searches | First command | Last command | All 52 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Earlier default | 52 | 0 | 0 | 20.2 ms | 27.5 ms | 1,230 ms |
| Revised default, S3 unavailable | 52 | 52 failed | 0 | 27.8 ms | 36.0 ms | 1,687 ms |
| `--allow-archive-lookup`, S3 unavailable | 52 | 52 failed | 0 | 27.5 ms | 36.9 ms | 1,678 ms |

The organizer never reopened an earlier local recording during these additions.
In the successful runs without Git, it consulted cached metadata 1,326 times as the folder grew from zero to 51 earlier local recordings.
The Git checkout started with one earlier recording for the same participant, raising that total to 1,378.
The revised CLI added 457 ms of local work in Git, about 8.8 ms per command or 37%.
It ran Git twice per command instead of once, checking separately for staged additions, and also attempted a manifest refresh.

## When can a recording go into the wrong folder?

**An apparently complete manifest can lead to either a false reuse or a split.** A false reuse groups different participant IDs in one folder.
A split puts one participant's recordings in different folders.
We tested specific failure modes in [42 commands across 21 scenarios](results/controls.csv).
Their frequency among DANDI users is unknown.

- One participant ID change absent from the manifest led to two false reuses, one with the default command and one with `--allow-archive-lookup`.
  A forced search stopped the next attempt.
- When the manifest omitted the entire earlier folder, the organizer created a second folder with the newer spelling.
- An out-of-date manifest also stopped a legitimate addition after a correction in the draft.
  A forced search allowed the addition and the next one with the same manifest.
  Once the manifest agreed with the correction, a later return to the conflicting ID stopped placement again.

**A known conflict still stopped placement when only the inventory check was lowered to a warning.** This held when a saved search and a new manifest listed different IDs at the same path, and when a truncated search returned a compatible ID for a path with a known conflict.
Both reported a conflict and incomplete inventory by default.
A complete search confirmed the conflict.
A required search that returned HTTP 403 stopped placement despite a prior successful search.

Each finding normally stops placement.
We changed one setting at a time with `--identity-check CONTEXT FINDING warn`.
The `archive` context applies to draft evidence, while `ambiguous` applies to local checks for labels that may represent several IDs.

| Context and finding | Evidence in the test | Effect of a warning |
| --- | --- | --- |
| `archive conflict` | A recorded participant ID differs from the incoming ID. | The organizer grouped different IDs. |
| `archive unverified` | A known recording lacks a usable participant ID. | The organizer placed a recording without verifying the earlier ID. |
| `ambiguous inventory` | The organizer cannot establish which paths exist. | The organizer created a second folder for the same participant. |

An unreadable local replacement and a conflicting archive ID produced two independent findings.
Lowering either one alone still stopped the command.
Removing an unpublished addition also stopped the next command before any archive request.

When git-annex had dropped the file contents, the remaining link still supplied a path.
A matching SHA-256 key let the organizer associate that path with the archive's participant ID.
A different key or a damaged local replacement left the ID unverified.
The archive's editable metadata can differ from the fields originally read from an NWB file even when the checksum matches.

## What does the uploader catch?

**A current subject listing caught all six conflicts and allowed all four compatible cases when the simulated draft stayed stable and returned every page.** An earlier recording without an ID stopped the upload.
Two legitimate additions also stopped when the server omitted records or refused access.
When two folders used different spellings for the same participant, the uploader warned about a possible split and allowed the upload.

The uploader reused the subject listing to check whether the destination path was already occupied.
Checking 52 additions separately still required 52 asset requests, the same count as checking just the proposed paths.
As the folder grew, those requests returned 1,378 records and 802,771 bytes of simulated JSON in total.
A batch used one request, one earlier record and 618 bytes.
Each command also made one schema request and one authentication request.
No manifest download was needed during upload.

**An edit between pages can still escape detection.** Changing an ID on the first page after the uploader had read it left the 1,001 paths and total unchanged.
The uploader would have proceeded.
A draft can also change after the last read.

## How well does this generalize?

**The CLI read all 982 saved manifests and reopened each cached inventory.** Its cache preserved the paths, asset IDs, SHA-256 values, participant IDs and session IDs of all 235,581 NWBs directly inside top-level subject folders, including missing fields.
Only [Dandiset 001203](../manifest_live/README.md) had a complete comparison with the live API in this study.

**The saved inventories occupied 120.5 MB, about 9% of the 1.34 GB of decoded manifests.** Across [all 982 drafts](cache/inventory.csv), the median local time to read, check and save a manifest was 0.82 ms.
Reopening it after an unchanged response took 0.14 ms.
The largest manifest took 1.43 seconds to process even though it contained no NWBs.

| Draft | Manifest bytes | NWBs in subject folders | Cache bytes | First local load | Local reuse |
| --- | ---: | ---: | ---: | ---: | ---: |
| 001203, repeated additions above | 1,148,808 | 83 | 46,812 | 5.89 ms | 0.29 ms |
| 001169, most direct NWBs | 89,188,811 | 23,033 | 11,078,907 | 488 ms | 36.5 ms |
| 000571, largest manifest | 330,176,306 | 0 | 263 | 1,433 ms | 0.36 ms |

These times cover one call to the CLI's manifest reader per draft in each condition.
They exclude network delays and the rest of the organizer.

## What could full coverage change in the four workflows?

**Supplying the earlier paths enabled 5,977 more correct placements in 10,538 simulations of adding back one recording.** It also allowed 27 additional splits.
Both estimates assume the organizer can read the recorded IDs.
Neither set of trials grouped different IDs.

| Placement model | Complete inventory | Offline copy without coverage |
| --- | ---: | ---: |
| Existing recordings assigned in one batch to an empty destination | 613 of 618 drafts | 613 of 618 drafts |
| Returning recording placed in the right folder | 10,491 of 10,538 | 4,514 of 10,538 |
| New subject placed separately and later matched in an existing Dandiset | 637 of 637 | 430 of 637 |
| Subject receiving all three incremental additions to a new Dandiset | 21,337 of 21,337 | 11,890 of 21,337 |

The [four workflow models](../inventory_workflows/README.md) assume either complete path coverage or an offline copy with neither Git nor a saved inventory.
They cannot estimate how often a manifest is complete or current.
When we withheld all earlier IDs, missing identity evidence could still stop placement even with full path coverage.

## How we tested

We compared [CLI revisions](../../CLI-REVISIONS.md) `a1b9fd08` and `3bd4356e`.
The [runner](run.py) exported both revisions and used isolated home directories and caches.
The [worker](worker.py) invoked the Click `organize` command with one worker, copy mode and a required session label for each 17,224-byte synthetic NWB.
Each series ran in one Python process after loading the CLI.
We reversed the order for the second repetition.
We checked destination paths, file hashes, reads of earlier NWBs, request URLs and body lengths for [each invocation](results/commands.csv).
All requests went through an intercepted HTTP transport with socket access blocked.

The local copy of Dandiset 001203 started with draft metadata and no recordings on disk.
The incoming ID `6197_20190718_daijobuDiscD4` belongs in the earlier `sub-6197-20190718-daijobuDiscD4` folder.
Two recordings in the saved response supplied that spelling.
A separate registered Git checkout had a readable file for `M_1` with its local metadata cached.
The [controls](controls.py) included a successful two-page search and an embargoed destination that made no request.

The [upload replay](results/provenance.json) compared 83 rows from the [upload check](../upload/results/trials.csv) and 233 rows from the [draft-change tests](../manifest_upload/results/observations.csv) with this CLI.
The decisions and request counts matched throughout.
The comparisons excluded timings and the derived difference from the earlier uploader.
The synthetic archive intercepted every transfer before any data could leave the machine.

The [cache check](cache.py) passed each saved body through the CLI's HTTP reader and returned a conditional 304 on the second call.
It verified the original manifest checksum and compared a hash of the selected fields against an independent extraction from the same file.
The [cache record](cache/provenance.json) and [workflow record](workflows/provenance.json) identify the CLI revision, scripts and inputs.
The [workflow replay](workflows.py) applied the CLI's inventory and naming functions to reconstructed layouts.
All 264 rows in the [paired table](../inventory_workflows/results/paired.csv) matched, including the [summary counts](../manifest/census/workflows.csv).
These models bypass HTTP and do not move files.

## Reproduction

From the audit repository root, verify the saved results and source hashes offline.

```sh
pixi run --locked python -m final_audit.manifest_cli.run
pixi run --locked python -m final_audit.manifest_cli.cache
pixi run --locked python -m final_audit.manifest_cli.workflows
```

A fresh replay needs a local CLI repository containing both commits with its `.venv`, the [original 982 manifests](../../data/index.json) and the [saved public responses](../manifest_live/results.json) for 001203.
The raw responses are outside Git.
Set `CLI`, `MANIFESTS` and `CAPTURE` to those directories and `OUT` to a new results directory.

```sh
PIN=3bd4356e5cd9a9b3794925e34e74e9a00bb7ffd5
pixi run --locked python -m final_audit.manifest_cli.run \
  --cli "$CLI" --revision "$PIN" --capture "$CAPTURE" --out "$OUT/results"
pixi run --locked python -m final_audit.manifest_cli.cache \
  --cli "$CLI" --revision "$PIN" --manifests "$MANIFESTS" --out "$OUT/cache"
pixi run --locked python -m final_audit.manifest_cli.workflows \
  --cli "$CLI" --revision "$PIN" --manifests "$MANIFESTS" --out "$OUT/workflows"
```
