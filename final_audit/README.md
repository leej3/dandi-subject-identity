# Choosing subject folders for NWB recordings and checking IDs before upload

This audit tests whether the proposed changes to `dandi organize` and `dandi upload` keep recordings for different subject IDs apart.
A local copy of a DANDI dataset, or Dandiset, can be out of date even if it contains every file in the last Git commit.
Suppose you add a session for `A_B` after a collaborator uploads a recording for `A-B`.
Both IDs produce the folder name `sub-A+B`.

**The organizer can now find a missing subject folder even in a copy without Git.** In a [replay of public responses](manifest_cli/README.md), `dandi organize` recreated the earlier folder spelling and placed all 52 sessions correctly.
The earlier default blocked all 52 because it could not tell which recordings were missing.

For a registered public draft, the organizer tries to download or refresh `assets.jsonld`, the archive's list of files and metadata.
This manifest request sends the Dandiset ID to Amazon S3, including on dry runs and in Git checkouts.
It sends no subject pattern.
The manifest may predate a collaborator's changes.

**For organized NWB files, `dandi upload` automatically checks the target draft before any transfers begin.** In the [upload tests](upload/README.md), one conflicting ID stopped an entire batch of 52 recordings.
With matching IDs, all 52 reached the transfer step.
We simulated the archive and intercepted transfers.
No files were uploaded.

## What does the organizer need to know?

A label like `A+B` is **ambiguous** because several IDs can produce it.
A **plain** label like `A7` contains only letters and digits.
The organizer checks earlier subject IDs for both kinds of folder.
The **inventory** is the list of earlier recording paths.
An entire folder can be missing even if every visible ID agrees.
In a nonempty destination, the organizer requires evidence that the inventory is complete if any incoming subject, session, tissue sample, slice or cell label is ambiguous.
Even with subject `A7`, session `D_1` triggers the check.

| Finding | What it means | What to check |
| --- | --- | --- |
| ID conflict (`conflict`) | Two IDs disagree. | Check the IDs and the location of the recording named in the message. |
| Insufficient ID evidence (`unverified`) | A recording's ID cannot be verified. | Restore the recording or check its original metadata. |
| Insufficient inventory evidence (`inventory`) | A path or a whole folder may be missing. | Check the local checkout or retry an incomplete draft search. |

A command can report several findings.
For example, an incomplete checkout may also contain a recording with a confirmed ID conflict.

## When should I check the draft?

