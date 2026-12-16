# Organizing 52 sessions offline in a registered Dandiset

This experiment measures whether `dandi organize` can add recordings to a registered Dandiset without contacting the archive and how long repeated additions take.
We compared two versions of the organizer using the same 52 synthetic NWB recordings per subject.
Each recording had a different session ID.

## Can a registered Dandiset accept repeated additions offline?

**A complete local Git checkout accepted all 52 additions without an archive request.** The earlier organizer stopped all 52 because it could not establish the contents of the current public draft.
The revised organizer checks the local inventory, the list of recording paths in the checkout.
The Dandiset identifier no longer prevents it from relying on that inventory.
This experiment concerns local file placement only.
The draft could have changed since checkout.
The [upload experiment](../upload/README.md) tested the separate check against the target draft.

The difference mattered for ambiguous labels.
For example, both `M_1` and `M-1` produce the folder name `sub-M+1`.
We used `M_1` consistently so that every repeat belonged in that folder.
We also tested the plain subject label `M1`.
All session labels contained only letters and digits.

**Without Git, a registered copy still blocked all 52 ambiguous additions by default.** Both versions reported insufficient evidence that every earlier path was accounted for.
The files on disk were readable and their IDs agreed.
An initially absent destination without a Dandiset identifier accepted the first recording and blocked the next 51.
Both versions allowed all 52 repeats with plain labels in the registered destinations.

## What did the checks cost?

**The revised organizer took 1.301 seconds to add all 52 sessions offline in a registered checkout.** That averages about 25 milliseconds per command.
Both versions started one Git process per command.
In the successful sequence, the organizer made 1,378 cached ID checks, one for the first addition and 52 for the last.
It never reopened an earlier NWB file.

With `--archive-lookup`, the same checkout made 52 simulated draft requests.
These runs took 25 to 84 milliseconds longer than the corresponding offline runs across all 52 files, before any network latency.
Without Git, combining the files into one command reduced the 52 searches to one for this subject and required just one check of an earlier ID.

| Destination and label | Draft search | Files copied, earlier → revised | Simulated requests | Earlier time (s) | Revised time (s) |
| --- | --- | ---: | ---: | ---: | ---: |
| Registered with Git, ambiguous | Off | 0 → 52 | 0 | — | 1.301 |
| Registered with Git, ambiguous | On | 52 → 52 | 52 | 1.415 | 1.376 |
| Registered with Git, plain | Off | 52 → 52 | 0 | 1.314 | 1.363 |
| Registered without Git, ambiguous | Off | 0 → 0 | 0 | — | — |
| Registered without Git, plain | Off | 52 → 52 | 0 | 0.836 | 0.903 |
| Registered without Git, ambiguous | On | 52 → 52 | 52 | 0.985 | 0.782 |
| Registered without Git, ambiguous | On, one batch | 52 → 52 | 1 | 0.585 | 0.493 |
| Initially absent, no Git or identifier, ambiguous | Off | 1 → 1 | 0 | — | — |

Request counts per run were identical in both versions.
Times are medians for copying all 52 files over four runs.
We omitted times for incomplete runs because they copied fewer files.
Times varied even for unchanged decisions.
For example, plain labels in a Git checkout were faster on the revised organizer in two runs and slower in the other two.

## How we tested

The [runner](run.py) compares CLI commits `8c66d49e` and `5ab0385d` using the [52-session measurement code](../inventory_cost/run.py).
Each synthetic file was 17,224 bytes.
For each registered destination we prepared a `dandiset.yaml` with a synthetic identifier and two recordings, one for each subject.
In a disposable local Git clone, `git replace` made the current commit refer to those files without creating a commit.
We verified that the commit, index and working files agreed.
Copies without Git began with the same files.
We primed the metadata cache for the earlier recording of the subject being tested.
Newly copied recordings stayed on disk without being committed between commands.

We alternated which CLI ran first across four pairs, using separate Python processes and isolated caches.
We timed the Click command in copy mode with one worker and a required session label.
Times include metadata extraction for incoming recordings and copying the files.
They exclude interpreter startup, fixture preparation and our file checks.
We verified the destination paths and file hashes and counted Git subprocesses, earlier metadata lookups and file opens.

We intercepted HTTP requests and [simulated a draft](../../recheck/controls/draft.py) containing the initial recording for this subject on one page.
The response stayed the same throughout each run.
We blocked network access and made no uploads.
The timings exclude real network latency.

[Recorded runs](results/runs.csv) · [Revisions, versions and checksums](results/provenance.json)

## Reproduce

From the audit root, verify the saved results without a CLI checkout.

```sh
pixi run --locked python final_audit/local_cost/run.py
```

To run the experiment again, set `CLI` to a local dandi-cli repository containing both revisions with dependencies installed in `.venv`.
Use a fresh output directory.

```sh
pixi run --locked python final_audit/local_cost/run.py \
  --cli "$CLI" --revision 5ab0385d --out scratch/local-cost
```
