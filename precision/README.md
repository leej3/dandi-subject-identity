# Subject folder names and participant IDs in the DANDI Archive

This report examines how often subject folder names in the DANDI Archive match the participant IDs listed for the recordings inside them.
It also tests whether `dandi organize` checks those IDs before adding a new recording to an existing folder.

We examined 982 public draft Dandisets as they appeared on December 15, 2026.
We found 240,172 NWB files across 639 of those drafts.
We took the participant IDs from the archive records without opening the original NWB files.
The records alone cannot tell us which files, if any, were misfiled or whether two IDs refer to the same animal.

[Results by folder](results/review_by_folder.csv) · [Results by Dandiset](results/review_by_draft.csv) · [All 982 drafts](results/by_draft.csv) · [Methods and checks](METHODS.md)

## When can a folder name be misleading?

**In 171 of the 20,424 subject folders we checked (0.84%), the name alone could mislead someone adding a recording.** These were top-level subject folders with NWB files directly inside them.

- **A recording has a different ID from the one in the folder name.** In 169 folders, at least one ID differed even after we allowed for changes in punctuation.
  For example, the archive might list `Mouse8` for a recording in `sub-Mouse7`.
- **Files in the same folder have different IDs.** We found 52 such folders.
  Two IDs can both fit the same folder name.
  For example, the older naming rule turns both `Mouse-7` and `Mouse_7` into `sub-Mouse-7`.

Fifty folders had both problems.
Counting each folder once gives **171 folders with 661 NWB files across 16 drafts**.
For 591 files, the recorded ID differed from the folder name.
The other 70 matched their folder name but shared the folder with a recording that had a different ID.

| Why we flagged a folder | Folders | NWB files in those folders |
| --- | ---: | ---: |
| One ID across all files, and it differed from the folder name | 119 | 160 |
| Multiple IDs, and at least one differed from the folder name | 50 | 432 |
| Multiple IDs, all consistent with the folder name after allowing for punctuation | 2 | 69 |
| **Total** | **171** | **661** |

Three Dandisets account for 475 of the 661 files (72%).
In 001347, one folder alone held 142 recordings, each with a different participant ID.
Asking the data owners how they intended to group those recordings would help explain a large share of the results.

| Dandiset | Folders flagged | NWB files in those folders |
| --- | ---: | ---: |
| 000952 | 12 | 216 |
| 001347 | 2 | 149 |
| 001063 | 74 | 110 |

## Would the organizer reuse a folder that contains recordings for a different ID?

The CLI revision tested here (`89499b0c`) did not address mismatches in folders whose labels contain only letters and digits.
In all 101 tests, the organizer trusted the folder name without checking the participant IDs of existing recordings.

For example, suppose `sub-Mouse7` contains only recordings for `Mouse8`.
If you add a recording for `Mouse7`, the organizer would propose putting it in that same folder.
The folder would then hold recordings for two different IDs.

We could compare participant IDs with 11,035 folder labels made up of letters and digits.
We found a mismatch in **101 of those folders (0.92%)**.
These 101 folders are part of the 171 above.

In each [simulated addition](policy/README.md), the new subject ID matched the folder label and differed from every participant ID already there.
The filename generators in both CLI 0.85.0 and the proposed revision chose an unused filename inside that existing folder.
No files were moved or uploaded.
We cannot tell how often users attempted such additions.

| What was already there | Folders | Existing NWB files | What the new recording would do |
| --- | ---: | ---: | --- |
| One ID, different from the label | 52 | 66 | Introduce a second ID |
| Several IDs, all different from the label | 49 | 430 | Add another ID to the group |
| **Total** | **101** | **496** | |

## Would validation warn users?

