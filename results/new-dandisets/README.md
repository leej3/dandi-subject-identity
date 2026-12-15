# Do incremental additions agree with organizing everything together?

After first arrivals, a repeat in the same session and a new session should use the original folder.
Different IDs must stay distinguishable.

## Primary order

| Scenario | Policy | Drafts | Trials | Reuse | Separate | Refused | Grouped | Split | Mixed | Blocked | Unknown | Skipped | New blocks |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ordinary-first | complete | 637 | 21,337 | 0 | 21,337 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| ordinary-first | proposal | 637 | 21,337 | 0 | 21,337 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| ordinary-first | release | 637 | 21,337 | 0 | 21,337 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| ordinary-repeat | complete | 637 | 21,337 | 21,337 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| ordinary-repeat | proposal | 637 | 21,337 | 11,890 | 0 | 0 | 0 | 0 | 0 | 9,447 | 0 | 0 | 9,447 |
| ordinary-repeat | release | 637 | 21,337 | 21,337 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| ordinary-session | complete | 637 | 21,337 | 21,337 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| ordinary-session | proposal | 637 | 21,337 | 11,890 | 0 | 0 | 0 | 0 | 0 | 9,447 | 0 | 0 | 9,447 |
| ordinary-session | release | 637 | 21,337 | 21,337 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

## Agreement with a fresh batch

| Scenario | Policy | Drafts | Files | Written separately | Batches stopped | Full agreement |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| ordinary-batch | complete | 637 | 64,011 | 64,011 | 0 | 637 |
| ordinary-batch | proposal | 637 | 64,011 | 45,117 | 0 | 395 |
| ordinary-batch | release | 637 | 64,011 | 64,011 | 0 | 637 |

## Constructed first arrivals

| Scenario | Policy | Trials | Separate | Refused | Grouped | Case risk |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| test-case-first | complete | 2 | 1 | 1 | 0 | 0 |
| test-case-first | proposal | 2 | 1 | 1 | 0 | 0 |
| test-case-first | release | 2 | 2 | 0 | 0 | 1 |
| test-distinct-first | complete | 2 | 2 | 0 | 0 | 0 |
| test-distinct-first | proposal | 2 | 2 | 0 | 0 | 0 |
| test-distinct-first | release | 2 | 2 | 0 | 0 | 0 |
| test-literal-first | complete | 2 | 1 | 1 | 0 | 0 |
| test-literal-first | proposal | 2 | 1 | 1 | 0 | 0 |
| test-literal-first | release | 2 | 2 | 0 | 0 | 0 |
| test-punctuation-first | complete | 2 | 1 | 1 | 0 | 0 |
| test-punctuation-first | proposal | 2 | 1 | 1 | 0 | 0 |
| test-punctuation-first | release | 2 | 1 | 0 | 1 | 0 |
| test-spacing-first | complete | 2 | 1 | 1 | 0 | 0 |
| test-spacing-first | proposal | 2 | 1 | 1 | 0 | 0 |
| test-spacing-first | release | 2 | 1 | 0 | 1 | 0 |

## Constructed repeats and new sessions

