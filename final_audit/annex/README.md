# Adding recordings after git-annex drops local files

This experiment measures how long `dandi organize` takes to check earlier recordings and whether it can still verify participant and session IDs offline after `git annex drop` leaves only links to the files.

These timings measure ID checks before the organizer required a complete list of paths for ambiguous additions.
See the [52-session test](../inventory_cost/README.md) for the effects of that requirement on repeated additions.

## When can you continue offline?

**All 24 matching additions succeeded after the earlier files were dropped.** The revised organizer verified 894 sets of IDs from its local cache across these additions.
It never reopened an earlier file or requested the archive.
In separate tests it blocked both a participant ID conflict and a session ID conflict after the drop.

The earlier CLI blocked all 12 matching additions to `sub-M+1`, an ambiguous label that can represent either `M_1` or `M-1`.
It accepted all 12 additions to `sub-M1`, a plain label made up of letters and digits, without reading any earlier IDs.
The revised CLI checked both kinds of folders.

To make the IDs available offline, **read each recording through its locked git-annex link before dropping the file**.
See the [cache lifecycle tests](../lifecycle/README.md) for how to do this before dropping files.
An empty or disabled cache blocked additions to the ambiguous folder in the offline tests.

## How much time do the checks add?

The first check of a plain folder with 100 earlier recordings took 1.397 seconds more command time than the earlier CLI.
With cached IDs, the extra time was 80 ms while the files were readable and 47 ms after they were dropped.
For each earlier file, the revised CLI extracted metadata once and read the full file once to check its SHA-256 digest.
Our files were just 17,224 bytes each.
The additional checksum work scales with the total size of the recordings.

In a growing folder with one dropped file, **52 successive additions took a median of 1.952 seconds** of command time across four runs of `756c0685`.
Each run used one Python process.
The organizer still checked every earlier recording on each addition.
It found cached IDs for the dropped link 52 times.
The other 1,326 checks used the cache keyed by the paths and file attributes of readable copies.
It reopened none of those recordings.

The table gives median times for the revised CLI across three trials per cell.
Each cell shows **fresh process / command** in milliseconds.
The first figure includes interpreter startup and measurement code.
The second covers the Click command alone.
**Cold** means an empty cache and readable files.
**Warm** means the same files after the first check.
**Dropped** means only the links and cache remain.

| Label | Earlier files | Cold | Warm | Dropped |
| --- | ---: | ---: | ---: | ---: |
| Ambiguous | 1 | 2,460 / 100 | 1,727 / 81 | 1,998 / 70 |
| Ambiguous | 5 | 2,599 / 201 | 1,939 / 79 | 1,795 / 73 |
| Ambiguous | 43 | 3,304 / 1,120 | 2,020 / 141 | 1,961 / 119 |
| Ambiguous | 100 | 4,134 / 2,259 | 1,528 / 192 | 1,454 / 128 |
| Plain | 1 | 1,833 / 77 | 1,329 / 52 | 1,311 / 50 |
| Plain | 5 | 1,033 / 81 | 742 / 31 | 782 / 33 |
| Plain | 43 | 1,633 / 602 | 1,175 / 71 | 926 / 53 |
| Plain | 100 | 2,664 / 1,425 | 1,081 / 111 | 1,057 / 91 |

The two label types ran at different times on a shared machine.
Startup time varied enough that comparing speeds across label types would be misleading.

## What if the draft disagrees?

With `--archive-lookup`, the revised organizer refused an addition when the draft and local cache listed different participant IDs for the same path and SHA-256 digest.
The intermediate version that introduced the cache had accepted this case.

With no local IDs, a matching draft record allowed an addition.
A different participant ID or incorrect digest blocked it.
A subsequent offline attempt still failed because the archive result did not populate the local cache.
Each of the five opt-in tests requested one draft listing, including when IDs were available locally.
These tests used simulated responses and blocked network connections.
See the [audit overview](../README.md) for results from selected live public draft requests.

## Did later fixes change the results?

The [regression run](regression/observations.csv) on `756c0685` repeated all four folder sizes and both label types once, along with the controls and growing folder.
All 89 calls matched the first trial of `82601b3b` in decisions, reads, cache hits and request counts.

The first two runs of 52 additions took 1.321 seconds on `82601b3b` and 3.199 seconds on `756c0685`.
To check for a slowdown, [growth.py](growth.py) ran the same sequence four more times per revision, alternating which ran first.
The [paired runs](growth.json) showed no slowdown.
The medians were 2.048 and 1.952 seconds respectively.
Every run used both caches and reopened no earlier files.

## Methods and data

[measure.py](measure.py) alternated the [earlier CLI](baseline/observations.csv) (`89499b0c`) and [revised CLI](final/observations.csv) (`82601b3b`) on identical files.
For the 100-file comparison, we report the median of the three differences within pairs.
The [cache revision](cache/observations.csv) (`93cb66ee`) ran separately.
Each `capture.json` gives full commits, versions and checksums.

Each trial used an isolated cache and a private repository with no remotes.
The test set `annex.private=true` before initialization, then verified the SHA256E keys against the original files.
The organizer copied one recording per stage using one job and a required session field.
The test checked each destination and its contents, then removed the copy to keep the folder size fixed except in the growing folder.
Two session IDs, `D_1` and `D-1`, shared label `ses-D+1` but had distinct filenames.

[worker.py](worker.py) counted earlier file opens, HDF5 opens, metadata extractions and SHA-256 calculations.
Checksum bytes sum the input file sizes.
A hit required the expected IDs without fresh extraction.
`process_ns` covers worker startup through shutdown and `command_ns` covers the Click invocation.
Both exclude repository setup, drops and verification.

## Reproduce

From the audit root, set `CLI` to a checkout with the tested commits and a working `.venv` with fscacher 0.5.0.
Use fresh output paths.
The [locked Pixi environment](../../experiments/annex/pixi.toml) supplies Git and git-annex.

```sh
measure_annex() {
    pixi run --locked --manifest-path experiments/annex/pixi.toml \
        python final_audit/annex/measure.py --cli "$CLI" --controls "$@"
}
measure_annex --ref 93cb66ee --reps 3 --out scratch/annex-cache
measure_annex --ref 82601b3b --reps 3 --plain --with-baseline --out scratch/annex-pair
measure_annex --ref 756c0685 --plain --out scratch/annex-regression
pixi run --locked --manifest-path experiments/annex/pixi.toml \
    python final_audit/annex/growth.py --cli "$CLI" --out scratch/annex-growth.json
python3 final_audit/annex/verify.py scratch/annex-cache \
    scratch/annex-pair/baseline scratch/annex-pair/final scratch/annex-regression
```

Use `python3 final_audit/annex/verify.py` to check the saved observations and recalculate the summaries without running the CLI.
