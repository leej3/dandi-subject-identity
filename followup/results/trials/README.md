# Does the revised organizer verify ambiguous labels?

These are synthetic CLI trials.
Each comparison uses the same inputs across policies.
The default and offline `--archive-lookup` runs agreed on placement and refusal.
No successful addition changed an earlier recording.
No refusal wrote a new one.

## Which earlier decisions changed?

The [paired cases](paired.csv) compare earlier and revised outcomes for the same [37 controls](cli.csv).
The table counts ambiguous labels only.
It distinguishes newly grouping different IDs from adding to an already mixed folder.

| Input | Trials | Released CLI | Previous proposal | Revised default | Revised opt-in |
| --- | ---: | --- | --- | --- | --- |
| Same ID | 9 | 5 reuse, 4 split | 2 reuse, 7 refused | 9 reuse | 9 reuse |
| Different ID | 11 | 3 separate, 8 wrong | 11 refused | 11 refused | 11 refused |
| Already mixed | 2 | 2 mixed | 2 refused | 2 refused | 2 refused |

The revised code accepted seven previously refused repeats and kept all earlier successes.
The plain-label mismatch remains a regression control outside this comparison.
In [default naming trials](defaults.csv), a second session still failed when the first and second files targeted the same name.
The failure for an ambiguous ID changed from a subject refusal to a destination conflict.

## Where did the evidence come from?

In the [fresh-process trials](cache.csv), 14 of 22 conditions changed from refusal to successful reuse.
The cache supplied 6 of these matches without reopening the NWB.
The other 8 required local reads.
Changed files and a contradictory cached ID led to refusals.
Only the opt-in run attempted a request for the dropped annex object.
We intercepted it before transmission, and the organizer refused the addition.

## What happened in each workflow?

[Detailed trials](scenarios.csv) include forward and reverse orders where relevant.

### Existing layouts

Inspecting the five existing files left them in place.
Four received naming hints and one received a mismatch warning.
A fresh batch stopped on the two mixed IDs.

### Returning subjects

All six recording, session and new-session trials reused the intended folder when given only the incoming files.
Supplying the earlier file gave the same placement.
A visible broken link, an unreadable recording and conflicting evidence each stopped the addition.
Hiding a conflicting file or its entire folder let both additions proceed.
Each would overlap a different recorded ID in the complete tree.
The same subject also had two session IDs that differed by punctuation.
The organizer refused the second session under the plus spelling and accepted it under the older hyphen spelling.
This session conflict did not mix subjects.

### New subjects

Both deliberate collisions stopped.
The unrelated additions and their repeats succeeded despite a pre-existing mixed folder or an unreadable file elsewhere.

### New Dandisets

The five ordinary additions agreed with a fresh batch in both orders.
A different ID colliding with the first stopped before writing in either order.
The combined conflicting batch also failed.

These are tests of specific failure modes.
Rates across the constructed cases do not estimate user impact.
See the [methods](../../trials/README.md) and [run record](provenance.json).
