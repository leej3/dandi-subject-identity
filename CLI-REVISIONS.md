# Recreate the CLI inputs for the two comparisons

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
