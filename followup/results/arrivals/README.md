# What happens after a new subject arrives?

We ran the revised CLI’s `_assign_labels` on the original layout plus one generated subject and then a second recording.
Each successful first assignment entered the layout before the next call.
The lookup returned either no evidence or all available recorded identifiers, including those on the first addition.
The historical controls are the proposal and complete columns of the [new-subject comparison](../../../results/new-subjects/README.md).

Across both orders there were 9,484 calls and 2,884 skipped follow-ups after refusals.
The [paired outcomes](arrivals.csv) differed from their controls in 0 rows.
The table counts the primary order only.

| Scenario | Prior IDs | Trials | Separate | Reuse | Refused | Blocked | Skipped | Used lookup |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| case-first | none | 441 | 188 | 0 | 253 | 0 | 0 | 0 |
| case-first | readable | 441 | 188 | 0 | 253 | 0 | 0 | 0 |
| case-later | none | 441 | 0 | 0 | 0 | 188 | 253 | 188 |
| case-later | readable | 441 | 0 | 188 | 0 | 0 | 253 | 188 |
| legacy-first | none | 231 | 0 | 0 | 231 | 0 | 0 | 231 |
| legacy-first | readable | 231 | 0 | 0 | 231 | 0 | 0 | 231 |
| legacy-later | none | 231 | 0 | 0 | 0 | 0 | 231 | 0 |
| legacy-later | readable | 231 | 0 | 0 | 0 | 0 | 231 | 0 |
| ordinary-first | none | 637 | 637 | 0 | 0 | 0 | 0 | 0 |
| ordinary-first | readable | 637 | 637 | 0 | 0 | 0 | 0 | 0 |
| ordinary-later | none | 637 | 0 | 430 | 0 | 207 | 0 | 207 |
| ordinary-later | readable | 637 | 0 | 637 | 0 | 0 | 0 | 207 |
| plus-first | none | 237 | 0 | 0 | 237 | 0 | 0 | 5 |
| plus-first | readable | 237 | 0 | 0 | 237 | 0 | 0 | 5 |
| plus-later | none | 237 | 0 | 0 | 0 | 0 | 237 | 0 |
| plus-later | readable | 237 | 0 | 0 | 0 | 0 | 237 | 0 |

Supplying earlier IDs raised correct reuse from 430 to 637 of 637 ordinary repeats.
The case, legacy and plus scenarios deliberately challenge existing spellings.
These counts cannot estimate how often those challenges arise.
We excluded the separate plain-label conflict test.
This checks label assignment with modeled evidence and distinct filenames.
It does not test file moves, cache availability or live API requests.

## Reproduce from the worktree root

The [runner](../../arrivals.py) needs the private pinned CLI checkout and retained manifests to reconstruct the generated spellings.
The verification command needs only the saved inputs and outputs.

```sh
pixi run --locked python -m followup.arrivals --cli "$CLI" --manifests "$DIR" --out scratch/arrivals
pixi run --locked python -m followup.arrivals --verify --out followup/results/arrivals
```
