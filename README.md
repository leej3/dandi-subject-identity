# When can DANDI reuse a subject folder?

**[Latest results from the CLI with metadata lookup](followup/README.md)**

The organizer reused the correct folder in all nine repeat tests and stopped all eleven tests with different IDs.
In ten live tests with unavailable recordings, opt-in archive lookup accepted five matches and rejected five conflicts.
Each request took a median of 92 ms.
The CLI checks one path per request, so a folder with many unavailable recordings can take several seconds.
[Recreate the two CLI revisions](CLI-REVISIONS.md) or [inspect the live results](followup/results/live.csv).

## What happens when only the input metadata is available?

**Keep existing names and check the original ID before reusing an occupied folder.** In a replay of 10,538 repeat additions, the proposed checks blocked 3,402 cases where CLI 0.85.0 would have reused the right folder.
A separate test found that even plain alphanumeric folder names can conceal a different recorded ID.

[Read the short reviewer summary](REVIEW.md) · [Methods and denominators](METHODS-v2.md) · [Original December 15 audit](https://github.com/leej3/dandi-subject-identity/tree/v1.0.0)

These are metadata simulations and controlled CLI experiments for [DANDI CLI #1981](https://github.com/dandi/dandi-cli/pull/1981).
No user activity was observed.
Different recorded IDs can describe one biological subject.

## Which decisions change?

Each command below runs independently on the [frozen layout tokens](data/layouts.jsonl.gz).
The [shared decision model](audit/model.py) has separate [tests against recorded CLI placements](tests/test_replay.py).

| Command | Inputs and implementation | Results and short answer |
| --- | --- | --- |
| `pixi run --locked existing-layouts` | [Observed paths and fresh batches](audit/existing.py) | [357 drafts get hints](results/existing-layouts/README.md). No hint requires a move. Five root-level batches stop. |
| `pixi run --locked returning-subjects` | [Recording and session holdouts](audit/returning.py) | [3,402 new blocks in 133 drafts](results/returning-subjects/README.md) for single recordings. |
| `pixi run --locked new-subjects` | [Unseen IDs and deliberate conflicts](audit/new.py) | [637 ordinary first arrivals succeed](results/new-subjects/README.md). Checking only ambiguous labels misses 101 constructed plain-label conflicts. |
| `pixi run --locked new-dandisets` | [Growth sequences](audit/growth.py) and [editable synthetic cases](data/sequences.json) | [395 of 637 ordinary sequences](results/new-dandisets/README.md) match batch placement with input evidence alone. All 637 match with complete evidence. |

Use [paired outcomes](results/returning-subjects/paired.csv), [draft membership](results/overview/membership.csv) and [group overlap](results/overview/overlap.csv) to inspect the denominators.

## What evidence helps, and how long does it take?

| Question and command | Inputs and implementation | Results and short answer |
| --- | --- | --- |
| Can a lookup restore a repeat? `pixi run --locked lookup` | Saved [blocks](results/returning-subjects/blocked.csv), [archive fields](results/returning-subjects/snapshot.csv), [pairs](results/returning-subjects/paired.csv), [sanitized responses](lookup/sample.json) and [coverage model](lookup/analysis.py) | [Up to 3,392 of 3,402](results/lookup/README.md) using optimistic Archive metadata, including session IDs. Historical availability is unknown. |
| Did the CLI use its cache? `pixi run --locked python -m experiments.check` | [CLI fixtures](experiments/cases.py), [fresh-process worker](experiments/worker.py) and [measurements](results/experiments/cache.csv) | [Only symlinks produced a cache hit](results/experiments/README.md) after normal organization in four explicit modes. |
| What does a check cost? `pixi run --locked benchmark` | [Synthetic cases](bench/cases.py), [timing harness](bench/run.py), [recorded trials](results/benchmark/samples.csv) and [summary code](bench/report.py) | [Five local subject reads took 0.78 ms](results/benchmark/README.md) on small warm files. API requests took 78–127 ms each in a separate live sample. |

## Reproduce the answers

Run from this directory with Pixi.
The first install may need package downloads.
Analysis and verification use no live drafts.

```sh
pixi run --locked baseline
pixi run --locked prepare
pixi run --locked verify --clean
pixi run --locked report
```

- [Baseline](scripts/analyze.py) checks every [published row](results/public-drafts.csv) against the compact [features](data/features.json.gz).
  [Preparation](audit/prepare.py) verifies the derived snapshot by default.
- [Verification](audit/verify.py) copies only the necessary code, locks, fixtures and recorded observations into scratch.
  It runs the tests and rebuilds the four workflows, lookup estimates and reports.
  Omit `--clean` to reuse the installed root environment.
- [Reporting](audit/report.py) reads saved tables.
  It does not time the CLI or query the Archive.
- [Benchmarking](bench/README.md) runs the resolver offline by default.
  Add `--workflow returning-subjects` to time one workflow.
  To measure the proposal end to end or repeat [CLI validation](experiments/README.md), supply the matching private checkout.
- [Private regeneration and optional API acquisition](METHODS-v2.md#private-inputs) are separate.
  The original [methods](METHODS.md), [citation](CITATION.cff) and [baseline hashes](data/baseline.json) identify v1.0.0.

### Rebuild one result or add a case

These commands leave the full results intact.
The holdout and reporting commands reproduce 36 session-related blocks among 92 trials in one draft.
The invented pair then tests a spelling collision in both orders without modifying any workflow.

```sh
mkdir -p scratch/example
pixi run --locked returning-subjects --dandiset 001538 --scenario recording \
  --output scratch/example/returning-subjects
pixi run --locked report --root scratch/example --workflow returning-subjects

printf '%s\n' '{"separator":["F_1","F-1"]}' > scratch/example/cases.json
pixi run --locked new-dandisets --cases scratch/example/cases.json \
  --scenario test-separator-first --output scratch/example/new-dandisets
```

All four workflows accept repeated `--dandiset` flags and one `--scenario` from the corresponding summary table.
A subset defaults to `scratch/<workflow>`.
Use a fresh output directory to keep multiple runs.
Choose an invented case name and invented IDs for custom sequences.
