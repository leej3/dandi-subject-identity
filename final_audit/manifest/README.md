# Can a saved list of recordings make offline additions safer?

This study asks whether DANDI's `assets.jsonld` manifest can help people add NWB recordings to a local copy without Git, and what the uploader still needs to check before sending files to the archive.
The manifest lists files and their metadata for a DANDI dataset, called a Dandiset.
A saved list can reveal a missing folder, but it can also predate a collaborator's changes.

**For copies without Git, we recommend that the CLI save the subject listing it already requests with `dandi organize --archive-lookup`.** In our prototype, a single saved response let us place 52 new sessions in the existing folder offline.
The response was 2,038 bytes.
Downloading the entire manifest took 1,148,808 bytes and still left us needing independent evidence that the list was complete.

**Keep the current draft check in `dandi upload`.** Using the latest available manifest alone would have missed five of six simulated conflicts.
The proposed uploader caught all six when the draft stayed stable and returned every page.
An edit between pages still escaped detection.

The [CLI proposal](https://github.com/dandi/dandi-cli/tree/a1b9fd084bbe7841e86d6fc18c862beda1481e5f) already supports offline additions in a complete Git checkout.
Saving a draft listing and reading a manifest are [experiments in this audit](snapshot.py).
The CLI currently repeats a requested search on each command.
All live measurements were public reads.
We intercepted every simulated transfer.

## What can the manifest establish?

**For [Dandiset 001203](../manifest_live/README.md), the manifest and the draft API agreed on all 706 paths, asset IDs, sizes and digests.** All 83 NWB recordings had one participant ID.
The session information agreed, including 82 session IDs and one missing ID.
Neither source supplied specimen metadata.
Only the API included `datePublished` and `publishedBy` for every asset.

The manifest had an October 27 modification date.
The draft and all 706 asset records had November 3 modification dates.
The dates alone could not tell us whether IDs had changed.
The archive [generates manifests separately from draft edits](../manifest_authority/README.md).
An S3 ETag identifies the stored object.
It cannot establish whether that object includes the latest edits to the draft.

**A complete list of paths and proof of identity answer different questions.** Across [982 saved manifests](census/drafts.csv), we found 654,017 assets with no duplicate paths or asset IDs within a draft.
Of 235,581 NWBs directly inside top-level subject folders, 235,579 had one usable participant ID, 187,330 had one usable session ID and 235,441 listed a SHA-256 digest.
These are observations about the saved metadata.
Only the 001203 comparison checked a complete draft against a live listing.
A digest from a manifest alone cannot identify a local file.

## How much work would a saved subject listing avoid?

**Saving one subject search would avoid 51 repeat requests across 52 separate commands.** In a local copy containing only the Dandiset description, each method below placed all 52 synthetic recordings under the older folder spelling used by the two earlier recordings.
The prototype also refused to use that subject's listing for a different subject.

| Evidence for Dandiset 001203 | Initial GETs | Initial body bytes | Build local index | GETs during 52 commands | Local command time for 52 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Proposed CLI with lookup on each addition | 0 | 0 | — | 52 | 737 ms |
| Prototype with saved subject listing | 1 | 2,038 | 0.79 ms | 0 | 827 ms |
| Prototype with complete draft API listing | 1 | 234,108 | 6.79 ms | 0 | 859 ms |
| Prototype comparing manifest and complete API listing | 2 | 1,382,916 | 10.20 ms | 0 | 871 ms |

The initial request counts and body sizes come from [one public measurement per endpoint](../manifest_live/README.md).
The 52 commands ran offline, with responses replayed for the CLI.
Saving and checking the subject list added about 90 ms of local work across the 52 commands, or 1.7 ms per addition.
If each response remained 2,038 bytes, the 51 avoided responses would save 103,938 bytes.
The single public subject request took 98.7 ms.
We did not measure 52 network round trips.

The subject index used 3,425 bytes, compared with 138,031 bytes for the full draft's NWB index.
A separate record of the source, checksums and local paths grew to about 4.8 KB.
After 52 additions, opening and checking the subject inventory took 1.47 ms.
The median time for a complete addition rose from 11.49 ms on the first command to 20.78 ms on the last as the folder grew.
The organizer checked 1,326 earlier local IDs without reopening any earlier NWB.

**A complete Git checkout already handled all 52 additions offline.** In a separate fixture with a readable earlier recording and a warm metadata cache, the proposed CLI took 1.187 seconds in Git.
In a copy without Git, placing a bare manifest beside the recordings left all 52 additions blocked for insufficient inventory evidence.
With simulated lookup the CLI placed all 52 in 761 ms, making 52 requests.
With a checked snapshot the prototype placed all 52 in 843 ms without further requests.
It made 1,430 cached ID checks, including 52 extra checks of the local file also named in the snapshot.
Neither approach reopened an earlier recording.

## What can go wrong when adding files offline?

**Using a manifest without checking its coverage grouped different IDs in two of five [simulated conflicts](controls/README.md).** One manifest omitted an earlier file.
Another still had an old participant ID at the same path.
Among eight legitimate additions, this approach placed three correctly, split one participant across two folders and blocked four.
The prototype used the API response when the manifest disagreed.
It placed all eight correctly and stopped all five conflicts known at capture or visible locally.

The prototype reserved earlier paths and kept track of additions that existed only in the local copy.
It stopped when a previously recorded local addition disappeared.
An archive search cannot restore an unpublished recording.
When a damaged NWB replaced a known file, its path alone could not establish its ID.
A dropped git-annex link still accounted for a path, and the matching SHA-256 key let the organizer use the saved ID.

**Both offline experiments missed a conflict introduced after the snapshot.** A fresh search found it.
The uploader needs to check for changes even when the local inventory is intact.

### How should the organizer respond?

The organizer should tell the user which subject and snapshot it checked.
It should preserve the CLI's [three independent settings](../README.md#what-changes-if-users-choose-warnings).
Different recorded IDs indicate a conflict.
A known recording without a usable ID calls for restoring the file or checking its metadata.
An incomplete list of paths leaves a different question open, whether a recording is missing entirely.
When the inventory is missing or damaged, the organizer should stop by default, identify the missing evidence and suggest `--archive-lookup` for a public draft.
If the missing evidence concerns unpublished work, the user also needs to restore or reconcile that work.
No request should happen automatically during organization.

## How much could this change the four workflows?

**The CLI and the audit agreed on participant and session IDs for all 235,581 recordings directly inside subject folders.** This agreement includes missing IDs.
The [new run](replay/provenance.json) reproduced all 264 rows of the earlier [four-workflow comparison](../inventory_workflows/README.md).

**When adding back one recording, supplying the full inventory and recorded IDs restored 5,977 correct placements in the simulation.** It would also allow 27 more splits, where a subject's recordings go into separate folders.
Neither set of trials grouped different participant IDs.
The table compares two assumptions about available evidence.
It estimates what a complete inventory could enable.
It does not measure how many users have such a copy or how often a manifest is current.

| Trial | Attempts | Correct placements offline without Git or lookup | Correct placements with paths and recorded IDs supplied |
| --- | ---: | ---: | ---: |
| Return one recording | 10,538 | 4,514 | 10,491 |
| Return a whole session | 7,420 | 2,545 | 7,416 |
| Add a new session | 20,651 | 10,935 | 20,360 |
| Keep an arrival separate in a folder that had held several IDs | 281 | 152 | 204 |
| Add a new subject and then a repeat in an existing Dandiset | 637 | 430 | 637 |
| Place all three recordings for a subject as a new Dandiset grows | 21,337 | 11,890 | 21,337 |

With paths supplied, 43 of the 10,538 returns split and four stopped.
Without Git or lookup, 16 split and 6,008 stopped.
The scenarios overlap.
For a genuinely new Dandiset, achieving the last row would require tracking local additions from the beginning.
There is no earlier draft to download.

**The checks on existing folders were unchanged.** The organizer stopped all 101 simulated additions where a folder name containing only letters and digits matched the incoming ID but contradicted every earlier participant ID.
The separate validator warned on all 496 existing files.
When starting from an empty destination, 613 of 618 draft layouts could be assigned in a single batch.
Five stopped on naming collisions.

## How should upload check for changes?

**A current subject listing can replace the uploader's exact-filename request.** It also covers other sessions in the same folder.
In the [upload experiment](../manifest_upload/README.md), 52 separate commands still used 52 asset GETs.
The responses now contained 1,378 metadata records as the simulated draft grew.
One batch used one GET and one record.
The earlier uploader needed 52 GETs even in a batch.
With the proposed checks, all four compatible additions to stable, complete drafts could proceed.
Two other compatible additions stopped because the server denied or truncated the listing.

Checking the manifest's ETag before the current search would have added 52 requests.
Checking paths and asset identifiers against a fixed snapshot first would have added 51.
Each successful addition changed the next listing.
Comparing paths and the archive's identifiers for file contents missed a participant ID edit that left the file and checksum unchanged.
A smaller listing of paths and asset IDs could save bytes if the server guaranteed that every relevant ID change creates a new asset ID.

**An edit to an earlier page can go unnoticed even when the total count is correct.** In a simulated 1,001-recording folder, a participant ID changed on the first page while the uploader read the second.
The uploader would have proceeded.
To close this gap, the archive would need to identify one revision across pages and check the revision again when accepting the write.

[Thirteen of 20,424 subject folders](coverage.py) already exceeded 1,000 direct NWBs and held 27,892 recordings between them.
A wildcard search can match more than one folder.
A full-draft search would exceed one page in 57 Dandisets containing 176,713 of the 235,581 direct NWBs.

## Methods and reproduction

The [offline prototype](snapshot.py) accepts a complete, single-page API response from a trusted acquisition step.
It checks the expected server, draft and query, total count, page links, unique paths and asset IDs.
When given a manifest, it compares paths, IDs, sizes, digests, participant, session and specimen metadata.
It retains records for direct NWBs and binds them to the local directory.
It checks for lost local paths, saves an interruption marker before copying and updates its list of local paths after success.
A checksum detects accidental damage.
This assumes a private cache and one writer.
It cannot detect a deliberate rewrite of the cache, a rollback of the entire directory or unpublished work it never saw.

The adapter supplies these records to the CLI's draft iterator in place of a network request.
It compares saved IDs with independently readable local fields at shared paths.
The [controls](controls/README.md) exercise the default settings.
The prototype rejects paginated acquisitions.
A production implementation would also need consistent pagination, locking, recovery after interruptions and messages that identify which records came from a saved snapshot.

The [timing runner](run.py) used CLI `a1b9fd08` and synthetic NWB files of 17,224 bytes.
It ran each series four times with isolated caches, reversing the order on alternate runs.
Local command and index timings are medians across four repetitions.
[Command timings](results/commands.csv) include local checks and copying in one Python process per repetition.
They exclude interpreter startup, initial acquisition and network latency.
[Acquisition timings](results/acquisition.csv) start with decoded response bytes and include building and saving the index.
Warm reopen times use ten reads after the final addition.
The [run record](results/provenance.json) identifies the inputs and dependencies.

The [manifest census](census.py) verified the hashes of the December 15, 2026 inputs.
The [workflow replay](replay.py) used the fields retained by the prototype for each direct NWB.
We independently compared the CLI's interpretation of participant and session IDs with the [workflow inputs](../workflows/METHODS.md).
The [paired decisions](../inventory_workflows/results/paired.csv) cover label assignment with and without the inventory check.
The [summary](census/workflows.csv) uses the primary order with recorded IDs where available.
These simulations use metadata as a proxy for NWB contents.
They do not exercise acquisition, local file moves or live archive changes.

Check the saved results offline from the audit root.

```sh
pixi run --locked python -m final_audit.manifest_live.run
pixi run --locked python -m final_audit.manifest.census
pixi run --locked python -m final_audit.manifest.replay
pixi run --locked python -m final_audit.manifest.coverage
pixi run --locked python -m final_audit.manifest.cases
pixi run --locked python -m final_audit.manifest.run
pixi run --locked python -m final_audit.manifest_upload.run
```

To repeat the measurements, use a checkout containing the [pinned CLI revision](../../CLI-REVISIONS.md) with its Python environment in `.venv`.
Set `DIR` to the original 982 manifest files and `CAPTURE` to the December 16 [raw response directory](../manifest_live/README.md#methods-and-reproduction).
The repository includes hashes and summaries of these public responses.
Exact timing runs require the original bodies, and later downloads may differ.
Use new output directories.

```sh
pixi run --locked python -m final_audit.manifest.census --manifests "$DIR" --out scratch/new-census
pixi run --locked python -m final_audit.manifest.replay --cli "$CLI" --manifests "$DIR" --out scratch/new-replay
pixi run --locked python -m final_audit.manifest.cases --cli "$CLI" --out scratch/new-controls
pixi run --locked python -m final_audit.manifest.run --cli "$CLI" --capture "$CAPTURE" --out scratch/new-times
pixi run --locked python -m final_audit.manifest_upload.run --cli "$CLI" --out scratch/new-upload
```
