# Reproducing the December 15 CLI comparison

[Findings](README.md) · [Previous methods](../METHODS-v2.md) · [Pinned versions](results/provenance.json)

The follow-up keeps the earlier audit and its outputs intact.
The [input index](../data/index.json) covers 982 drafts on December 15, 2026.
The 639 with NWBs contribute 240,172 files.
The [original audit](../data/baseline.json) and [derived layouts](../data/provenance.json) retain their original pins.
We used the public API only to test selected current responses.

The two private CLI revisions share base `7ef60307792c08d32bf47cc1ea9f8bd4c56d1b18`.
Their binary diff hashes start with `071c8018` for the earlier proposal and `fe67bafa` for the revision with lookup.
[Staging](pin.py) checks the base, binary diff, runtime files, tracked test and untracked test before copying the necessary runtime files into a temporary export.
The CLI checkout stays untouched.
The comparison with the earlier proposal uses [its recorded outcomes](../results/experiments/provenance.json).
The CLI reference is the pinned 0.85.0 distribution.
Each measurement records code and input hashes against its own environment lock.
Fixture hashes identify a particular run because new NWBs receive fresh object IDs.

## Rebuild from saved evidence

Run from the worktree root.
The first command checks the earlier audit.
The second runs the new tests, verifies the saved measurements and checks the regenerated aggregate files byte for byte.
Both clean checks install the locked environment into temporary directories.
Once the locked packages are available, the analysis needs no private checkout, manifests or API calls.

```sh
pixi run --locked verify --clean
pixi run --locked python -m followup.verify --clean
pixi run --locked python -m followup.report --out scratch/comparison
```

The [verifier](verify.py) copies only analysis files, fixtures and tables into a fresh directory.
The [report](report.py) uses the retained observations as inputs.
It checks the previous per-draft predictions for the same scenarios and orderings.
The [summary](results/summary.json) combines the live experiments, Git checks and root batches.
Timings in the stored tables are measurements from the original runs.
Offline verification never retimes a simulated response as a network request.

## Repeat experiments with private inputs

Set `CLI` to the pinned local checkout and `DIR` to the retained manifest directory.
Choose a fresh output location per run.
The [main lock](../pixi.lock) supports the offline comparison.
The [CLI lock](../experiments/pixi.lock) and [annex lock](../experiments/annex/pixi.lock) isolate the other environments.
The commands below exercise independent paths through the analysis.

```sh
pixi run --locked --manifest-path experiments/pixi.toml python -m followup.trials --cli "$CLI" --out scratch/controls
pixi run --locked --manifest-path experiments/pixi.toml python -m followup.trials --cli "$CLI" --workflow returning-subjects --out scratch/returning
pixi run --locked --manifest-path experiments/pixi.toml python -m followup.native --cli "$CLI" --manifests "$DIR" --out scratch/native
pixi run --locked python -m followup.arrivals --cli "$CLI" --manifests "$DIR" --out scratch/arrivals
pixi run --locked --manifest-path experiments/pixi.toml python -m followup.growth --cli "$CLI" --manifests "$DIR" --out scratch/growth
pixi run --locked --manifest-path experiments/pixi.toml python -m followup.timing --cli "$CLI" --output scratch/timing
pixi run --locked --manifest-path experiments/pixi.toml python -m followup.io_cost --cli "$CLI" --out scratch/reads
pixi run --locked --manifest-path experiments/pixi.toml python -m followup.layouts --cli "$CLI" --out scratch/layouts.json
pixi run --locked --manifest-path experiments/pixi.toml python -m followup.mixed --cli "$CLI" --out scratch/mixed
pixi run --locked --manifest-path experiments/pixi.toml python -m followup.archive.run --cli "$CLI" --manifests "$DIR" --output scratch/replay
```

### What each comparison establishes

