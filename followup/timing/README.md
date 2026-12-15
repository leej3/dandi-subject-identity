# Cost of checking earlier recordings in the revised CLI

[Measured results and methods](../results/timing/README.md) cover the actual revised organizer, with and without `--archive-lookup`.
The unchanged PR at `7ef60307` provides a control.
Keep its refusals separate from successful copies when interpreting time differences.

## Replay without the private checkout

Run from the repository root.
The first command rebuilds the report from the saved measurements.
The second verifies the source and result hashes without writing files.

```sh
pixi run --locked python -m followup.timing.report
pixi run --locked python -m followup.timing.report --verify
pixi run --locked python -m unittest followup.timing.test_report
```

## Repeat the measurements

Set `PROPOSAL` to the local checkout that matches the [follow-up pin](../pin.py).
The runner checks that revision and its uncommitted changes before exporting private copies.
A measurement creates a fresh directory in `scratch/timing/` unless you supply `--output DIR`.
Existing measurements are never replaced.

```sh
pixi run --manifest-path experiments/pixi.toml --locked python -m followup.timing --cli "$PROPOSAL"
pixi run --manifest-path experiments/pixi.toml --locked python -m followup.timing --cli "$PROPOSAL" --scenario legacy-5
```

The [runner](__main__.py) pairs the same synthetic files and initial cache state within each repetition.
The [worker](worker.py) measures old-file reads, calls to the metadata getter and label assignment without supplying evidence itself.
Controls use an alphanumeric label and five earlier recordings.
Ambiguous cases use hyphenated and plus labels with 1, 5, 43 and 100 earlier recordings.
Use `--repetitions` for an already running interpreter and `--launches` for fresh processes.
Default counts are 20 and three.
The 100-recording case caps them at three and one.
This measurement covers fully available NWB files and blocks network access.
It cannot predict the cost of remote requests or the availability of evidence on a user's machine.