**The [revised CLI](https://github.com/dandi/dandi-cli/commit/89499b0c30ce25110b466f7b860583a5282d48b5) issued subject warnings for all 496 existing files in those 101 folders.** Validating existing files and choosing where to put a new file are separate operations.
A subject warning can alert a user to a mismatch, but it does not prevent the organizer from reusing that folder.

Across the whole snapshot, the validator issued subject warnings for **552 of the 591 files** whose participant ID differed from the folder name (93.4%).
Of the 661 files in the flagged folders, 109 received no subject warning.

- For 39 files, the CLI found a [problem with the path](results/path_errors.csv) and stopped before comparing IDs.
- For 70 files, the ID agreed with the folder name.
  Checking one file at a time could not reveal that another file in the same folder had a different ID.

### What do session warnings mean for the review?

**Most filename warnings concerned sessions alone.** For 3,087 of the 3,639 files with warnings, the session label in the filename differed from the session ID in the archive, and we found no problem with the subject ID.

| [Filename warnings](results/file_groups.csv) | NWB files |
| --- | ---: |
| Subject only | 499 |
| Session only | 3,087 |
| Both | 53 |
| **Total** | **3,639** |

Of the 3,140 files with session warnings, 1,766 were in Dandiset 001845.
Adding the 3,087 files with only a session warning to the 661 files in flagged subject folders gives **3,748 distinct files in 314 folders across 31 drafts**.
The [overlap table](results/overlaps.csv) shows which findings concern the same files, folders or drafts.

### Does a spelling suggestion mean the ID is wrong?

**A spelling suggestion alone gives no reason to move a file.** It tells users which characters the proposed naming rules prefer.
Of the 175,305 files that received a suggestion, 172,332 had no subject or session discrepancy that we could detect.

## What would the proposed changes prevent?

**The revision prevented all five wrong placements that CLI 0.85.0 made in folders that had held multiple IDs.** Of [281 simulated additions](../recheck/results/native/decisions.csv), the revision blocked those five and 72 others that the release had kept separate.
In [separate tests with deliberately conflicting IDs](../recheck/results/summary/additions.csv), the revision blocked all 231 conflicts involving older labels and all 237 involving `+` labels.

**The proposed organizer would stop in five of 618 Dandisets if users organized them from scratch.** In each of those five, different subject IDs produce labels that are identical or differ only in case.
[Replacing punctuation with `+`](spelling/README.md) creates 15 new pairs of IDs that produce identical labels.
All 15 pairs are in Dandiset 001702, where the IDs in each pair currently have separate folders.
Two pairs already produce identical names under the older rule.
Ignoring case brings in two more pairs.

**Checking every occupied folder could also prevent the 101 conflicts involving letters and digits alone.** An [earlier simulation](../results/new-subjects/README.md) of that rule blocked all 101 additions when the existing IDs were readable.
Revision `89499b0c` blocked none of them.
The [subsequent CLI study](../final_audit/README.md) tested this broader rule on the same snapshot and measured its cost for large folders and incomplete checkouts.

These tests measure different decisions, and some use the same recordings.
The organizer leaves existing folders in place.
We cannot combine these results into a percentage of archive errors fixed.

## What could this audit miss?

**The archive sometimes lacks the ID needed to check a recording.** [Fourteen NWB files in six drafts](results/metadata.csv) had no participant record.
In two subject folders, the only NWB file directly inside the folder lacked a participant ID.
Of the 49,488 files without a usable session ID, 48,188 had a session record with no ID and 1,300 lacked a session record entirely.

**We found [17 more mismatches in nine directories](results/nested_folders.csv) outside the folder structure the organizer searches.** These include 16 files in eight directories whose labels contained only letters and digits.
We report these separately because the main count covers NWB files directly inside top-level subject folders, such as `sub-Mouse7/recording.nwb`.
For some of the [4,591 files in other locations](results/outside_root.csv), the path gave us no way to identify a single subject folder.

**Copies of a file can share the same metadata error.** The archive listed consistent participant IDs for all [4,901 apparent copies](duplicates/README.md) we could compare.
Session IDs also agreed wherever they were available.
The comparison covered only 2.04% of files.

To estimate how many errors went undetected, we would need to sample recordings from both flagged and apparently consistent folders, compare the IDs inside the NWB files with the archive records and ask data owners about intentional differences.

See the [methods](METHODS.md) for the folder counts, the [filename tests](METHODS.md#how-did-we-test-whether-the-organizer-checked-earlier-ids) and the [validation checks](METHODS.md#how-did-we-check-the-cli-warnings).
