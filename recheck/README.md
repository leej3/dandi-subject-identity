# What improved when the organizer started priming the cache?

**The first repeat after a large import improved most.** After copying 100 recordings, the next addition took 0.83 s in a fresh process, down from 1.70 s.
In a separate 52-addition sequence, the revised CLI never reopened an earlier NWB.
The legacy session check also caught a class of conflicts the previous CLI missed.
An incomplete destination and stale supplied metadata can still cause different recorded IDs to share a folder.

This December 16 rerun compares the [December 15 lookup revision](../followup/README.md) at `3cac2f91` with the [pinned working tree](revision.json).
The result concerns identifiers recorded in files.
It cannot identify individual animals or estimate the frequency of interrupted uploads.
[Methods and rerun commands](METHODS.md) · [Saved measurements](results/) · [Offline verification](report.py)

## Repeated additions

I ran each version on identical synthetic NWBs, retaining the private cache between commands.
Each row starts with one real copy operation for the indicated batch, then adds one file at a time.
Each invocation launched a fresh Python process.
Values are medians of three paired runs, in milliseconds.
Arrows go from the previous CLI to the revision.

| Initial batch | First repeat including startup | First repeat inside the CLI | Second repeat inside the CLI | Initial batch inside the CLI |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 750 → 721 | 28 → 20 | 29 → 22 | 20 → 20 |
| 5 | 771 → 766 | 62 → 22 | 30 → 22 | 55 → 63 |
| 43 | 1,157 → 846 | 382 → 31 | 42 → 32 | 416 → 454 |
| 100 | 1,700 → 834 | 907 → 42 | 49 → 41 | 971 → 1,026 |

[Fresh-process measurements](results/summary/fresh.csv) include a plain-label control.
The first repeat after 100 files went from 100 earlier NWBs read to zero.
The previous CLI cached those 100 reads, so on the second repeat it had only the newest file left to read.
The revision pays some of that cost up front.
Priming took about 61 ms for the 100-file batch and about 1 ms for a single file.
The plain control needed no earlier-file checks and showed about 1 ms of extra command time per addition.
Small differences in process time are sensitive to startup noise.

**One new recording a week.** I organized one file and then made 52 separate Click calls in the same interpreter, with a new session each time.
[Five paired sequences](results/summary/weekly.csv) produced these results for the 52 additions, excluding the initial file.

| Measure | Previous | Revised |
| --- | ---: | ---: |
| Median total command time | 1.211 s | 0.753 s |
| Median per addition | 22.7 ms | 15.0 ms |
| 95th percentile per addition | 29.0 ms | 27.1 ms |
| Median at week 53 | 26.2 ms | 17.2 ms |
| Prior-file cache hits out of 1,378 checks per sequence | 1,326 | 1,378 |
| Earlier files read / file opens per sequence | 52 / 208 | 0 / 0 |

That is a **38% reduction in total command time** inside a running interpreter.
The CLI still checks every earlier recording, so the number of checks grows with the folder.
In separate fresh-process controls, all four normal transfer modes reused cached metadata, up from symlink alone.
Changed files invalidated the cache.
See [transfer controls](controls/results/cache.csv).

**Existing folders still have a cold start.** The revision cannot retroactively prime a previous import.
With 100 readable files in an older hyphenated folder, the revised command took 835 ms cold and 24 ms warm in a running interpreter.
The previous command took 840 and 23 ms.
For 43 files the revised times were 367 and 16 ms.
These [legacy-folder tests](results/summary/legacy.csv) exclude live network traffic.

## Results from the four workflows

[The actual command tests](controls/README.md) used small, real synthetic NWBs.
The larger replay called each CLI's label routine with metadata derived from the frozen December 15 manifests.
The latter measures assignment decisions under explicit evidence assumptions.
It does not reconstruct original NWB contents or historical cache availability.

| Workflow | Result with readable evidence |
| --- | --- |
| [Existing layouts](results/native/native.csv) | The same 5 of 618 eligible whole-layout batches stopped. On five synthetic files, the validators left every file in place and gave four naming hints and one ID warning. |
| [Returning subjects](results/summary/outcomes.csv) | Correct reuse was unchanged in the original holdouts. Both modes now reject the legacy hyphenated session conflict. |
| [New subjects](results/summary/additions.csv) | All 637 ordinary first additions stayed separate and all 637 later additions reused their folder. The CLI refused all 231 legacy and 237 plus collisions. Of 441 capitalization challenges, 253 stopped and 188 stayed separate. |
| [New Dandisets](results/growth/batches.csv) | All 637 ordinary sequences agreed with batch placement in both orders. All 21,337 subjects got the correct folder for the repeat and the new session in the primary order. |

