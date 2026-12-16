# Can the public draft supply an earlier ID?

This experiment checks whether `dandi organize --archive-lookup` can distinguish a match from a conflict when a git-annex link remains but its content and cached IDs are unavailable.
We repeated ten additions using public paths in seven draft Dandisets on December 16, 2026.

**With lookup off, the organizer stopped all ten additions for insufficient evidence and made no requests.** With lookup on, the organizer accepted five matches and stopped five conflicts.
Four conflicts concerned the participant ID and one concerned the session ID.
The decisions matched the [earlier trial](../../regression/results/live/trials.csv).

| What the organizer could verify | Additions | Accepted | Stopped |
| --- | ---: | ---: | ---: |
| No earlier IDs, lookup off | 10 | 0 | 10 |
| A matching participant ID and, where required, a matching session ID | 5 | 5 | 0 |
| An ID different from the incoming one | 5 | 0 | 5 |

**The CLI used one request per addition with lookup enabled.** The median request took 127 ms.
The median difference in command time between the paired runs was 132 ms, including the time needed to copy a file on success.
Seven commands warned that draft recordings were missing from the local folder.
The CLI can use more than one request if a search spans several pages or the input includes multiple subjects.

**Revisions [`756c0685`](replay/trials.csv) and [`8c66d49e`](../inventory_workflows/public/trials.csv) made the same 20 decisions in offline replays.** We used the December 15 metadata for that check, including draft paths missing from each destination.
The [replay](replay.py) made no new public requests.

## How strong is the evidence?

Two trials used a link from a [separate Git checkout](../../followup/independent.py) of Dandiset 001203.
The checksum there was independent of our archive snapshot.
The matching addition succeeded and the conflicting one stopped.

In the other eight trials we built real git-annex links from checksums recorded in the December 15 archive snapshot.
Those tests show that the CLI could retrieve matching records from the live service.
They do not establish how often uploaders have checksums from a separate source.
The sample was selected for known outcomes and cannot estimate overall coverage.

## How we tested

The [runner](run.py) exported CLI revision `82601b3b` and used the [existing test driver](../../recheck/archive.py).
The driver constructed disposable local destinations, cleared the cache for each command and organized synthetic NWB files in copy mode.
No files were uploaded.
With lookup enabled the driver limited requests to the selected public draft endpoints, checked the search patterns and compared the returned paths, SHA-256 digests and IDs with the saved records.
It checked the destination and preservation of earlier files after each command.
Times exclude interpreter startup.

The [trial table](results/trials.csv) contains the requests, response sizes, timings and decisions.
The [run record](results/run.json) records the first finding for each refusal.
In two session trials the subject folder had a plain label, so the first missing ID was reported under `plain`.
The other eight used `ambiguous`.
We corrected the offline verifier to expect those two plain labels after collecting the responses.
The run record retains the original runner hash.
No calls were repeated to make that correction.

To verify the saved results from the audit root without network requests to DANDI, run

```sh
pixi run --locked python -m final_audit.public.run
pixi run --locked python -m final_audit.public.replay
```

A fresh live run sends ten public queries.
It requires a local CLI repository containing the tested commit, the December 15 manifests and the 001203 checkout at `709e791c1c205a1736cb0d8964a5693f21531145`.
A changed draft can invalidate the comparison.

```sh
pixi run --locked --manifest-path experiments/pixi.toml python -m final_audit.public.run \
  --live --cli "$CLI" --manifests "$DIR" --repo "$REPO" --out scratch/public-new
pixi run --locked --manifest-path experiments/pixi.toml python -m final_audit.public.replay \
  --cli "$CLI" --manifests "$DIR" --repo "$REPO" --out scratch/replay-new
```
