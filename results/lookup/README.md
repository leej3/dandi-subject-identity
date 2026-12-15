# How many repeat additions could a lookup restore?

Every relevant recording must have a matching subject ID, session ID or both, depending on which labels the proposal needs to verify.
A single unresolved recording stops the addition.
These are cases where the release reused the right folder and the proposal blocked reuse for lack of evidence.
Each row uses one ordering of a separate scenario.
The same folder can contribute to several rows.

## How much evidence exists in the snapshot?

This optimistic calculation assumes the earlier files had already been uploaded, their metadata was reliable and the user could verify each digest independently.
The snapshot cannot establish any of those conditions at the time of an addition.
We require one participant identifier and a SHA-256 digest for every earlier file.
When the organizer also needs a session check, the archive must supply the matching session identifier.

| Input | Blocked for evidence | Earlier files with both fields | Restored using participant IDs | Restored including session checks | Still blocked | Complete evidence restores |
| --- | --- | --- | --- | --- | --- | --- |
| One recording | 3,402 | 62,539 / 62,571 | 3,356 | 3,392 | 10 | 3,402 |
| Whole session | 2,454 | 51,946 / 51,947 | 2,453 | 2,453 | 1 | 2,454 |
| New session | 9,377 | 71,856 / 71,912 | 9,352 | 9,352 | 25 | 9,377 |

In the “One recording” scenario, 36 additions need session evidence.
With a cache that independently covers half the files and this optimistic archive, the expected count for that scenario rises from 674.4 with the cache alone to 3,394.2.
The archive cannot help if the files had yet to be uploaded or their content cannot be verified.

The “New session” scenario has 9,379 new blocks in all.
The table excludes 2 where the organizer refused for a reason other than missing evidence.
Even with complete metadata, those 2 additions would still be blocked.

The [per-Dandiset comparison](drafts.csv) counts each draft once per scenario.
It uses the same optimistic archive assumption, including session checks.

| Input | Drafts with blocks | At least one restored | All restored | At least one still blocked |
| --- | --- | --- | --- | --- |
| One recording | 133 | 133 | 129 | 4 |
| Whole session | 63 | 63 | 62 | 1 |
| New session | 232 | 231 | 220 | 12 |

## What if only some recordings have evidence?

Suppose the cache covers 50% of earlier files, the archive covers 50% and direct local reads cover 90%, all independently.
The table gives expected correct reuses to one decimal place, using the same newly blocked cases as above.
The cache and archive each cover the same fraction in this example, so either one alone gives the same expectation.
These assumptions illustrate sensitivity and do not estimate real hit rates.

| Input | Input alone | Cache alone | Local alone | Archive alone | Cache then archive | Extra from archive after cache | Cache then local then archive |
| --- | --- | --- | --- | --- | --- | --- | --- |
| One recording | 0.0 | 674.4 | 1,958.4 | 674.4 | 1,259.4 | 585.0 | 2,777.4 |
| Whole session | 0.0 | 519.9 | 1,437.1 | 519.9 | 948.5 | 428.6 | 2,003.3 |
| New session | 0.0 | 3,333.7 | 7,143.3 | 3,333.7 | 5,432.6 | 2,098.9 | 8,534.4 |

When the cache and archive cover exactly the same files, a second lookup restores zero additional cases.
If their halves never overlap, using both reaches the complete evidence ceiling.
If each source covers half the folders in full, independently, the two together recover 75% of eligible cases regardless of folder size.

## What would it take to restore 90%?

| Input | Independent file coverage required | Whole folder coverage required |
| --- | --- | --- |
| One recording | 98.91% | 90.00% |
| Whole session | 98.94% | 90.00% |
| New session | 97.12% | 90.00% |

## How much did the live sample cost?

Replaying a separate metadata probe reproduced the expected identity decisions for 8 of 8 query plans.
Each plan checked two target recordings.
We selected three pairs that shared an ID and one pair with different IDs.
The 13 live requests took 78–127 ms each with fresh HTTPS connections.
The recorded times exclude the one-second pauses between calls.

| Request plan | Pairs | Correct target IDs | Calls | Body bytes | Median live time per pair |
| --- | --- | --- | --- | --- | --- |
| One query per path | 4 | 8 / 8 | 8 | 23,698 | 181.9 ms |
| One query per folder | 4 | 8 / 8 | 5 | 62,179 | 104.3 ms |

We forced pagination on one folder query and tested another on a mixed folder containing more than the two target assets.
This small fixed-order sample does not estimate tail latency or archive coverage.
An archive lookup also needs a trusted local digest, which can be expensive to compute from scratch.

Start with verified local evidence.
If the cache getter opens an old file on a miss, count that operation as a local read.
Ask the user for the missing originals or clarification if evidence runs out or conflicts.
Use a matching archive record only when the earlier upload and content can be verified.

See the [methods](../../lookup/README.md), [coverage scenarios](sensitivity.csv), [coverage thresholds](thresholds.csv), [snapshot estimates](snapshot.csv) and [API measurements](api.csv).
