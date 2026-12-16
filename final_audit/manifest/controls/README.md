# When can a saved inventory guide an offline addition?

These tests ask whether a downloaded `assets.jsonld` can help an organizer put a new NWB recording in the right subject folder when the local copy lacks Git history.

**Given a complete draft listing, the prototype put all eight valid additions in the right folder.** The proposed CLI stopped all eight offline because it could not establish which paths existed.
Using the manifest alone placed three correctly, split one participant across two folders and stopped four valid additions.

| Outcome in the synthetic cases | Offline CLI | Manifest alone | Checked snapshot |
| --- | ---: | ---: | ---: |
| Valid repeat in the right folder, out of 8 | 0 | 3 | 8 |
| Different IDs grouped together, out of 5 conflicts visible at capture or locally | 0 | 2 | 0 |
| Stopped with an unknown ID or occupied path, out of 4 | 4 | 4 | 4 |
| Stopped when the inventory could not be verified, out of 18 | 18 | 0 | 18 |
| Different IDs grouped after a later draft change, out of 1 | 0 | 1 | 1 |

The manifest missed a conflicting addition and an ID edit that left the file digest unchanged.
It also missed an older folder spelling and a correction to a participant ID.
The checked snapshot used the complete draft response in those four cases and when three manifests contained invalid or duplicate entries.

**A replacement at the same path needs its own ID.** When a damaged NWB replaced a file, the prototype refused to borrow the earlier ID and reported insufficient evidence.
When the replacement had a readable ID that disagreed with the snapshot, the prototype reported a conflict.
An unavailable ID in a local file can still mask a simultaneous disagreement in the saved metadata.
The prototype stops in that situation and we tested only its default settings.

**A conflict introduced after capture escaped both offline experiments.** A fresh listing exposed it.
This is why [upload needs its own check](../../manifest_upload/README.md).
The counts describe deliberately chosen cases and cannot estimate their frequency in the archive.

## Methods

[The test](../cases.py) ran the organizer from [CLI `a1b9fd08`](https://github.com/dandi/dandi-cli/tree/a1b9fd084bbe7841e86d6fc18c862beda1481e5f) on synthetic NWBs in 36 scenarios.
Both `M_1` and `M-1` can produce `sub-M+1`.
The incoming ID was `M_1`.
For a returning participant with an older `sub-M-1` folder, creating `sub-M+1` counted as a split.
The test used synthetic draft responses and simulated dropped SHA-256 links.
No network requests or uploads occurred.

Each scenario used three fresh copies.
The offline CLI ran with its defaults.
Both experiments supplied records through [an adapter](../snapshot.py) in place of a draft search.
The manifest alone (`parse-only`) underwent structural checks.
The prototype checked the scope and completeness of a simulated API page, compared the manifest with it and recorded local additions.
It used the API records when the manifest disagreed and refused to build a snapshot from an incomplete response.
The trials included a missing unuploaded addition, an interrupted command, damaged records, a different Dandiset, an unexpected server or query, and incomplete or inconsistent API pages.
A copy made without sufficient inventory evidence counts separately from a known conflict.

The test checked destination paths, file hashes, links and directories.
On every refusal, it checked that the destination remained unchanged and monitored Python file operations for writes.
The [decisions](cases.csv) and [source hashes](provenance.json) can be verified from the audit root.

```sh
pixi run --locked python -m final_audit.manifest.cases
pixi run --locked python -m final_audit.manifest.cases --cli "$CLI" --out scratch/new-controls
```

The second command reruns the experiment with the CLI checkout's Python environment in `.venv`.
Choose a fresh output directory.
