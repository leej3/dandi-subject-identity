# How does the inventory check affect repeated additions?

This experiment measures how the new inventory check affects uploaders who add 52 recordings for the same subject, one session at a time.
The inventory is the list of earlier recording paths.
Cached metadata can tell the organizer which subject a known file belongs to, but it cannot reveal a missing path.
We compared an earlier organizer (`1871cd98`) with a revision (`8c66d49e`) that checks whether the list is complete.
Every earlier recording was readable, and all subject IDs agreed within each folder.

This comparison covers the version that required a current draft listing even in a registered Git checkout.
The [offline checkout experiment](../local_cost/README.md) shows how all 52 additions can proceed when the uploader checks the current draft separately.

## When can an uploader keep working offline?

**For an ambiguous subject label in a registered Dandiset, all 52 additions stopped by default, even with a Git checkout.** The folder `sub-M+1` is ambiguous because both `M_1` and `M-1` can produce that label.
We also tested the plain subject label `M1`.
All session labels contained only letters and digits so that only the subject label could trigger the check.
Git can account for the files in a local snapshot, but it cannot show that a registered Dandiset's public draft still contains the same paths.
The organizer reported insufficient inventory evidence in every refusal.
There was no confirmed ID conflict.

**The first addition to a new destination succeeded.** After that, the directory held a recording but had no Git snapshot or Dandiset identifier.
The remaining 51 attempts stopped.
With a committed local snapshot and no Dandiset identifier, all 52 additions succeeded.

| Destination and options | Label | Earlier CLI, files copied | Revised CLI, files copied | Revised CLI, inventory errors | Simulated requests per run |
| --- | --- | ---: | ---: | ---: | ---: |
| Initially absent directory, no Git or identifier | Ambiguous | 52 | 1 | 51 | 0 |
| Committed local snapshot, no identifier | Ambiguous | 52 | 52 | 0 | 0 |
| Registered Dandiset with Git | Ambiguous | 52 | 0 | 52 | 0 |
| Registered Dandiset without Git | Ambiguous | 52 | 0 | 52 | 0 |
| Registered Dandiset with Git | Plain | 52 | 52 | 0 | 0 |
| Registered Dandiset without Git | Plain | 52 | 52 | 0 | 0 |
| Registered without Git, inventory warning | Ambiguous | N/A | 52 | 0 | 0 |
| Registered without Git, separate draft searches | Ambiguous | 52 | 52 | 0 | 52 |
| Registered without Git, one batch with draft lookup | Ambiguous | 52 | 52 | 0 | 1 |

With plain labels, all 52 recordings were copied offline in both versions.
The organizer still checked the earlier IDs, but it did not require proof of a complete inventory.

With `--identity-check ambiguous inventory warn`, the revised organizer issued 52 warnings and copied all 52 files.
The earlier CLI had no such option.
This setting permits a placement without resolving whether an earlier file is missing.
See the [incomplete checkout tests](../inventory/README.md) for the risk when an unseen recording has a different ID.

## How much work does a batch save?

**Combining the same 52 files into one command with `--archive-lookup` reduced draft requests from 52 to one.** This sample involved one subject and a single page of draft results.
Multiple subject labels and longer listings can require more requests.
When the files are ready together, pass them to the same command so the organizer can reuse the listing.

A batch checked one earlier ID.
Separate successful additions to an existing folder made 1,378 earlier ID checks, one for the first addition and 52 for the last.
The organizer never needed to reopen an earlier NWB file in either version.
Both versions started one Git process per command in our ordinary Git checkouts.

## How long did successful additions take?

The largest median increase was about 6 milliseconds per recording in the unregistered Git checkout.
In a registered copy without Git, the revised organizer took 1.043 seconds for 52 separate additions with simulated draft lookup and 0.632 seconds for the batch.
Real searches would also incur network latency.

| Case with all 52 files copied | Earlier median, seconds | Revised median, seconds | Median paired change, seconds |
| --- | ---: | ---: | ---: |
| Local Git, ambiguous label | 1.287 | 1.534 | +0.312 |
| Registered with Git, plain label | 1.266 | 1.443 | +0.173 |
| Registered without Git, plain label | 0.883 | 0.905 | +0.065 |
| Separate draft searches | 0.955 | 1.043 | +0.042 |
| One batch with draft lookup | 0.607 | 0.632 | −0.011 |
| Inventory warning | N/A | 0.950 | N/A |

Times varied across the four pairs.
For example, in the local Git case the revised organizer finished 0.145 seconds sooner in one run and up to 0.372 seconds later in the others.
We excluded cases with refusals from this comparison because they copied fewer files.

## How we measured

The [runner](run.py) exported both CLI versions and created synthetic NWB files of 17,224 bytes each.
Each session had its own ID.
Apart from the initially absent destination, each experiment began with one earlier file for the subject and one for another subject.
Both files were in a single local Git commit in the checkout cases, with a `.git` directory at the destination.
We did not time linked Git worktrees or git-annex here.
Later additions remained visible on disk without being committed during the run.
Registered destinations contained a synthetic Dandiset identifier in `dandiset.yaml`.
We primed the metadata cache for the earlier recording once before starting.

Each pair used the same inputs in separate Python processes and isolated caches.
We alternated which revision ran first over four pairs.
We timed the Click command in copy mode with one worker and a required session label.
Each time in the table is the median of four totals for 52 files.
We computed the change within each pair before taking the median, so the final column can differ from subtracting the two medians.
Times include metadata extraction for incoming files and writing accepted additions.
They exclude interpreter startup, fixture creation and checking file contents afterwards.
We compared the destination file set and hashes with the expected recordings and checked for earlier file opens and Git subprocesses.

The [simulated draft](../../recheck/controls/draft.py) listed the initial recording for that subject.
We intercepted requests before transport and blocked network access.
The timing includes local request handling and excludes network latency.
No draft changed during a run.
These tests do not estimate how often users have incomplete checkouts.

[Recorded runs](results/runs.csv) · [Revisions, versions and checksums](results/provenance.json)

## Reproduce

Verify the saved results from the audit root without a CLI checkout.

```sh
pixi run --locked python final_audit/inventory_cost/run.py
```

For a fresh measurement, set `CLI` to a local dandi-cli repository containing both commits with dependencies installed in `.venv`.
Use an unused output directory.
The runner creates a temporary local Git repository with no remote and removes it afterwards.

```sh
pixi run --locked python final_audit/inventory_cost/run.py \
  --cli "$CLI" --revision 8c66d49e --out scratch/inventory-cost
```
