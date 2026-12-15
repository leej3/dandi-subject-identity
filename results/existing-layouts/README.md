# Can existing data stay where they are?

A hint should leave a file in place.
A fresh batch should stop when labels would hide different IDs.

## Validation without organizing

| Scenario | Policy | Drafts | Files | BIDS | Path errors | Hints | Warnings | Mixed folders | Required moves |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| observed | proposal | 639 | 240,172 | 731 | 4,336 | 175,305 | 3,639 | 52 | 0 |
| observed | release | 639 | 240,172 | 731 | 4,336 | 0 | 0 | 52 | 0 |

## Organization from scratch

| Scenario | Policy | Drafts | Files | Subject clashes | Session clashes | Drafts stopped | Folders merging IDs | Moves |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| all-batch | proposal | 637 | 240,158 | 27 | 0 | 6 | 0 | 73,755 |
| all-batch | release | 637 | 240,158 | 2 | 0 | 0 | 2 | 6,390 |
| root-batch | proposal | 618 | 235,579 | 19 | 0 | 5 | 0 | 70,198 |
| root-batch | release | 618 | 235,579 | 2 | 0 | 0 | 2 | 1,811 |

Observed paths use the same grammar in both versions.
A warning compares explicit manifest metadata with a label.
A batch rejection stops the entire draft.
Moves count changes of subject directory in accepted scratch batches only.
Nested collections in the all-file sensitivity check may belong apart.

Scores concern subject assignment under distinct destination filenames.
The manifests cannot reproduce all CLI inputs.
Counts of constructed cases do not estimate frequency.
Reversed orders in the tables test sensitivity and do not add incidents.

The [summary](summary.csv) includes the pinned PR control.
Each `with_` column counts rows with a nonzero value in that scenario and order.
A row represents one draft or one constructed sequence.
