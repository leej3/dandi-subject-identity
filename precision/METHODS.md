# How we compared folder names, filenames and archive records

This document explains which files we counted in the December 15, 2026 snapshot, how we decided whether two IDs matched and how to reproduce the [results](README.md).

[Reproducibility record](provenance.json) · [Prior study](../METHODS-v2.md) · [CLI commits](../CLI-REVISIONS.md)

## Which files did we count?

We used the 982 public draft Dandisets in the [December 15 inventory](../data/index.json).
Of the 654,017 assets in these drafts, 240,172 had paths ending in `.nwb`.
We found NWB files in 639 drafts.
The other 343 had none.

For the main comparison we followed the same directory structure that `dandi organize` searches.
For example, `sub-Mouse7/recording.nwb` counts because the subject folder is at the top of the Dandiset and the file is directly inside it.
We included files even if their paths failed validation.
We counted folders with the same name in different drafts separately.
This gave us 20,424 folders and 235,581 files in 619 drafts.
Of these files, 235,579 had a participant ID.

A path such as `sub-Mouse7/day1/recording.nwb` or `study/sub-Mouse7/recording.nwb` falls outside the main comparison.
We [checked these paths separately](results/outside_root.csv) when exactly one directory in the path had a subject label.
Of 4,591 such paths, 2,100 had no subject directory and 212 had several.
We did not assign those files to a subject folder.
For the 2,279 paths with just one subject directory, one file lacked a participant ID.
We compared the other files with their directory labels and recorded the [results separately](results/nested_folders.csv).

We used the identifier in the archive’s Participant record as a proxy for the subject ID in the NWB file.
We took the session ID from the Session record.
We treated missing IDs as unknown.
The [metadata table](results/metadata.csv) distinguishes a missing record from a record without an ID.
For each field we confirmed that requiring exactly one record with a nonblank string gave the same results as the original test for a nonempty ID.

## How did we compare a subject folder with its contents?

We asked two questions independently.

1. **Does the participant ID on a file match the folder label?** We compared the ID with the part of the directory name after `sub-`, regardless of the filename.
   On both sides we replaced each character other than an ASCII letter, digit or `+` with `+`.
   We preserved case.
   Thus `Mouse_7` and `Mouse-7` match under this rule, but `Mouse7` and `mouse7` differ.
   The tables use `plain` for labels made up entirely of ASCII letters and digits.
2. **Do the files in a folder have different participant IDs?** Here we compared the original IDs exactly as recorded, including punctuation and case.
   A folder with both `Mouse_7` and `Mouse-7` counts as `mixed`, even if both IDs match the folder label under the first rule.
   We included every file in a mixed folder when counting files that warrant review.

The distinction matters for 25,919 files whose participant ID and folder label differ when compared character by character.
For 25,258 files, the older naming rule produces exactly the label on the folder.
For another 70, the ID and the label agree after applying either naming rule to both strings.
That leaves 591 files where the ID still differs from the label.
Three of those would match if we also ignored case.

## How do the file and folder counts fit together?

A single folder can contain both matching and mismatching files.
For example, the 169 folders with a mismatch contained 592 files.
One file matched its label but shared its folder with a file that did not.
That leaves 591 mismatches.

| What we counted | Drafts | Folders | NWB files |
| --- | ---: | ---: | ---: |
| Files whose ID differed from the folder label | 15 | 169 | 591 |
| All files in folders with multiple IDs | 6 | 52 | 501 |
| Files counted in both rows | 5 | 50 | 431 |
| **Files counted in either row, counting each once** | **16** | **171** | **661** |
| Files with a session warning | 17 | 196 | 3,140 |
| **Files in the 171 folders or with a session warning** | **31** | **314** | **3,748** |

The [overlap table](results/overlaps.csv) compares files, folders and drafts separately.
Two problems can affect different files in one folder or different folders in one draft.

## How did we test whether the organizer checked earlier IDs?

### Selecting the folders

