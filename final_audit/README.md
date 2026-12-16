# Checking subject IDs before adding a recording

This audit examines how `dandi organize` checks subject IDs before reusing a folder, how much time those checks take and what happens when earlier recordings are unavailable.

**The proposed organizer stopped all 101 simulated additions where the incoming ID matched the folder label but differed from every recorded subject ID inside.** With access to earlier IDs, it preserved all 10,491 correct placements in a separate test of returning recordings.
A missing folder can still hide a conflict.

## Why check a folder like `sub-Mouse7`?

An **ambiguous** label like `Mouse+7` can come from either `Mouse_7` or `Mouse-7`.
The earlier organizer (`89499b0c`) already checked IDs in those folders.
A **plain** label contains only letters and digits, but it can still mislead.
For example, `sub-Mouse7` could hold a recording for `Mouse8`.
The proposed organizer (`756c0685`) checks every NWB recording directly inside either kind of folder.

The [December 15, 2026 survey](../precision/README.md) found 101 plain folders where every participant ID in the archive differed from the folder label.
The separate validator warned about all 496 recordings in those folders.
The earlier organizer would still have used all 101 folders when the incoming ID matched the label.
We used archive metadata to represent the subject IDs inside the recordings.
Different IDs alone cannot establish that the recordings came from different animals.

## What changes for returning subjects?

**Both revisions chose the same folders for returning recordings when earlier IDs were available.** In each of 10,538 simulations, we hid one recording and checked where the organizer would put it back.
When we also withheld the earlier IDs, the proposed organizer stopped 6,458 additions the earlier revision had placed correctly.
No files were moved.

| Earlier IDs available | Correct folder | Another folder for the same ID | Stopped |
| --- | ---: | ---: | ---: |
| All IDs recorded in the snapshot | 10,491 | 43 | 4 |
| Only IDs for files with matching checksums (modeled) | 10,458 | 43 | 37 |
| None | 0 | 43 | 10,495 |

Neither revision put a returning recording in a folder containing a different participant ID.
Both still split recordings for the same ID across folders in 43 trials.
Of the four stops with IDs available, three were due to conflicting IDs and one to indistinguishable labels.
The [model](workflows/METHODS.md) assumes matching local files wherever the archive lists a SHA-256 checksum.

**One new session that the earlier organizer refused would now go to a separate folder.** In [20,651 tests of new sessions](workflows/README.md) with IDs available, both revisions reused the correct folder 20,360 times.
The proposed organizer split recordings for the same ID across folders in 283 cases, up from 282.
It stopped eight additions, down from nine.

In the other workflows, validation results stayed the same.
With earlier IDs available, all 637 new subjects with distinct labels got separate folders and reused them on the next addition.
In initially empty datasets, the organizer chose the same folders for all 21,337 subjects whether recordings arrived one at a time or together.

## Which findings should stop an addition?

A **conflict** means an earlier ID differs from the incoming ID.
**Insufficient evidence** (`unverified`) means the organizer cannot establish the earlier ID.
By default, either finding stops the addition.
The organizer identifies a conflicting recording even if another file is unreadable.

**Allowing an unverified ID can let a conflict through.** With `--identity-check plain unverified warn`, the organizer stopped all 101 conflicting additions when it could read the earlier IDs.
When we withheld those IDs, the same rule allowed all 101.
The [command tests](controls/README.md) show how to control warnings and errors separately for plain labels, ambiguous labels and public draft evidence.

## How can uploaders keep IDs available?

**The number of checks roughly tripled.** Across the 10,538 trials with IDs available, the organizer looked up earlier IDs 214,788 times, up from 71,439.
For readable files, it can reuse metadata cached for the path and file attributes.
With git-annex, [read the recording through its locked link](lifecycle/README.md) before removing the local contents.
This lets the organizer save the IDs under the link's path and verified checksum.
Computing the checksum can take one full read.

**All 24 [matching additions](annex/README.md) succeeded offline after git-annex removed the local file contents.** In a separate [timing study](annex/growth.json), 52 additions to a growing folder of small synthetic recordings took a median of 1.952 seconds on the proposed revision and 2.048 seconds on an intermediate revision (`82601b3b`).
We alternated the two revisions over four runs each, timing the commands in one Python process per run.
Every run used both local caches and never reopened an earlier recording.

**Public draft lookup is optional.** With empty caches and only the links available, all ten [public draft tests](public/README.md) stopped for insufficient evidence.
With `--archive-lookup`, the organizer made one live request per test, accepted five matches and stopped five conflicts.
Two tests used a link from an independent Git checkout.
We built the other links from archive checksums.

**A complete local copy remains important.** In [six simulated cases](checkout/README.md), the entire folder was missing locally and Git had no record of it.
By default, all six additions would have grouped different IDs in the complete dataset.
With simulated draft lookup, three would still have grouped different IDs.
Two draft listings omitted the earlier recording and one described a different version.
These tests cannot tell us how often this happens in practice.

## Guide to the command-line changes

| What reviewers can examine | CLI commits |
| --- | --- |
| Recover verified IDs after git-annex drops content | `93cb66ee` |
| Check the subject when verifying a session or sample label | `6274efaf` |
| Derive missing session IDs from current NWB start times when an export is stale | `16e8ff35` |
| Stop if Git cannot list tracked recordings | `1b6c0cb5` |
| Distinguish ID conflicts from insufficient evidence and control each response | `0480b7a1` |
| Check plain subject folders, including during optional draft searches | `4057c767` |
| Use distinct session IDs to resolve a filename collision without renaming the earlier file | `4acb3542` |
| Ignore a misleading subject label in a filename outside the destination folder | `e8ce4add` |
| Use a verified session ID when the matching draft omits it, and stop if the sources disagree | `756c0685` |
| Isolate test data and preserve metadata types in tests | `51b23d2c`, `82601b3b` |
| Explain the policy options and how to prepare the cache in command help and documentation | `1871cd98` |

The last commit changes help text and documentation only.
We tested the placement logic at `756c0685` and reran the organizer tests after updating the help.
The 24 offline additions and live draft checks used `82601b3b`.
Revision `756c0685` reproduced all 20 [public draft decisions](public/replay/trials.csv) using saved archive metadata offline.
It also matched the decisions, reads, cache hits and request counts in [89 local checks](annex/regression/observations.csv).
