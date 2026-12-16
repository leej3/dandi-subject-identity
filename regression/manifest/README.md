# Does preserving dots in labels change decisions in archived layouts?

**Preserving dots in filenames did not change where the organizer would put a recording or which additions it would refuse.** The [revised parser](results/summary/parsing.csv) recognized the full subject label and a previously hidden session label in 36 of 240,172 NWB filenames.
All came from Dandiset 000288.
The earlier [snapshot scan](../../recheck/results/sessions/coverage.csv) found no punctuation in any of these session labels.
The change could not resolve a separate problem in that draft.
None of its [nine recorded subject IDs](results/summary/affected.csv) matched any of its nine folder names even after allowing for punctuation.
In the first order we tested, both versions still used a different folder for all three returning recordings, three returning sessions and nine new sessions.

Across the full snapshot, the two revisions agreed on all 56,848 simulated additions in both orders and under all three assumptions about access to earlier IDs.
When the organizer could read those IDs, it still put 43 of 10,538 returning recordings in a different folder in each order.
The table shows the results with earlier IDs available.

| Trial | Eligible | Reused | Split | Blocked |
| --- | ---: | ---: | ---: | ---: |
| Recording, each order | 10,538 | 10,491 | 43 | 4 |
| Whole session, each order | 7,420 | 7,416 | 3 | 1 |
| New session, primary | 20,651 | 20,360 | 282 | 9 |

Both versions stopped in five of 618 attempts to organize a Dandiset from scratch.
They also blocked 77 of 281 simulated additions to folders that had held recordings with different IDs.
All 637 ordinary new subjects stayed separate and then reused their folders.
Incremental placement matched the batch result for all 21,337 simulated subjects across 637 new Dandisets in each order.
Both versions refused all 596 deliberately conflicting session IDs, which the initial lookup revision accepted.
These injected conflicts are separate from the original holdouts.

## How to read the results

The [paired table](results/summary/paired.csv) shows the [initial lookup revision](../../followup/README.md) at `3cac2f91`, the [pre-fix working tree](../../recheck/revision.json) at diff `ee21d7e9` and the [revised tree](../revision.json) at diff `92bb2df0`.
The final column counts trials with that exact sequence of outcomes.
The [changes table](results/summary/changes.csv) isolates differences between the two working trees by draft.
Read primary and reverse order separately.
The workflows overlap, and the subject and session rows describe the same trials.

- `subject` scores the existing folder occupants against the incoming recorded subject ID.
  Reuse means that only the matching recorded ID occupied that folder.
  A split places that ID in a different folder.
  A block stops placement.
- `session` compares the returned session label with IDs on earlier recordings under that label.
  A previously unused label can become a match when the parser recovers an entity.
- `none` supplies no earlier IDs.
  `readable` supplies the manifest IDs for all requested recordings still in the layout.
  `optimistic` supplies them for rows meeting the original Participant and digest criteria.
  A valid digest field alone cannot establish that a current file matches that snapshot.

## Method

A single reader checks each of the 982 retained manifest counts and SHA-256 values against the [index](../../data/index.json).
It reconstructs the original ID tokens, sampled arrivals and session names before adding possible spellings from dotted filenames.
Both CLI processes receive the same stream.
Each uses its own `_get_entities` on every NWB basename.
Only the subject and session tokens from filenames can change.
The old parser must reproduce the original tokens exactly.
The new parser removes the final `.nwb` extension and retains dots elsewhere.
Neither the manifest spellings nor a token dictionary are saved here.

The replay uses the earlier [native scorer](../../followup/native.py), [session observer](../../recheck/replay.py), [new arrivals](../../followup/arrivals.py) and [growth sequences](../../followup/growth.py).
Holding the raw IDs, root folders and date ranks fixed preserves the within-draft trial order.
Each version’s parsed layout enters both the holdouts and the arriving-subject trials.
Growth starts empty, so it uses only the recorded subject IDs.
The [596 session challenges](../../recheck/sessions.py) retain the original selection based on the two earlier versions.
Each challenge changes one character of an incoming session ID while preserving both filename spellings.

The experiments run actual label assignment against modeled evidence.
They cannot establish biological identity, the availability of local files or the contents of original NWBs.
The [capture record](results/capture.json) lists input and output hashes.
All seven rerun pre-fix tables must match [the previous results](../../recheck/results/) byte for byte.
Identical tables are referenced there and only differing revised tables are saved again.

## Reproduce

From the audit root, verify the saved comparisons offline without the CLI checkout or private manifests.

```sh
pixi run --locked python -m regression.manifest --verify
```

For a fresh capture, set `CLI` to the pinned checkout and `DIR` to the retained manifest directory.
Set `BEFORE` to the matching pre-fix runtime tree if it is outside `scratch/pre-fixes`.
Use a new output directory.

```sh
OUT=scratch/manifest
pixi run --locked --manifest-path experiments/pixi.toml python -m regression.manifest --cli "$CLI" --manifests "$DIR" --out "$OUT"
pixi run --locked python -m regression.manifest.report --out "$OUT"
pixi run --locked python -m regression.manifest --verify --out "$OUT"
```
