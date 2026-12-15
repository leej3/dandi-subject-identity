# CLI controls and persistent cache tests, version 1

The [measurements](../results/experiments/README.md) test when an actual invocation groups or refuses files and whether a later process can reuse the first invocation’s cached metadata.
They use synthetic recordings only.

## Reproduce or inspect the measurements

From the root, the following commands check the saved observations and rebuild their interpretation offline.
They use the standard library and the root Pixi environment.

```sh
pixi run --locked python -m experiments.check
pixi run --locked python -m experiments.check --report
```

To repeat the measurements, set `CLI` to the local checkout of the pinned uncommitted proposal.
Use a filesystem that supports symlinks and hard links.
The [CLI lock](pixi.lock) targets Linux x86-64 and macOS arm64, and the [annex fixture lock](annex/pixi.lock) requires macOS 14 or later on Apple Silicon.
The recorded run used case-sensitive storage on Apple Silicon.

```sh
pixi run --locked validate-cli --cli "$CLI"
pixi run --locked python -m experiments.check --report
pixi run --locked validate-cli --cli "$CLI" --case same-session-modality
pixi run --locked python -m experiments.check --tables scratch/cli-subset --report
```

The first command replaces the measured CSV files and run record.
Pass `--out scratch/trial` to retain a separate run.
A case subset restricts the main CLI trials and writes to `scratch/cli-subset` by default.
The cache and default naming controls run in either case.

The [remote check](revisions.json) records the latest stable tag and [PR #1981](https://github.com/dandi/dandi-cli/pull/1981) head seen on December 15.
An optional `pixi run --locked python experiments/revisions.py` prints current refs without changing the pins.
[Staging](support.py) checks the 0.85.0 wheel revision, PR base, full binary Git diff digest and untracked test digest.
It exports the PR package to scratch and overlays only the changed organizer in a second copy.
The [run record](../results/experiments/provenance.json) identifies these inputs and records hashes of code, environments, synthetic files and measured tables.
A rerun uses new PyNWB object UUIDs, so compare decisions and placement instead of expecting identical NWB bytes.

## What counts as a successful addition?

[Cases](cases.py) specify the old folder spelling and original subject and session IDs, incoming IDs and expected placement before running.
The two Dandiset patterns use invented values with matching punctuation.
All controls receive the same NWB bytes.
The [worker](worker.py) invokes the actual Click `organize` command with one job and copy mode.
It checks exit status, the specific refusal, placement by file digest and preservation of earlier paths and contents.
A refusal must leave the set of NWB files unchanged.
`placement` gives the folder label for each incoming file in input order, excluding the `sub-` prefix.
One trial has a literal comma in a single label.
Case-sensitive storage permits two distinct directories differing only in case.

The main comparison requires `--required-field=session_id` to avoid unrelated destination conflicts.
A `-full` case supplies every old path alongside the incoming files.
The released CLI can then copy a prior recording again under a different spelling.
The two `-modality` trials add a SpatialSeries to the second recording, requiring the CLI to create a distinct `_behavior.nwb` file within the same session.
[Default naming controls](../results/experiments/defaults.csv) omit the required field and compare two separate invocations with one batch.
They report the final exit status, number of files and number bearing session labels.

## What qualifies as a cache hit?

The first process organizes one recording using copy, move, symlink or hardlink mode.
A separate automatic-mode trial records the mode chosen here.
Each trial uses a unique path under a private scratch home.
The scripts allow 30 ms for the cache’s 10 ms recent-change guard before reading newly created fixtures for priming.
A second Python process probes the organized path, invokes the CLI with only the incoming recording and then calls the normal metadata getter.

- A hit requires an entry for the current file fingerprint, path and software tokens with no NWB open.
  The pinned [probe](support.py) uses private fscacher and joblib interfaces on the experiment’s own trusted cache.
  A matching entry is evidence of identity only if the original ID agrees.
  The [shared resolver](../lookup/__init__.py) checks that condition.
- The cache fingerprint uses the resolved path and file statistics.
  A symlink can preserve the path used when the source was read.
  File statistics do not prove content identity.
  A changed-file trial replaces the earlier content after priming.
  A separate trial primes a different original ID and tests for a conflict.
- The cold case has a real local file with no entry.
  The [private annex fixture](annex/missing.py) creates a real link without local content using the synthetic file’s key.
  The partial cases omit the whole folder or leave it empty.
  An omitted folder cannot reveal an unseen conflicting recording.
- The transfer trial primes the released CLI’s cache and runs the proposal against those same paths and cache.
  The Git export reports `0+unknown` and uses version token `0`, while the wheel uses `0.85.0`.
  The observed misses demonstrate sensitivity to version tokens.
  They cannot predict reuse for a future release.

Python audit hooks count NWB open attempts and block socket connections and DNS requests in the CLI workers.
A separate counter tracks h5py file construction.
The same read can appear in both counters, and an unavailable path can fail before h5py runs.
The measurements cover one synthetic trial per condition and mode, with no estimate of how often users choose a given mode or retain their cache.
