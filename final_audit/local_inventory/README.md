# Adding recordings offline in a Git checkout

This study tests when `dandi organize` can safely reuse a folder in a registered Dandiset without contacting the archive.
It also examines what a complete local Git checkout can miss when other people have added or replaced recordings elsewhere.

## Which additions can now proceed offline?

**A complete local Git snapshot allowed two more correct repeats in the [original 41 cases](../inventory/README.md).** One project had a Dandiset identifier and the other had just a project name in `dandiset.yaml`.
Both already held a recording for `A_B`.
The organizer checked the earlier ID and placed the next session in `sub-A+B`.
That check matters because `A-B` would produce the same folder label.

| Default outcome in the original cases | Earlier CLI | Revised CLI |
| --- | ---: | ---: |
| Correct repeat | 3 | 5 |
| First recording | 2 | 2 |
| Different subject IDs together | 1 | 1 |
| One subject split across folders | 0 | 0 |
| Stopped before copying | 35 | 33 |

**All six hidden conflicts in copies without a Git record of the missing folder still stopped.** The remaining incorrect grouping involved plain incoming labels, which contain only letters and digits.
The organizer placed subject `X`, session `2`, in `sub-X` even though the missing folder held a recording for `Y`.
Requiring `--identity-check plain inventory error` stopped that addition.

Neither version attempted a request by default.
The 30 cases with `--archive-lookup` had identical outcomes and 25 simulated requests per version.
All 44 commands with explicit warning or error settings made the same placement decisions as before.
The two correct repeats that now pass by default no longer produced inventory warnings.

## What makes a local snapshot insufficient?

**The revised organizer still stopped when Git showed that the checkout was incomplete.** We tested five incomplete checkouts.
In the first four, we removed the Git index, a tracked `dandiset.yaml`, a tracked file under `.dandi` or a tracked recording.
In the fifth test we also staged the recording's deletion, leaving it visible only in the last commit.
All five stopped by default.

**A visible git-annex link accounted for the path even when its content was unavailable.** A cached subject ID allowed a correct repeat.
Without that ID, the organizer stopped because it could not verify the recording's identity.
A readable recording with a different ID produced a confirmed conflict.

We also inspected the actual Git checkout of Dandiset 001203 at commit `709e791c1c205a1736cb0d8964a5693f21531145`.
The organizer found all 83 tracked NWB paths, even though all 83 were dropped git-annex links.
This read-only check confirmed that the paths were present.
It did not test whether the local cache held IDs for those recordings.

## What can still go wrong when copies diverge?

**An internally complete checkout can be out of date.** In four additional tests, a recording existed outside both the local Git snapshot and the working directory.
The earlier default stopped all four additions.
The revised default accepted all four.
Combining the resulting paths with the withheld recordings would group different subject IDs in three cases and split one subject across two folders in the fourth.

| Where the earlier recording was available | Offline placement after combining copies | With simulated draft lookup |
| --- | --- | --- |
| Newer draft, including one test with a stale local list of paths | Two incorrect groupings | Both stopped for a conflict |
| Newer draft under the older spelling `sub-A-B` | One split across folders | Reused the original spelling |
| Another local copy only | One incorrect grouping | Same incorrect grouping |

**Draft lookup also missed a change at a path that existed locally.** The readable local recording identified `A_B`, while a different version at the same draft path identified `A-B`.
Both versions with lookup and the revised default trusted the readable local file.
The placement matched the local recording.
The [upload check](../upload/README.md) compares the incoming ID with the draft ID before transferring any recording.

## How we tested

The [runner](run.py) compared organizer commits `8c66d49e` and `5ab0385d` in copy mode.
Each ran 115 commands from the original study and 14 additional cases with and without `--archive-lookup`, for 286 commands in total.
The earlier revision reproduced all 115 original observations.

We used synthetic NWB recordings and disposable Git clones.
For the additional cases, we used a local Git tree replacement to give the last commit a Dandiset layout.
We verified that Git listed the expected paths in both the commit and the index before removing any files.
We kept the earlier recording in each missing-folder test separately so we could compare IDs and paths directly.
We intercepted HTTP and supplied synthetic draft responses.
No live requests, uploads or merges took place.
These deliberately chosen cases do not estimate how often copies diverge.

The [decision table](results/decisions.csv) records IDs as `subject/session`.
The `outcome` column scores copies against the earlier recording, including any withheld file.
In `newer-version`, `reuse` describes the local match and the `draft` column shows the conflicting remote ID.
The [provenance record](results/provenance.json) lists the revisions, options and input checksums.

From the audit root, verify the saved results or repeat the experiment with a local CLI repository containing both revisions.

```sh
pixi run --locked python -m final_audit.local_inventory.run
pixi run --locked --manifest-path experiments/pixi.toml python -m final_audit.local_inventory.run \
  --cli "$CLI" --out scratch/local-inventory-new
```

## Did the upload changes affect offline placement?

**The four workflows gave identical results in copies without Git.** We repeated the [placement study](../inventory_workflows/README.md) using the CLI revision that checks the draft at upload (`7f05857b`).
The [new run record](replay/workflows.json) gives the same checksum for all 264 rows of the [paired table](../inventory_workflows/results/paired.csv).
The [public cases](replay/public/trials.csv) also gave the same 20 decisions with stored metadata.
These were organizer checks and did not contact the public archive.

The [verification script](replay.py) checks the saved comparison without a CLI checkout.

```sh
pixi run --locked python -m final_audit.local_inventory.replay
```

To repeat it, set `DIR` to the December 15 manifest directory and `REPO` to the 001203 checkout used in the [public cases](../public/README.md).
The two runs use the same new output directory and different Python environments.
The script selects the CLI revision recorded above in both runners.

```sh
out=scratch/confirm-current
pixi run --locked python -m final_audit.local_inventory.replay \
  --cli "$CLI" --manifests "$DIR" --out "$out"
pixi run --locked --manifest-path experiments/pixi.toml python -m final_audit.local_inventory.replay \
  --cli "$CLI" --manifests "$DIR" --repo "$REPO" --out "$out"
pixi run --locked python -m final_audit.local_inventory.replay --out "$out"
```
