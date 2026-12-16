# Reproduce the December 16 comparison

[Results](README.md) · [Input and output hashes](provenance.json) · [CLI pin](revision.json) · [Earlier methods](../followup/METHODS.md)

## Rebuild the summaries offline

From the research worktree root, choose an unused directory for the second command.

```sh
pixi run --locked python -m recheck.report
pixi run --locked python -m recheck.report --out scratch/new-summary
```

The first command checks the recorded files, reruns both sets of synthetic outcome checks and regenerates six summary tables in temporary storage.
It requires neither a private CLI checkout nor public API access.
The second command writes the regenerated tables to a new location.
The retained summary includes timings from the measured runs.
Rebuilding it does not repeat the timing experiment.

## Rerun the experiments

Use Bash from the worktree root.
Set `CLI` to the working tree that matches [the revision record](revision.json), `DIR` to the December 15 manifest directory and `REPO` to the existing public 001203 Git checkout at `709e791c1c205a1736cb0d8964a5693f21531145`.
The private inputs are needed only for the applicable commands.
Use a fresh `OUT` for each run.
The example keeps all temporary files on the work volume.

```bash
set -eu
export PYTHONHASHSEED=0 DANDI_NO_ET=1
mkdir -p scratch
OUT=$(mktemp -d "$PWD/scratch/identity.XXXXXXXX")
experiment() {
    local module="$1"
    shift
    pixi run --locked --manifest-path experiments/pixi.toml python -m "recheck.$module" "$@"
}
experiment replay native --arm prior --cli "$CLI" --manifests "$DIR" --out "$OUT/prior"
experiment replay native --cli "$CLI" --manifests "$DIR" --out "$OUT/native"
experiment replay arrivals --cli "$CLI" --manifests "$DIR" --out "$OUT/arrivals"
experiment replay growth --cli "$CLI" --manifests "$DIR" --out "$OUT/growth"
experiment sessions --cli "$CLI" --manifests "$DIR" --results "$OUT" --out "$OUT/sessions"
experiment controls --cli "$CLI" --out "$OUT/controls"
experiment edge --cli "$CLI" --out "$OUT/edge"
experiment prior_edge --cli "$CLI" --out "$OUT/prior-edge.csv"
experiment weekly --cli "$CLI" --out "$OUT/weekly"
experiment cold --cli "$CLI" --out "$OUT/cold.csv"
experiment archive --cli "$CLI" --out "$OUT/mixed"
experiment archive --cli "$CLI" --public --manifests "$DIR" --repo "$REPO" --out "$OUT/replay"
```

For a separate, optional measurement against the public draft API, run the following command once.
It uses the same sample as the frozen replay and checks paths and metadata against the snapshot.
It can stop if the public draft has changed.

```bash
experiment archive --cli "$CLI" --public --manifests "$DIR" --repo "$REPO" --live --out "$OUT/live"
```

The [staging helper](pin.py) verifies HEAD, the full binary diff and individual changed and untracked files.
It exports the previous CLI and overlays the five changed runtime files for the proposal.
The release wheel comes from the locked experiments environment.
The original audit and CLI checkout stay in place.
Synthetic NWB object IDs and timings vary between runs.
The archive fixtures use the [locked annex environment](../experiments/annex/pixi.toml) and set private mode before initialization.

## What the comparison counts

The command tests ran on small synthetic NWB files.
For the larger comparison we supplied each version of the CLI with IDs derived from the December 15 archive records.
These trials examine how the label assignment code responds to the IDs available in each scenario.
They cannot establish what IDs an original NWB file contained or whether a user had already cached them.

- The [replay](replay.py) uses the earlier scenario generators and scoring routines.
  It verifies each relevant manifest against the original index.
  The additional [scan](sessions.py) verified all 982 indexed counts and hashes, including the drafts without NWBs.
  The 639 drafts with NWBs contain 240,172 NWBs, including 235,581 direct subject-folder paths.
  The direct scan looks for a dot before an explicit session entity and any nonalphanumeric character inside that session label.
  Formatting on disk is only a proxy for what an older organizer might have produced.
