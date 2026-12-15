# Methods and limits

## Scope

The [public listing](https://api.dandiarchive.org/api/dandisets/?draft=true&empty=true&page_size=1000) returned 982 drafts on December 15, 2026.
We used each listed ID once.
We excluded embargoed Dandisets, historical versions and S3 prefixes missing from that listing.
Empty drafts remain in the denominator for archive-wide counts.

[The input inventory](data/index.json) maps each six-digit Dandiset ID to its draft asset count and the SHA-256 digest of the corresponding `https://dandiarchive.s3.amazonaws.com/dandisets/{id}/draft/assets.jsonld` response.
Public drafts can change.
We used metadata only and did not retrieve NWB contents.

## Three comparisons

1. [Original PR, a568dc5e](https://github.com/dandi/dandi-cli/blob/a568dc5ee1ddd37dfd8539936c68ce032950de09/dandi/organize.py) checks collisions within the incoming batch and can reuse an existing label by spelling.
2. [PR head, 7ef60307](https://github.com/dandi/dandi-cli/blob/7ef60307792c08d32bf47cc1ea9f8bd4c56d1b18/dandi/organize.py) also checks case conflicts and requires matching metadata in the current input to reuse a subject label containing a plus sign.
3. The stricter policy models requiring evidence for older ambiguous spellings too.
   This is a comparison scenario, not a released CLI feature.

The initial audit replayed the subject assignment functions on recorded identifiers, with one existing folder and no prior recording metadata for each incremental trial.
The published scripts implement the corresponding comparisons independently.
We verified their output against every row of the initial audit.
This does not simulate whole CLI invocations, simultaneous competing folders, session collisions or a working metadata cache.

## How to read the results

- `assets` and `nwb` count all assets and paths ending in `.nwb`.
  `organized` counts root-level NWB paths with matching subject folders and filenames that satisfy the PR grammar.
  A directory containing dataset_description.json marks a BIDS subtree excluded from the hint calculation.
- `hint` counts eligible paths with any entity label outside ASCII letters, digits and plus signs.
  `hint_sub` and `hint_ses` overlap.
  The hint calculation approximates validation using paths alone.
- Identity analysis uses NWB paths with exactly one nonempty Participant identifier in wasAttributedTo as a proxy for the original subject ID.
  Missing or multiple identifiers contribute no identity evidence.
  This analysis uses root-level subject folders regardless of hint eligibility.
- `root_batch_reject` flags distinct IDs whose proposed labels coincide, including case-only differences.
  The five drafts were 000246, 001250, 001428, 001702 and 001791.
  `batch_reject` pools all NWB paths and adds 000892, where separate nested collections may warrant separate treatment.
- `multiple_ids` counts folders with different recorded IDs.
  `collision_orders` counts ordered pairs that collide together but can each reuse the existing older spelling.
  Both orders occur in 000246 and 001250.
  In [000246](https://dandiarchive.org/dandiset/000246/draft), the IDs are `AAV V15 D5` and `AAV V15-D5`.
  Their folder is `sub-AAV-V15-D5`.
- `stricter` counts recordings whose existing folder matches after both hyphen and plus normalization but differs from the proposed plus spelling.
  This broad measure includes single recordings.
  `repeat_folder` restricts it to folders with multiple observations and one observed ID.
  `followup_files` subtracts one initial recording per such folder.
  The resulting 63,707 possible later additions are a scenario, not an observed sequence.

## Rebuilding the inputs

- Run `pixi run --locked test` for small synthetic cases.
  Run `pixi run --locked verify` to reproduce the CSV offline once the environment is installed.
- Optionally run `pixi run --locked rebuild` to fetch public manifests into ignored scratch storage (several GB).
  Alternatively append `--manifests PATH` for a directory of previously downloaded manifests named by six-digit ID with a .json extension.
  The program stops if a digest has changed.
  Use the bundled snapshot for exact historical comparison.
- [prepare.py](scripts/prepare.py) reduces each draft to path-category counts and frequency groups.
  Each group stores five integers in order — original ID token, case-folded proposed label token, folder token (zero for no root folder), older spelling match flag, recording count.
  Tokens are assigned independently per Dandiset.
  The compressed JSON excludes raw filenames and participant IDs.
  [analyze.py](scripts/analyze.py) computes collisions and repeat counts from these groups.
- For a new study, supply `--capture PATH` to the rebuild task with a complete, unpaginated API listing and use a fresh manifest directory.
  Outputs go to scratch.
  Keep the original snapshot unchanged.

The offline check covers aggregation from derived features.
It cannot reconstruct the original spelling or independently validate the parser after a manifest changes.
The linked DANDI records remain the source for those details.

## Attribution

The filename grammar and substitutions are adapted from dandi-cli, copyright 2019–2026 DANDI developers, under Apache 2.0.
The [license](LICENSE) covers this repository's software.
Source Dandisets retain their respective licenses and attribution requirements.
