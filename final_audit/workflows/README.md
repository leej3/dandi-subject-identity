# Checking participant IDs before reusing a subject folder

This report examines whether `dandi organize` can keep recordings for different participant IDs apart while letting returning subjects reuse their folders.
We compared two versions of the organizer using the public DANDI Archive as it appeared on December 15, 2026.
We used the participant ID listed for each NWB recording in a dataset, or Dandiset, as the subject ID.
The earlier version checked labels that could result from replacing punctuation.
The proposed version also checks subject labels containing only letters and digits.
It uses the parent folder to decide which recordings belong to that folder, even if a filename says otherwise.

These tests supplied the list of earlier paths directly.
The [inventory study](../inventory_workflows/README.md) measures how the results change when the organizer must establish whether the list is complete.

**The proposed organizer prevented all 101 wrong placements in simulated additions to folders with those labels.** With earlier IDs available, both versions correctly placed 10,491 of 10,538 returning recordings.
With no earlier IDs available, the proposed organizer could no longer confirm any of the 6,458 placements the earlier version would have made correctly.

[Placement results](results/summary.csv) · [Changes by scenario](results/paired.csv) · [Methods and reproduction](METHODS.md) · [CLI revisions and input hashes](results/provenance.json)

## What if a folder name contradicts the recordings inside?

Suppose `sub-Mouse7` holds only recordings for `Mouse8`.
Adding a recording for `Mouse7` would mix two IDs.
The [archive survey](../../precision/README.md) found 101 such folders containing 496 NWB files in nine Dandisets.
In all 101 simulated additions, the earlier version proposed an unused filename inside the conflicting folder.

**With access to the earlier IDs, the proposed organizer confirmed a conflict and stopped the addition in all 101 folders.** With those IDs withheld, it stopped the same additions for insufficient evidence.
In two other folders the only recording lacked a participant ID in the archive.
The organizer reported insufficient evidence in both, even with access to the recorded metadata.

Changing a refusal to a warning lets placement proceed.
The risk of doing that depends on which IDs the organizer can read.

| Response for labels containing only letters and digits | Wrong placements with IDs | Wrong placements without IDs | Placements in the two folders with missing IDs |
| --- | ---: | ---: | ---: |
| Stop for either problem (default) | 0 of 101 | 0 of 101 | 0 of 2 |
| Warn only about insufficient evidence | 0 of 101 | 101 of 101 | 2 of 2 |
| Warn only about conflicts | 101 of 101 | 0 of 101 | 0 of 2 |

These are deliberately challenging additions.
The results cannot tell us how often a user would attempt one.
We used the IDs recorded in the archive as the reference.
We did not open the original recordings, move files or upload anything.

## Can a returning subject still reuse the right folder?

**With the earlier IDs available, the proposed organizer preserved every correct placement for returning subjects.** Neither revision grouped a returning recording with a different participant ID or reused a session label for a different recorded session ID.
A split means the organizer assigned a returning ID to a different folder.
A refusal left the recording unplaced.

| What we added | Trials | Correct reuse | Splits | ID conflicts | Label collisions |
| --- | ---: | ---: | ---: | ---: | ---: |
| One recording | 10,538 | 10,491 | 43 | 3 | 1 |
| A whole session | 7,420 | 7,416 | 3 | 1 | 0 |
| A new session | 20,651 | 20,360 | 283 | 5 | 3 |

The last two columns distinguish the causes of refusal in the proposed version.
A label collision means the names would be indistinguishable, including when case is ignored.
The same recordings can appear in different rows, so the rows should be read separately.
Reversing the order of the recording and whole-session trials gave the same counts.

**One new session that the earlier version refused would now go to a separate folder.** Three existing recordings had a different subject label in the filename than in the parent folder.
The earlier version treated each of those recordings as though it belonged to both folders.
In Dandiset 001791, that led to a collision between labels differing only in case.
Using only the parent folder resolved the collision, but the organizer still could not find the earlier recording under the expected folder name.

