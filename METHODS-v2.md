# Methods for the incremental organization study, version 2

## Scope and provenance

We asked whether a recording goes to the right subject folder, which evidence could restore correct placements and how long a lookup takes.
The unit is an organization decision on recorded IDs.
We cannot infer biological identity, upload order, user intent, working tree completeness or incident rates.
The [reviewer summary](REVIEW.md) compares 0.85.0 with the intended proposal.

The [baseline](data/baseline.json) pins v1.0.0 at `72b3188abaeb2a2700b52585c76a557abb80e42d`.
Its locked environment reproduced all 982 CSV rows without discrepancies.
The 654,017 assets include 240,172 NWB files in 639 drafts.
The other 343 drafts remain in the archive denominator.
The retained directory contained all 982 indexed files and 51 extra JSON files.
Every indexed SHA-256 digest and asset count matched, and regenerating the original compact features gave the same uncompressed content.
We excluded all extras.

We followed the [STAMPED Pixi and DataLad walkthrough](https://examples.stamped-principles.org/examples/pixi-stellar-distance-walkthrough/) by pinning the prior research object, separating acquisition from analysis and reports, and isolating dependency sets.
The starting object is an ordinary Git repository.
DataLad run would create automatic commits outside the required commit-provenance workflow.
Instead, JSON records identify the base revision, code and I/O hashes, commands, parameters, determinism or seeds and environments. The [root lock](pixi.lock) is unchanged. [CLI experiments](experiments/pixi.lock) and the [private annex fixture](experiments/annex/pixi.lock) have independent locks.
No raw manifest, local CLI patch, private test file or lookup credential is required for offline replay.

## Private inputs

Set `MANIFESTS` to the retained December 15 directory and `PROPOSAL` to the specific CLI checkout.
Use fresh scratch destinations for additional runs.

```sh
pixi run --locked prepare --manifests "$MANIFESTS" --output scratch/prepared
pixi run --locked rebuild --manifests "$MANIFESTS"
pixi run --locked validate-cli --cli "$PROPOSAL" --out scratch/controls
pixi run --locked benchmark --cli "$PROPOSAL" --repetitions 20 --launches 3
```

The new preparation command requires every indexed file and never fetches missing data.
It compares the new reduction with the frozen fixture.
Use the original v1 rebuild only after that check, since it can fetch any missing inputs.
A changed manifest cannot substitute for this snapshot.
The [optional live API sample](lookup/README.md#optional-current-api-sample) uses public metadata only and has its own command, rate limit, page bounds and output path.
Fresh measurements can differ.
The [CLI methods](experiments/README.md) explain platform requirements and how the staged controls avoid editing the original checkout.

## Frozen inputs

The [preparation record](data/provenance.json) links the [manifest inventory](data/index.json) to the [layout reduction](data/layouts.jsonl.gz).
The [original compact groups](data/features.json.gz) suffice for baseline counts and benchmark sizing.
They omit competing labels, sessions, missing records and the spelling relationships needed for incremental replay.

Each compressed JSON line contains a public Dandiset number and one object.
All comparison tokens are integers assigned within that draft.
Zero indicates absence.
The token map, original IDs, paths, timestamps and content digests do not appear in the reduction.
Per-draft counts and equality patterns can still be distinctive.

- `records` stores subject ID, explicit session ID, root folder, first filename subject and session labels, layout category, time rank and a flag indicating usable participant and SHA-256 fields.
  Only immediate NWB children of root subject folders contribute existing label evidence.
  The model also indexes the first subject entity in each filename, even if it disagrees with the folder.
  `roots` includes subject directories implied by other assets, including directories with no immediate NWB file.
- `labels` maps a token to proposed and released spellings, a lowercase equivalence class and a literal plus flag.
  Equality on the original tokens scores identity before any substitution.
  `sessions` reserves fresh labels.
  `cases` stores generated unseen IDs.
- As in v1, exactly one nonempty `Participant.identifier` supplies the subject proxy.
  Fourteen files lack it, including two in root subject folders.
  Two NWB drafts have no usable subject ID at all.
  We use an explicit identifier from a unique Session record.
  We leave 49,488 absent session IDs unresolved.
  We do not guess time-derived IDs or substitute display names.
  The [archive methods](lookup/README.md#what-counts-as-evidence) describe additional trust checks.

## Policies and outcomes

The [December 15 remote check](experiments/revisions.json) found no newer stable release or PR head.
[Staging and source hashes](experiments/support.py) and the [experiment record](results/experiments/provenance.json) pin the untracked test and the proposal's Git diff.

| Policy | Decision rule |
| --- | --- |
| release | CLI 0.85.0, commit `fe0e3d15f3de2bc403f98fe1fc8563a3222cb9bf`. Apply the old substitutions without subject identity checks. |
| pr | PR #1981 at `7ef60307792c08d32bf47cc1ea9f8bd4c56d1b18`. Prefer exact plus spelling, exact legacy spelling, then a unique compatible alias. Reject case and batch conflicts. Verify reused plus labels using current inputs only. |
| proposal | Same base, full binary diff SHA-256 `071c8018ca234c4385275f326b174d84781b82ced40f23615683f38cd9372aa0`. Also require evidence for older ambiguous subject spellings. |
| complete | Supply original IDs for all visible prior recordings to the proposal's checks. Leave missing values unknown. Do not reprocess old files. |
| check-all | Also verify every reused subject label, including plain alphanumeric ones. Use the same complete evidence. |

The [path index](audit/model.py) contains labels and recording keys.
An input-only decision never receives the withheld metadata.
For complete evidence, each required field must match on every relevant prior path.
A conflicting or missing record prevents reuse.
An empty set of recordings cannot prove a match.
Session checks apply within the chosen subject.
The simulator checks case conflicts before evidence, so a refusal with both problems could have a different diagnostic.
The [regression tests](tests/test_replay.py) compare predicted exits and placement against 37 real synthetic NWB trials for each of the three code versions, including both collision patterns, punctuation, case, session scope, mixed folders and filename conflicts.

We model a case-sensitive filesystem.
The release's separate case variants can collide elsewhere.
An accepted subject decision assumes a distinct destination, as with explicit session labels or a distinct acquisition modality.
The manifests cannot recover all filename fields, generated session labels, object IDs, modality choices, validation errors or local content.
We cannot conclude the complete CLI invocation would succeed.
Actual CLI tests verify earlier paths and content hashes and check that refusals write nothing.
The simulator reserves distinct suffixes, indexes earlier files by immutable keys, and checks virtual placement.
Passing old files to the real CLI can also reorganize them.
The complete-evidence arm supplies facts only to the identity check.

An occupied destination containing just the incoming ID scores **reuse**.
A different ID entering that folder scores **grouped**.
If the incoming ID already shares the folder with a different ID, reuse scores **mixed**.
An occupant without usable evidence can produce **unknown**.
An unoccupied destination scores **separate** for a new ID or **split** for a repeat.
An identity stop scores **refused** for a new ID and **blocked** for a repeat.
A later step after a failed first arrival is **skipped**.
A new block requires correct release reuse in the same trial.
A move, a hint, a pre-existing mixture and a destination conflict are separate from that definition.

## Trial populations

1. **[Existing layouts](results/existing-layouts/layouts.csv).** Score all 240,172 paths in place.
   Exclude 731 paths under BIDS descriptions from layout checks.
   The same grammar flags 4,336 pre-existing errors in 24 drafts.
   The proposal adds 175,305 hints in 357 drafts and 3,639 potential metadata warnings in 28 drafts.
   These can overlap.
   Neither requires a move.
   Separately submit all 235,579 known root recordings together within each of 618 drafts to an empty destination.
   A second analysis pools 240,158 known recordings in 637 drafts, adding nested collections and one collision draft, 000892.
   A batch stops as a unit for subject or explicit session conflicts.
   Count candidate directory changes before rejection and actual modeled changes in accepted batches separately.
   Batch label collisions are order invariant.
2. **[Returning subjects](results/returning-subjects/counts.csv).** Use one trial per recorded subject and root folder.
   Of 20,651 pairs, 10,538 in 10,514 folders have another recording after withholding one.
   Whole-session holdouts require all of that subject's files in the same folder, explicit sessions for all and at least two distinct sessions.
   The 7,420 trials hold out 14,991 files in the primary order.
   The new-session arm uses every known pair, including singletons.
   A separate mixed-arrival test removes all occurrences of one ID, retains the other subjects and directories, then tests that ID without a session.
   It asks whether the folder decision alone could recreate a pre-existing mixture.
3. **[New subjects](results/new-subjects/counts.csv).** Preserve every observed layout, including missing metadata and irregular folders.
   Generate one ordinary unseen ID per eligible draft by extending its first observed ID with digits until the folded spelling is unused.
   All 637 first arrivals stayed separate, including all six drafts with mixed folders.
   No unrelated conflict blocked an ordinary addition.
   Of 637 later recordings, 207 needed evidence.
   Separately use the first available case-swapped spelling, punctuation variant with the same legacy spelling and variant with the same proposed spelling but a different legacy spelling.
   The plain-label challenge uses every occupied alphanumeric label absent from the draft's recorded IDs and with a known occupant.
   Each case starts afresh.
   Reverse the two fresh sessions as a sensitivity check.
4. **[New Dandisets](results/new-dandisets/batches.csv).** Start empty for each of 637 drafts and use its observed distinct IDs as templates.
   Exclude both sides of potential label conflicts, leaving 21,337 of 21,391 ID tokens.
   Introduce every subject, repeat the initial session with a distinct suffix, then add a new session.
   Compare separate invocations with one batch of the same inputs and reverse the subject order.
   The [invented sequences](data/sequences.json) test punctuation, spacing, case and a literal plus separately.
   A successful prior step determines the next state for that policy.
   Availability estimates apply to the recorded decision, without propagating hypothetical earlier recoveries.

A unique, timezone-aware acquisition time can order observations but does not establish CLI or upload order.
Where all files in a group have times, we withhold the latest and then the earliest.
Ties use manifest order.
Otherwise we use the last and first manifest entries.
Of 10,538 recording trials, 9,081 have time coverage and 3,310 of those tie at the latest time.
All orderings are simulated.
Reversing the holdout gives the same counts of new blocks for recordings and whole sessions.
Do not add the two orders or pool scenarios.

## Reconciliation and interpretation

- [Overlap](results/overview/overlap.csv) includes drafts outside every flagged group.
  All five root collision drafts occur among both the 357 hint drafts and 134 candidate-repeat drafts.
  Two of the five have a shared legacy collision.
  Overall, six drafts contain 52 mixed folders.
  The original two count the narrower case where both IDs could use the same legacy spelling in either direction.
  The mixed-arrival trial adds a one-way grouping in 001791.
- [Reconciliation by draft](results/returning-subjects/reconciliation.csv) explains the change from 3,401 candidate folders to 3,402 newly blocked repeat additions.
  In 35 candidates the release would split the ID because the existing spelling differs from the released spelling.
  The remaining 3,366 require subject evidence.
  Another 36 outside those candidates require session evidence in 001538.
  Of the 134 candidate drafts, 132 contribute new blocks.
  One additional draft brings the total to 133.
  The original 63,707 possible follow-up files count every file after the first in a candidate folder.
  Here each pair contributes just one recording trial per ordering.
- Each workflow's `summary.csv` sums its per-draft counts.
  Columns starting with `with_` count draft or synthetic sequence rows with a positive value.
  In incremental results, `folders` counts source folders for holdouts and distinct incoming IDs for generated subjects.
  Outcome-specific folder columns use the chosen destination where available.
  `paired.csv` gives joint outcomes.
  `blocked.csv` limits availability analysis to new evidence blocks.
  `snapshot.csv` includes the number of earlier files with usable Archive fields.
  Generated files have no assumed upload.
  The [lookup analysis](results/lookup/README.md) varies evidence availability and dependence.
  The [benchmark](results/benchmark/README.md) measures work per invocation.
  Its [methods](bench/README.md) separate CLI, resolver and network costs.

These are deterministic counts conditional on the frozen metadata and design.
Sampling intervals would not describe the main uncertainties.
A prospective study would need actual invocation histories, cache survival, local inventories, prior uploads and timing on representative storage.
The software follows the original [license and attribution](METHODS.md#attribution).
