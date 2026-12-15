# Can the revised CLI reuse a subject as a new Dandiset grows?

The real label assignment routine reproduced the earlier proposal and complete-evidence model for every ordinary draft, stage and order.
Among 21,337 simulated subjects in 637 drafts, making all earlier metadata readable restored 9,447 blocked same-session repeats and 9,447 blocked new sessions.
These stages reuse the same subjects and should be read separately.
Incremental placement matched the complete batch in 395 drafts without lookup evidence and 637 with readable metadata.

Each draft starts empty.
Use one unambiguous Participant field per NWB file as the recorded ID proxy and exclude both sides of any case-insensitive label conflict under either spelling.
Replay a first file, a second in the same session and one in a new session, using two synthetic session IDs and distinct path tokens.
The callback can return only metadata for earlier accepted recordings.
Only the candidate subject and its sessions need to enter each incremental call because no other retained label can match.
A separate batch call checks every subject together.
Counts above use manifest order, with reverse order as a sensitivity check.
This models metadata availability and tests actual label assignment only.
It cannot establish biological identity, historical cache hits or final filenames.

[Paired outcomes and callback counts](paired.csv) · [Batch agreement](batches.csv) · [Provenance](provenance.json)

Rebuild from the pinned private checkout and retained manifests, or verify the saved tables offline.

```sh
pixi run --manifest-path experiments/pixi.toml --locked python -m followup.growth --cli "$PROPOSAL" --manifests "$MANIFESTS" --out scratch/growth
pixi run --locked python -m followup.growth --verify
```
