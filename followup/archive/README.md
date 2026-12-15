# Dropped recordings and the public draft API

[See the paired CLI results](../results/archive/README.md).
The question is whether `--archive-lookup` lets a returning subject or session reuse the right label when earlier files are present only as git-annex links.
For these ambiguous labels, the command should refuse a mismatch or an incomplete answer before writing.

## Recheck the saved evidence offline

Run from the audit worktree root.

```sh
pixi run --locked python -m followup.archive.check
pixi run --locked python -m unittest discover -s followup/archive
```

[The check](check.py) validates hashes, replays decisions from the recorded equality checks and regenerates the report in memory.
[Regression tests](test_archive.py) also remove required responses, alter evidence and check that a matching participant cannot settle a conflicting session.
These steps need neither raw paths nor the private CLI revision.

## Run the command again

Set `CLI` to the local checkout containing [the pinned revision](../pin.py).
Set `DIR` to the privately retained December 15 manifests for the second command.
Use new output directories for new runs.

```sh
pixi run --locked --manifest-path experiments/pixi.toml python -m followup.archive.run \
  --cli "$CLI" --output scratch/dropped-synthetic
pixi run --locked --manifest-path experiments/pixi.toml python -m followup.archive.run \
  --cli "$CLI" --manifests "$DIR" --output scratch/dropped-snapshot
```

The first command exercises the synthetic controls.
The second adds eight cases, with simulated HTTP responses built from the verified manifests.
To query the current public API, append `--live` to the second command and choose a fresh output directory.
Only that mode sends paths to DANDI.
Changes to the current drafts can cause the agreement checks to fail.
The recorded results stay separate.

## What the experiment checks

[The fixture builder](fixtures.py) checks manifest hashes and counts against [the frozen inventory](../../data/index.json).
It uses small subsets of six drafts.

- Three repeats use all NWB files in 001460, 001706 and 001092.
- In 000246 and 001250, it selects the first two different recorded IDs in a shared folder.
  Each incoming ID conflicts with one earlier recording.
  The mixed case keeps both earlier recordings from 001250 and repeats the first ID.
- In 001538, it selects one recording with an ambiguous session label and a filename that leaves room for a distinct addition.
  One incoming recording repeats that session ID.
  Another changes its punctuation without changing the resulting label.

[The git-annex setup](annex.py) uses the locked [annex environment](../../experiments/annex/pixi.toml).
Each disposable repository has `annex.private=true` before initialization.
For public recordings, `git annex fromkey` creates absent-content links using the manifest size and SHA-256.
This deliberately gives the CLI a key matching the recorded archive metadata.
No public NWB payload was fetched or independently hashed.
The separate synthetic control instead adds an actual local NWB file to git-annex, compares the resulting key with a SHA-256 computed directly from its bytes, then drops that content.

[The runner](run.py) creates fresh synthetic incoming NWBs and checks their IDs with both PyNWB and the staged CLI metadata getter.
It gives the real Click command a fresh copy of the incoming bytes each time.
Both runs use `-J 1 -f copy --required-field=session_id` with the same earlier links and Dandiset number.
The default goes first.
Only the second run adds `--archive-lookup`.
Each trial compares link targets and verifies file placement and content before discarding any new scratch copy.

The synthetic controls replace only the HTTP response or raise a timeout.
They cover a match, a changed digest, repeated or missing participants, a different recorded ID, inconsistent paths, a prefix-only result, duplicate results, a second page, an absent asset, an unavailable draft (404), denied access (403), a redirect (302) and offline operation.
A public draft can exist without a published version.
The 404 control covers an unavailable draft endpoint.

## Measurement limits

[The request monitor](observe.py) allows live GETs only for the selected public paths at the expected Dandiset draft endpoint.
It checks the query arguments and timeout, disables access during offline controls and records socket connections.
It permits at most 13 live GETs, spaced at least 1.01 seconds apart.
The [request table](../results/archive/requests.csv) records elapsed time, HTTP status, page and retry counts, response hashes, decoded bytes and transferred body bytes without headers.
Status zero indicates a simulated timeout.
Blank session comparisons mean the manifest had no session ID to compare.

[Trial times](../results/archive/trials.csv) include the full Click invocation, file operations and instrumentation within a running interpreter.
`wall_ms` includes the rate limiter and `net_of_pause_ms` subtracts its measured pauses.
Network path, upstream caching and storage cache state were uncontrolled.
We ran each case once per setting.
The mixed case can stop after one or two requests because file iteration order can vary.
PyNWB also assigns fresh object identifiers, so generated file hashes can change between runs.
The selected cases cannot estimate the frequency of an earlier upload, a matching key, a cache hit or a conflict.
