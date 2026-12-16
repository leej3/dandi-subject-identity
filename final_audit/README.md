# Checking subject IDs when earlier recordings may be missing

This audit tests how `dandi organize` decides whether to reuse a subject folder, which mistakes it prevents and what the checks cost when users add one recording at a time.

**Checking for missing paths reduced the number of additions that grouped different subject IDs from nine to one.** In the same [41 tests of the full command](inventory/README.md), correct additions to an existing folder fell from 13 to three.
We compared the default settings in the earlier revision (`1871cd98`) and the proposed revision (`8c66d49e`) using synthetic recordings.
We deliberately tested incomplete copies and conflicting IDs, so these counts cannot tell us how often users encounter them.

## Why can the organizer stop even if every visible ID agrees?

An entire folder can be absent from the local copy.
The organizer checks the list of earlier recording paths, called the **inventory**, as well as the IDs for known recordings.

| Finding | What it means | What to check |
| --- | --- | --- |
| ID conflict (`conflict`) | An earlier ID differs from the incoming ID. | Check the IDs and the location of the recording named in the message. |
| Insufficient ID evidence (`unverified`) | The organizer knows the path but cannot verify the ID. | Restore the recording or verify its original metadata. |
| Insufficient inventory evidence (`inventory`) | A recording path or a whole folder may be missing. | Check the local copy and the public draft, if there is one. |

One command can report several findings.
For example, the organizer can confirm a conflict in one recording even if it cannot establish whether other recordings are missing.

An **ambiguous** label like `Mouse+7` can come from either `Mouse_7` or `Mouse-7`.
In a nonempty destination, the organizer checks for a complete inventory if any incoming subject, session, tissue sample, slice or cell label is ambiguous.
A **plain** label like `Mouse7` contains only letters and digits.
Pair it with session ID `D_1` and the session alone triggers the inventory check.

With entirely plain incoming labels, the organizer checks known recordings but can proceed without proof that the list is complete.
In the remaining incorrect grouping, the missing folder `sub-X` held a recording for `Y`.
The stricter `--identity-check plain inventory error` stopped that addition and a correct repeat.

## Can users still add one session at a time?

**In a registered DANDI dataset, or Dandiset, all 52 additions with an ambiguous subject label stopped by default.** Every visible recording was readable and the IDs agreed.
Even a committed Git checkout could not establish which paths were in the current public draft.

The [52-session experiment](inventory_cost/README.md) used one subject and plain session labels.
Public draft lookup requires `--archive-lookup`.
A local Git snapshot can establish the inventory before registration only when the paths are accounted for, `.dandi` is absent and `dandiset.yaml` is absent or contains only `{}`.

| Destination and settings | Subject label | Files copied out of 52 | Simulated requests |
| --- | --- | ---: | ---: |
| Registered Dandiset, default | Plain | 52 | 0 |
| Registered Dandiset, default | Ambiguous | 0 | 0 |
| New directory, no Git or registration | Ambiguous | 1 | 0 |
| Local Git commit, no Dandiset metadata | Ambiguous | 52 | 0 |
| Registered Dandiset, draft lookup each time | Ambiguous | 52 | 52 |
| Same files in one command with draft lookup | Ambiguous | 52 | 1 |

With plain labels and no Git, median command time for all 52 additions rose from 0.883 to 0.905 seconds.
With an ambiguous label and simulated draft lookup, batching reduced command time from 1.043 to 0.632 seconds and earlier ID checks from 1,378 to one.
These timings exclude network delays.
The draft listing fit on one page.

**Caching saves file reads but cannot reveal a missing path.** The organizer never reopened an earlier recording in this experiment.
For readable files, the organizer can use metadata cached for the path and file attributes.
With git-annex, [read the recording through its locked link](lifecycle/README.md) before dropping its contents.
The organizer can then recover IDs from the link path and [verified checksum](annex/README.md).

## What can draft lookup miss?

**The revised default stopped all six additions where a [missing folder](checkout/README.md) hid a conflict in the earlier tests.** Four involved ambiguous subject labels and two involved ambiguous session labels.
With `--archive-lookup`, three still grouped different IDs in the [simulation](inventory/README.md).
Two draft listings omitted the earlier recording and one described a different version.
Keep a complete local copy of additions that have yet to reach the draft.

In a [separate live test](public/README.md), revision `82601b3b` accepted five matches and stopped five conflicts in ten requests.
All ten tests had visible git-annex links.
Only two used a link from an independent Git checkout.
The [current revision](inventory_workflows/README.md) reproduced all ten outcomes with saved draft responses.
These tests cannot establish coverage for missing folders.

## What do the filename tests tell us?

**Given the paths and IDs, the filename generator stopped all 101 additions where the new ID matched the plain folder label but differed from every recorded ID inside.** The separate validator warned about all 496 existing files in those folders.
We used participant IDs in the [December 15, 2026 snapshot](../precision/README.md) as the reference for subject IDs inside the recordings.
Different IDs alone cannot establish that recordings came from different animals.

The [four workflows](workflows/README.md) supplied the list of recording paths directly.
With earlier IDs available, the generator chose the correct folder in 10,491 of 10,538 trials of returning recordings.
It split recordings for the same ID across folders in 43 cases and refused four.
These counts describe proposed filenames.
The full command can also stop if it cannot establish that the list is complete.

**Requiring proof of a complete inventory stopped 5,977 of those 10,491 correct returns.** In a [second simulation](inventory_workflows/README.md), we modeled an ordinary local copy without Git or a draft search.
The organizer still had the earlier IDs.
It proposed the correct folder 4,514 times, split recordings for the same ID across folders 16 times and stopped 6,008 additions.
The inventory rule accounted for 6,004 new stops, including 27 additions that would have caused a split.
We cannot tell from the archive how many users work with copies like this.

## How risky is a warning?

Warnings allow placement if no other check stops it.
Users can set the response to each [ID finding](controls/README.md) and [inventory finding](inventory/README.md) independently for plain labels, ambiguous labels and public draft evidence.

- `--identity-check ambiguous inventory warn` let all 52 correct repeats proceed in a registered Dandiset.
  It also let all six hidden conflicts through.
- `--identity-check plain unverified warn` let all 101 conflicting placements through in the filename tests when we withheld earlier IDs.
  With those IDs available, all 101 still stopped.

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
| Check the last Git commit for paths staged for deletion | `5f197046` |
| Require inventory evidence for ambiguous additions and allow separate warning policies | `8c66d49e` |
| Explain the evidence needed for local projects and registered Dandisets | `cbd9524f` |
