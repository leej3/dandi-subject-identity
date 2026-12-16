# When can a successful addition still group different IDs?

The [17 paired stress tests](cases.csv) use synthetic recordings and the [pinned CLI](../revision.json).
Each pair runs the same addition once by default and once with `--archive-lookup`.
These cases deliberately target failure modes.
They contribute no observations to the four workflow denominators.

**Two failures occurred with all files readable.** A stale metadata export let two subject IDs share a folder.
A dot in an existing subject label hid a session collision.
Both failures persisted with archive lookup enabled.

| Situation | Default | With simulated draft lookup |
| --- | --- | --- |
| Current JSON Lines input for an existing file and a conflicting arrival | Refused | Refused |
| Same export after replacing the prior file on disk | Grouped different subjects | Grouped different subjects, even with the current draft record |
| Different session IDs under `sub-A+B` | Refused | Refused |
| Same session test under nonconforming `sub-A.B` | Shared session label | Shared session label |
| Missing indexed file, Git available | Refused | Refused before any request |
| Same indexed omission, Git executable unavailable | Warned, then grouped different subjects | Warned, then refused on draft evidence |
| Omitted repeat in a legacy folder, current listing | Split the subject | Reused the legacy folder |
| Omitted conflicting subject, current listing | Grouped different subjects | Refused |
| Successful empty listing for either omission | Split or grouped | Same as default |
| Omitted conflicting subject, draft has a different version at that path | Grouped different subjects | Grouped different subjects |
| Omitted conflicting subject, simulated connection failure | Grouped different subjects | Refused |

For an omitted file, “grouped” and “split” describe the result **if the original recording returns to its original path**.
The CLI sees only the destination, the Git index when present and accessible, and any requested draft response.
It cannot infer that an empty draft lacks an unuploaded file.
A draft record for another version has a different digest, but an absent local path has no local content key to compare.

## What the controls show

- The JSON Lines export contains both file paths and their original IDs.
  After export, we replaced the prior recording with a file whose subject changed from `A_B` to `A-B`.
  The CLI trusted the supplied ID.
  This case tests the freshness of user input independently of the persistent cache.
- The old session is `D_1`, and the new session is `D-1`.
  In the dotted case the filename parser stops at the first dot in `sub-A.B_ses-D+1.nwb`.
  It misses the existing session label.
  The incoming recording adds a behavior modality, so the CLI writes a different filename with the same `ses-D+1` label.
  The subject ID stays the same.
- With an ordinary readable file at the exact draft path, both modes followed the local recording.
  Matching IDs permitted reuse even when the draft disagreed.
  A local conflict stopped the addition even when the draft agreed.
  Local success does not establish agreement with the next upload.
- Two additional controls test the deferred plain-subject case separately.
  A recording for `Y` was already misfiled under `sub-X`.
  An arrival for `X` sharing the original session ID joined it in both modes.
  A different session ID producing the same ambiguous session label stopped in both modes.

## How to check

The [runner](__main__.py) stages the pinned proposal in scratch space and calls the actual Click command with a single worker, copy mode and explicit session labels.
It reads subject and session IDs directly from HDF5 and checks SHA-256 for every prior and added NWB.
All 34 invocations preserved the earlier bytes, including withheld files.
Each success wrote exactly one new recording and every refusal left the recording inventory unchanged.
The Git cases use a local index with the original file staged and then removed from the working tree.

The [transport fixture](../controls/draft.py) intercepted 16 GET attempts including one simulated connection error.
The worker blocked network access and observed zero socket or DNS attempts.
In the CSV, `flag=1` enables lookup.
The `prior`, `incoming` and `draft` columns refer to synthetic file keys in the [run record](provenance.json).
The special values `empty` and `offline` distinguish a valid empty listing from a transport error.

From the worktree root, check the saved evidence offline or rerun with the pinned private checkout and a fresh output path.

```sh
pixi run --locked python -m recheck.edge --verify
pixi run --locked --manifest-path experiments/pixi.toml python -m recheck.edge --cli "$CLI" --out scratch/edge
cmp recheck/edge/cases.csv scratch/edge/cases.csv
```

Two independent fixture builds produced identical CSVs.
PyNWB creates new object IDs, so the recorded file hashes identify each run individually.
