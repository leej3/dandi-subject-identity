# Did the two identity fixes change other decisions or slow down additions?

**Both failures now stop before an incorrect placement.** The four workflows produced the same placements, splits and refusals as before.
For 52 successive NWB additions, median total command time changed from 754 to 755 ms.
Verifying a supplied JSON export has a separate cost.
With 101 records it added 15 ms with a warm metadata cache and 833 ms with an empty one.

This December 16 comparison uses the [previous working tree](../recheck/revision.json) and the [revised working tree](revision.json) at the same CLI base, `3cac2f91`.
The respective diff hashes begin with `ee21d7e9` and `92bb2df0`.
The [previous report](../recheck/README.md) measures the gains from cache priming and the legacy session check.
This run isolates the two subsequent fixes.

## Direct tests of both failures

I ran the organizer on real synthetic NWBs using the [same 17 scenarios](../recheck/edge/README.md) with archive lookup off and on.
[Four of 34 outcomes changed](results/summary/resolved.csv), exactly the two cases below in both modes.
Each refused addition left the original recording intact and added no file.

- An old JSON Lines export identified a recording as `A_B` after its ID changed to `A-B`.
  The organizer used to group it with another `A_B` file.
  It now checks subject, session, tissue sample, slice and cell IDs on each retained export row against current NWB metadata, including incoming files.
  A mismatch or unreadable file stops the command before it creates the destination or queries the draft.
  The error tells the user how to regenerate the export.
  The check covers identifiers only.
- In `sub-A.B_ses-D+1.nwb`, the first dot used to hide the session label.
  The parser now strips only the final `.nwb`, preserving dots within labels and all later entities.
  It catches the conflict between `D_1` and `D-1` even when different modalities give the recordings distinct filenames.

The [larger synthetic suite](results/controls/) also preserved every decision in 300 Click calls, including setup, with 106 refusals and 129 simulated requests.
In [five refused calls](results/summary/refusal_order.csv), a different order of checking two files changed the number of HDF5 opens by four, equivalent to one metadata read.

**Remaining false reuses.** In the [17 scenarios](results/edge/cases.csv), five incomplete-layout cases still grouped different IDs by default.
With lookup enabled, two of those still did so when the draft lacked the missing recording or listed another version of it.
A Git-tracked omission stopped in both modes.
One deliberately misfiled plain subject also grouped different IDs in both modes.
Checking plain subject folders remains outside this comparison.
These tests demonstrate failure modes and cannot estimate their frequency.

## Four workflows

The [manifest replay](manifest/README.md) verified all 982 frozen December 15 manifests and used each CLI's actual filename parser and label assignment with modeled evidence.
No original NWBs were downloaded.
[36 of 240,172 filenames](manifest/results/summary/parsing.csv) regained session labels, all in Dandiset 000288.
None of the 36 had a conflicting session in the replay.
The [seven outcome tables](manifest/results/capture.json) matched the previous results byte for byte.

| Workflow | Result with prior IDs available |
| --- | --- |
| Existing layouts | The same 5 of 618 eligible batches stopped. Of 281 mixed histories, 77 stopped and 204 separated the IDs. |
| Returning subjects | No holdout or new session joined a different recorded ID. All 596 deliberately conflicting legacy sessions still stopped. |
| New subjects | All 637 ordinary first additions stayed separate and all 637 repeats reused the folder. All 231 legacy and 237 plus spelling conflicts stopped. |
| New Dandisets | Incremental and batch placement agreed in 637 of 637 sequences in both orders, covering 21,337 subjects. |

The [returning-subject trials](manifest/results/summary/paired.csv) below use the primary order with readable evidence.
A split puts the same ID into another folder.
A block leaves the incoming recording unplaced.
The trials overlap and measure recorded IDs, not biological identity.

| Trial | Eligible | Correct reuse | Split | Blocked |
| --- | ---: | ---: | ---: | ---: |
| One recording held out | 10,538 | 10,491 | 43 | 4 |
| Whole session held out | 7,420 | 7,416 | 3 | 1 |
| New session | 20,651 | 20,360 | 282 | 9 |

## Repeated additions and JSON verification

The [timing runs](results/weekly/additions.csv) used the same small synthetic files for both revisions on an [Apple M4](results/weekly/machine.json).
I randomized run order within each pair, used one worker in copy mode, required the session label and kept a separate cache for each chain.
Archive lookup was off.
Medians below are in milliseconds.

| 52 additions in one running interpreter | Before | After |
| --- | ---: | ---: |
| Total command time, median of five chains | 754.0 | 755.5 |
| Median individual addition | 14.3 | 15.0 |
| 95th percentile | 20.1 | 19.5 |
| Earlier-file cache hits per chain | 1,378 | 1,378 |
| Earlier-file opens per chain | 0 | 0 |

