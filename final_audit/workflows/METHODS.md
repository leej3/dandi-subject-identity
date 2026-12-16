# How we tested the organizer on archived recordings

We asked how two versions of `dandi organize` would handle the same additions to the same Dandisets.
We used public draft metadata saved on December 15, 2026.
The [input index](../../data/index.json) lists 982 drafts, including 639 with 240,172 NWB files.
A participant ID in the archive stands in for the subject ID inside an NWB file.
We excluded recordings with no participant ID from trials that required an incoming ID.
The archive cannot tell us whether two IDs identify the same animal or whether a user actually attempted an addition.

## Which decisions did we test?

The [runner](__main__.py) exports the earlier revision `89499b0c` and the proposed revision `756c0685` from a local Git repository and runs them in separate processes with empty caches.
The [run record](results/provenance.json) gives both commit hashes.
The runner checks the file counts and hashes for all 982 manifests and reconstructs the original names in memory.
Each revision parses the filenames and decides which subject labels to associate with a recording.
If the filename and parent folder disagree, we check whether the CLI also lists the recording under the label from the filename.
We use that same membership information when we simulate additions and remove earlier recordings.
The runner pairs the two decisions on each trial before adding them to the results tables.
It checks the original results against the earlier audit and retains only aggregate counts.

- **Existing Dandisets.** We examined the 235,581 NWB files directly inside top-level subject folders.
  We excluded 209 files in BIDS datasets from the DANDI path checks.
  The CLI checked each remaining path, then compared the filename labels with the archived IDs if the path passed.
  Separately, we asked whether all direct recordings with a participant ID in each draft could receive labels as a single batch starting in an empty destination.
- **Returning subjects.** We removed one recording or an entire session before asking where the organizer would put it back.
  The primary order used the latest session start when all dates were available, otherwise the last recording in manifest order.
  The reverse order used the opposite end.
  We also added a new, distinct session with no recording removed.
  To test an arrival in a folder that contained several IDs, we removed all recordings for the incoming ID from the draft.
  Only recordings left in the simulated destination could supply earlier IDs.
- **New subjects in existing Dandisets.** We generated one new ID per eligible draft that avoided existing labels.
  We tried a second recording only if the first addition succeeded.
  Other trials deliberately challenged capitalization, older spellings and labels containing `+`.
  In the [alphanumeric folder tests](../../precision/policy/README.md), the incoming ID was the literal folder label.
  We also included both folders whose one recording lacked a participant ID.
- **Growth from an empty Dandiset.** We retained IDs whose possible labels were unique under both spelling rules even after ignoring case.
  Each ID received a first recording, a second in the same session, then a third in a new session.
  We compared incremental placement with assigning labels to all three recordings per ID together.

The [worker](worker.py) calls the CLI's label assignment function with the [original returning-subject](../../followup/native.py), [new-subject](../../followup/arrivals.py) and [growth](../../followup/growth.py) scenarios.
For a returning subject, one input represents the recording or group of recordings removed from that session.
A separate challenge covers [596 recordings](../../recheck/sessions.py) where enforcing checks on older session labels had stopped an otherwise accepted addition when earlier IDs were withheld.
We changed the punctuation in the incoming session ID while preserving the label under both spelling rules.
The organizer must distinguish the original IDs to detect the conflict.

For the alphanumeric folder tests, the worker calls the filename generator and checks whether the proposed pathname is occupied.
We tried both the default naming rule and a requirement to include the session label.
While requiring the session label, we also passed the settings corresponding to `--identity-check plain unverified warn` and `--identity-check plain conflict warn` separately to the filename generator.
The worker checked that the organizer reported the expected warning and identified an earlier recording.
The comparison always uses the original organizer's default checks under the same naming rule.
These tests stop at filename generation.
They do not exercise the later command step that compares local and draft session IDs when a filename is already occupied.
No files were moved or uploaded.

## What did the organizer know about earlier recordings?

The placement decisions and requests for earlier IDs came from the CLI.
We modeled which IDs it could obtain.

| Evidence in the tables | What the lookup returned |
| --- | --- |
| `readable` | The recorded participant and session IDs, when present |
| `none` | No IDs for any earlier recording, even for a file added in a prior step |
| `optimistic` | Recorded IDs only for assets with a single usable participant ID and an archive SHA-256 digest |

The last scenario applies only to returning subjects and arrivals in previously mixed folders.
It assumes any required local keys would match the archive.
We did not inspect local keys, open the original files or query the live archive.
These scenarios cannot estimate cache hit rates, successful archive lookups or how often users have incomplete checkouts.
The [cache experiments](../annex/README.md) measured actual file reads and command times on synthetic recordings.

## How to read the tables

The [summary](results/summary.csv) gives one row per placement scenario, order and evidence setting.
The [paired results](results/paired.csv) separate each change in outcome and the reason the organizer gave.
A trial can have more than one problem.
We count the first error the CLI reports, giving priority to a confirmed ID conflict when both a conflict and missing evidence are reported.

- A **reuse** puts the incoming recording with recordings for the same ID.
  A **split** puts a returning ID in a different folder.
  A **wrong** placement joins recordings for different IDs.
  If no ID is available for comparison, we count a proposed placement as **unknown**.
- A **refusal** leaves the recording unplaced.
  The paired table calls this `blocked` for returning IDs and `refused` for new IDs.
  A skipped trial would have followed a first addition that failed.
  In the alphanumeric tests, `available` means the generator proposed an unused filename inside the occupied folder.
- **Conflict** means an earlier ID differed.
  **Unverified** means the organizer lacked enough evidence to confirm a match.
  **Collision** means two labels were indistinguishable or differed only in case.
  **Alias** means the organizer could not select a unique compatible earlier spelling.
- In the paired table, `plain` refers to a label containing only ASCII letters and digits.
  An `ambiguous` label includes `+` under the current spelling rule.
  The `warn-unverified` and `warn-conflict` rows change only the indicated check for plain labels.
- **Checked** counts trials in which the organizer requested at least one earlier record.
  **Calls** counts all such requests, once per distinct earlier file within a trial.
  A request can return no ID.
  Prefixes of `prior_` refer to the comparison revision.
- Rows marked `session` in the first column of the paired table score the session label for the same trials as the `subject` rows.
  `unused` means no earlier recording used that session label, or the incoming recording had no session label.
- A spelling hint can coexist with a validation warning.
  The `clear` count excludes path errors and metadata warnings but may include spelling hints.
- The `membership` row counts recordings whose filename gives a different subject label from the parent folder.
  `parent-and-filename` means that the organizer listed a recording under both labels.
  `parent-only` means it listed the recording only under its actual folder.

## Reproduce the comparison

From the audit root, verify the saved hashes and recompute the totals against the [original workflow results](../../regression/manifest/results/summary/paired.csv), [validation results](../../precision/results/file_groups.csv) and [alphanumeric placement results](../../precision/policy/results/placements.csv).

```sh
pixi run --locked python -m final_audit.workflows --verify
```

For a fresh replay, set `CLI` to a local dandi-cli repository containing both commits and `DIR` to the retained December 15 manifest directory.
Use a fresh output directory.

```sh
REV=756c068560ffbd66757877eadcdcb4f2148eb4e5
pixi run --locked python -m final_audit.workflows --cli "$CLI" --revision "$REV" --manifests "$DIR" --out scratch/workflows
cmp final_audit/workflows/results/paired.csv scratch/workflows/paired.csv
cmp final_audit/workflows/results/summary.csv scratch/workflows/summary.csv
```