- Existing-layout inspection and return trials share the original layout reader.
  A root batch includes direct recordings with an identifiable subject.
  There are 618 such drafts.
  The previous label routine reproduced the saved decisions and batch counts byte for byte.
  Each version produced 56,848 paired scenarios across both orders, with three evidence conditions plus 618 batch calls.
  The two orders test sensitivity.
  They are not independent histories.
- Each holdout is removed before the CLI chooses a label.
  The scorer checks the resulting folder against its original occupants and checks any reused explicit session label against earlier sessions within that subject.
  Missing session evidence stays unknown.
  The label replay does not model file transfers, sample chains, default filename collisions or the current draft listing.
  The [Click trials](controls/README.md) separately test actual files, hashes and exits.
- In the tables, `none` withholds prior IDs, `readable` supplies the original snapshot ID proxies and `optimistic` supplies them only when the earlier audit marked the recording eligible for archive evidence.
  These conditions do not measure cache prevalence, upload chronology, actual annex availability or the behavior of a live flag invocation.
  The `required` column in the inherited native table describes the earlier proposal's evidence set.
  The ordered tables also retain cases outside that set.
- The [session challenge](sessions.py) selects primary recording holdouts newly blocked without evidence.
  It makes one punctuation change preserving both the old and current normalized label and resubmits it with prior metadata available.
  The held-out recording stays excluded.
  A wrong reuse requires the same subject folder and exact session label despite a different original session ID.
  The 596 selected trials are stress tests over real label patterns.
- The [additional probes](edge/README.md) and [four previous-version controls](results/prior_edge.csv) use direct HDF5 reads to distinguish stale input, a changed recording, and a cache error.
  These cases do not contribute to the historical denominators.

## Timing and I/O

The [weekly driver](weekly.py) pairs identical input bytes with separate cache homes for each revision and repetition.
Both commands use copy mode, one job, an explicit session field and no Git index.
For each batch size we ran three pairs of tests.
Each test copied the initial batch and added two more recordings, one at a time.
Every command started a fresh Python process but retained the same private cache for that test.
To simulate one new recording a week, we ran five pairs of tests in running Python interpreters.
Each test organized one file and then made 52 more calls to the CLI, each with a new session.
The total excludes the initial recording.
The 52 subsequent calls per sequence supply the pooled median and interpolated 95th percentile.
There is no simulated week-long cache expiration.
The sequence totals are medians across the five chains.
Raw command time covers the Click invocation, including priming.
Process time also covers interpreter setup, measurement code and exit.
The process and in-process test paths use different Click entry points and should be compared within each design.
A paired delta is the median of the within-pair differences.
It can differ from the difference between two displayed medians.

For a cache hit the getter had to return the expected original subject and session and avoid prior-file opens.
The monitor freezes the earlier paths before each command, so a new destination seed cannot count as a prior-file hit.
The driver verifies placement and file hashes outside the measurement.
File opens and HDF5 opens overlap and must not be summed.
Logical bytes count HDF5 file-object reads rather than physical storage traffic.
The [legacy controls](cold.py) rebuild cold or fully primed earlier-file states in isolated caches, with a cold incoming file.
They use three repetitions per cell, 50 total files or the candidate size if larger, and synthetic responses for the flag.
The [machine record](results/weekly/machine.json) describes the host.
Timing precision is limited by startup variability, concurrent work and small samples.

The [archive driver](archive.py) tests real unavailable annex links, a mixed five-file folder, the frozen public sample and a separately pinned existing link.
It checked all 83 links in that checkout against the index and Git before using one.
The public tests compare local keys and returned metadata.
They do not independently hash public payloads.
The ten live calls used public subject patterns only and waited at least one second between requests.
No public NWB content was downloaded.
The 15 earlier GETs came from the [previous live trials](../followup/results/live.csv).
The byte comparison uses decoded response bodies in both versions.
Live command time excludes interpreter startup and deliberate spacing.
Simulated GETs measure request counts only.
