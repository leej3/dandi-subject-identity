# What can a filename tell us about a recording's session?

This census compares the `ses-` label in an NWB filename with the session ID recorded in the DANDI Archive.
It uses the [December 15 snapshot](../../../data/index.json) of 982 public drafts.
A recording can lack a filename label, a recorded session ID, or both.

## Where could a replacement stop?

**In five drafts, 4,062 recordings had a hyphenated session label and no usable session ID in the archive.** Different IDs can produce the same label.
For example, `day_1` and `day-1` can both appear as `ses-day-1` in older filenames.

In the [simulated upload checks](../changes/decisions.csv), the proposed CLI stopped a replacement at such a path even when the incoming file supplied a session ID.
With no session label in the filename, the check allowed a replacement when the draft lacked a session ID.
The 4,062 recordings are candidates for this problem.
We do not know how many users would try to replace them.
Whether to allow these replacements with a warning remains an open question.

**Start times alone would obscure distinctions between labels.** Across the 4,062 recordings, we counted 3,949 distinct combinations of participant and session label, but only 307 combinations of participant and start time.
We counted each draft separately.
The snapshot cannot tell us which recordings belong to the same session when the ID is missing.

## Do filenames combine different recorded sessions?

**We found no case where a label referred to two different known session IDs for the same participant in the same draft.** We checked 135,463 labels after treating differences in punctuation and case as equivalent.

A single session ID sometimes appeared under several labels.
That happened for 133 of 135,305 recorded sessions, even after accounting for punctuation and case.
These cases covered 291 recordings across five drafts and 28 combinations of draft and participant.

Of 183,148 files with both a label and a session ID, 93,959 matched exactly.
Another 86,049 matched after applying the current naming rule.
The remaining 3,140 (1.71%) differed.
These differences warrant a review of naming conventions.
They do not establish that recordings were assigned to the wrong session.

## Which files did we compare?

For the replacement question, we counted all 235,581 NWBs directly inside top-level `sub-` folders.
Of the 48,251 without a usable session ID, 3,461 lacked a label, 40,728 had an alphanumeric label and 4,062 had a hyphenated label.

For the naming comparison, we used the [organized paths](../../../precision/README.md) from the same snapshot.
Of all 240,172 NWBs, the audit excluded 731 under BIDS dataset roots and 4,336 that failed the path or filename rules.
All 4,062 hyphenated cases above passed those rules.

| Session information | Files among 235,105 organized paths |
| --- | ---: |
| Label and ID | 183,148 |
| Label only | 44,788 |
| ID only | 3,869 |
| Neither | 3,300 |

We required a single Session record with a nonblank string identifier.
We replaced each character outside `[A-Za-z0-9+]` with `+` in both the filename label and the recorded ID.
We preserved case for this comparison.
To check whether labels grouped different sessions, we ignored case in normalized labels and kept participant and session IDs exact.
All groups stayed within one draft.

## Reproduce the counts

From the repository root, recompute the [aggregate counts](results/counts.json) from the [published comparison data](../../../data/layouts.jsonl.gz) and verify the recorded hashes.

```sh
pixi run --locked python -m final_audit.current.sessions
```

The comparison data preserve whether punctuation made a label ambiguous.
To verify which punctuation appeared, add `--manifests DIR` with the original indexed JSON files.
This also checks each manifest's hash, file count, metadata and path classifications.
To save a separate result, also specify `--out NEW_DIRECTORY`.