The original [new-subject](results/arrivals/arrivals.csv) and [growth](results/growth/paired.csv) tables exactly match the previous run.
In the 281 alternative histories of mixed layouts, both revisions refused 77 cases and separated 204.
Neither grouped different IDs.
The earlier release grouped five.
The original synthetic controls also reused all nine matching ambiguous labels and refused all eleven different-ID and two mixed cases in both modes.

### Remaining blocks and splits

These are primary-order results with all earlier IDs readable.
A split places the same ID in a different folder.
A blocked addition stops without placement.
The scenarios overlap, so adding their denominators would count subjects more than once.

| Trial | Eligible | Correct reuse | Split | Blocked | Joined another ID |
| --- | ---: | ---: | ---: | ---: | ---: |
| Recording holdout | 10,538 | 10,491 | 43 | 4 | 0 |
| Whole-session holdout | 7,420 | 7,416 | 3 | 1 | 0 |
| New session | 20,651 | 20,360 | 282 | 9 | 0 |

**What the legacy fix buys.** With no usable prior metadata, recording holdouts blocked rose from 3,441 to 4,037.
The additional 596 cases span 23 drafts.
Every one was a valid repeat when the earlier IDs were available.
I then deliberately changed one character of each incoming session ID while preserving both filename spellings.
The [previous routine](results/sessions/prior.csv) wrongly reused the session in all 596 tests.
The [revised routine](results/sessions/proposal.csv) refused all 596.
This stress test measures protection against a constructed collision.
None of the 596 original recordings had that injected conflict.

Reversing the holdout order added 588 blocks without evidence.
With optimistic snapshot evidence, the primary results stayed unchanged and four reversed recording holdouts became blocked.
With readable evidence, the decisions were unchanged in both orders.

## Remaining false reuses

- **Missing paths.** In the two original untracked omissions, the default command accepted a first wrong reuse and extended one already mixed folder when judged against the restored tree.
  With a complete simulated draft, lookup warned once per run and stopped both.
  Both modes stopped indexed Git omissions before HTTP.
  When Git was unavailable the command warned and continued.
  A successful empty draft listing or a different version of an omitted recording can still conceal a conflict.
  See [omission controls](controls/results/omissions.csv).
- **Stale supplied metadata.** An old JSON Lines export identified a file as `A_B` after its contents changed to `A-B`.
  Both modes trusted the export and placed another `A_B` recording in that folder.
  The [previous CLI](results/prior_edge.csv) failed on JSON input before checking either version.
  This newly reachable failure is independent of cache invalidation.
- **Dotted subject prefix.** Both revisions missed the session label in `sub-A.B_ses-D+1.nwb`.
  With another modality the filenames differed, allowing `D_1` and `D-1` to share the label.
  The [snapshot scan](results/sessions/coverage.csv) found 36 direct NWBs with a dot before a session entity, all in one draft.
  None also had punctuation in the session label.
- A readable local file takes precedence when the draft has a different recording at the same path.
  The local decision does not establish whether a later upload would reconcile safely.
  A deliberately misfiled plain subject still allowed wrong reuse in a separate control.
  Plain-subject verification remains deferred to Kata v1cm.

The [17 additional paired tests](edge/README.md) deliberately stress these conditions.
They are separate from the four workflow denominators.
The timing runs required a session label.
With default filename selection, two otherwise valid additions still targeted the same filename and stopped in [both naming controls](controls/results/defaults.csv).

## What changed for the archive?

[Ten live pairs](results/summary/live.csv) across seven public drafts retained all five matches and five refusals.
Each revised flag invocation made one GET, down from 15 total GETs to 10, with no retries.
The default made zero GETs and refused all ten dropped-link additions.
The opt-in command also checks an ambiguous subject when the local files are readable.

The three successful multi-link tests went from seven requests to three and from 765 to 421 ms in total.
Across all ten tests, decoded response bodies grew from 47,251 to 318,129 bytes.
For one conflict the search returned 55 assets in place of a single path.
Median successful command time fell from 199 to 128 ms, while median refusal time rose from 96 to 130 ms.
These single live observations were collected on different days and include differences in Git inventory and network conditions.
They are too few for a general latency estimate.

In [offline tests on real annex links](results/mixed/trials.csv), successful checks of 5, 43 and 100 dropped files went from 5, 43 and 100 simulated GETs to one each.
Both first and last conflicts stopped.
A multi-page response still needs one request per page.
The [snapshot replay](results/replay/trials.csv) and [live calls](results/live/trials.csv) are separate.

**Recommendation.** Keep priming, the legacy checks and opt-in lookup.
For regular additions use a complete, readable copy of the original Dandiset.
I would address stale supplied IDs first, then parse the final extension without dropping later filename entities.
Measure total response bytes alongside request counts when tuning archive queries.
