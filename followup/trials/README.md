# Local CLI trials for the revised proposal

These [results](../results/trials/README.md) test four workflows with synthetic NWB files.
A case represents a specific decision, not an observation of user behavior.
The main comparison concerns existing ambiguous subject labels.
The previous plain-label mismatch stays in the raw table for reproducibility and is excluded from these rates.

## Reproduce the trials

From the repository root, set `CLI` to the local checkout of the revised proposal.
The [source check](../pin.py) requires the pinned base, diff and test hashes before exporting the two changed runtime files into scratch.
The [CLI environment](../../experiments/pixi.lock) and [private annex fixture](../../experiments/annex/pixi.lock) use the earlier audit’s locks.
No uncommitted CLI source is included here.

```sh
pixi run --manifest-path experiments/pixi.toml --locked python -m followup.trials --cli "$CLI"
pixi run --manifest-path experiments/pixi.toml --locked python -m followup.trials --cli "$CLI" --workflow returning-subjects
```

The first command replaces the local follow-up trial tables and report.
Use `--out scratch/comparison` for a separate run.
The second command selects one workflow and saves only its scenario table and interpretation in `scratch/followup/returning-subjects`.
The other choices are `existing-layouts`, `new-subjects` and `new-dandisets`.

To check the recorded measurements offline and rebuild the paired comparison and report from tables, run the following commands.
Neither needs the private checkout.

```sh
pixi run --locked python -m followup.trials.check
pixi run --locked python -m followup.trials.check --report
pixi run --locked python -m unittest followup.trials.test_trials
```

## What each comparison measures

[The runner](exercise.py) invokes the installed Click `organize` command on the same bytes under 0.85.0 and the revised proposal with and without `--archive-lookup`.
It verifies exit status, placement by digest and preservation of prior paths and content.
A refusal must leave all NWB files unchanged.
It blocks sockets and DNS in the worker processes and intercepts HTTP sends as offline errors.
The API samples in the separate archive study are outside these trials.

- [CLI controls](../results/trials/cli.csv) repeat the [earlier cases](../../experiments/cases.py).
  The [comparison](../results/trials/paired.csv) pairs each with the [previous proposal’s recorded result](../../results/experiments/cli.csv).
  A repeat succeeds when its destination already held the same recorded ID.
  A new ID placed with a different ID counts as wrong.
  A folder with several prior IDs counts as mixed even if one matches.
  Two separate folders with conflicting spellings do not count as an already mixed folder.
- [Default naming](../results/trials/defaults.csv) omits the otherwise explicit `--required-field=session_id`.
  This isolates filename conflicts that can persist after successful identity checks.
- [Cache trials](../results/trials/cache.csv) repeat the [earlier preparation](../../experiments/README.md) and use a fresh Python process for the next invocation.
  The probe checks for a current entry before calling the CLI.
  We count NWB open attempts and h5py file constructions separately, excluding the reads used to score preserved files.
  A cache hit must avoid both kinds of open.
  Release-to-proposal transfer uses separate, identically prepared paths for the two runs.
  The unversioned Git export uses a different cache version token from the release.
  The unavailable annex link is real.
  Its opt-in request never leaves the process.
  The order of checks over multiple existing paths can change the number of reads before an early refusal.
- [Workflow trials](../results/trials/scenarios.csv) exercise the revised CLI against the released CLI.
  Static inspection calls the CLI’s path validators directly and has no process exit code.
  The recording holdout leaves a file from the same session in place.
  The session holdout removes both recordings from a second session.
  A distinct behavior modality lets the two recordings coexist.
  Each test compares incoming files alone with all earlier recordings supplied.
  Two omissions move a conflicting file outside the tree before the CLI runs.
  The `hidden_conflict` column asks what would happen if that recording became visible again.
  We score distinct session IDs sharing a session label separately from mixing subjects.
  Growth trials use repeated Click invocations and compare the same inputs in a single batch.
  Reverse orders are sensitivity checks, not additional incidents.

The [run record](../results/trials/provenance.json) binds the commands, sources, reference tables, environment and input and output hashes.
PyNWB assigns fresh object UUIDs on each run.
The [offline checker](check.py) verifies the saved observations and regression expectations without regenerating NWB bytes.
