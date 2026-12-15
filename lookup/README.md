# When can a lookup restore a blocked addition?

Use the [recorded comparison](../results/lookup/README.md) to distinguish what the snapshot contains from what a user could have checked at the time.
The snapshot does not tell us whether an upload preceded a later recording or how often a cache entry survived.

## Reproduce the analysis offline

Run these commands at the repository root.

```sh
pixi run --locked lookup
pixi run --locked lookup --dandiset 001538 --scenario recording
pixi run --locked python -m lookup.report results/lookup
pixi run --locked python -m unittest discover -s lookup
```

The first command reads [paired decisions](../results/returning-subjects/paired.csv), [blocks for missing evidence](../results/returning-subjects/blocked.csv), the [same blocks split by available fields](../results/returning-subjects/snapshot.csv) and [sanitized responses](sample.json).
The second writes a subset to `scratch/lookup` and keeps the separate API sample intact.
The third rebuilds the interpretation from five CSVs.
See [provenance](../results/lookup/provenance.json) for hashes and parameters.
To use different paired results, pass `--input DIR/blocked.csv` with its matching `DIR/snapshot.csv` and `DIR/paired.csv` and a fresh `--output DIR2`.

## What counts as evidence?

1. Enumerate every earlier recording that uses the candidate label, including known entries missing locally.
   If the checkout is partial and the list is incomplete, ask for the inventory first.
2. [Check each recording](__init__.py) against its required original ID.
   Try current input metadata first, then use each strategy's sources in order on a miss.
   The first verified match for that recording suffices.
   A known contradiction must stop the lookup, even if a later source could match.
   An unqueried source can still disagree.
3. Require an exact ID match, including spelling, punctuation and capitalization.
   If a recording cannot be verified, ask the user to supply its original metadata or clarify which recordings belong together.
   A conflict needs resolution by the data owner.
   Do not infer biological identity from these IDs.

The [pinned CLI](https://github.com/dandi/dandi-cli/blob/0.85.0/dandi/metadata/util.py#L745-L771) maps `subject_id` to `wasAttributedTo` → `Participant.identifier` and `session_id` to `wasGeneratedBy` → `Session.identifier`.
The archive values are proxies because their extraction history and agreement with NWB contents are unverified.
A participant ID cannot resolve an ambiguous session on its own.
The [replay](replay.py) requires a unique exact path in the requested Dandiset and version, matching metadata path, trusted SHA-256 digest and exactly one nonempty participant ID.
It rejects incomplete pages and conflicting assets.
When a session check applies, require exactly one matching session ID as well.
The [synthetic tests](test_lookup.py) exercise that additional check.
Only subject IDs were checked in the live sample.

A digest supplied by the archive itself cannot prove the local file is unchanged.
Use an independently trusted content reference, such as a verified local SHA-256, or decline the match.
Computing one from scratch can require reading the entire file.
The [cache experiment](../results/experiments/cache.csv) distinguishes a persistent cache hit from a getter that opens the file.
Neither those fixture hits nor the API sample are estimates of archive-wide coverage.

## How to read the tables

[The calculation](analysis.py) uses only primary-order cases in which the released CLI reused the correct folder and the proposal required more evidence.
Each trial counts once, even if it holds out several recordings.
The maximum recoverable count includes only trials where complete evidence restores correct reuse.
Other outcomes among those evidence checks remain in the denominator.
The [paired comparison](../results/returning-subjects/README.md) also includes two new-session blocks in 001428 caused by case conflicts, which no lookup can repair.
Unrelated failures and mixed folders without an unambiguous correct reuse are outside this comparison.

- [Sensitivity](../results/lookup/sensitivity.csv) assigns probabilities to verified, correct hits.
  Cache and archive coverage vary from zero to complete.
  Their overlap ranges from the minimum possible through independent coverage to the maximum possible.
  The probability that at least one has evidence is the sum of both coverages minus the overlap.
  Direct local reads are independent in this model.
  The archive increment compares each chain with the same chain omitting its last archive step.
- Each trial needs all `n` earlier recordings.
  With independent combined coverage `p` per file, its probability of recovery is `p**n`.
  If the same sources cover every file in the folder together, it is `p`.
  Summing those probabilities gives expected counts without sampling or rounding individual trials.
  [Thresholds](../results/lookup/thresholds.csv) use bisection to find the minimum combined coverage at each target.
  Blank thresholds mean no denominator or an unreachable target.
- [Snapshot estimates](../results/lookup/snapshot.csv) instead count every earlier file with a usable participant field and SHA-256 as uploaded and trusted.
  Where session evidence is required, the complete comparison also verifies the session identifier.
  The cache only needs to cover files without the required archive fields.
  [Draft counts](../results/lookup/drafts.csv) show where that optimistic assumption still leaves additions unresolved.
  Real availability could also be correlated across entire Dandisets.

## Optional current API sample

Only [acquisition](acquire.py) needs network access and the privately retained manifests.
It checks the three selected manifest hashes and counts against [the index](../data/index.json).
Run with a new output path to keep the historical sample intact.

```sh
pixi run --locked archive-sample --manifests DIR --output scratch/live.json
pixi run --locked lookup --sample scratch/live.json --output scratch/live-comparison
```

The sample uses the first two-recording folder with one recorded ID in each of 001460, 001706 and 001250.
In 001250 it also uses two different IDs from a mixed folder.
For each pair, the probe requests one listing per target path, then a listing by folder prefix.
The [CLI path lookup](https://github.com/dandi/dandi-cli/blob/0.85.0/dandi/dandiapi.py#L1417-L1469) also filters prefix results for an exact match.
The probe asks for metadata with `metadata=true`, uses a fresh HTTPS connection per page, waits one second between requests, makes no retries and fetches no NWB payloads.
It caps each query at two pages of at most one MiB each.
A page size of one deliberately tests pagination for 001706.

[API measurements](../results/lookup/api.csv) include connection and response time, excluding pauses, JSON parsing and local digest computation.
Bytes count HTTP bodies.
The live network path and upstream cache state were uncontrolled.
A replay verifies response decisions and reports the recorded times.
It makes no network requests.
The [CLI benchmark](../results/benchmark/README.md) separately measures synthetic offline response processing.
Paths, content digests and participant IDs in the recorded response bodies have been replaced by per-case equality tokens.
Only the fields needed for replay, timing, response hashes and provenance remain.
