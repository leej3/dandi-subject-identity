# Can an uploader trust a saved list of recordings?

This experiment asks whether `dandi upload` can use a saved `assets.jsonld` manifest to check for changes since `dandi organize` placed a recording offline.
The manifest lists the archive’s recording paths and metadata at the time it was generated.
We ran the CLI against simulated drafts and measured how many records it checked for one new session and for 52 sessions.
We stopped every transfer before any data left the computer.

## Which conflicts would the uploader catch?

**The proposed uploader stopped all six conflicts when the draft stayed unchanged during the search and the server returned a complete listing.** All four compatible additions could proceed.
In one more test, a recording had no participant ID.
The uploader stopped and reported insufficient identity evidence.

Using the latest available manifest alone would have let five of the six conflicts through.
It would also have blocked one legitimate addition because the draft had already corrected an ID that was still wrong in the manifest.
The Archive stores the manifest in Amazon S3.
Its ETag lets a client check whether the saved file has changed.
The [archive review](../manifest_authority/README.md) explains why that file can lag behind the draft.
We also modeled checking the current number of recordings, the file contents at each path or each asset’s unique identifier (UUID).

| Check before transfer | Conflicts allowed out of 6 | Compatible additions blocked out of 4 | Missing ID allowed out of 1 |
| --- | ---: | ---: | ---: |
| Earlier CLI, proposed filename only | 6 | 0 | 1 |
| Proposed CLI, current recordings for the subject | 0 | 0 | 0 |
| Model, latest available manifest by S3 ETag | 5 | 1 | 1 |
| Model, reuse saved IDs if the count matches | 3 | 1 | 0 |
| Model, reuse if paths and file contents match | 1 | 1 | 0 |
| Model, reuse if paths and asset UUIDs match | 0 | 0 | 0 |

**An unchanged file can acquire a different participant ID.** In one test, the participant changed from `A_B` to `A-B` at the same path.
The file and checksum stayed the same.
Trusting the saved ID would have let another `A_B` recording enter that folder.
The current draft metadata exposed the conflict.

