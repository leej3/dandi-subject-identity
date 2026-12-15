# Will a new subject get a separate folder?

An unseen ID with an unused spelling should enter a new folder and reuse it later.
A collision should stop before any incorrect write.

## Primary order

| Scenario | Policy | Drafts | Trials | Reuse | Separate | Refused | Grouped | Split | Mixed | Blocked | Unknown | Skipped | New blocks |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| case-first | complete | 441 | 441 | 0 | 188 | 253 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| case-first | proposal | 441 | 441 | 0 | 188 | 253 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| case-first | release | 441 | 441 | 0 | 441 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| case-later | complete | 441 | 441 | 188 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 253 | 0 |
| case-later | proposal | 441 | 441 | 0 | 0 | 0 | 0 | 0 | 0 | 188 | 0 | 253 | 188 |
| case-later | release | 441 | 441 | 441 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| legacy-first | complete | 231 | 231 | 0 | 0 | 231 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| legacy-first | proposal | 231 | 231 | 0 | 0 | 231 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| legacy-first | release | 231 | 231 | 0 | 0 | 0 | 231 | 0 | 0 | 0 | 0 | 0 | 0 |
| legacy-later | complete | 231 | 231 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 231 | 0 |
| legacy-later | proposal | 231 | 231 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 231 | 0 |
| legacy-later | release | 231 | 231 | 0 | 0 | 0 | 0 | 0 | 231 | 0 | 0 | 0 | 0 |
| ordinary-first | complete | 637 | 637 | 0 | 637 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| ordinary-first | proposal | 637 | 637 | 0 | 637 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| ordinary-first | release | 637 | 637 | 0 | 637 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| ordinary-later | complete | 637 | 637 | 637 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| ordinary-later | proposal | 637 | 637 | 430 | 0 | 0 | 0 | 0 | 0 | 207 | 0 | 0 | 207 |
| ordinary-later | release | 637 | 637 | 637 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| plain-first | check-all | 9 | 101 | 0 | 0 | 101 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| plain-first | complete | 9 | 101 | 0 | 0 | 0 | 101 | 0 | 0 | 0 | 0 | 0 | 0 |
| plain-first | proposal | 9 | 101 | 0 | 0 | 0 | 101 | 0 | 0 | 0 | 0 | 0 | 0 |
| plain-first | release | 9 | 101 | 0 | 0 | 0 | 101 | 0 | 0 | 0 | 0 | 0 | 0 |
| plain-later | complete | 9 | 101 | 0 | 0 | 0 | 0 | 0 | 101 | 0 | 0 | 0 | 0 |
| plain-later | proposal | 9 | 101 | 0 | 0 | 0 | 0 | 0 | 101 | 0 | 0 | 0 | 0 |
| plain-later | release | 9 | 101 | 0 | 0 | 0 | 0 | 0 | 101 | 0 | 0 | 0 | 0 |
| plus-first | complete | 237 | 237 | 0 | 0 | 237 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| plus-first | proposal | 237 | 237 | 0 | 0 | 237 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| plus-first | release | 237 | 237 | 0 | 237 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| plus-later | complete | 237 | 237 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 237 | 0 |
| plus-later | proposal | 237 | 237 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 237 | 0 |
| plus-later | release | 237 | 237 | 237 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

New blocks count only trials in which the release reused the right folder.
Grouped means adding a different ID to an occupied folder.
Mixed means the folder already contained both the incoming ID and another ID.

Complete supplies all recorded evidence that the proposal requests.
Check-all also verifies plain subject labels.
It cannot repair absent metadata or resolve every conflict.
The [availability estimates](availability.csv) assume independent per-file coverage of 50% for cache and Archive and 90% for local reads.
They describe one decision at a time.

Ordinary IDs extend one recorded pattern per eligible draft.
The other scenarios deliberately target occupied labels.
Plain uses the literal spelling of an alphanumeric folder when its occupants have different recorded IDs.
A later attempt is skipped if the first addition failed.
Each successful addition uses a fresh session.
Existing irregular paths remain in the model.

Scores concern subject assignment under distinct destination filenames.
The manifests cannot reproduce all CLI inputs.
Counts of constructed cases do not estimate frequency.
Reversed orders in the tables test sensitivity and do not add incidents.

The [summary](summary.csv) includes the pinned PR control.
Each `with_` column counts rows with a nonzero value in that scenario and order.
A row represents one draft or one constructed sequence.
