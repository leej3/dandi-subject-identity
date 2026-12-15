# Can DANDI reuse a subject folder when a recording arrives later?

[CLI PR #1981](https://github.com/dandi/dandi-cli/pull/1981) proposes using `+` in new labels while keeping existing names.
That transition depends on knowing whether a new recording belongs to a returning subject.

**Two public drafts show why the distinction matters.** Each contains two different recorded IDs in one folder.
The PR revision rejects those IDs together but accepts either one when given the existing folder alone.
The IDs could be alternate spellings for one subject.
Only the data owners can resolve that question.

## Evidence from December 15, 2026

The audit covered all 982 drafts listed by the public DANDI API, including 286 empty drafts.
The manifest counts matched the API for all 654,017 assets.
There were 240,172 NWB files across 639 drafts.

- **357 of 639** NWB drafts had at least one otherwise conforming path that would receive a naming hint.
  These 175,305 paths would not require renaming.
- **Five drafts** had subject IDs that would collide if organized together from root-level subject folders.
  In two, the distinction was already absent from a shared folder name.
- **134 drafts** contained repeated recordings in 3,401 folders where requiring evidence for ambiguous spellings could interrupt a later addition.
  These folders contained just one observed participant ID each.
  This models a possible workflow cost.
  It does not count incidents or affected users.

[Inspect the per-Dandiset results](results/public-drafts.csv) · [Read the methods and limitations](METHODS.md)

## A concrete example

In [001250](https://dandiarchive.org/dandiset/001250/draft), both `vivo-marques-smith` and `vivo_marques_smith` appear under `sub-vivo-marques-smith`.
The proposed naming rule maps both to `vivo+marques+smith`.

| Input | Original PR | December 15 PR head | Stricter policy under study |
| --- | --- | --- | --- |
| Both IDs in one batch | Reject | Reject | Reject |
| Either ID arriving later with only the hyphenated folder as evidence | Reuse | Reuse | Ask for evidence |
| Same ID arriving again with only that folder as evidence | Reuse | Reuse | Ask for evidence |

The last two rows look identical to the organizer.
A reliable record of the earlier ID could distinguish them without downloading the earlier NWB file.
The study leaves the choice of metadata source open.

## Reproduce the results

From a checkout of this repository, run `python3 scripts/analyze.py` with Python 3.12.
This offline check uses only the standard library.
It recomputes every row from the compact snapshot and fails if any value differs from the published CSV.

For a pinned environment, run `pixi run --locked verify`.
See [rebuilding the inputs](METHODS.md#rebuilding-the-inputs) for the optional network step, tests and provenance.

## Cite this audit

John Lee (2026).
*Subject identity in incremental DANDI organization*.
[Version 1.0.0](https://github.com/leej3/dandi-subject-identity/tree/v1.0.0).
[Citation metadata](CITATION.cff).

This STAMPED research object was prepared with Codex.
It describes a public metadata snapshot and a simulated naming decision.
It is independent of the DANDI project's release decisions.