A separate example illustrates why some subjects still end up in a second folder.
In [Dandiset 000288](../../regression/manifest/README.md), none of the nine recorded participant IDs matched a subject folder name even after allowing for punctuation.

**When earlier IDs were unavailable, the new checks stopped many more additions.** We also tested an optimistic scenario where an archive record could supply IDs whenever it had a usable participant ID and SHA-256 digest.
A digest in an archive record alone does not establish that a local file matches it.
We made no live archive requests.

| What we added | Refusals with no earlier IDs, earlier → proposed | Refusals with optimistic access, earlier → proposed | Refusals with all recorded IDs, earlier → proposed |
| --- | ---: | ---: | ---: |
| One recording | 4,037 → 10,495 | 14 → 37 | 4 → 4 |
| A whole session | 2,480 → 7,417 | 2 → 20 | 1 → 1 |
| A new session | 9,434 → 20,368 | 34 → 88 | 9 → 8 |

In the optimistic single-recording trials, insufficient evidence accounted for 33 of the 37 refusals.
The other four were the same conflicts and collision seen with all recorded IDs.
When no earlier IDs were available, the organizer still split 43 returning recordings, three whole sessions and 283 new sessions.

## What happens when a Dandiset grows?

**With earlier IDs available, the proposed organizer placed every ordinary addition correctly.** We chose 637 new IDs whose labels were distinct from the ones already in use.
Each got a separate folder and reused it on the next addition.
With no earlier IDs, correct reuse fell from 430 to zero.

Starting with empty Dandisets, the organizer gave each of 21,337 subjects a separate folder.
When the organizer could read earlier IDs, adding a second recording and then a new session gave the same result as organizing the entire batch in each of 637 Dandisets.
With no earlier IDs, neither later addition could proceed for any subject.
The number of complete Dandisets fell from 395 to zero.

**A refusal does not always mean two IDs conflict.** Of 281 simulated arrivals in folders that had held several IDs, both versions kept 204 separate and refused 77.
With earlier IDs available, the proposed organizer found five conflicts.
In the remaining 72 cases, punctuation in a candidate folder label made the original ID ambiguous and there was no earlier recording under that label to verify.

Both versions also refused 596 deliberately conflicting session IDs, 231 challenges involving older subject labels and 237 involving `+` labels.
For the last group, the proposed version rejected 232 because it could not choose a unique compatible spelling.
It identified a conflicting participant ID in the other five.

## Which checks apply to existing recordings?

**Validation results were unchanged.** Of 235,581 NWB files directly inside top-level subject folders, 552 received a subject warning and 3,140 a session warning.
Fifty-three received both.
There were 175,305 spelling suggestions.
A suggestion alone does not establish an ID conflict.
The [separate validator](../../precision/README.md) warned about the subject ID on all 496 files in the 101 conflicting folders.
A warning on an existing file alone does not stop the organizer from adding a new file.
The [methods](METHODS.md) explain which paths qualified for each check.

Separately, organizing existing recordings from scratch stopped in five of 618 Dandisets because the proposed names collided.
The other 613 passed the label checks.

## How much extra work did verification require?

**The proposed organizer requested about three times as many earlier records for the single-recording trials when the earlier IDs were available.** The number of additions that required a lookup rose from 4,036 to 10,494.
The organizer also checks for conflicts across the folder when some IDs are missing.
That is why the increase was larger when no IDs were available.

| What we added | Earlier records requested with IDs, earlier → proposed | Earlier records requested without IDs, earlier → proposed |
| --- | ---: | ---: |
| One recording | 71,439 → 214,788 | 4,036 → 214,788 |
| A whole session | 53,008 → 161,324 | 2,480 → 161,324 |
| A new session | 73,169 → 235,169 | 9,433 → 235,169 |

A request for an earlier record can use cached metadata, read a file or find no usable ID.
These counts measure lookup requests across independent trials.
The [cache experiments](../annex/README.md) measure file reads and elapsed time on synthetic recordings.