- The [workflow and cache tests](trials/README.md) run Click over real synthetic NWB files, compare the resulting file paths and hashes, and inspect failures.
  The [workflow rows](results/trials/scenarios.csv) retain variant orders, complete-input controls and hidden conflicts.
  Existing-layout inspection uses the CLI validators directly.
  The four workflows can run separately with `--workflow`.
- The [existing-layout and returning-subject replay](native.py) exercises the revised `_assign_labels` on the original spellings behind the layout tokens.
  It checks all NWB manifest hashes and counts, aligns file IDs, session IDs and filename entities with the frozen fixture and removes each holdout before calling the routine.
  It retains potentially matching and case-equivalent subject labels and their applicable sessions.
  One input represents a group with the same subject and held-out session.
  Callback keys are opaque and omit held files.
  A batch contains only known IDs in root subject folders.
- The [new-subject replay](arrivals.py) reproduces the frozen generated IDs and compares each first and later assignment with [the prior counts](../results/new-subjects/counts.csv).
  The [growth replay](growth.py) starts empty, excludes both sides of ordinary label collisions and compares incremental outcomes and a complete batch with [the earlier sequences](../results/new-dandisets/batches.csv).
  The synthetic CLI tests cover difficult growth sequences separately.
- The [timing harness](timing/README.md) pairs identical fixtures across three arms.
  The [local timing table](README.md#what-does-the-local-check-cost) reports median times for a hyphenated subject label.
  We timed the metadata reader alone in a running interpreter and the full command in fresh processes.
  Each fresh process included startup and copying.
  We used three runs per condition except at 100 files, where we used one.
  For the change with an empty cache we compared paired successful additions against the unchanged proposal at `7ef60307`.
  The [byte counter](io_cost.py) separately exercises eleven of the earlier benchmark cases across all four workflows.
  It skips the deferred plain-label test and the earlier generic broken-link simulation.
  Use `--workflow new-dandisets` to measure a single workflow.
  It counts the bytes that file objects returned to HDF5 on each earlier NWB, including repeated reads.
  Physical device traffic and cache storage traffic remain unknown.
  The [180 samples](results/io/reads.csv) prime incoming metadata, discard one warm-up pair per condition and measure five paired runs in a running interpreter with randomized flag order.
  These instrumented times have a different cache setup from the fresh-process measurements.

### Interpret the lookup scenarios

In the [per-draft decisions](results/native/decisions.csv), `release` is the earlier model for 0.85.0.
The three other columns use actual revised label assignment with different callbacks.
`none` supplies no omitted metadata, `readable` returns recorded IDs and `optimistic` returns the recorded fields only for earlier assets with one participant identifier and a valid SHA-256.
The routine tests the field or fields required for that label.
A recorded Participant identifier proxies for the NWB subject ID and an explicit Session identifier proxies for its session ID.
These fields cannot establish what the local getter, BIDS context, extensions or filename generation would have produced for every actual file.

The [repeat table](README.md#how-many-repeat-additions-remain-blocked) counts each scenario in the primary order only.
We also checked the revised CLI’s decisions against the earlier model with and without readable IDs.
The results agreed in all 56,848 comparisons across both orders.
The revision changes how the CLI obtains the IDs it needs.

The [callback counts](results/native/native.csv) cover the root batches and the primary trials that the release handled correctly but the previous proposal blocked for missing evidence.
They count calls to the modeled provider.
The order of paths can change how quickly a refusal occurs.
The [earlier reconciliation](../METHODS-v2.md#reconciliation-and-interpretation) explains how 3,401 candidate folders led to 3,402 newly blocked additions.
Reversing the ordering leaves the readable result unchanged.
It reduces optimistic recoveries from 3,392 to 3,390 for a recording and from 2,453 to 2,452 for a session.
Do not sum the orders.

The [availability table](results/availability.csv) models the incremental benefit of the actual flag when all paths are visible.
Let L be the chance that a path supplies trustworthy local evidence and D the conditional chance that an unresolved path is an eligible dropped link with an available, matching public record.
For a folder with `n` required paths, let `a` count records with the necessary archive fields.
If local availability is independent across files, the default succeeds with probability `L^n`.
Opting in gives `L^(n-a) × (L + (1-L) × D)^a`.
The folder scenario gives all paths the same local and dropped state.
A completely dropped folder then needs an eligible record for every path.

At L = 90% and D = 50%, independent availability restores about 1,958 of 3,402 recording cases locally and 2,416 with the flag, an additional 457 before rounding.
When whole folders share a state the corresponding numbers are 3,062 and 3,231, an additional 170 before rounding.
If all required records are readable, the flag adds nothing.
These are sensitivity calculations.
A visible invalid NWB cannot use the fallback and an invisible path never enters the check.

### How costs change with growth and batch size

The [workflow medians](results/reads.csv) separate work on earlier recordings from reading supplied inputs.
Checking five earlier files used 335,040 logical bytes cold with one incoming recording or five, and with 50 or 1,224 total existing paths.
Submitting five files together incurred five checks instead of five per incoming file.
A first ordinary subject needed none.
A deliberate conflict stopped after one check.
For a growing Dandiset, the first, second and later additions took 1.2, 9.2 and 45.5 ms respectively with incoming metadata primed and earlier paths uncached.
Priming the earlier paths reduced the latter two to 1.3 and 2.4 ms.
These are independent checkpoints on small fixtures.

## Optional live evidence

Only repeat these commands for a new acquisition.
Use a local checkout of public Dandiset 001203 at the [recorded commit](results/independent.json) for `REPO`.
It must already contain the expected dropped links.

```sh
pixi run --locked --manifest-path experiments/pixi.toml python -m followup.archive.run --cli "$CLI" --manifests "$DIR" --live --output scratch/live
pixi run --locked --manifest-path experiments/pixi.toml python -m followup.independent --cli "$CLI" --manifests "$DIR" --repo "$REPO" --live --output scratch/independent.json
pixi run --locked --manifest-path experiments/annex/pixi.toml python -m followup.keys --manifests "$DIR" --output scratch/keys.json
```

The [first experiment](archive/README.md) limits requests to selected public paths.
The 13 GETs returned 18,508 transferred body bytes over 13 pages with zero retries.
Exact paths, SHA-256 and recorded participants agreed throughout, and all five responses with comparable session IDs agreed.
The [second experiment](independent.py) checked all 83 dropped SHA256E links in the local checkout against Git and the snapshot, then copied one link verbatim into scratch for a positive and a conflicting addition.
Each GET returned 3,904 decoded bytes.
The [combined times](results/live.csv) subtract intentional pauses.
Successful additions include a copy that default refusals skipped.
The experiments used different incoming cache states.
Each pair ran once, so latency estimates are descriptive.

[Git inspection](keys.py) fetched pinned trees and symlink blobs only.
The nine deliberately selected public repositories include the six from the first experiment and three with digest gaps.
Of 3,605 frozen NWB paths, 3,577 had a corresponding SHA256E link.
The snapshot agreed on digest and size for 3,536.
Another 41 lacked a snapshot digest and 28 paths in 000246 were missing in the pinned Git tree.
No available pair contradicted the stored digest or size.
This sample cannot establish archive-wide coverage.

The [layout tests](layouts.py) created actual private git-annex repositories with a normal or separate Git directory.
In [both tested layouts](results/layouts.json), simulated responses succeeded with dropped SHA256E and SHA256 links.
SHA512E and MD5E stopped without a request.
Only the observed symlink structure is covered.
The CLI requires a target under the resolved `.git/annex/objects` directory and a key matching its parent.
The archive must return one exact path with matching metadata path and digest in the specified public draft.
The command stops on further pages or incomplete or conflicting required evidence.
The [offline negative controls](results/archive/README.md) also cover timeout, missing upload, forbidden access, duplicates, redirects and changed content.