The [totals](results/summary/paired_chains.csv) exclude the initial recording.
The difference between medians was +0.19%.
The median change within matched pairs was −5.6 ms, with individual changes from −64 to +219 ms.
Neither difference establishes a speed change.
The organizer still consults each earlier recording's cache entry.

| Initial copies | First addition including startup | Inside the command |
| ---: | ---: | ---: |
| 1 | 750 → 741 | 20.6 → 20.1 |
| 5 | 811 → 809 | 22.3 → 22.9 |
| 43 | 905 → 950 | 34.6 → 38.1 |
| 100 | 929 → 933 | 47.7 → 49.8 |

Each [fresh-process cell](results/summary/fresh.csv) uses five paired runs.
The largest shift was at 43 files, where paired process times changed by −35 to +141 ms.
Process times include Python startup and instrumentation.
Some other computation ran concurrently.
These small samples can miss modest changes.

**A cold export now incurs a real cost.** The [separate cold and warm runs](results/summary/evidence.csv) timed three pairs per condition in running interpreters.
The cold condition cleared the metadata cache.
The warm condition populated it before timing.
The export contains all earlier files and one incoming file.
The NWB control supplies only the incoming file and checks a legacy folder.

| Input | Cold before → after | Warm before → after |
| --- | ---: | ---: |
| 6 JSON records | 2.0 → 52.1 | 1.6 → 2.7 |
| 44 JSON records | 4.0 → 372.2 | 4.2 → 9.7 |
| 101 JSON records | 7.8 → 841.0 | 7.9 → 22.8 |
| One NWB with 100 earlier files | 822.9 → 838.0 | 25.3 → 24.6 |

The old JSON path trusted the supplied IDs without opening the source files.
The new path uses the ordinary cached NWB metadata reader on every retained row.
Each miss reads an NWB, so results depend on the files and storage.
All 144 trials checked the copied file and original contents by SHA-256.
The [raw observations](results/evidence/cost.csv) include a separate simulated opt-in NWB control.

## Public archive

Default mode made no requests and refused all ten additions involving dropped content in the public sample.
With `--archive-lookup`, [ten live checks](results/summary/live.csv) returned the same five matches and five refusals, one GET each, no retries and the same decoded response sizes.
These are single observations per case and include network variation.
[Snapshot replay](results/replay/trials.csv) used simulated responses.
In [separate annex tests](results/mixed/trials.csv), a single simulated page covered 5, 43 or 100 dropped links.
Conflicts in the first or last link still stopped the command.
The [earlier methods](../recheck/METHODS.md) explain the independently sourced links in 001203 and the limits of snapshot-derived evidence.

## Verify or rerun

From the audit worktree root, verify the [saved hashes](provenance.json), synthetic outcomes and regenerated summaries offline.
The second command writes another copy of the comparison tables to an unused location.
Neither command needs the CLI, private manifests or live API.

```sh
pixi run --locked python -m regression.report
pixi run --locked python -m regression.report --out scratch/new-summary
```

To repeat the measurements, set `CLI` to the pinned checkout, `DIR` to the retained December 15 manifests and `REPO` to the 001203 Git checkout at `709e791c1c205a1736cb0d8964a5693f21531145`.
[Staging](pin.py) verifies the revised checkout and the five pre-fix runtime files in `scratch/pre-fixes` or `$BEFORE`.
Run the following commands from the audit root, keeping each new capture separate.

```bash
set -eu
export PYTHONHASHSEED=0 DANDI_NO_ET=1
mkdir -p scratch
OUT=$(mktemp -d "$PWD/scratch/regression.XXXXXXXX")
experiment() {
    local module="$1"
    shift
    pixi run --locked --manifest-path experiments/pixi.toml python -m "regression.$module" "$@"
}
experiment run controls --cli "$CLI" --out "$OUT/controls"
experiment edge --cli "$CLI" --out "$OUT/edge"
experiment run weekly --reps 5 --cli "$CLI" --out "$OUT/weekly"
experiment evidence --cli "$CLI" --out "$OUT/evidence"
experiment run archive --cli "$CLI" --out "$OUT/mixed"
experiment run archive --cli "$CLI" --public --manifests "$DIR" --repo "$REPO" --out "$OUT/replay"
experiment manifest --cli "$CLI" --manifests "$DIR" --out "$OUT/manifest"
pixi run --locked python -m regression.manifest.report --out "$OUT/manifest"
pixi run --locked python -m regression.manifest --verify --out "$OUT/manifest"
```

Only the optional live command contacts the public drafts.
It can stop if a draft has changed since the snapshot.

```bash
experiment run archive --cli "$CLI" --public --manifests "$DIR" --repo "$REPO" --live --out "$OUT/live"
```
