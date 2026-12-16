# Do archive records for the same file agree on the participant and session?

We checked whether apparent copies of a recording have the same participant and session IDs in the DANDI Archive.

## Did we find conflicting IDs?

**The participant IDs agreed across all 4,901 apparent copies.** We found 2,446 groups of files that appeared to have identical contents.
Every file had a participant ID.
Session IDs also agreed in all 1,468 groups that had them.
In the other 978 groups, every record lacked a usable session ID.

The comparison covers only 2.04% of the 240,172 NWB files in the December 15 snapshot.
If DANDI extracted an ID incorrectly from a file, each copy could carry the same error.

## Where did the copies appear?

We found copies within individual drafts and across drafts.
The IDs agreed in both situations.

| Comparison | Groups | NWB records | Drafts | Participant conflicts | Groups with comparable session IDs | Session conflicts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| All repeats | 2,446 | 4,901 | 69 | 0 | 1,468 | 0 |
| Within a draft | 938 | 1,878 | 27 | 0 | 9 | 0 |
| Across drafts | 1,509 | 3,025 | 45 | 0 | 1,459 | 0 |

One file appeared twice in a single draft and once in another.
Its group appears in both of the last two rows.
The first row counts it once.

## Methods

We grouped files by the SHA-256 checksum reported by the archive.
A shared checksum suggests that two records describe identical file contents.
We did not open the files or calculate their checksums ourselves.

The archive supplied a usable checksum for 240,031 files with paths ending in `.nwb`.
Of the 237,576 distinct checksums, 235,130 appeared only once.
We could not compare those files or the 141 files without a usable checksum.

For the [counts within a draft](results/summary.csv), we counted each repeated checksum once in each draft where it repeated.
For the comparison across drafts, we counted each shared checksum once and included all the records with that checksum.
The `one-draft` rows in the table cover copies found exclusively in a single draft.

We compared the [recorded participant and session IDs](../../METHODS-v2.md#frozen-inputs) exactly as written.
If two known IDs differed, we counted a conflict even if a third record lacked the ID.
If only one distinct ID was present and some records lacked it, we counted the evidence as partial.
We found no groups with partial evidence for either field.

## Verify or repeat

From the audit root, verify the [recorded hashes](results/provenance.json), aggregate totals and synthetic tests offline.

```sh
pixi run --locked python -m precision.duplicates --verify
pixi run --locked python -m unittest precision.duplicates.test_duplicates
```

To repeat the grouping, set `DIR` to the retained manifest directory and use a new output directory.
The program checks each of the 982 saved manifests against its recorded hash and its counts of assets and NWB files.
It saves only the totals.

```sh
pixi run --locked python -m precision.duplicates --manifests "$DIR" --out scratch/duplicates
cmp precision/duplicates/results/summary.csv scratch/duplicates/summary.csv
```
