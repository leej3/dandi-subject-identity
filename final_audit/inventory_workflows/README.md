# Which additions need a complete list of recording paths?

This report measures how often the proposed organizer would stop an otherwise correct addition if the user worked offline in an ordinary copy of a Dandiset.
We used the same December 15, 2026 archive snapshot for all four [placement workflows](../workflows/METHODS.md).

**In 10,538 trials of returning recordings, the inventory rule stopped 5,977 additions that would have reused the correct folder.** The organizer could check every visible ID in these trials.
It could not establish whether another recording or a whole folder was missing.
We modeled a copy without Git or a public draft search in every trial.
The results cannot tell us how often uploaders work this way.

A [complete registered Git checkout](../local_cost/README.md) can supply the local inventory offline.
The [upload check](../upload/README.md) addresses later changes to the target draft.

## How often can a returning subject reuse a folder?

**When we supplied the list of earlier recordings, the organizer chose the correct folder 10,491 times. With the offline inventory check, it proposed the correct folder 4,514 times.** The organizer still checked earlier IDs when it allowed a placement.
Neither test grouped a returning recording with a different participant ID.

| What we added | Trials | Correct reuse with paths supplied | Correct reuse offline | Split offline | Stopped offline |
| --- | ---: | ---: | ---: | ---: | ---: |
| One recording | 10,538 | 10,491 | 4,514 | 16 | 6,008 |
| A whole session | 7,420 | 7,416 | 2,545 | 3 | 4,872 |
| A new session | 20,651 | 20,360 | 10,935 | 167 | 9,549 |

A split puts recordings for the same ID in separate folders.
The scenarios overlap and should be read separately.
In the first row, the inventory rule stopped 6,004 additional placements.
Of these, 5,977 would have reused the correct folder and 27 would have split recordings across folders.
The other four stops were three ID conflicts and one naming collision.
Choosing the recording at the other end of the sequence changed the number of correct offline returns from 4,514 to 4,516.

In a separate test of arrivals in 281 folders that had held multiple IDs, the organizer kept 152 arrivals separate and stopped 129 offline.
With the list of paths supplied, it kept 204 separate and stopped 77.
Neither test combined different IDs.

## Can a new subject or Dandiset get started?

**A first recording can require a draft search even if no folder with that name is visible.** Of 637 new subjects with distinct labels in existing Dandisets, 430 received a folder offline and reused it on their next addition.
The other 207 had ambiguous labels and stopped on their first attempt.
With the paths supplied, all 637 first additions and repeats succeeded.

**Starting with one batch avoided the inventory problem in all 637 growth simulations.** The batch assigned folders to all 21,337 subjects whose labels were distinct under both naming rules.
When we added one recording at a time, only 395 Dandisets accepted every addition.
In the other 242, the organizer could no longer establish which paths should be present after the first file arrived.

Of the 21,337 subjects, 12,097 received an initial folder offline.
Only 11,890 could receive all three recordings.
The 207 remaining subjects in that first group had an ambiguous label but happened to arrive first in an empty destination.
The second attempt stopped for 9,447 subjects, including 9,240 whose first attempt had already failed.

## What stayed the same?

**The organizer still stopped all 101 additions where the incoming ID matched a plain folder label but differed from every recorded ID inside.** The separate validator warned on the 496 earlier files in those folders.
The inventory rule did not change the validator's findings.
When we tried to assign the existing recordings in each draft to a new empty destination in one batch, 613 of 618 drafts succeeded and five stopped on naming collisions.

**Draft lookup still distinguished the five matches from the five conflicts in the [public test cases](../public/README.md).** We repeated the ten cases with and without lookup using saved metadata.
All ten stopped without lookup.
All [20 decisions](public/trials.csv) matched the earlier live test.
This replay made no new public requests.
Each case had a visible git-annex link, so the result does not establish how well a draft search can uncover missing folders.

## How we tested

The [runner](run.py) used CLI revision `8c66d49e` for both versions of each trial.
It checked all 982 manifest hashes and rebuilt the folder layout in memory.
The first run supplied the paths to the label assignment code.
Its totals matched the [earlier placement study](../workflows/results/paired.csv).
The second run applied the CLI's inventory check to the same incoming IDs before assigning labels.

We represented an existing destination with a directory containing a draft identifier and no Git checkout.
A separate empty directory represented a new destination.
For growth, only the first recording of the first subject starts in the empty directory.
Each later attempt uses a nonempty directory and the paths for previously successful placements.
This gives the same inventory decision as an unregistered directory without Git once it holds a file.

A plain label contains only letters and digits.
An ambiguous label contains a `+` after the organizer replaces punctuation, so several original IDs can produce the same label.
We supplied subject and session IDs from the [original scenarios](../workflows/METHODS.md).
Either can trigger the inventory rule.
These scenarios omit tissue sample, slice and cell IDs, which can also trigger it in the full command.
The results describe proposed folders.
We did not move NWB files, consult a live draft or measure how often a local copy omits recordings.
The [full command tests](../inventory/README.md) separately cover known missing paths, Git checkouts and simulated draft responses.

The [paired table](results/paired.csv) counts each change from `assigned` (paths supplied) to `offline` (inventory check applied).
The results above use the primary order and recorded IDs where available (`readable`).
`none` withholds earlier IDs.
`optimistic` assumes usable archive checksums would match local files.
Neither assumption establishes that all paths are present.
`reason` gives the first error for the offline decision.
A conflict takes precedence over an inventory error, which takes precedence over an unverifiable ID.
`skipped` means a follow-up depended on a failed first addition.
`incomplete` means at least one incremental addition failed.

## Reproduce the results

Verify the [saved workflow results](results/provenance.json) and [public replay](public/run.json) from the audit root.

```sh
pixi run --locked python -m final_audit.inventory_workflows.run
pixi run --locked python -m final_audit.inventory_workflows.public
```

To rerun the workflows, set `CLI` to a local repository containing the [tested CLI revision](../../CLI-REVISIONS.md) and `DIR` to the saved manifest directory.
The public replay also needs the [001203 checkout](../public/README.md) as `REPO`.
Use new output directories.

```sh
pixi run --locked python -m final_audit.inventory_workflows.run \
  --cli "$CLI" --manifests "$DIR" --out scratch/inventory-workflows
pixi run --locked --manifest-path experiments/pixi.toml python -m final_audit.inventory_workflows.public \
  --cli "$CLI" --manifests "$DIR" --repo "$REPO" --out scratch/inventory-public
```
