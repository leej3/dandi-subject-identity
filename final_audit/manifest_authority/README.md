# Can a saved DANDI manifest replace an archive search?

This review asks when `dandi organize` and `dandi upload` can rely on `assets.jsonld`, the archive’s list of files and their metadata.

**A trusted manifest can support offline additions to a known snapshot.**
It can reveal a folder missing from a local copy.
It cannot tell the uploader whether someone added a conflicting recording five minutes ago.
The [revised organizer](../manifest_cli/README.md) attempts an anonymous manifest request by default.
Only a subject search requires permission during organization.
Upload checks the target draft separately.

## What can the organizer trust offline?

**A complete Git checkout already suffices.**
In [Dandiset 001203][tree], the [committed inventory][sidecar] contained 706 records.
Its 83 NWB paths matched all 83 NWB symlinks in Git.
[Retrieving the content][get] is a separate operation.
The [earlier implementation][local] checked Git and visible paths without importing either `.dandi/assets.json` or the archive’s `assets.jsonld`.

For copies without Git, the [prototype](../manifest/README.md) explored a stricter policy than the implemented CLI.
The following conditions describe how to check a manifest against an independent listing at acquisition.

1. **Establish the source.** Save the complete download during an explicit lookup.
   Check the paths and IDs against an independent inventory covering the same scope, such as the complete draft API response for that subject.
   A download URL and a hash cannot show whether a folder was missing at acquisition.
   Record the archive, Dandiset, version, query, retrieval time, length and hash separately.
   Verify the bytes on reuse and reject unsafe paths, malformed entries and duplicate paths or asset IDs.
   A file supplied without this history could belong to another Dandiset.
2. **Account for local changes.** Add visible and tracked paths on each run.
   Reserve missing paths from the snapshot.
   For ambiguous additions, stop by default if the inventory is incomplete and suggest `--archive-lookup`.
   Restore missing local changes separately. The archive cannot recover an unuploaded recording.
3. **Verify IDs separately.** A dropped git-annex link accounts for a path.
   Before using archived IDs for that link, require the same path and [matching SHA-256][annex].
   Distinguish an unverifiable ID from two IDs that disagree.

## Why can a fresh download miss a conflict?

**The draft can change while the archive writes the manifest.**
Suppose the writer reads `sub-A+B` containing only recordings for `A_B`.
Someone then adds a recording for `A-B`.
The writer can [save the earlier list][storage] after that addition.
Even a later S3 `Last-Modified` time can accompany stale data.
An unchanged S3 ETag identifies the stored object alone.

| Signal | Why it cannot establish whether IDs changed |
| --- | --- |
| Same asset count and size | An equally large replacement preserves both. |
| Same path and [file digest][digest] | Editing a participant ID in archive metadata preserves the NWB bytes. |
| [Draft status and modification time][version] | The manifest carries no matching revision. [Validation][validation] also changes this timestamp. |
| Different publication fields | [Publishing][publish] adds [publication metadata][fields] without changing participant or session IDs. |

## How much can the uploader reuse?

**One subject search can cover many proposed files.**
Looking up exact filenames alone misses conflicting IDs in other sessions.
The [uploader][upload] checks subject folders through the [draft API][location] and [reuses exact matches][reuse] for replacement decisions.

A [smaller listing][compact] could save bytes by comparing every relevant path and asset identifier (UUID) with a trusted snapshot.
[Ordinary ID edits][change] create a [new UUID][uuid].
Relying on this shortcut would require an archive guarantee that every relevant ID edit does so.
It still costs one request per page.
If any pair differs, fetch current metadata.
The [asset change feed][audit] requires administrator access.

**A collaborator can still change page one while the uploader reads page two.**
An ID edit can preserve every path and count, or arrive after the final page.
To close both gaps, the server would need to identify the same revision of paths and IDs on every page and in the manifest, then reject writes against an outdated revision.

## How I checked

I inspected DANDI Archive `8fda9285` and CLI `a1b9fd08` and compared Git tree `709e791c` with its committed inventory and [timestamp][state].
The links pin each revision.
The concurrent edits are examples derived from source. This review made no network requests.

* [Adds and removals][pending] mark the draft pending.
  A [scheduled job][schedule] queues validation and [manifest generation][tasks] separately.
  The [60-second default][interval] sets the polling interval, with no completion deadline.
  The [writer][writer] emits all assets as a JSON array with no independent total or enclosing Dandiset ID.
* The [model][uuid] orders assets by creation time and database ID.
  The [API][api] filters before [offset pagination][pages] and reports the total on page one.
  The [CLI][check] orders by path, requests up to 1,000 rows and checks page links, duplicates and the final total.

