# Which subject IDs would produce the same folder name?

We compared how the released and proposed versions of `dandi organize` turn subject IDs into folder names.
We wanted to know when two IDs that the older rule kept separate would become indistinguishable under the proposed rule.

## Which recordings would be affected by the change to `+`?

**The new rule would give 15 more pairs of distinct IDs the same folder name.** All 15 pairs are in Dandiset 001702, where the recordings for each ID in a pair currently sit in separate folders.
The 30 IDs account for 282 of the 481 recordings we checked in that Dandiset.

In every new pair, one of the IDs already contains a `+`.
Consider the invented IDs `A+1` and `A_1`.
The older rule produces `sub-A+1` and `sub-A-1`.
The proposed rule replaces the underscore with `+`, so both IDs produce `sub-A+1`.
We call that a collision.

## What would happen if we organized each Dandiset from scratch?

**The proposed organizer would [stop in five of the 618 Dandisets we tested](../../results/existing-layouts/README.md#organization-from-scratch).** It compares the original IDs before assigning filenames.
If two different IDs produce identical labels or labels that differ only in case, it stops the entire operation.
This prevents two IDs from sharing a folder but also leaves the other recordings in that batch unplaced.

| How the resulting labels compare | Dandisets | ID pairs | NWB files with either ID | Pairs already sharing a folder |
| --- | --- | ---: | ---: | ---: |
| Identical under both rules | 000246, 001250 | 2 | 69 | 2 |
| Identical only under the proposed rule | 001702 | 15 | 282 | 0 |
| Differ only in case under both rules | 001428, 001791 | 2 | 4 | 1 |
| **Total** | **5** | **19** | **355** | **3** |

The older rule produces two exact collisions.
The proposed rule keeps those two and adds 15, bringing the total to 17.
Ignoring case adds two more pairs.
The pair in 001791 already shares a folder.
The pair in 001428 has separate folders.

Each conflicting label represents exactly two IDs, so the 19 pairs account for 19 conflicting labels.

## Can these naming rules explain why different IDs already share folders?

**Most pairs of IDs that already share a folder would still have distinct names under the proposed rule.** Only three of the 10,211 pairs would produce the same label, even if we ignore case.
Most of these pairs would still need an explanation from the people who organized the recordings.

The [52 folders with multiple participant IDs](results/drafts.csv) held 501 NWB files.
One folder in 001347 held 142 distinct IDs, accounting for 10,011 pairs on its own.
The number of pairs tells us little about how many files were misfiled or whether different IDs represent different animals.

## Methods

We used the [saved December 15 data](../../METHODS-v2.md#frozen-inputs) for NWB files directly inside top-level subject folders.
We could compare IDs for 235,579 files.
We counted IDs separately within each of 618 drafts, giving 20,533 IDs.
Of those drafts, 535 contained at least two IDs.
Together they gave us 3,008,982 possible pairs to compare.
We excluded nested files and files without a usable participant ID.
We did not compare session IDs here.

The [summary table](results/summary.csv) shows how much of the difference comes from punctuation and how much comes from ignoring case.
For each spelling rule we compared labels exactly, then repeated the comparison in lowercase.
CLI 0.85.0 used exact spellings when organizing a batch, so the lowercase comparison for the older rule is hypothetical.

The `same_folder` row in the summary counts every file with one of the IDs that shared a folder.
It includes the 501 files in those folders and 72 files in 001063 where the same IDs also appeared in other folders.
That brings the count to 573 files.

The [analysis](./__init__.py) counts each pair once per draft, even if the two IDs share several folders.
Within each summary row, it counts each ID and its files only once.
The [table by draft](results/transitions.csv) lists pairs that share a folder or could collide under either rule.
`case_only` means the labels match only after converting them to lowercase.
`one_literal_plus` counts pairs where exactly one original ID contains `+`.

## Reproduce the comparison

From the audit root, verify the [saved tables and hashes](results/provenance.json), run the synthetic tests or write a fresh copy to an unused directory.
All commands use local inputs.

```sh
pixi run --locked python -m precision.spelling --verify
pixi run --locked python -m unittest precision.spelling.test_spelling
pixi run --locked python -m precision.spelling --out scratch/spelling
```
