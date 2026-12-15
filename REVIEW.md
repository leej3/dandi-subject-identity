# What would #1981 change for someone adding a recording?

**Keep existing names. Verify each recording in the candidate folder before reusing it.** A folder label can hide different IDs even when it contains only letters and digits.
Only the data owner can say whether two recorded IDs refer to one animal.

## Where the proposed checks help

The December 15 snapshot covers 982 public drafts, including 639 with NWB files.
The [357 drafts with naming hints](results/existing-layouts/README.md) need no moves because of those hints.
Organizing from scratch is different.
Of 618 drafts with known IDs in root subject folders, five would stop for collisions.
CLI 0.85.0 would group distinct IDs in two.

In [mixed-folder holdouts](results/returning-subjects/README.md), the release would put a different ID into an occupied folder in five of 281 trials across three drafts.
The proposal prevented all five.
These include both directions of each collision in 000246 and 001250.
These trials simulate alternative histories of the same folders.

A [deliberate test](results/new-subjects/README.md) also exposed a gap.
In nine drafts, 101 plain folder names differed from every recorded ID in their draft.
When we used each name as a new ID, both policies grouped it with a different ID in all 101 trials.
Checking every candidate with complete evidence caught all 101.
We do not know how often anyone would choose those IDs.

## What happens to repeat recordings?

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