[writer]: https://github.com/dandi/dandi-archive/blob/8fda92858c88482aaeb95b5e0bb807880ff476cf/dandiapi/api/manifests.py#L104-L118
[storage]: https://github.com/dandi/dandi-archive/blob/8fda92858c88482aaeb95b5e0bb807880ff476cf/dandiapi/api/manifests.py#L74-L83
[location]: https://github.com/dandi/dandi-archive/blob/8fda92858c88482aaeb95b5e0bb807880ff476cf/dandiapi/api/manifests.py#L32-L41
[digest]: https://github.com/dandi/dandi-archive/blob/8fda92858c88482aaeb95b5e0bb807880ff476cf/dandiapi/api/models/asset.py#L90-L95
[version]: https://github.com/dandi/dandi-archive/blob/8fda92858c88482aaeb95b5e0bb807880ff476cf/dandiapi/api/views/serializers.py#L186-L201
[validation]: https://github.com/dandi/dandi-archive/blob/8fda92858c88482aaeb95b5e0bb807880ff476cf/dandiapi/api/services/metadata/__init__.py#L81-L88
[publish]: https://github.com/dandi/dandi-archive/blob/8fda92858c88482aaeb95b5e0bb807880ff476cf/dandiapi/api/services/publish/__init__.py#L35-L48
[fields]: https://github.com/dandi/dandi-archive/blob/8fda92858c88482aaeb95b5e0bb807880ff476cf/dandiapi/api/models/asset.py#L291-L325
[compact]: https://github.com/dandi/dandi-archive/blob/8fda92858c88482aaeb95b5e0bb807880ff476cf/dandiapi/api/views/serializers.py#L479-L515
[change]: https://github.com/dandi/dandi-archive/blob/8fda92858c88482aaeb95b5e0bb807880ff476cf/dandiapi/api/services/asset/__init__.py#L115-L166
[uuid]: https://github.com/dandi/dandi-archive/blob/8fda92858c88482aaeb95b5e0bb807880ff476cf/dandiapi/api/models/asset.py#L105-L134
[audit]: https://github.com/dandi/dandi-archive/blob/8fda92858c88482aaeb95b5e0bb807880ff476cf/dandiapi/api/views/audit.py#L50-L59
[pending]: https://github.com/dandi/dandi-archive/blob/8fda92858c88482aaeb95b5e0bb807880ff476cf/dandiapi/api/services/asset/__init__.py#L89-L112
[schedule]: https://github.com/dandi/dandi-archive/blob/8fda92858c88482aaeb95b5e0bb807880ff476cf/dandiapi/api/tasks/scheduled.py#L91-L110
[interval]: https://github.com/dandi/dandi-archive/blob/8fda92858c88482aaeb95b5e0bb807880ff476cf/dandiapi/settings/base.py#L245
[tasks]: https://github.com/dandi/dandi-archive/blob/8fda92858c88482aaeb95b5e0bb807880ff476cf/dandiapi/api/tasks/__init__.py#L53-L62
[api]: https://github.com/dandi/dandi-archive/blob/8fda92858c88482aaeb95b5e0bb807880ff476cf/dandiapi/api/views/asset.py#L450-L525
[pages]: https://github.com/dandi/dandi-archive/blob/8fda92858c88482aaeb95b5e0bb807880ff476cf/dandiapi/api/views/pagination.py#L57-L109
[annex]: https://github.com/dandi/dandi-cli/blob/a1b9fd084bbe7841e86d6fc18c862beda1481e5f/dandi/support/organize.py#L130-L145
[local]: https://github.com/dandi/dandi-cli/blob/a1b9fd084bbe7841e86d6fc18c862beda1481e5f/dandi/organize.py#L746-L804
[upload]: https://github.com/dandi/dandi-cli/blob/a1b9fd084bbe7841e86d6fc18c862beda1481e5f/dandi/support/upload.py#L164-L219
[reuse]: https://github.com/dandi/dandi-cli/blob/a1b9fd084bbe7841e86d6fc18c862beda1481e5f/dandi/upload.py#L430-L448
[check]: https://github.com/dandi/dandi-cli/blob/a1b9fd084bbe7841e86d6fc18c862beda1481e5f/dandi/support/organize.py#L64-L127
[tree]: https://github.com/dandisets/001203/tree/709e791c1c205a1736cb0d8964a5693f21531145
[sidecar]: https://github.com/dandisets/001203/blob/709e791c1c205a1736cb0d8964a5693f21531145/.dandi/assets.json#L1-L12
[state]: https://github.com/dandisets/001203/blob/709e791c1c205a1736cb0d8964a5693f21531145/.dandi/assets-state.json#L1-L3
[get]: https://github.com/datalad/datalad/blob/2a0fecc356ae20ed3ddc18a6c31a350564731e65/datalad/distribution/get.py#L679-L720
