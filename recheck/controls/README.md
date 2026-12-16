# What changed in actual organizer runs?

The revised CLI refused the legacy session conflict in both modes.
By default, a missing entry in the local Git checkout also stopped the command.
For ordinary copies with no Git index, the CLI could still place different subjects together when a recording was missing.
With `--archive-lookup`, the CLI caught both hidden conflicts when they appeared on page two of a simulated draft response.
An empty draft result left the same gap as a local omission.

## Comparing the four workflows

The [workflow table](results/scenarios.csv) repeats the [earlier sequences](../../followup/trials/README.md) with real synthetic NWB files.
Each mode has 52 Click outcomes and three direct validation runs.
The [changes table](results/changes.csv) lists every difference in exit status, reason, placement or cache hit compared with the recorded prior run.
That run blocked outbound requests.
This run supplied simulated responses to the new draft queries.

| Workflow | Result |
| --- | --- |
| Existing layouts | Validation left all five files unchanged. It flagged four older label spellings and one ID mismatch. A fresh batch of the mixed pair failed. |
| Returning subjects | All six recording, session and new-session trials reused the intended folder with either the incoming files alone or the earlier recordings included. Two different session IDs under one subject now failed under both spellings. |
| New subjects | Two deliberate collisions failed. Unrelated additions and repeats succeeded despite mixed or unreadable files elsewhere. |
| New Dandisets | The five ordinary additions agreed with a single batch in both orders. A conflicting subject stopped on arrival. The conflicting batch failed in both orders. |

In the [37 original controls](results/cli.csv), each mode reused nine matching ambiguous subject labels and refused all eleven distinct-ID and two mixed-folder cases.
Other cases include case sensitivity, session identity, naming conflicts and the deferred plain-label mismatch.
The [default naming trials](results/defaults.csv) still produced a destination conflict when successive sessions targeted a single filename.

## How complete was the evidence?

The [omission table](results/omissions.csv) reconstructs the original folder membership from the hashes of visible and withheld recordings.
In `partial-omission`, adding the incoming file would extend an already mixed folder.
In `absent-folder`, it would mix two different subjects for the first time.
Without Git, the default command accepted both.
The opt-in command requested two simulated pages per case, warned once about missing recordings and refused both additions.
With a local Git index marking a missing path as skip-worktree, both modes refused before making a request.

The [additional controls](results/partial.csv) vary the evidence for those same underlying situations.
These variations are sensitivity tests and should not be added up as independent incidents.

- Matching evidence on the second page restored the earlier hyphen spelling.
  Missing or multiple participant IDs, mismatched metadata paths, an incomplete listing and a transport failure all caused opt-in refusals.
- A successful response with zero records allowed the addition even though the complete fixture had a different subject in the same folder.
  A draft cannot reveal a recording absent from both inventories.
- A simulated dropped link worked with matching digest and identity.
  A wrong digest or missing participant ID prevented reuse.
  The link used a synthetic SHA-256 annex target.
  No annex repository was initialized.
- An omitted legacy session could be reused with matching draft metadata.
  A different or unknown session ID caused a session refusal despite a matching subject.
  Without the draft, these requests used a separate plus-spelled folder.

## Fresh-process cache results

Both modes accepted 15 of the [22 cache trials](results/cache.csv) and refused seven, as before.
All four ordinary modes now had a persistent hit and zero measured opens of the earlier recording.
Previously only symlinks did.
Copy, move and hard link each went from four open attempts to zero.
The four changed-file controls all missed, read the replacement and stopped.
A conflicting cached identity also stopped the addition.
All four transfers from 0.85.0 still required local reads.
The dropped-link cache trial supplied no matching draft asset.

The probe checked for a valid cache entry before the second invocation and verified its original subject and session IDs.
Open counts track Python file opens and h5py file constructions during the CLI call.
They exclude the separate digest checks.
Each mode used its own cache, with a fresh interpreter for the cache probes and another for release-to-proposal transfers.

## Evidence and reproduction

[The runner](worker.py) used the pinned Click command with one job and synthetic files shared across modes.
The [transport](draft.py) replaced HTTP sends, checked the prepared request and returned records derived from the fixture IDs.
A full first page of 1,000 longer labels matched the broad wildcard but lay outside the requested subject scope.
The relevant records followed on page two.
A Python audit hook blocked socket connections and DNS.
These trials measure specific decisions and request counts.
They cannot estimate population rates or live service reliability.

[Per-invocation evidence](results/proof.jsonl) records 300 Click calls, including setup.
Each mode made 146 calls, and 0.85.0 prepared eight transfer fixtures.
All 106 refusals left the destination recordings unchanged.
Successful additions preserved earlier files and matched the input hashes.
The 129 simulated HTTP sends include setup.
No request reached a live service.
The [run record](results/provenance.json) binds the source revision, packages, reference tables, synthetic IDs and SHA-256 hashes.
PyNWB generates fresh UUIDs on each run.

Verify the saved results offline from the repository root.

```sh
python -m recheck.controls.check
```

To repeat the experiment, set `CLI` to the pinned local checkout.
Use a separate output directory to preserve the recorded fixtures and results.

```sh
pixi run --locked --manifest-path experiments/pixi.toml python -m recheck.controls --cli "$CLI" --out "$TMPDIR/identity-controls"
python -m recheck.controls.check --out "$TMPDIR/identity-controls"
```
