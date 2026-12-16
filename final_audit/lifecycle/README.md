# When can DANDI reuse IDs after git-annex drops a recording?

This experiment checks whether `dandi organize` can verify an earlier recording's participant ID when only a git-annex link remains.
It also checks whether the CLI can recover the session ID and how much of an earlier metadata read it can reuse.
The tests use synthetic NWB files, ambiguous folder labels and the default settings with archive lookup off.

A cached ID can verify a known recording.
The [inventory check](../inventory/README.md) can still stop an addition when the organizer cannot establish which paths should be present.

## What uploaders can rely on

**Read the recording with the revised CLI after annexing it and before dropping its content.** The following command worked with a readable, locked SHA256E link.

```sh
dandi ls -f json -F subject_id,session_id /path/to/recording.nwb
```

A locked git-annex link points to an object whose key can include a hash of the file.
When the CLI can verify that hash, it saves the original IDs for that key and path.
Repeating the listing required no further metadata extraction or hash calculation.
In all eight cases with verified IDs, a fresh organizer process placed the next session in the right folder without reopening the earlier recording or contacting the archive.

The work needed for the first read after annexing depends on what the earlier CLI had cached.

| What the earlier CLI did | Observed result |
| --- | --- |
| The earlier CLI read the same locked SHA256E link and the cache versions still matched. | The CLI reused the metadata and read the file once to check its hash. It skipped NWB metadata extraction. |
| The earlier CLI organized a regular file by copying, moving or hard-linking it. | All three destinations had reusable metadata while still regular files. After annexing, each needed one metadata extraction and one hash check. |
| The earlier CLI organized an ordinary symbolic link. | Git kept the link to the source file. Dropping the source left a broken link that could supply no verified IDs. |

**An entry in the ordinary metadata cache alone was insufficient after a drop.** The organizer stopped five additions without creating any NWB files.
Two recordings had been dropped too soon, one was behind the broken link, one had a key without a content hash and one had changed participant and key.
For one of the early drops, restoring the file and reading it through the locked link allowed a later process to recover both IDs after a second drop.

In separate checks, the CLI returned no saved IDs for the same key at a different path, with caching disabled or with a simulated change in the DANDI version.
We chose these 13 cases to test specific transitions.
They cannot tell us how often users encounter them.

## How the test works

[The runner](run.py) exports two CLI revisions from a local Git repository.
It gives each phase a fresh Python interpreter and the same isolated cache.
It creates a private git-annex repository without remotes, sets `annex.private=true` before initialization and blocks network calls from the Python workers.

The earlier CLI (`89499b0c`) organizes the transfer cases and populates ordinary metadata entries.
The revised CLI (`756c0685`) reads the destinations before and after annexing.
Both source exports report the same DANDI cache version (`0`).
This tests reuse with compatible cache versions.
It does not establish that entries survive a release upgrade.
The `token-change` control substitutes a different DANDI version before the cache initializes.

The [observations](results/transitions.csv) record each case by phase.

- `before-annex` and `old-locked` establish which earlier entries exist.
  `promote` checks the first read after annexing and `warm` repeats it.
  The four supported key types are SHA256, SHA256E, SHA512 and SHA512E.
  WORM is the control without a content hash.
  The `ls` case uses the CLI to list the participant and session IDs and checks whether that read makes the IDs available after a drop.
- `unlocked` checks that reading an edited file returns its new participant ID.
  After relocking under a different key, the test drops the new file before reading it again.
  `old-only` drops an already locked recording after only the earlier CLI has read it.
  `early-drop` drops a copy after annexing, before either CLI has read the locked link.
- `dropped` checks for both original IDs.
  `addition` runs the real organizer on a new session, verifies each accepted destination and compares the copied bytes with the input.
  Each refusal must leave the set of organized NWBs unchanged.
  `restored` and `recovered` repeat the early-drop test after restoring the original content.
- The read counters cover the earlier recording only.
  `extractions` and `digest_reads` count calls to the NWB metadata extractor and the content hash calculator.
  `python_opened` and `hdf5_opened` indicate whether Python or HDF5 opened the recording at least once.
  A single extraction can cause several opens.
  `network_attempts` counts attempted socket connections, address lookups and datagram sends.

## Reproduce the checks

Run the following from the audit repository root with `CLI` pointing to a local DANDI CLI checkout containing both revisions.
Use an unused output directory.

```sh
pixi install --locked --manifest-path experiments/pixi.toml
pixi run --locked --manifest-path experiments/annex/pixi.toml \
  python final_audit/lifecycle/run.py --cli "$CLI" --revision 756c0685 \
  --out scratch/lifecycle
cmp final_audit/lifecycle/results/transitions.csv scratch/lifecycle/transitions.csv
```

[The run record](results/provenance.json) gives the full commits, software versions and input checksums.
To check the saved results without rerunning the experiment, run `pixi run --locked python final_audit/lifecycle/run.py --verify`.
