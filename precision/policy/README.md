# When does the organizer trust a folder name without checking earlier recordings?

This report examines what `dandi organize` would do when a folder name matches a new recording’s subject ID but conflicts with the participant IDs of the recordings already there.
We focused on labels made up of letters and digits, such as `Mouse7` in `sub-Mouse7`.

## Would the proposed changes prevent different IDs from sharing a folder?

**The organizer in revision `89499b0c` could still group different participant IDs together when the label contained only letters and digits.** In [all 101 simulated additions](results/placements.csv), the organizer trusted the folder name without checking the IDs of existing recordings.
CLI 0.85.0 and that revision both proposed an unused filename inside the folder that held recordings with different participant IDs.
The [subsequent study](../../final_audit/workflows/README.md) tests the revision that checks these IDs before choosing a folder.

For example, if `sub-Mouse7` holds a recording for `Mouse8`, the organizer would put a new recording for `Mouse7` beside it.
The two files could have completely different names, so a check for overwrites would miss the problem.

| Participant IDs already in the folder | Folders | Existing NWB files | Effect of adding a recording for the label |
| --- | ---: | ---: | --- |
| One | 52 | 66 | Introduces a second ID |
| More than one | 49 | 430 | Adds another ID to a folder that already contains several |
| **Total** | **101** | **496** | One trial per folder across nine drafts |

The [separate validator](../README.md#would-validation-warn-users) issued a subject warning for all 496 existing files when we supplied the archive IDs.
Those warnings can help users find existing mismatches.
They do not stop the organizer from proposing the same folder for another recording.

No files were moved or uploaded.
Other command checks or a change in the destination could still prevent a write.
The snapshot cannot tell us how often people attempted these additions.

## How common was this mismatch?

We found [101 folders in nine drafts](../results/review_by_draft.csv) where the label contained only letters and digits and disagreed with at least one recorded participant ID.
That is 0.92% of the 11,035 folders with such labels and enough information to compare IDs.
In each of the 101 cases, the label differed from every participant ID recorded in that draft.

## How do these folders relate to the [171 in the full audit](../README.md)?

The 101 folders include 49 of the 52 folders in the archive that held multiple participant IDs.
The remaining three had labels containing punctuation or other characters.
Counting those three alongside the 101 gives 104 folders with 567 NWB files in 11 drafts.

The full audit also found 67 folders with a single participant ID that differed from the folder label even after allowing for punctuation.
Their labels contained characters other than letters and digits, so they fall outside this test.

## Methods

The [audit methods](../METHODS.md#how-did-we-test-whether-the-organizer-checked-earlier-ids) explain how we selected the folders, simulated each addition and measured whether the filename generator checked earlier IDs.
The [test program](__main__.py) ran the two versions of the CLI offline.
In the [results table](results/placements.csv), `available` means the proposed filename was unused inside the conflicting folder.
It says nothing about whether the participant IDs agreed.

## Reproduce

Run these checks from the audit root.
They use the [saved data](../../data/layouts.jsonl.gz) to identify the folders again, compare the recorded outcomes with the [earlier simulation](../../results/new-subjects/paired.csv) and verify the [hashes](results/provenance.json).

```sh
pixi run --locked python -m precision.policy --verify
pixi run --locked python -m unittest precision.policy.test_cases
```

For a fresh replay set `CLI` to a local dandi-cli repository containing the pinned commit and `DIR` to the retained December 15 manifests.
Use a fresh output directory.
The runner reads the pinned commit from Git and leaves the checkout untouched.

```sh
pixi run --locked python -m precision.policy --cli "$CLI" --manifests "$DIR" --out scratch/placements
cmp precision/policy/results/placements.csv scratch/placements/placements.csv
```
