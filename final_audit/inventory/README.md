# Adding recordings when a local copy may be incomplete

This experiment tests whether `dandi organize` can keep recordings for different subject IDs apart when an earlier file or an entire folder is missing.
It also measures how often the same precaution stops a correct addition.

The revision tested here required a draft search in every registered Dandiset with ambiguous incoming labels.
The [local Git study](../local_inventory/README.md) tests the proposal to rely on a complete checkout during organization and [check the current draft at upload](../upload/README.md).

## Which placements changed?

**The revised default prevented eight of nine incorrect groupings, but it also blocked ten correct repeats.** The organizer now requires evidence that it can account for every relevant recording path when an incoming label is ambiguous.
For example, subject IDs `A_B` and `A-B` both produce `sub-A+B`.
A session such as `D_1` can trigger the same check even when the subject label is plain, containing only letters and digits.

| Result | Earlier default | Revised default | With draft lookup, either version |
| --- | ---: | ---: | ---: |
| First recording | 4 | 2 | 1 |
| Same subject ID, correct folder | 13 | 3 | 9 |
| Different subject IDs together | 9 | 1 | 3 |
| Same subject ID split across two folders | 2 | 0 | 1 |
| Stopped before copying | 13 | 35 | 16 |
| Cases tested | 41 | 41 | 30 |

Both versions used the same 41 cases.
Only 30 had a Dandiset identifier for draft lookup, which we simulated offline.
We deliberately included incomplete copies and conflicting IDs, so these figures cannot estimate their frequency among uploaders.

**The revised default blocked all six hidden conflicts from the [earlier checkout study](../checkout/README.md).** The organizer could not establish which paths existed and suggested `--archive-lookup`.
It also stopped when a saved list of paths was stale and when a file was still in the last Git commit but staged for deletion.

**The remaining incorrect grouping involved entirely plain incoming labels.** The organizer placed subject `X`, session `2`, in `sub-X` without knowing that the missing folder held a recording for `Y`.
The stricter `--identity-check plain inventory error` stopped that addition and a correct repeat for the same label.

## What can a draft search recover?

**Draft lookup recovered a missing folder when the draft listed the earlier recording.** The organizer used the original folder spelling `sub-A-B` for a returning subject.
When the draft omitted the earlier recording, the organizer created `sub-A+B` instead.

**A complete draft listing can still omit local work.** Of the six hidden conflicts, the simulated draft exposed two and a connection failure stopped one addition.
The organizer grouped different IDs in the other three cases.
Two drafts omitted the earlier recording and the third listed another version at the same path.
Keep a complete copy of local additions that have yet to reach the draft.

Across all 30 lookup cases, six draft listings showed a path missing from the local copy.
The organizer warned about the incomplete copy in all six.

## When can a repeat proceed offline?

**A local Git snapshot was enough for an unregistered project with an empty metadata record.** A staged file without a commit or a checkout missing its index was insufficient.
For an ambiguous label, a registered Dandiset still required a draft check, even when Git accounted for every local file.
An empty or absent directory accepted the first addition.
The organizer blocked additions to a directory containing only `dandiset.yaml`, even without an identifier.
A file containing just a project name also blocked a repeat in a local Git project.
See the [52-session experiment](../inventory_cost/README.md) for effects on repeated uploads.

**A visible path can still lack a verifiable subject ID.** A visible git-annex link counted as a path even after the recording content was dropped.
In the local Git project, a [cached ID](../lifecycle/README.md) allowed the repeat.
Without it the organizer could not verify the ID.
In the registered copy, a cached ID still left the inventory uncertain.

## Why did the organizer stop?

**An incomplete inventory was the most common reason in these tests.** Of 35 refusals under the revised default, 33 reported uncertainty about which paths existed, eight reported a confirmed ID conflict and five reported an ID that could not be verified.
Those counts overlap because one command can report several problems.
A stale metadata export accounted for one additional refusal.

**A confirmed conflict remained visible even when Git could not establish the inventory.** The organizer reported both problems when a tracked file was missing or Git itself was unavailable.
For the missing tracked file it also reported that the ID could not be verified.

**Lowering only the inventory check to a warning let all six hidden conflicts through.** With `--identity-check ambiguous inventory warn`, a visible conflicting ID or a known recording without a verifiable ID still stopped the addition.
Conversely, lowering either ID check alone left the inventory error in force.
With `--archive-lookup --identity-check archive inventory warn`, a simulated connection failure allowed an incorrect grouping.

## How we tested

The [runner](run.py) compared CLI commits `1871cd98` and `8c66d49e` in copy mode with synthetic NWB files.
The earlier commit reproduced all 38 decisions and request counts from the 19 original pairs.
We added 22 cases, including disposable Git checkouts and synthetic SHA-256 annex links.
We compared original HDF5 IDs and paths with the destination after each command, including recordings withheld from the local copy.
No refusal changed destination files, and all original recordings remained intact.

We intercepted HTTP and supplied synthetic draft responses.
Each version attempted 25 requests in the 30 paired lookup cases and zero by default.
The stale metadata export and four cases with Git problems stopped before a request.
We ran 44 additional commands with explicit warning or error settings on the revised version, including one simulated draft request.
There were no live requests.

The [decision table](results/decisions.csv) shows IDs as `subject/session`.
`grouped` means different subject IDs together, `split` means one ID in two folders and `reuse` means a correct repeat.
The error and warning columns preserve simultaneous findings.
The [provenance record](results/provenance.json) identifies the inputs and lists the options for each mode.

From the audit root, check the saved results or repeat the experiment with a local CLI repository containing both commits.

```sh
pixi run --locked python -m final_audit.inventory.run
pixi run --locked --manifest-path experiments/pixi.toml python -m final_audit.inventory.run \
  --cli "$CLI" --revision 8c66d49e --out scratch/inventory-new
```
