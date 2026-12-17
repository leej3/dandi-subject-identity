# Can the public archive help the CLI find a folder missing from a local copy?

We ran four `dandi organize` previews against the public draft of [Dandiset 001203](https://dandiarchive.org/dandiset/001203/draft) on December 17, 2026.
The local copy initially contained only the Dandiset ID.
We checked whether the organizer could find the existing folder, what it sent to the archive and whether a local ID conflict would still stop the addition.
The requests were live.
No files were moved or uploaded.

**All three previews with matching IDs proposed the same existing folder and session spelling.** The default command downloaded the draft's list of 706 assets, the [manifest](https://dandiarchive.s3.amazonaws.com/dandisets/001203/draft/assets.jsonld).
With `--allow-archive-lookup`, the next command checked whether that manifest had changed.
Neither request sent a subject label.
With `--force-latest`, the CLI sent the public subject pattern and found both earlier recordings directly in the draft.

**The organizer stopped when a local recording in that folder had a different participant ID.** The error identified the file and both IDs.
We deliberately put the file in the wrong folder for this test.
The two recordings returned by the live archive agreed with the incoming ID.

## What did each preview cost?

Each command made one anonymous GET.
The archive request took most of the time in every case.
Even the check that returned no body took about a quarter of a second.

| Preview | Response | Body bytes | HTTP time | Other command time | Total time |
| --- | --- | ---: | ---: | ---: | ---: |
| Default, empty cache | Manifest, 200 | 1,148,808 | 733.7 ms | 25.4 ms | 759.1 ms |
| `--allow-archive-lookup` | Manifest unchanged, 304 | 0 | 247.4 ms | 12.1 ms | 259.5 ms |
| `--force-latest` | Two recordings, 200 | 2,029 | 303.7 ms | 5.0 ms | 308.7 ms |
| `--force-latest` with local conflict | Two recordings, 200 | 2,072 | 225.0 ms | 13.4 ms | 238.4 ms |

These are individual observations in order of execution.
Network delays vary, and the commands shared a local cache.
The manifest and both subject searches agreed here.
The 304 confirmed only that the manifest on Amazon S3 was unchanged.
Recent changes to the draft can still be missing from it.
The [offline audit](../manifest_cli/README.md) tests that risk and measures 52 separate additions.

## How we tested

The [runner](run.py) exported CLI commit `3bd4356e5cd9a9b3794925e34e74e9a00bb7ffd5` and invoked its Click command in a temporary directory with a private home and cache.
The initial `dandiset.yaml` contained only `identifier: DANDI:001203`.
Each command previewed the same synthetic NWB file with `-J 1 -f dry --required-field=session_id`.
We verified that the previews left the destination paths unchanged.

The input used two IDs from the [saved public metadata](../manifest_live/README.md).
The participant was `6197_20190718_daijobuDiscD4` and the session was `6197-2019-07-18-16-31-26-daijobuDiscD4`.
The folder on the archive uses hyphens in place of the participant ID's underscores.
The new file lacked the earlier recordings' modality suffix, so the proposed filename was available.
Before the fourth command we added a synthetic file for another public participant, `Ast_NPX_06`, to that folder locally.

The runner allowed only the expected URL for each command and blocked extra requests, credentials and retries.
Both forced searches sent the same [public query](https://api.dandiarchive.org/api/dandisets/001203/versions/draft/assets/?glob=sub-6197%2A20190718%2Adaijobudiscd4%2F%2A.nwb&metadata=true&order=path&page_size=1000).
The second participant's ID stayed local.
The CLI supplied the first response's ETag in its conditional request.

HTTP time includes connecting, receiving headers and reading and decoding the body.
Other command time is the remainder of the Click invocation, including local checks and measurement overhead.
The totals exclude interpreter startup, initial imports and fixture creation.
We counted response body bytes before decompression, excluding headers and transport overhead.
The two gzip responses decoded to identical 7,843-byte bodies.

## Verify or repeat the check

From the audit root, verify the [saved observations](results.json) offline with Python 3.12.

```sh
python -B final_audit/manifest_check/run.py
```

This checks the script hash, request URLs, status codes, cached ETag, timing arithmetic and CLI decisions.
It compares decoded response hashes with the [December 16 capture](../manifest_live/results.json).
The saved observations contain no raw response bodies.

To repeat the **four live reads**, set `CLI` to a checkout containing the pinned commit and its Python environment at `.venv`.
Use a new result file to preserve the original observations.

```sh
mkdir -p scratch
"$CLI/.venv/bin/python" -B final_audit/manifest_check/run.py \
  --live "$CLI" --result scratch/manifest-check-new.json
```

A changed draft or response format can cause the comparison with the original observations to fail.
Review the new results before drawing conclusions about a change in CLI behavior.
