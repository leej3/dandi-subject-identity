# What if the draft changes after a recording is organized?

This experiment tests whether `dandi upload` catches a conflicting ID in the target draft after `dandi organize` has placed a recording offline.
We ran both commands on synthetic NWB files and simulated the archive.
We intercepted every request and stopped at the point where the command would start uploading each file.
No data left the computer.

## Can a change in the draft stop an upload?

**A newly added recording for a different ID stopped the entire upload before the first file transfer.** The local Git checkout had a recording for subject `A_B` in `sub-A+B`.
The organizer added the next session to that folder without contacting the archive.
We then added a recording for `A-B` to the simulated draft in the same folder, at a different path.

The earlier uploader checked only whether the proposed filename was already taken and would have proceeded.
The revised uploader found the new recording, reported both IDs and stopped.
This also worked when the draft used the older folder spelling `sub-A-B`, when all labels contained only letters and digits and when the conflict involved a session ID.
Skipping ordinary file validation did not disable the ID check.

**A newly occupied filename also stopped a forced replacement.** The organizer initially named a recording for session `2` as `sub-N/sub-N.nwb`.
The draft then acquired a recording for the same participant and session `1` at that exact path.
Even with `--existing force`, the uploader caught the different session IDs before transfer.
The filename contained neither session ID.

**The check covers the whole selection before uploads start.** When the conflict affected the second of two subjects, neither file reached the upload step.
When we selected 52 recordings for one subject with a conflict, none reached it.
With matching IDs, all 52 did.

**Matching IDs can still end up in separate folders.** When the draft used `sub-A-B` for the same ID `A_B`, the revised CLI warned that uploading to `sub-A+B` could split the recordings.
It allowed the upload to proceed.
A search that also returned an unrelated subject and a nested NWB file did not cause a false conflict.

## How many extra requests did the check need?

**For one new recording, checking the subject took the same number of requests as checking the proposed path alone.** The revised uploader used the subject listing to check both the earlier IDs and whether the proposed path was taken.
It shared the listing across files for the same subject.

| Selection and draft | Earlier asset requests | Revised asset requests | Change |
| --- | ---: | ---: | ---: |
| One new recording, one page for the subject | 1 | 1 | 0 |
| Two recordings for different subjects | 2 | 2 | 0 |
| One file already present with an identical checksum | 2 | 1 | −1 |
| One new recording, conflict on the second page | 1 | 2 | +1 |
| 52 recordings for one subject, separate commands | 52 | 52 | 0 |
| The same 52 recordings in one command | 52 | 1 | −51 |

Both versions also made one schema request and one authentication request per command.
The table counts only requests for assets and their metadata before or between intercepted transfers.
It excludes all requests to transfer data or write to the archive.

**Equal request counts can hide a difference in the amount of metadata returned.** In the 52 separate commands, the simulated draft started with one recording and grew by one after each successful check.
The revised uploader received 1,378 metadata records across the 52 searches, from one on the first call to 52 on the last.
The earlier path searches found no matching assets.
In one batch the revised uploader needed only the initial recording's metadata.
Longer listings can require additional pages.

## What happens when evidence is missing?

**Missing IDs and incomplete listings stopped uploads for different reasons.** An earlier recording without a usable participant ID produced `[archive unverified]`.
A truncated listing or a rejected request produced `[archive inventory]`.
An ID that differed produced `[archive conflict]`.

We lowered each of these three findings to a warning in turn with `--identity-check archive <finding> warn`.
For each problem, only changing the corresponding setting let the file reach the upload step.
Allowing a confirmed conflict would let different IDs share a folder.

**A warning for an incomplete inventory did not authorize overwriting a conflicting file.** We simulated a truncated response that omitted an earlier recording at the exact path the user wanted to replace.
With `--existing force` and `--identity-check archive inventory warn`, the uploader made two more requests after the incomplete search.
It checked the exact path and fetched the file's metadata.
The IDs differed, so the uploader stopped before a transfer.

## How we tested

The [runner](run.py) exported both versions from a local CLI repository.
We compared `8c66d49e` with `7f05857b` on 73 commands each, then ran ten additional commands with warning settings on the revised CLI.
Among the 73 paired commands, the revised uploader stopped nine for confirmed conflicts, three for insufficient inventory evidence and one for an unverifiable ID.
These deliberately selected cases include repeated scenarios, so the counts cannot tell us how often a user encounters a conflict.
The [run record](results/provenance.json) includes the full commit IDs, package versions and file hashes.

We created a temporary Git checkout with a Dandiset identifier and two earlier recordings.
A replacement tree in a local clone supplied the committed layout without creating commits or contacting a remote.
We used the revised organizer to add 52 sessions for one subject and four control recordings, one file per command.
All 56 additions succeeded offline.
We checked each destination against the source file's checksum.
We requested session labels in every filename except `sub-N/sub-N.nwb`.
Both uploaders then received the same selected files and simulated draft changes.

We ran the upload command with one worker and the default validation policy, except for the explicit validation control.
We used an isolated cache and suppressed the NWB Inspector version check.
We configured a synthetic instance and supplied the draft responses at the HTTP transport layer.
We checked the selected instance, authentication header and query parameters.
We intercepted the file upload method to count which paths reached it, blocked network access and checked that local NWB files stayed unchanged.

The [decision table](results/trials.csv) records the number of files that reached the intercepted method in `intents`.
The `paths`, `subjects` and `details` columns count exact-path searches, pages of subject results and separate asset metadata requests.
`additional_gets` measures the change from the earlier uploader on the same case.
The `split_advisory` column records a warning when one participant ID could occupy two folders.
Rows beginning with `individual-` give the 52 successive checks.
The warning controls are separate from the paired comparison.

The experiment measures client decisions against a simulated service.
It does not measure network latency, test server writes or rule out changes after the last search.

## Reproduce the results

From the audit root, verify the saved outcomes without a CLI checkout.

```sh
pixi run --locked python -m final_audit.upload.run
```

For a fresh run, set `CLI` to a local dandi-cli repository containing both commits with the CLI dependencies installed in `.venv`.
Use a new output directory.

```sh
pixi run --locked python -m final_audit.upload.run \
  --cli "$CLI" --revision 7f05857b --out scratch/upload-new
```
