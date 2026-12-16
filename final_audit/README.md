# Organizing NWB recordings offline and checking IDs before upload

This audit tests whether the proposed changes to `dandi organize` and `dandi upload` keep recordings for different subject IDs apart.
A local copy of a DANDI dataset, or Dandiset, can be out of date even if it contains every file in the last Git commit.
Suppose you add a session for `A_B` after a collaborator uploads a recording for `A-B`.
Both IDs produce the folder name `sub-A+B`.

**A complete Git checkout lets you add sessions offline, even in a registered Dandiset.** In the [52-session test](local_cost/README.md), `dandi organize` copied all 52 recordings into the right folder without contacting the archive.
There was no need to commit between additions.
Searching the public draft during organization still requires `--archive-lookup`.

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

## How much work does each addition take?

**In a complete Git checkout, adding 52 sessions one at a time for subject `M_1` took 1.301 seconds in total.** That was the median command time over four runs with small synthetic NWB files and a primed cache, excluding interpreter startup.
The organizer checked one earlier ID on the first addition and 52 on the last.
Across 1,378 checks it never reopened an earlier recording.

| Registered Dandiset in the [same experiment](local_cost/README.md) | Ambiguous subject label | Plain subject label |
| --- | ---: | ---: |
| Complete Git checkout, offline | 52 copied | 52 copied |
| Copy without Git, offline | 0 copied | 52 copied |

With `--archive-lookup` and a simulated draft, the copy without Git accepted all 52 ambiguous additions.
Batching them reduced the number of draft requests from 52 to one for this subject.

**A git-annex link can account for a path even when the recording is unavailable.** For offline use, [read the recording through its locked link](lifecycle/README.md) before dropping the content.
The organizer can recover the saved IDs using the path and [verified checksum](annex/README.md).
A cache entry for a readable file alone was insufficient after a drop.

## Could one draft search support future offline additions?

**In an [audit prototype](manifest/README.md), one saved subject listing let the organizer place all 52 new sessions offline in a copy without Git.** The listing covered two earlier recordings and took 2,038 bytes to download.
The prototype rejected an attempt to use that listing for another subject.
The CLI proposal still requires `--archive-lookup` for each ambiguous addition to a nonempty copy without Git under the default settings.

The [public manifest for Dandiset 001203](manifest_live/README.md) agreed with all 706 paths in the draft.
A manifest can nevertheless [lag behind edits](manifest_authority/README.md).
In the [offline controls](manifest/controls/README.md), relying on the manifest alone grouped different IDs in two cases.
Comparing it with a complete draft listing prevented both.

## What can a local copy miss?

**The organizer detected missing tracked files.** In the [checkout tests](local_inventory/README.md), it stopped all five additions where a tracked path or the Git index was missing, including a staged deletion.
In four other cases an earlier recording was absent from both the local files and the last Git commit.
Combining the copies after offline organization would have grouped different IDs three times and split one ID across folders once.

Searching the simulated public draft during organization stopped two conflicts and prevented the split by reusing the older folder spelling.
Neither command can discover a recording that exists only in another person's local copy.

**The organizer grouped different IDs once in [41 tests of the default settings](local_inventory/README.md).** It stopped 33 additions, accepted two first recordings and placed five repeats correctly.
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

In the [four placement workflows](workflows/README.md), the generator reused the correct folder for 10,491 of 10,538 returning recordings when supplied with paths and IDs.
It assigned 43 to a different folder for the same ID and stopped four.
A [second simulation](inventory_workflows/README.md) modeled a nonempty copy **without Git** or a draft search.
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

- In copies without Git, [warning about an uncertain inventory](inventory/README.md) with `--identity-check ambiguous inventory warn` let all six hidden conflicts through.
- In the [filename tests](controls/README.md), `--identity-check plain unverified warn` let all 101 wrong placements through when we withheld earlier IDs.
  With those IDs available, all 101 still stopped.
- At [upload](upload/README.md), `--identity-check archive inventory warn` allowed an incomplete listing but still stopped a forced replacement when the exact path revealed a conflict.

## Guide to the command-line changes

The [revision index](../CLI-REVISIONS.md) identifies the code used in each study.
The local checkout and timing tests used `5ab0385d`.
The upload tests used `7f05857b` for both offline organization and upload.
The [four workflows on that revision](local_inventory/README.md#did-the-upload-changes-affect-offline-placement) reproduced all 264 rows of the paired results.
The [manifest experiments](manifest/README.md) used `a1b9fd08`, whose CLI code is identical to `7f05857b`.
The experimental code lives in the audit repository.

| What reviewers can examine | CLI commits |
| --- | --- |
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