| Scenario | Policy | Trials | Reuse | Blocked | Mixed | Skipped |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| test-case-repeat | complete | 2 | 1 | 0 | 0 | 1 |
| test-case-repeat | proposal | 2 | 1 | 0 | 0 | 1 |
| test-case-repeat | release | 2 | 2 | 0 | 0 | 0 |
| test-case-session | complete | 2 | 1 | 0 | 0 | 1 |
| test-case-session | proposal | 2 | 1 | 0 | 0 | 1 |
| test-case-session | release | 2 | 2 | 0 | 0 | 0 |
| test-distinct-repeat | complete | 2 | 2 | 0 | 0 | 0 |
| test-distinct-repeat | proposal | 2 | 2 | 0 | 0 | 0 |
| test-distinct-repeat | release | 2 | 2 | 0 | 0 | 0 |
| test-distinct-session | complete | 2 | 2 | 0 | 0 | 0 |
| test-distinct-session | proposal | 2 | 2 | 0 | 0 | 0 |
| test-distinct-session | release | 2 | 2 | 0 | 0 | 0 |
| test-literal-repeat | complete | 2 | 1 | 0 | 0 | 1 |
| test-literal-repeat | proposal | 2 | 0 | 1 | 0 | 1 |
| test-literal-repeat | release | 2 | 2 | 0 | 0 | 0 |
| test-literal-session | complete | 2 | 1 | 0 | 0 | 1 |
| test-literal-session | proposal | 2 | 0 | 1 | 0 | 1 |
| test-literal-session | release | 2 | 2 | 0 | 0 | 0 |
| test-punctuation-repeat | complete | 2 | 1 | 0 | 0 | 1 |
| test-punctuation-repeat | proposal | 2 | 0 | 1 | 0 | 1 |
| test-punctuation-repeat | release | 2 | 0 | 0 | 2 | 0 |
| test-punctuation-session | complete | 2 | 1 | 0 | 0 | 1 |
| test-punctuation-session | proposal | 2 | 0 | 1 | 0 | 1 |
| test-punctuation-session | release | 2 | 0 | 0 | 2 | 0 |
| test-spacing-repeat | complete | 2 | 1 | 0 | 0 | 1 |
| test-spacing-repeat | proposal | 2 | 0 | 1 | 0 | 1 |
| test-spacing-repeat | release | 2 | 0 | 0 | 2 | 0 |
| test-spacing-session | complete | 2 | 1 | 0 | 0 | 1 |
| test-spacing-session | proposal | 2 | 0 | 1 | 0 | 1 |
| test-spacing-session | release | 2 | 0 | 0 | 2 | 0 |

## Constructed batches

| Scenario | Policy | Files | Written separately | Batches stopped | Grouped folders | Full agreement |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| test-case-batch | complete | 6 | 3 | 1 | 0 | 0 |
| test-case-batch | proposal | 6 | 3 | 1 | 0 | 0 |
| test-case-batch | release | 6 | 6 | 0 | 0 | 1 |
| test-distinct-batch | complete | 6 | 6 | 0 | 0 | 1 |
| test-distinct-batch | proposal | 6 | 6 | 0 | 0 | 1 |
| test-distinct-batch | release | 6 | 6 | 0 | 0 | 1 |
| test-literal-batch | complete | 6 | 3 | 1 | 0 | 0 |
| test-literal-batch | proposal | 6 | 1 | 1 | 0 | 0 |
| test-literal-batch | release | 6 | 6 | 0 | 0 | 1 |
| test-punctuation-batch | complete | 6 | 3 | 1 | 0 | 0 |
| test-punctuation-batch | proposal | 6 | 1 | 1 | 0 | 0 |
| test-punctuation-batch | release | 6 | 6 | 0 | 1 | 1 |
| test-spacing-batch | complete | 6 | 3 | 1 | 0 | 0 |
| test-spacing-batch | proposal | 6 | 1 | 1 | 0 | 0 |
| test-spacing-batch | release | 6 | 6 | 0 | 1 | 1 |

New blocks count only trials in which the release reused the right folder.
Grouped means adding a different ID to an occupied folder.
Mixed means the folder already contained both the incoming ID and another ID.

Complete supplies all recorded evidence that the proposal requests.
Check-all also verifies plain subject labels.
It cannot repair absent metadata or resolve every conflict.
The [availability estimates](availability.csv) assume independent per-file coverage of 50% for cache and Archive and 90% for local reads.
They describe one decision at a time.

Ordinary sequences use distinct recorded IDs with no label conflict under either convention.
Test sequences use invented IDs.
Batch agreement requires every addition to succeed with the same placement.
Agreement can still hide a grouping error.
A refused first addition has no repeat.

Scores concern subject assignment under distinct destination filenames.
The manifests cannot reproduce all CLI inputs.
Counts of constructed cases do not estimate frequency.
Reversed orders in the tables test sensitivity and do not add incidents.

The [summary](summary.csv) includes the pinned PR control.
Each `with_` column counts rows with a nonzero value in that scenario and order.
A row represents one draft or one constructed sequence.
