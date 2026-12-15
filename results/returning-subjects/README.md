# Can another recording reuse the right folder?

A repeat should enter a folder holding only the same recorded ID.
A different ID should stay separate or trigger a refusal.

## Primary order

| Scenario | Policy | Drafts | Trials | Reuse | Separate | Refused | Grouped | Split | Mixed | Blocked | Unknown | Skipped | New blocks |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| mixed-arrival | check-all | 6 | 281 | 0 | 204 | 77 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| mixed-arrival | complete | 6 | 281 | 0 | 204 | 77 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| mixed-arrival | proposal | 6 | 281 | 0 | 204 | 77 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| mixed-arrival | release | 6 | 281 | 0 | 276 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| new-session | complete | 618 | 20,651 | 20,360 | 0 | 0 | 0 | 282 | 0 | 9 | 0 | 0 | 2 |
| new-session | proposal | 618 | 20,651 | 10,935 | 0 | 0 | 0 | 282 | 0 | 9,434 | 0 | 0 | 9,379 |
| new-session | release | 618 | 20,651 | 20,314 | 0 | 0 | 0 | 332 | 5 | 0 | 0 | 0 | 0 |
| recording | check-all | 452 | 10,538 | 10,491 | 0 | 0 | 0 | 43 | 0 | 4 | 0 | 0 | 0 |
| recording | complete | 452 | 10,538 | 10,491 | 0 | 0 | 0 | 43 | 0 | 4 | 0 | 0 | 0 |
| recording | proposal | 452 | 10,538 | 7,054 | 0 | 0 | 0 | 43 | 0 | 3,441 | 0 | 0 | 3,402 |
| recording | release | 452 | 10,538 | 10,456 | 0 | 0 | 0 | 79 | 3 | 0 | 0 | 0 | 0 |
| session | complete | 249 | 7,420 | 7,416 | 0 | 0 | 0 | 3 | 0 | 1 | 0 | 0 | 0 |
| session | proposal | 249 | 7,420 | 4,937 | 0 | 0 | 0 | 3 | 0 | 2,480 | 0 | 0 | 2,454 |
| session | release | 249 | 7,420 | 7,391 | 0 | 0 | 0 | 28 | 1 | 0 | 0 | 0 | 0 |

## How many earlier files would we need to verify?

For correctly reused folders, the table counts every required earlier file once per trial under complete evidence.
Repeated checks of one file in different trials count separately.

| Scenario | Scope | Reuses | Reuses needing evidence | Earlier files |
| --- | --- | ---: | ---: | ---: |
| new-session | check-all | 20,360 | 20,360 | 235,029 |
| new-session | complete | 20,360 | 9,425 | 73,132 |
| recording | check-all | 10,491 | 10,491 | 214,667 |
| recording | complete | 10,491 | 3,437 | 63,743 |
| session | check-all | 7,416 | 7,416 | 161,311 |
| session | complete | 7,416 | 2,479 | 53,007 |

New blocks count only trials in which the release reused the right folder.
Grouped means adding a different ID to an occupied folder.
Mixed means the folder already contained both the incoming ID and another ID.

Complete supplies all recorded evidence that the proposal requests.
Check-all also verifies plain subject labels.
It cannot repair absent metadata or resolve every conflict.
The [availability estimates](availability.csv) assume independent per-file coverage of 50% for cache and Archive and 90% for local reads.
They describe one decision at a time.

Recording holds out one file per repeated subject and folder.
Session requires at least two explicit sessions with the whole subject in one folder.
New-session adds one invented session per known subject and folder.
Mixed-arrival instead removes one ID from a mixed layout and models its first appearance.
It tests grouping risk, outside the repeat denominator.

Scores concern subject assignment under distinct destination filenames.
The manifests cannot reproduce all CLI inputs.
Counts of constructed cases do not estimate frequency.
Reversed orders in the tables test sensitivity and do not add incidents.

The [summary](summary.csv) includes the pinned PR control.
Each `with_` column counts rows with a nonzero value in that scenario and order.
A row represents one draft or one constructed sequence.
