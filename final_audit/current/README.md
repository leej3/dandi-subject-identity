# Adding recordings offline and checking replacements

This report tests how [DANDI CLI revision `b63845d5`](https://github.com/dandi/dandi-cli/commit/b63845d52f72e66cd758cc67dd078bb31f53bdd1) chooses a subject folder when recordings arrive one at a time.
It covers new Dandisets without Git, existing drafts whose files differ from local copies, and the checks that run before upload.
We used synthetic NWB files and saved or simulated archive responses.
No recordings were uploaded.

## Starting a new Dandiset

**One initialization let the organizer place 52 sessions in 52 separate commands without contacting the archive.** With no initialization, the first addition succeeded and the second stopped because the organizer could not tell whether any paths were missing.
Both tests used a participant ID whose punctuation could give another ID the same folder name.

```sh
dandi organize -d study --init-inventory -f copy --required-field=session_id w001.nwb
dandi organize -d study -f copy --required-field=session_id w002.nwb
```

Use `--init-inventory` before or with the first addition to a new, unregistered Dandiset.
Keep the marker in `.dandi/organize-id` and the list of recording paths in your DANDI cache.
The organizer [stopped a conflicting addition and detected the removal of session 17](offline/README.md).
Acknowledging that exact path let the next addition proceed.
After registration, ambiguous labels also require a complete Git checkout or evidence from the archive.

**For a project inside another Dandiset, give the destination explicitly with `-d`.** The inner project had no `dandiset.yaml` of its own.
With its marker intact, the organizer found the inner project automatically.
When we removed its only marker and omitted `-d`, the organizer requested the parent’s manifest and placed the recording in the parent.
With `-d` pointing to the inner project, the same missing marker stopped the command before any request or placement.

## When the local file and the draft differ

**A shared path can refer to two different recordings.** In our example, the local file belonged to `X_Y` and the archived recording to `X-Y`.
Both fit in `sub-X+Y`.
When the archive response omitted its participant ID, the earlier organizer used the local ID to justify another addition for `X_Y`.
The proposed version stopped because the two files had different SHA-256 checksums.
With permission to search the draft, it found the conflicting ID.

| Evidence for the next addition | Earlier manifest implementation (`3bd4356e`) | Proposed CLI (`b63845d5`) |
| --- | --- | --- |
| Archived ID absent, different content | Copied | Stopped with insufficient ID evidence |
| Archived ID absent, matching content | Copied | Copied |
| Different content and `--allow-archive-lookup` | Copied without a search | One subject search revealed the conflict and stopped placement |
| Conflicting ID in the manifest | Stopped | Stopped |
| A new archive asset replaced the one covered by a saved search | Copied | Stopped on a conflict and a disagreement about the inventory |
| Sandbox selected, no Git inventory | Consulted the production manifest and copied | Made no production request and stopped |

A saved search can correct an outdated manifest.
When a later manifest shows a new asset identifier, the organizer rechecks the saved search even if the path, checksum and participant ID in the manifest are unchanged.
When the two sources disagree, `--force-latest` requests a current subject listing.

## What still gets through?

**One simulated draft edit led to an incorrect folder choice with two options.** The default command and `--allow-archive-lookup` both grouped different IDs because the manifest looked complete.
`--force-latest` detected the conflict.
A third incorrect grouping occurred only when we explicitly reduced a confirmed conflict to a warning.
In two other tests, the same participant ended up in separate folders, once because the manifest omitted an entire folder and once after we reduced an inventory error to a warning.
These [42 test commands](replay/controls.csv) cover specific failure modes.
They cannot estimate how frequently users encounter them.

**Upload now warns when the proposed files alone would split a participant across two folders.** The earlier uploader missed that case when the draft was empty.
The current check warned once and allowed the selection.
It also warned once when the draft already contained both spellings, stayed quiet for a single folder, and stopped on conflicting IDs.
Each check used one draft listing.

**An omitted session label and an unknown session ID have different consequences.** A replacement with no `ses-` label passed when the draft lacked a session ID.
With the legacy label `ses-day-1` and the same gap in the draft metadata, the check stopped on both revisions.
The [session census](sessions/README.md) identified 4,062 potentially affected paths in five drafts.
It also found 133 known sessions with multiple filename spellings.

## How much work did repeated additions take?

**The organizer used the metadata cache for all 1,326 checks of earlier recordings in the new project.** It never reopened an earlier NWB.
The first ten additions took a median of 33.0 ms each and the last ten took 49.6 ms each.
The 52 commands took 2.30 seconds in total, or 61.61 seconds including Python startup, imports and measurement code in each process.

When adding to a public draft on the production archive, the organizer also requests the manifest or a subject listing.
All five [registered test series](replay/commands.csv) below placed 52 of 52 sessions without reopening earlier NWBs.

| Starting point and option | Manifest requests | Subject searches | Local time for 52 |
| --- | ---: | ---: | ---: |
| Dandiset description alone, default | 52 | 0 | 1.166 s |
| Dandiset description alone, `--allow-archive-lookup` | 52 | 0 | 1.090 s |
| Dandiset description alone, `--force-latest` | 0 | 52 | 1.105 s |
| Saved manifest, refresh unavailable | 52 failed | 0 | 1.125 s |
| Complete Git checkout, refresh unavailable | 52 failed | 0 | 2.011 s |

In the default replay, one 1,148,808-byte manifest and 51 empty replies covered all additions.
When the manifest service was unavailable and no saved inventory existed, allowing searches required one subject search in addition to the 52 failed attempts.
The organizer reused the answer for the next 51 commands.

The registered series used a single Python process per series.
Times are medians of three runs and exclude network latency and startup.
Other audit jobs were running during both experiments.
The timings illustrate local costs under those conditions.
The [earlier live previews](../manifest_check/README.md) measured network delays separately.

## Did the four placement workflows change?

**All 264 rows of the [paired workflow results](../inventory_workflows/results/paired.csv) matched.** With the earlier paths supplied, the organizer reused the right folder in 10,491 of 10,538 simulated returns, split 43 and stopped four.
No returning recording joined a different participant ID.
The comparison with an offline copy lacking a reliable inventory still yielded 4,514 correct returns, 16 splits and 6,008 stops.
These [four models](../inventory_workflows/README.md) test folder choices without moving files.
They do not initialize a local project.

## How we checked

- The [comparison script](changes.py) exported both CLI revisions and ran the organizer on synthetic files.
  It called the uploader’s planning function against simulated listings, stopping before transfer.
  The [27 observations](changes/decisions.csv) include 12 cases on each revision and three nested-project tests on the new version.
  Request counts cover the measured command.
  The asset replacement case first used two dry runs to establish the saved search.
- The [offline test](offline/README.md) launched a new Python process for each session and checked file hashes after each command.
- The [registered replay](replay/provenance.json) repeated the [manifest experiment](../manifest_cli/README.md#how-we-tested).
  All fields except timing matched in 1,563 command rows (468 from baseline `a1b9fd08`, 1,092 from `b63845d5` and three cache setup commands) and 42 additional controls.
  Upload decisions and request counts matched all 83 earlier checks and 233 checks of changing drafts.
- The CLI [cached and reopened all 982 manifests](cache/inventory.csv).
  The recorded fields matched for all 235,581 NWBs directly inside top-level subject folders.
  Median local processing took 0.688 ms per manifest on first use and 0.133 ms on reuse.
  The [workflow record](workflows/provenance.json) identifies the exact CLI source and input hashes.

## Reproduction

Verify the saved results and recompute the session counts from the repository root.

```sh
pixi run --locked python -m final_audit.current
```

For fresh measurements, use the [CLI checkout and dependencies](../../CLI-REVISIONS.md#testing-the-current-proposal).
Only the last four commands need external data.
Set `CAPTURE` to the saved [001203 responses](../manifest_live/README.md) and `MANIFESTS` to the [indexed draft manifests](../../data/index.json).

```sh
PIN=b63845d52f72e66cd758cc67dd078bb31f53bdd1
mkdir -p scratch
OUT=$(mktemp -d scratch/current.XXXXXXXX)
pixi run --locked python -m final_audit.current.changes --cli "$CLI" --out "$OUT/changes"
pixi run --locked python -m final_audit.current.offline.run --cli "$CLI" --out "$OUT/offline"
pixi run --locked python -m final_audit.current.sessions --manifests "$MANIFESTS" --out "$OUT/sessions"
pixi run --locked python -m final_audit.manifest_cli.run --cli "$CLI" --revision "$PIN" --capture "$CAPTURE" --out "$OUT/replay"
pixi run --locked python -m final_audit.manifest_cli.cache --cli "$CLI" --revision "$PIN" --manifests "$MANIFESTS" --out "$OUT/cache"
pixi run --locked python -m final_audit.manifest_cli.workflows --cli "$CLI" --revision "$PIN" --manifests "$MANIFESTS" --out "$OUT/workflows"
```
