# Recreate the CLI inputs for the audit

The [regression report](regression/README.md) compares the fixes for exported IDs and dotted filenames with the [cache and lookup changes](recheck/README.md).
The offline reports work without a CLI checkout.
To rerun the commands on NWB files, use the commits below to reproduce the exact working trees the audit measured.

## Testing the current proposal

The [current report](final_audit/current/README.md) tests [`b63845d5`](https://github.com/dandi/dandi-cli/commit/b63845d52f72e66cd758cc67dd078bb31f53bdd1) on `feat/1981-identity-lookup`.
The [offline experiment](final_audit/current/offline/README.md) starts a new inventory and runs each command in a separate process.
The [replacement and upload cases](final_audit/current/changes.py) compare that revision with `3bd4356e`.
The registered replay also runs `a1b9fd08`, the baseline before the CLI used public manifests.

Set `CLI` to a local dandi-cli repository containing those three commits.
The runners export each commit to a temporary directory and use the repository's `.venv/bin/python`.
Install the CLI's test dependencies, including `pytest` and `responses`, in that environment.
The [run record](final_audit/current/replay/provenance.json) lists the versions used in the replay.
Follow the [reproduction commands](final_audit/current/README.md#reproduction) to verify the saved results or run new trials.
The [session census](final_audit/current/sessions/README.md) can also be verified independently without a CLI checkout.

## Organizing with the public manifest

The [CLI manifest tests](final_audit/manifest_cli/README.md) compare `a1b9fd084bbe7841e86d6fc18c862beda1481e5f` and `3bd4356e5cd9a9b3794925e34e74e9a00bb7ffd5`.
The only changes through `f3737784` after the timing runs were the shared test fixture and dry-run help text.
The organizer can use the public manifest without first checking it against the draft API.
The timing tests replay HTTP responses for organization and upload.
The [live check](final_audit/manifest_check/README.md) used four anonymous requests to Dandiset 001203 with `3bd4356e`.
We separately checked the manifest reader on the full snapshot and reran the four placement models.
The [commit guide](final_audit/README.md#guide-to-the-command-line-changes) groups the changes by what they do.

## Testing a saved inventory and checking for changes

The [manifest study](final_audit/manifest/README.md) uses [CLI revision `a1b9fd08`](https://github.com/dandi/dandi-cli/commit/a1b9fd084bbe7841e86d6fc18c862beda1481e5f).
Its `dandi/` tree matches `7f05857b` exactly.
The [offline prototype](final_audit/manifest/snapshot.py) runs in the audit repository.
The [upload tests](final_audit/manifest_upload/README.md) compare `a1b9fd08` with `8c66d49e` and model the cost and accuracy of alternative checks.
All commands used synthetic files or saved responses except for the [public measurements](final_audit/manifest_live/README.md).

## Organizing offline and checking the draft before upload

The [complete checkout tests](final_audit/local_inventory/README.md) and [52-session runs](final_audit/local_cost/README.md) compare `8c66d49e` with `5ab0385d58822ebfcbaaee29b397029a511a97a5`.
The latter allows a registered Git checkout to serve as the local recording inventory.
The [upload experiment](final_audit/upload/README.md) compares `8c66d49e` with `7f05857b26057c715b69ee683a081eed010b152f`.
It uses a simulated target draft and intercepts every transfer.
The [commit guide](final_audit/README.md#guide-to-the-command-line-changes) lists the individual changes.
Use a local repository containing the required commits to reproduce the measurements.

## Checking the inventory before adding recordings

The [full command tests](final_audit/inventory/README.md) and [52-session measurements](final_audit/inventory_cost/README.md) compare `1871cd982d55e086da84bf47e6487aa89e0be52a` with `8c66d49ef1588110eac015ce5d629c6a0eeee316`.
The [four workflow replay](final_audit/inventory_workflows/README.md) uses the latter revision to isolate the effect of the inventory check on placement.
It also includes a separate offline replay of the public cases.

## Checking all subject folders and reusing verified IDs

The [ID comparison](final_audit/workflows/README.md) compares `89499b0c` with the implementation at `756c068560ffbd66757877eadcdcb4f2148eb4e5`.
Its runners export committed sources directly from the Git repository.
They need a checkout containing the listed commits, with no changes to the working tree required.
The [cache measurements](final_audit/annex/README.md) also cover the cache change alone (`93cb66ee`) and the revision used for the [live draft tests](final_audit/public/README.md) (`82601b3b`).
The public cases were repeated offline on `756c0685`, `8c66d49e` and [`7f05857b`](final_audit/local_inventory/README.md#did-the-upload-changes-affect-offline-placement).
Follow the reproduction commands in each report for its required inputs.

## Cache priming, incomplete checkouts and identity fixes

Both runs started at [3cac2f91](https://github.com/dandi/dandi-cli/commit/3cac2f91c008e453d9950057e9187a8aed8324d5).
The [first revision](https://github.com/dandi/dandi-cli/commit/56d0958138725d59ca637f77f79206e2aed01004) added cache priming, legacy label checks and checks for missing recordings.
The [second revision](https://github.com/dandi/dandi-cli/commit/89499b0c30ce25110b466f7b860583a5282d48b5) fixed the two remaining failures with readable files.

From the audit root, set `SOURCE` to a local dandi-cli clone containing both commits.
Use fresh directories and leave the changes unstaged so the original verifiers can check the diff and the five files that were untracked during the runs.

```bash
set -eu
base=3cac2f91c008e453d9950057e9187a8aed8324d5
before=56d0958138725d59ca637f77f79206e2aed01004
after=89499b0c30ce25110b466f7b860583a5282d48b5
mkdir -p scratch
export BEFORE="$PWD/scratch/cli-recheck"
export CLI="$PWD/scratch/cli-regression"
for dir in "$BEFORE" "$CLI"; do
    git clone --no-checkout "$SOURCE" "$dir"
    git -C "$dir" checkout --detach "$base"
    revision=$before
    if [ "$dir" = "$CLI" ]; then
        revision=$after
    fi
    git -C "$dir" restore --source="$revision" --worktree -- dandi docs/source/cmdline/organize.rst
done
pixi run --locked python - <<'PYTHON'
from os import environ
from pathlib import Path
from recheck import pin as first
from regression import pin as second

first.verify(Path(environ["BEFORE"]))
second.verify(Path(environ["CLI"]))
PYTHON
```

Use these variables for the [regression commands](regression/README.md#verify-or-rerun).
For the [earlier measurements](recheck/METHODS.md), set `CLI="$BEFORE"` in a separate shell that inherited the variables.

## Initial identity checks and metadata lookup

The [first comparison](REVIEW.md) tested the [input metadata checks in #1981](https://github.com/dandi/dandi-cli/commit/9dede59ee5a111ae25607a24caadfefa3d2c6ab6).
The [follow-up](followup/README.md) tested the [separate lookup change](https://github.com/dandi/dandi-cli/commit/3cac2f91c008e453d9950057e9187a8aed8324d5).

Both experiments ran before the commits were created.
The verification scripts check the original working tree changes against a common base, including a test file that was still untracked.
Use fresh directories to recreate those inputs when rerunning the CLI experiments.
The offline reports already include the saved observations.

Run these commands from the audit repository root in Bash.

```bash
set -eu
base=7ef60307792c08d32bf47cc1ea9f8bd4c56d1b18
checks=9dede59ee5a111ae25607a24caadfefa3d2c6ab6
lookup=3cac2f91c008e453d9950057e9187a8aed8324d5
testfile=dandi/tests/test_organize_identity.py
mkdir -p scratch
git clone --no-checkout https://github.com/dandi/dandi-cli.git scratch/cli-source
for mode in checks lookup; do
    dir=scratch/cli-$mode
    git -C scratch/cli-source worktree add --detach "../cli-$mode" "$base"
    if [ "$mode" = checks ]; then
        git -C "$dir" restore --source="$checks" --worktree -- dandi
        git -C "$dir" show "$lookup:$testfile" |
            python3 -c 'import sys; print(sys.stdin.read().rsplit("@pytest.mark.ai_generated", 1)[0].rstrip())' > "$dir/$testfile"
    else
        git -C "$dir" restore --source="$lookup" --worktree -- dandi
    fi
done
```

Use `scratch/cli-checks` for the [initial experiments](METHODS-v2.md) and `scratch/cli-lookup` for the [follow-up experiments](followup/METHODS.md).
The earlier test file ends just before the archive lookup tests added for the follow-up.
The [initial checks](experiments/support.py) and [follow-up checks](followup/pin.py) verify the file hashes.