The [ordinary update procedure](../manifest_authority/README.md#how-much-can-the-uploader-reuse) assigns a new asset UUID on this kind of edit.
That made a smaller search for paths and UUIDs work in these tests.
In a separate hypothetical test, we changed the ID while keeping the UUID.
The shortcut missed the conflict and the proposed CLI caught it.
Relying on UUIDs would require a guarantee that all relevant changes invalidate the old UUID, plus a trustworthy association between each saved UUID and its metadata.

## When can the current search still fail?

**An incomplete or unavailable listing can stop a legitimate addition.** The CLI blocked two matching additions when one listing was truncated and another returned HTTP 403.
It also stopped a third addition when the truncated listing hid a conflict.
In all three cases it reported insufficient inventory evidence.
Lowering that check to a warning let all three proceed, including the hidden conflict.
After the warning the CLI checked only the proposed filename, missing the conflict at a different path.

**A change between pages can escape detection.** A stable draft with 1,001 relevant recordings revealed a conflict on the second page.
In a separate trial, we changed the first recording's participant ID after the uploader had read the first 1,000 records.
The paths remained distinct and the total stayed at 1,001.
The uploader would have proceeded despite the new conflict.
A consistent revision across pages would address this race.
To cover changes after the last read as well, the server would need to check that revision again when accepting a write.

## How much does one check cost?

**For subjects on a single page, the proposed CLI used one request for both unchanged and edited drafts.** Comparing UUIDs saved 340 bytes on an unchanged subject.
When a recording or ID changed, checking UUIDs first cost an extra request.
Checking the S3 object first and then querying the draft always added a request.

| Draft at upload time | Proposed CLI | Model, S3 object alone | Model, check UUIDs first |
| --- | ---: | ---: | ---: |
| Unchanged | 1 GET, 618 bytes | 1 GET, 0 bytes | 1 GET, 278 bytes |
| Conflicting addition, refreshed manifest | 1 GET, 1,200 bytes | 1 GET, 980 bytes | 2 GETs, 1,718 bytes |
| Conflicting addition, unchanged manifest | 1 GET, 1,200 bytes | 1 GET, 0 bytes, missed conflict | 2 GETs, 1,718 bytes |
| Same file, participant edited | 1 GET, 618 bytes | 1 GET, 0 bytes, missed conflict | 2 GETs, 896 bytes |

These are synthetic response bodies before compression.
One matching recording was already present before the edit.
The S3 model starts with a saved object and its ETag.
It counts only the requests made at upload time.
The second-page conflict required two requests and 1,001 metadata records from the proposed CLI.

## What does checking 52 additions cost?

**One batch needed one asset request.** For separate commands the uploader checked the growing subject folder 52 times, at no extra request cost over checking just the proposed filenames.
The responses grew from one metadata record to 52.
All 52 compatible additions reached the transfer step in either workflow.

| Method and selection | Asset GETs | Rows returned | JSON bytes | Local gzip bytes |
| --- | ---: | ---: | ---: | ---: |
| Earlier CLI, separate or batched | 52 | 0 | 2,132 | 2,912 |
| Proposed CLI, separate | 52 | 1,378 | 802,771 | 157,910 |
| Proposed CLI, batch | 1 | 1 | 618 | 359 |
| Model, recheck the unchanged manifest then search, separate | 104 | 1,378 | 802,771 | 157,910 |
| Model, compare UUIDs to a fixed snapshot, separate | 103 | 2,755 | 1,134,512 | 235,777 |
| Model, retain each accepted asset's UUID and IDs, separate | 52 | 1,378 | 332,359 | 78,226 |

**Keeping a fixed snapshot can cost more requests than reading current metadata directly.** After the first addition, the smaller UUID listing disagreed with the saved snapshot on all 51 subsequent calls.
Each difference required another request for current metadata.
Saving every accepted asset's UUID and IDs would avoid those follow-up requests in this idealized sequence.
The uploader would still need to check the current paths and UUIDs each time.

Each command also made one schema request and one authentication request.
The proposed CLI therefore made 156 requests for 52 separate commands and three for one batch before transfers.
These are counts from the intercepted commands.
The byte totals describe small synthetic responses, with each body compressed separately for the gzip estimate.
In a [separate public measurement](../manifest_live/README.md), a real two-recording subject search transferred 2,038 bytes with metadata and 446 without it.
Rechecking the unchanged manifest took one more request and 118.5 ms for a response with no body.

**Local command times were similar with and without the ID checks.** Across 52 separate commands the two versions differed by 7 ms on the warm runs.
On both versions the batch took longer locally.
The [upload loop](https://github.com/dandi/dandi-cli/blob/a1b9fd084bbe7841e86d6fc18c862beda1481e5f/dandi/upload.py#L580-L587) can pause for half a second when ten files are pending.
This test used one worker and omitted network time, process startup and data transfer.
It cannot predict end-to-end upload time.

| Time for 52 additions | First pass | Median of three warm passes |
| --- | ---: | ---: |
| Earlier CLI, separate | 2.527 s | 1.146 s |
| Proposed CLI, separate | 2.430 s | 1.153 s |
| Earlier CLI, batch | 2.587 s | 2.589 s |
| Proposed CLI, batch | 2.601 s | 2.602 s |

## How we tested

The [runner](run.py) reuses the [upload experiment](../upload/README.md).
It exported CLI commits `8c66d49e` and `a1b9fd08`, checking that the latter has the same `dandi` source tree as `7f05857b`.
We organized synthetic NWB files for subject `A_B` into `sub-A+B` and selected session 2 for each individual conflict test.
For each CLI version we ran the separate commands followed by the batch in the same Python process, repeating this sequence four times.
The first pass followed the individual conflict tests in the same cache, and the batch followed the 52 separate commands.
The timings do not represent a fresh installation.
We intercepted HTTP requests and the start of each file transfer, blocked socket access and verified local file checksums.
A false reuse means that the command would have started a transfer into a folder occupied by a different participant.
These deliberately chosen cases do not estimate how often users encounter such conflicts.

The 11 complete, stable tests cover an unchanged draft, matching and conflicting additions with either current or lagging manifests, a different path at the same count, replaced contents, two metadata-only ID edits in opposite directions, a missing ID and a second-page conflict.
The warning tests changed only the applicable setting via `--identity-check archive <finding> warn`.
Lowering `conflict` or `unverified` also allowed the corresponding addition.
The incomplete listings, hypothetical UUID-preserving edit and concurrent edit are separate from the 11 tests.

The [command records](results/observations.csv) distinguish the earlier CLI (`prior`), proposed CLI (`current`) and proposed CLI served the saved snapshot instead of current records (`replay`).
The `proceeds` field counts intercepted transfers.
The `elapsed_ns` field measures the local command, including validation, response handling and simulated HTTP calls.
We compressed the synthetic JSON locally at gzip level 9 after timing each command.
The CLI does not import the S3 object.
For the replay we returned the saved participant and session metadata through the same simulated API.
The [models](results/models.csv) use these recorded decisions to evaluate alternative policies.

- For `etag`, an unchanged S3 object returns HTTP 304 and the model uses the saved decision.
  Four missed conflicts had unchanged objects.
  A fifth came from a regenerated object with an unrelated publication update that still predated the conflicting replacement.
  The two fully refreshed objects contained current IDs.
- For `count`, `blob` and `asset_id`, the model requests the subject listing without metadata and compares the total, path and content reference, or path and UUID respectively.
  On any mismatch it requests the full subject listing with metadata.
  Incomplete and denied responses stop the check.
- For the 52 separate additions the simulated draft gained one matching session after each success.
  The batch started with just the first session in that folder.
  The `asset_id+receipts` model assumes that each separate transfer returned the stored UUID and verified IDs.
  We did not exercise server writes.

The [run record](results/provenance.json) gives source hashes, package versions and result hashes.
To check the saved results from the audit root, run

```sh
pixi run --locked python -m final_audit.manifest_upload.run
```

For a new offline run, set `CLI` to a local DANDI CLI repository with both commits and a configured `.venv`.
Choose a new output directory.

```sh
pixi run --locked python -m final_audit.manifest_upload.run \
  --cli "$CLI" --out scratch/manifest-upload-new
```
