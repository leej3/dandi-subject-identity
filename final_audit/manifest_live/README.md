# Can a saved DANDI manifest support offline organization?

This report compares the public [`assets.jsonld` manifest](https://dandiarchive.s3.amazonaws.com/dandisets/001203/draft/assets.jsonld) for Dandiset 001203 with its [draft asset listing](https://api.dandiarchive.org/api/dandisets/001203/versions/draft/assets/?metadata=true&order=path&page_size=1000) on December 16, 2026.
It asks what the organizer can learn from a local copy and what the uploader still needs to check with the Archive.

## What a local copy can tell the organizer

The manifest contained every path and participant ID we found in the draft.
Both sources listed 706 distinct paths, with no duplicates.
Asset identifiers, sizes, DANDI ETags and SHA-256 digests agreed at every path.
Several paths shared content, with only 692 distinct SHA-256 values.
A checksum alone cannot identify the path.

The 83 NWB recordings in 81 subject folders each had one participant ID.
All 83 had a session record, but only 82 supplied a session ID.
Neither source contained `wasDerivedFrom`, so this example tells us nothing about the quality of specimen metadata.
The only differences in asset metadata were `datePublished` and `publishedBy`, present only in the API for all 706 assets.

A local copy can therefore supply evidence about recordings missing from a checkout, including their identities where available.
The organizer still needs to establish which Dandiset and snapshot the copy covers, verify its integrity and include subsequent local additions.
The file itself is a [JSON array of asset metadata](https://github.com/dandi/dandi-archive/blob/e2dfbd4cbea2ef4d7831c0e94410333f3c15fc47/dandiapi/api/manifests.py#L104-L118).
It has no independent total or draft revision to tell a reader that the list is complete.

## What the uploader still needs to check

Rechecking the manifest cannot establish that a draft is current.
S3 returned `304 Not Modified` for the saved ETag.
That [response concerns the S3 object](https://docs.aws.amazon.com/AmazonS3/latest/API/API_GetObject.html).
The Archive [queues draft manifest generation separately](https://github.com/dandi/dandi-archive/blob/e2dfbd4cbea2ef4d7831c0e94410333f3c15fc47/dandiapi/api/tasks/scheduled.py#L90-L107), so a newly added recording can be missing from an unchanged manifest.

In this example S3 last modified the object on October 27.
The API reported November 3 for the draft and for all 706 asset records.
Those dates differed even though we found **no missing paths or changed identities**.
The API record timestamps are separate from the modification dates inside asset metadata.
The [draft information](https://api.dandiarchive.org/api/dandisets/001203/versions/draft/info/) advertised the API listing as its `manifestLocation`.
We found no shared revision in these responses that tied the S3 object to the current draft.

Before writing, the uploader can use a current API listing that covers all relevant paths and provides the identity evidence it needs.
A listing without metadata can establish which paths exist, but omits the participant and session IDs.
A count alone would miss a replacement at one path.
Concurrent changes after a read remain possible.
We made no uploads and observed no live conflict in this comparison.

## How much a lookup transferred

For one subject, a single API request returned the same two NWB records as the full listing.
Including metadata added 1,592 bytes for that subject.
For the whole draft, the compressed API listing with metadata transferred about one fifth as many bytes as the S3 download.

| One public GET per row | HTTP status | Body bytes received | Decoded bytes | Elapsed ms |
| --- | ---: | ---: | ---: | ---: |
| S3 manifest | 200 | 1,148,808 | 1,148,808 | 264.7 |
| S3 manifest with saved ETag | 304 | 0 | 0 | 118.5 |
| API draft information | 200 | 3,729 | 13,890 | 92.8 |
| API all paths without metadata | 200 | 54,384 | 255,348 | 230.3 |
| API all paths with metadata | 200 | 234,108 | 1,717,619 | 365.3 |
| API one subject without metadata | 200 | 446 | 694 | 90.2 |
| API one subject with metadata | 200 | 2,038 | 7,843 | 98.7 |

The API used gzip.
S3 sent the full object uncompressed despite accepting requests with `Accept-Encoding: gzip`.
Compressing the downloaded file locally at gzip level 6 produced 151,008 bytes.
That figure estimates storage space.
The table shows actual response bodies, excluding headers and transport overhead.
Each timing includes a fresh HTTPS connection through the last response byte and excludes decompression and JSON parsing.
These are single observations, so small timing differences may reflect network variation.

## Methods and reproduction

[The reader](fetch.py) made seven measured, unauthenticated GETs between 22:04 and 22:06 UTC.
Two earlier setup requests were excluded after the reader failed to recognize a gzip header.
The reader requested 1,000 rows per page in path order.
For the subject queries it chose the folder with the most direct NWB recordings, breaking ties alphabetically, then used the CLI pattern that replaces punctuation with wildcards.
[The comparison](run.py) checked those results against all matching paths in the complete response.
The requests were sequential and did not lock the draft.

The comparison rejects duplicates and incomplete pages.
It checks each manifest record against the API metadata under the same path, distinguishes missing fields from null values, and checks the path, asset ID and size against the outer API record.
It counts usable IDs only when the recording has exactly one entry of the relevant type with a nonblank identifier.

[Saved results](results.json) include timings, selected headers, SHA-256 hashes and aggregate counts.
The repository omits raw responses.
From the repository root, check the saved observations and script hashes offline with

```sh
pixi run --locked python -m final_audit.manifest_live.run
```

To sample the public draft again, use fresh paths.
The first command makes at most seven GETs and saves the bodies.
The second recalculates the summary offline from those bodies.
A later draft can yield different results.

```sh
pixi run --locked python -m final_audit.manifest_live.run --live \
  --capture scratch/manifest-new --out scratch/manifest-new/results.json
pixi run --locked python -m final_audit.manifest_live.run \
  --capture scratch/manifest-new --out scratch/manifest-new/results.json
```