**A recent draft edit can make an apparently complete manifest misleading.** In one [test of a changed participant ID](manifest_cli/README.md#when-can-a-recording-go-into-the-wrong-folder), the organizer grouped recordings for different IDs.
Both the default command and `--allow-archive-lookup` relied on the old ID.
`--force-latest` found the conflict.
In a separate test, a manifest missing a whole folder led to a second folder for the same participant.

| Organize option | What the organizer sends to the public archive |
| --- | --- |
| Default | The Dandiset ID to fetch or refresh the entire manifest. |
| `--allow-archive-lookup` | The same manifest request, then a search pattern derived from the incoming subject ID only when needed to fill a gap or resolve a disagreement. |
| `--force-latest` (also `--archive-lookup`) | A search pattern for each incoming subject, even if local evidence is sufficient. The organizer skips the manifest download. |

These requests apply to public drafts.
An identifier alone in `dandiset.yaml` is sufficient to try the anonymous request.
The organizer skips it when the file indicates a restricted draft, a published version or another archive.
If the refresh fails, a saved manifest, a saved search covering the subject or a complete Git checkout can supply the paths.
A missing, previously observed local addition still stops placement by default because the recording may never have been uploaded.

## How much work does each addition take?

**The organizer placed 52 sessions without reopening any earlier NWB.** In the [replay](manifest_cli/README.md#what-do-52-additions-cost), the first request downloaded a 1,148,808-byte manifest for Dandiset 001203.
The next 51 requests confirmed that the stored file was unchanged and returned no body.
That still means one request per command.
If the manifest service was unavailable, `--allow-archive-lookup` made one subject search and reused the saved result on the next 51 additions.

| Starting evidence for 52 separate additions | Correct placements | Manifest attempts | Subject searches | Local time |
| --- | ---: | ---: | ---: | ---: |
| Dandiset description alone, earlier default | 0 | 0 | 0 | 464 ms |
| Dandiset description alone, revised default | 52 | 52 | 0 | 869 ms |
| Saved manifest, refresh unavailable | 52 | 52 failed | 0 | 916 ms |
| Dandiset description alone, `--force-latest` | 52 | 0 | 52 | 881 ms |
| Complete Git checkout, earlier default | 52 | 0 | 0 | 1,230 ms |
| Complete Git checkout, revised default, refresh unavailable | 52 | 52 failed | 0 | 1,687 ms |

Times are medians across three runs of each series with small synthetic files.
They exclude interpreter startup and network latency.
We simulated failed connections immediately.
A timeout in real use can delay every command.

**Even a request with an empty response body takes time.** In [four live previews on one public draft](manifest_check/README.md), the initial manifest request took 734 ms and the check for changes took 247 ms.
The two live subject searches took 304 ms and 225 ms.
The draft supplied matching IDs in both searches.
We introduced a conflicting local recording before the second search, and the organizer stopped.
These individual requests illustrate the network cost excluded from the replay timings.

**In the Git checkout, the additional checks cost about 8.8 ms per command.** The organizer now distinguishes files staged for a commit from files already in the last commit.
That required a second Git command in this checkout.
Without that distinction, staging and later unstaging an unpublished recording could cause the organizer to forget its path.

**A git-annex link can account for a path even when the recording is unavailable.** For offline use, [read the recording through its locked link](lifecycle/README.md) before dropping the content.
The organizer can recover the saved IDs using the path and [verified checksum](annex/README.md).
A cache entry for a readable file alone was insufficient after a drop.

**Archive IDs are separate from IDs read from the recording.** A matching path and SHA-256 key can associate a dropped link with archive metadata.
Someone can edit those IDs without changing the NWB file.
The organizer checks both sources when available and stops on a conflict by default.
It also requires independent evidence for a local replacement at the same path.

The CLI [read and reopened 982 saved manifests](manifest_cli/README.md#how-well-does-this-generalize).
For 235,581 recordings directly inside top-level subject folders, it retained the same paths, asset IDs, SHA-256 values, participant IDs and session IDs as an independent reading of the same files.
Only [Dandiset 001203](manifest_live/README.md) had a complete comparison against a live draft listing.
The [prototype study](manifest/README.md) measured a stricter alternative that first compared manifest contents with a complete API response.

## What can a local copy miss?

**A complete checkout can still be behind the archive.** In the [checkout tests](local_inventory/README.md), it stopped all five additions where a tracked path or the Git index was missing, including a staged deletion.
In four other cases an earlier recording was absent from both the local files and the last Git commit.
Combining the copies after offline organization would have grouped different IDs three times and split one ID across folders once.

Searching the simulated public draft during organization stopped two conflicts and prevented the split by reusing the older folder spelling.
Neither command can discover a recording that exists only in another person's local copy.

**Without manifest evidence, the organizer grouped different IDs once in [41 tests of the earlier default settings](local_inventory/README.md).** It stopped 33 additions, accepted two first recordings and placed five repeats correctly.
The organizer stopped all six [hidden conflicts](local_inventory/README.md) involving ambiguous labels.
With entirely plain labels, the organizer could proceed without proof of a complete inventory.
It placed subject `X` in `sub-X` even though the missing folder held a recording for `Y`.
Requiring `--identity-check plain inventory error` stopped that addition and a correct repeat.
We deliberately tested incomplete copies and conflicting IDs, so these counts cannot show how often users encounter them.

## What does upload check?

**A changed draft can stop an upload even if the proposed filename is free.** For non-BIDS NWB files directly inside top-level subject folders, the uploader checks additions and replacements against the selected files and the target draft.
In [73 commands against a simulated draft](upload/README.md), the uploader stopped nine times for conflicts, three times for incomplete or unavailable draft listings and once for an unverifiable ID.
When two sessions shared a filename, the uploader stopped the replacement even with `--existing force`.

**Batching reduced the number of archive requests.** For one subject whose listing fit on one page, 52 separate commands made 52 asset requests and retrieved 1,378 metadata records as the draft grew.
A single batch needed one asset request and one earlier record.
These counts exclude authentication, schema checks and file transfers.

**Matching IDs can still end up in separate folders.** When the draft used `sub-A-B` for the same ID, the uploader warned that using `sub-A+B` could split the recordings and allowed the upload to proceed.
The draft can also change between the check and the transfer.

**The uploader still needs current IDs.** When the draft stayed still and returned every page, it caught all six conflicts in the [freshness tests](manifest_upload/README.md).
Relying on the latest manifest would have missed five.
In another test, the uploader missed an edit to the first page while it read the second.
The archive would need to check a shared revision at write time to cover edits made during or after the search.

## What did the archive studies establish?

**The filename generator stopped all 101 simulated additions where the incoming ID matched a plain folder label but differed from every recorded ID inside.** The separate validator warned about all 496 existing files in those folders.
We used participant IDs from the [December 15, 2026 snapshot](../precision/README.md) as the reference.
Different IDs alone cannot establish that recordings came from different animals.

In the [four placement workflows](manifest_cli/README.md#what-could-full-coverage-change-in-the-four-workflows), the generator reused the correct folder for 10,491 of 10,538 returning recordings when supplied with paths and IDs.
It assigned 43 to a different folder for the same ID and stopped four.
A [second simulation](inventory_workflows/README.md) modeled a nonempty copy **without Git, a manifest or a saved search**.
The inventory rule stopped 5,977 otherwise correct returns.
That left 4,514 correct returns, 16 splits and 6,008 stops.
These were proposed folders based on subject and session IDs.
They cannot tell us how often users work without Git.

**The [live public test](public/README.md) covered ten cases with visible git-annex links.** Organizer revision `82601b3b` stopped all ten additions without lookup.
With lookup enabled it accepted five matches and stopped five conflicts.
Only two trials used a checksum from an independent checkout.
With saved draft responses, the [offline replay](local_inventory/replay/public/trials.csv) on `7f05857b` reproduced all 20 decisions.
These cases cannot establish coverage for missing folders or live uploads.

## What changes if users choose warnings?

Both commands accept `--identity-check CONTEXT FINDING ACTION`.
Choose `plain` or `ambiguous` for local labels and `archive` for draft evidence.
A finding stops the command by default (`error`).
Setting it to `warn` permits the operation if no other check stops it.

- In copies without Git or archive evidence, [warning about an uncertain inventory](inventory/README.md) with `--identity-check ambiguous inventory warn` let all six hidden conflicts through.
- In the [filename tests](controls/README.md), `--identity-check plain unverified warn` let all 101 wrong placements through when we withheld earlier IDs.
  With those IDs available, all 101 still stopped.
- At [upload](upload/README.md), `--identity-check archive inventory warn` allowed an incomplete listing but still stopped a forced replacement when the exact path revealed a conflict.
- In the [manifest tests](manifest_cli/README.md#when-can-a-recording-go-into-the-wrong-folder), an incomplete search returned a matching ID for a path with a known conflict.
  Setting only `archive inventory` to `warn` left the conflict in force and stopped placement.

## Guide to the command-line changes

The [revision index](../CLI-REVISIONS.md) identifies the code used in each study.
The local checkout and timing tests used `5ab0385d`.
The upload tests used `7f05857b` for both offline organization and upload.
The [four workflows on that revision](local_inventory/README.md#did-the-upload-changes-affect-offline-placement) reproduced all 264 rows of the paired results.
The [manifest experiments](manifest/README.md) used `a1b9fd08`, whose CLI code is identical to `7f05857b`.
The [manifest CLI tests](manifest_cli/README.md) measured `3bd4356e`.
The two subsequent commits share a test fixture and clarify the CLI help.
They leave the placement and upload checks unchanged.

| What reviewers can examine | CLI commits |
| --- | --- |
| Check that a public request is appropriate for the destination | `3b83554d` |
| Fetch the anonymous public manifest and save it for conditional refresh | `4216799b` |
| Remember complete subject listings and protect unpublished local paths | `d1e03dd6` |
| Preserve conflicts across local and archive records, including partial searches | `ac76e91d` |
| Reconcile the manifest and local inventory, fill gaps on request or require a current draft check | `5900852a` |
| Explain the requests, cache updates and upload checks | `3bd4356e`, `f3737784` |
| Isolate the manifest tests from the network and user cache | `94a8eafc` |
| Recover verified IDs after git-annex drops content | `93cb66ee` |
| Check the subject when verifying a session or sample label | `6274efaf` |
| Derive missing session IDs from current NWB start times when an export is stale | `16e8ff35` |
| Check plain subject folders, including during optional draft searches | `4057c767` |
| Use distinct session IDs to resolve a filename collision without renaming the earlier file | `4acb3542` |
| Use the parent folder to determine which recordings belong to a subject | `e8ce4add` |
| Use a verified session ID when the matching draft omits it and stop if the sources disagree | `756c0685` |
| Distinguish conflicts from insufficient evidence and control each response | `0480b7a1`, `8c66d49e` |
| Check Git for missing paths and staged deletions | `1b6c0cb5`, `5f197046` |
| Allow offline additions to complete registered Git checkouts | `5ab0385d` |
| Check the target draft before upload and share the subject listing across files | `1c4dfa97`, `8516dc42` |
| Protect session and sample IDs when replacing a file in the draft | `7f05857b` |
| Isolate test data and preserve metadata types in tests | `51b23d2c`, `82601b3b` |
| Document offline organization, cache preparation, policy options and draft checks | `1871cd98`, `cbd9524f`, `a1b9fd08` |
