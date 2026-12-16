# What can the organizer miss in an incomplete checkout?

This experiment tests what happens when an earlier recording is entirely absent from the directory where a user adds data.
We compare the proposed placement with the contents of the complete Dandiset.
We also test whether an optional public draft search could reveal the missing recording.

These tests used revision `756c0685`.
The [inventory check](../inventory/README.md) in `8c66d49e` stopped all six hidden conflicts by default when we repeated these cases.

**A locally missing path can still hide a conflict.** In six tests the entire folder was absent, Git had no record of it and the earlier recording had a different subject ID.
All six additions would have grouped different IDs once the complete dataset was assembled.
With simulated draft lookup, three still would have.

| What the simulated draft returned | Cases | Default | With lookup |
| --- | ---: | --- | --- |
| The missing recording and its conflicting ID | 2 | Both proceeded | Both stopped for a conflict |
| No record of the missing file | 2 | Both proceeded | Both proceeded |
| Another version at the same path with a matching ID | 1 | Proceeded | Proceeded |
| A connection failure | 1 | Proceeded | Stopped because the search failed |

Four tests used a subject label with punctuation.
Two had a subject label containing only letters and digits and a session label with punctuation.
These examples demonstrate what is possible, without estimating how often checkouts are incomplete.
**Use an up-to-date local copy for additions.** A dropped git-annex file with its link still present is a [different case](../lifecycle/README.md).
The link tells the organizer which file needs checking.

**A Git index can reveal the missing path.** The organizer stopped when Git listed a tracked recording absent from the checkout.
When the Git executable itself was unavailable in a checkout with an index, the organizer stopped before making any requests.
In the [earlier trial](../../regression/results/edge/cases.csv) that same Git failure only produced a warning and the default command grouped different IDs.

**Missing paths can also split recordings for one ID across two folders.** When the older folder `sub-A-B` was entirely absent, the organizer chose `sub-A+B`.
The simulated search recovered the earlier spelling only when the draft listed it.

## How we tested

The [runner](run.py) exercised CLI revision `756c0685` in copy mode with and without `--archive-lookup`.
It repeated the [17 earlier cases](../../recheck/edge/__main__.py) and added two cases where a missing folder named `sub-X` held a recording for `Y`.
The two new cases differed in whether the draft listed the earlier recording.
We intercepted HTTP requests and supplied synthetic responses.
There were no live requests.

We kept a copy of each withheld recording outside the destination and read IDs directly from HDF5.
The [decision table](results/decisions.csv) uses `grouped` for adding a different subject ID to the same folder, `split` for putting the same ID in a different folder and `reuse` for a correct match.
Other outcomes identify the reason the command stopped.
All 38 commands preserved the original recordings.
The results include controls for readable recordings, stale exports, matching labels in different subjects and session labels that follow a dot in a filename.

From the audit root, verify the [saved observations](results/provenance.json) or repeat the experiment using a local CLI repository.

```sh
pixi run --locked python -m final_audit.checkout.run
pixi run --locked --manifest-path experiments/pixi.toml python -m final_audit.checkout.run \
  --cli "$CLI" --out scratch/checkout-new
```