We examined all 11,037 top-level subject folders whose labels after `sub-` contained only ASCII letters and digits.
Two lacked participant IDs.
Among the remaining 11,035, we selected every folder where at least one ID differed from the label, preserving case.
This gave us 101 folders in nine drafts.

The [earlier test](../results/new-subjects/README.md) excluded a folder if its label appeared as a participant ID anywhere in the draft.
We removed that restriction and found the same 101 folders.
None of those 101 labels appeared as a participant ID in its draft.

### Testing the placement decision

The [test program](policy/__main__.py) verified the hashes and asset counts of all 982 saved manifests.
It ran `create_unique_filenames_from_metadata` from CLI 0.85.0 and [the revised CLI](https://github.com/dandi/dandi-cli/commit/89499b0c30ce25110b466f7b860583a5282d48b5) in separate processes.
This function chooses a destination path for a recording.

For each selected folder, we simulated adding a recording whose subject ID matched the folder label exactly.
We supplied a fresh session ID and left the modality unspecified.
We tested both the default naming rules and a rule that required the session ID in the filename.
These two runs cover the same 101 folders.

We checked whether the proposed path pointed to the existing folder and whether it matched any NWB path already there.
An unused filename in that folder would allow the new recording to sit alongside files with other participant IDs without overwriting them.
We recorded the proposed paths as outcomes only.
We did not download, move or upload any recordings.

### Measuring whether the organizer read the IDs

The revised filename generator accepts a lookup function that it can call with the path of an existing recording.
We provided the existing labels and paths and counted calls to that function.
In one run, the function could return the participant and session IDs from the saved archive metadata.
In a companion run, it returned no IDs.
The filename generator in CLI 0.85.0 has no equivalent lookup argument.

The revised generator made **zero calls** in both runs under both naming rules.
The [recorded counts](policy/results/placements.csv) appear in `calls_readable` and `calls_no_ids`.
This shows that the generator chose a folder without checking earlier IDs even when the metadata was available.
The lookup was local to the test program.
It did not prompt users or make live archive requests.

## How did we check the CLI warnings?

We checked the filenames of existing recordings separately from the test of where a new file would go.
We ran the [revised CLI validators](https://github.com/dandi/dandi-cli/blob/89499b0c30ce25110b466f7b860583a5282d48b5/dandi/organize.py) with archive IDs in place of IDs read from NWB files.
We skipped files under a directory containing `dataset_description.json` because the CLI treats them as part of a BIDS dataset.

First we compared the CLI’s path errors and spelling suggestions with the earlier audit’s predictions for every remaining file.
The CLI skipped the comparison with archive IDs for [4,336 files with path errors](results/path_errors.csv) and 731 files covered by a BIDS dataset description.
A spelling suggestion, called a `hint` in the tables, concerns the characters used in a label.
A file can have both a hint and a warning.

For each path that passed the layout check, we verified which subject and session warnings the CLI issued.
A warning requires both a label in the filename and a recorded ID.
We compared the two using the same punctuation rule as for folder labels.
The older parser missed parts of [36 filenames](../regression/manifest/README.md) after a dot.
All 36 paths failed the layout check, so that difference did not affect the warning counts.

Of the 235,105 filenames that passed the layout check, we could compare 235,103 subject labels and 183,148 session labels with the archive IDs.
For the remaining session comparisons, 44,788 files had a label but no ID, 3,869 had an ID but no label and 3,300 lacked both.

## How do I read the tables?

The [analysis program](inventory.py) produces separate counts for subject and session checks.
The `subject_review` count includes files whose participant ID differs from the folder label and all files in folders with multiple IDs.
The `identity_review` count also includes files with a subject or session warning.
In this snapshot every subject warning already counted toward `subject_review`.
A file marked `session_only` had a session warning and no subject discrepancy that we could detect.

| Table | How to use it |
| --- | --- |
| [Counts](results/counts.csv) · [All drafts](results/by_draft.csv) | A file may count in several rows. `root` covers files directly inside top-level subject folders. `plain_known` counts files with known IDs under plain labels and folders with at least one such file. `folder_difference` counts files with a mismatch. `in_different_folder` counts all files in those folders. |
| [Review by folder](results/review_by_folder.csv) | The table covers 314 folders with a subject or session finding and two more with a missing participant ID. Use the draft and `folder_token` together to find the files in the saved data. The token is the third field of each NWB record and is meaningful only within its draft. `known_ids` counts distinct participant IDs. The other counts refer to files. |
| [Review by draft](results/review_by_draft.csv) | Start here to see which drafts have the most files to review. We also include drafts with missing participant IDs. |
| [Folder groups](results/folder_groups.csv) | Each row groups folders that have the same kind of label, number of known IDs (none, one or several), missing ID status and comparison result. `here`, `elsewhere` and `absent` tell you whether the exact folder label occurs as a participant ID in that folder, elsewhere in the draft or nowhere in the draft. |
| [File groups](results/file_groups.csv) · [Path errors](results/path_errors.csv) | Each file appears in one group. A path can fail several rules. `excluded` means the CLI skipped the comparison with the recorded ID. |
| [One category per file](results/partition.csv) | Use this table to account for every file exactly once. We give subject and session findings priority, then missing participant IDs, path errors, BIDS files, spelling suggestions and other eligible filenames, in that order. Use the counts table to find all instances of a particular problem. |
| [Nested folders](results/nested_folders.csv) | `below-root` means that the subject folder is at the top of the Dandiset but the file is in a subdirectory. `inside-collection` means the subject folder itself is inside another directory. |

## How did we check the saved inputs?

The [extraction program](capture.py) reads the 982 local manifests listed in the inventory and ignores the 51 extra manifests in the same directory.
It checks each manifest’s SHA-256 checksum and asset count.
It then assigns numbers to the participant IDs, session IDs and labels in the order they occur in each draft.
The same string gets the same number within a draft, so we can compare IDs without publishing the original strings.
The program checks these numbers, the availability of archive evidence and the path categories against the [saved layout data](../data/layouts.jsonl.gz).

The [supplement](supplement.json.gz) records how often IDs were present or missing and which combinations of path errors the CLI reported in each draft.
For each file outside the main comparison, it records whether the path contains zero, one or several possible subject directories.
When there is one, it records a number for that directory, where the directory sits in the path, whether the label contains only letters and digits, and the result of the ID comparison.
We assigned different numbers to folders with the same name in different collections.

The supplement contains no paths, participant or session names, per-file checksums or key to the directory numbers.
Repeating the extraction and the original CLI calls requires the retained manifests.

## Reproduce the results

The [filename tests](policy/README.md), [comparison of spelling rules](spelling/README.md) and [check for inconsistent IDs on copies](duplicates/README.md) each have separate instructions.
They count proposed filenames, pairs of IDs and groups of files with the same checksum, respectively.

Use Bash from the audit root.
After Pixi installs the locked packages, the following commands need no archive access, CLI checkout or private manifests.
The first command rebuilds all inventory tables in temporary storage and compares each draft with the earlier results.
It also checks the three studies above and runs the tests with invented data.
The second repeats this in a clean directory containing only the recorded inputs.
The third writes the inventory to a new directory.

```sh
pixi run --locked python -m precision --verify
pixi run --locked python -m precision --clean
pixi run --locked python -m precision --out scratch/new-inventory
```

To repeat the manifest checks, set `DIR` to the retained December 15 manifest directory and `CLI` to a local dandi-cli repository containing revision `89499b0c`.
This uses the [locked CLI environment](../experiments/pixi.toml) and a temporary export of the commit.
The calculation is deterministic and uses no random seed.
Choose a new output path.

```sh
mkdir -p scratch
pixi run --locked python -m precision.capture --manifests "$DIR" --cli "$CLI" --output scratch/new-supplement.json.gz
cmp precision/supplement.json.gz scratch/new-supplement.json.gz
```

The offline checks rebuild the inventory and the comparison of spelling rules from the saved data.
They also check the recorded filename choices and counts of duplicate files against earlier results.
To rerun the CLI with the original paths or regroup files by their checksums, you need the retained manifests.
