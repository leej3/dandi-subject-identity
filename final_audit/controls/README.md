# Adding a recording to an existing subject folder

This experiment checks when `dandi organize` can safely add another session, how it handles contradictory or missing participant IDs, and what changes when a user turns an error into a warning.
It compares two CLI revisions on synthetic NWB recordings.
The files and organizer commands were real.
The archive responses were simulated.

These tests cover two findings about IDs.
The [inventory study](../inventory/README.md) tests a third finding about missing paths and shows how to control it separately.

A **plain** subject label such as `AB` contains only letters and digits.
An **ambiguous** label such as `A+B` can represent several original IDs, including `A_B` and `A-B`.

## Which placements changed?

The revised CLI accepted both valid repeat additions and stopped all four cases where the earlier CLI grouped recordings with different participant IDs.
Three of those conflicts were in local recordings.
In the fourth, a simulated public draft contained an additional recording with a different participant ID.

Nine of the 22 paired cases changed the decision or the destination.
The other 13 kept the same outcome and filename.

| Situation | Earlier CLI | Revised CLI |
| --- | --- | --- |
| Another session for the same participant ID, in one plain and one ambiguous folder | Both additions stopped at the occupied filename. | Both additions used `_ses-2` and left the first recording in place. |
| A different participant ID in an existing folder, including a case where the session IDs matched | Four additions proceeded. | All four stopped. |
| The only earlier recording was unreadable in a plain folder | The addition proceeded. | The organizer reported insufficient evidence and stopped. |
| The metadata export supplied an outdated start time and no session ID | The filename used `19900101` from the export. | The filename used `20200101` from the NWB. |
| Git could not read the destination index and archive lookup was enabled | The organizer made one simulated request and copied the file. | It stopped before the request and identified the Git problem. |

**An occupied filename still protects the earlier recording.** A second file from the same session stopped in both folders.
The revised CLI also stopped when either recording lacked an explicit session ID or when the alternative filename was already taken.

## What happens if an error becomes a warning?

A **conflict** means an earlier recording has a different participant ID.
**Unverified** means the organizer lacks enough evidence to establish the earlier ID.
A folder can have both problems.
When the unreadable file came first, the revised CLI still identified the conflicting recording and reported the conflict first.

The table shows how the organizer handled those two problems in a plain folder.
Each rule is a separate `--identity-check` option.

| Rule | Result |
| --- | --- |
| No override | Stopped and reported both problems. |
| `plain unverified warn` | Warned about the unreadable file and stopped on the conflict. |
| `plain conflict warn` | Warned about the conflict and stopped on the unreadable file. |
| Both rules | Warned about both and copied the file into the folder. |

**Allowing conflicts can group recordings with different participant IDs.** Four of the 12 additional policy tests did so after an explicit override.
They covered a plain folder, an ambiguous folder, a simulated archive conflict and the mixed case above.
A warning alone did not justify choosing a different filename when the original destination was occupied.
Changing the rule for one context left the other contexts unchanged.

## Methods and reproduction

[The runner](run.py) exports the earlier CLI (`89499b0c`) and the revised CLI (`756c0685`) into separate temporary directories with isolated caches.
It invokes the Click command in copy mode with one worker.
The tests of occupied filenames use default filename selection.
Other cases request a session field to isolate identity checks from filename collisions.
For each invocation the runner verifies the prior files and links, checks the contents of any new file against the input and records the diagnostic categories.

The secondary label test uses the same `D_1` session in both recordings under `sub-AB`, with different participant IDs.
The mixed case puts a broken link before a readable recording with a different participant ID.
The Git test uses a damaged index in a disposable local repository.

The draft and Git cases pass `--archive-lookup`.
The runner replaces the HTTP response, counts requests and blocks external connections.
The draft cases test CLI decisions only.
They provide no evidence about live archive coverage.

[The results](results/decisions.csv) give every destination, identity rule, finding and simulated request count.
The errors and warnings columns contain only the identity categories.
A filename collision or Git failure can stop the command without either category.
[The run record](results/provenance.json) gives both commits and file checksums.

From the audit root, set `CLI` to a local checkout containing both commits and use an unused output directory.

```sh
pixi run --locked --manifest-path experiments/pixi.toml \
  python final_audit/controls/run.py --cli "$CLI" --revision 756c0685 \
  --out scratch/controls
cmp final_audit/controls/results/decisions.csv scratch/controls/decisions.csv
pixi run --locked python final_audit/controls/run.py --verify
```
