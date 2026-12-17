# Can I add recordings to a new Dandiset offline without Git?

This experiment tests whether `dandi organize` can keep track of all the recording paths in a new, unregistered Dandiset as a researcher adds one session at a time.

**Using `--init-inventory` on the first addition let the organizer copy all 52 recordings without a network request.** Without initialization, the first addition succeeded and the second stopped.
The organizer had no way to tell whether the folder contained all earlier recordings.
We tested only two additions in that comparison.

The first command can initialize the inventory and copy the first recording together.

```sh
dandi organize -d study --init-inventory -f copy --required-field=session_id w001.nwb
dandi organize -d study -f copy --required-field=session_id w002.nwb
```

The organizer keeps a list of paths in the user's DANDI cache and places an identifier in `study/.dandi/organize-id`.
Keep both when working on this project.
Initialization applies to new Dandisets before their first addition.
After registration, the organizer also needs a [draft inventory or complete Git checkout](../../manifest_cli/README.md) for ambiguous labels.

## Did the inventory prevent incorrect additions?

**Both a participant conflict and a missing recording stopped placement.** All 52 recordings belonged to `M_1`.
A recording for `M-1` would have gone into the same `sub-M+1` folder.
The organizer detected the different participant ID and left the folder unchanged.

After we removed session 17, the organizer named the missing path and stopped the next addition for `M_1`.
Repeating the command with `--acknowledge-removal sub-M+1/sub-M+1_ses-w017.nwb` let the new session through.
The following session also succeeded without repeating the acknowledgement.

## How long did repeated additions take?

**The organizer checked earlier recordings 1,326 times through the metadata cache without reopening any earlier NWB.** Each addition still checked the earlier IDs in the folder, growing from zero on the first command to 51 on the last.

| Measured time | Median of first ten | Median of last ten | Total for 52 |
| --- | ---: | ---: | ---: |
| Organizer command | 33.0 ms | 49.6 ms | 2.30 s |
| Entire Python process | 1.15 s | 1.13 s | 61.61 s |

The command time includes reading each new recording and copying it.
The process time also includes starting Python, importing dependencies and installing the measurement code.
We [timed a single series](results/commands.csv) with small synthetic recordings while other audit jobs were running.
Larger incoming files can take longer to read and copy.

## How we tested

The [runner](run.py) exported [DANDI CLI revision `b63845d5`](https://github.com/dandi/dandi-cli/commit/b63845d52f72e66cd758cc67dd078bb31f53bdd1) and generated synthetic NWB files of 17,224 bytes each.
Each invocation used a [fresh Python process](worker.py) with a shared private cache for that destination.
The worker ran the Click `organize` command in copy mode with a single job, blocked network calls, counted requests for metadata from earlier files and monitored Python and HDF5 file opens.
After each process exited, the runner checked the expected paths and SHA-256 digests outside both timers.
The six additional checks after the 52 placements are excluded from the timings.

From the repository root, verify the saved results with

```sh
pixi run --locked python -m final_audit.current.offline.run
```

To repeat the experiment, set `CLI` to a DANDI CLI checkout containing the pinned commit and a `.venv/bin/python` with the [recorded dependencies](results/provenance.json).
Use a fresh output directory.

```sh
pixi run --locked python -m final_audit.current.offline.run --cli "$CLI" --out scratch/offline-repeat
```
