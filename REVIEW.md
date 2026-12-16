# What would #1981 change for someone adding a recording?

**Keep existing names. Verify each recording in the candidate folder before reusing it.** A folder label can hide different IDs even when it contains only letters and digits.
Only the data owner can say whether two recorded IDs refer to one animal.

## Where the proposed checks help

**The proposal would stop users from accidentally grouping different IDs when organizing a Dandiset from scratch.** Of 618 drafts with known IDs in top-level subject folders, five would stop because different IDs could produce the same label.
CLI 0.85.0 would group distinct IDs together in two of those drafts.
For existing files, the [spelling suggestions in 357 drafts](results/existing-layouts/README.md) require no moves.

**The proposal also prevented five wrong placements when we added recordings to existing folders.** In [281 simulated additions](results/returning-subjects/README.md) across folders that had held several IDs, CLI 0.85.0 grouped different IDs five times across three drafts.
These included adding the recordings in either order in 000246 and 001250.

**The proposal could still put recordings with different IDs together when the folder label contained only letters and digits.** We found 101 such labels in nine drafts that differed from every recorded participant ID in the same draft.
When we [simulated adding a recording for each label](results/new-subjects/README.md), both policies chose the conflicting folder all 101 times.
A separate model that checked every candidate folder blocked all 101 additions when the earlier IDs were readable.
We cannot tell how often someone would choose those IDs.

## What happens to repeat recordings?

**Without the IDs of existing recordings, the proposal would block thousands of additions the release handled correctly.** For a single recording, access to the archive could resolve up to 3,392 of 3,402 such cases under the assumptions below.

| Separate trials | Eligible | Release reuses correctly | Proposal newly blocks | Optimistic Archive restores |
| --- | ---: | ---: | ---: | ---: |
| Hold out one recording | 10,538 | 10,456 | 3,402 | 3,392 |
| Hold out a whole session | 7,420 | 7,391 | 2,454 | 2,453 |
| Invent a new session | 20,651 | 20,314 | 9,379 | 9,352 |

The [lookup estimates](results/lookup/README.md) assume prior upload, reliable IDs and an independently trusted digest for every match.
Participant IDs alone restore 3,356 single-recording cases.
Session IDs add 36.
Ten remain unresolved across four drafts.
Two new-session refusals concern capitalization and persist even with complete evidence.

The [growing Dandiset test](results/new-dandisets/README.md) shows why lookup matters before upload.
All 637 ordinary sequences worked in one batch.
Only 395 matched that result across separate invocations without earlier metadata.

At 50% independent coverage per file for each source, a cache alone would restore about 674 single-recording cases.
Adding the Archive raises that to 1,259.
Actual coverage is unknown.
The [cache experiment](results/experiments/README.md) found a normal hit only for symlinks among four explicit modes.

## Scope of this comparison

The [December 15 snapshot](METHODS-v2.md) covers 982 public drafts, including 639 with NWB files.
We simulated different orders of arrival for the same recordings.
The trials show where the original proposal would place a file under each condition.
They cannot tell us how users originally organized those files.

## Recommendation

Use supplied metadata first, then read the local ID where reliable.
Use verified cache entries when available and batch remaining Archive requests by folder when a trusted digest exists.
Stop for incomplete inventories, missing evidence or contradictions and ask for the original metadata or the owner's clarification.

[Five local reads](results/benchmark/README.md) took 0.78 ms versus 1.50 ms for five warm cache probes.
On a plain repeat, checking every candidate by direct read added 0.77 ms to an already running command.
The small files were warm.
Checking all candidates across the 10,491 correct recording reuses would require 214,667 earlier file checks, up from 63,743 for ambiguous labels alone.
Measure representative storage and actual hit rates before adding a more complex cache.

The proposed correction for older ambiguous spellings still awaits inclusion.
The lookup strategies and checks on plain labels are experiments.
[Default filenames can also collide](results/experiments/defaults.csv) even with the right ID.
The replay isolates folder assignment and cannot predict how many users will encounter either problem.
