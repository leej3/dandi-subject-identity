"""Check repeat additions against a local Git snapshot and a separate synthetic draft."""

import argparse
import csv
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

from experiments.support import ROOT, digest, isolate
from final_audit.inventory import run as prior

HERE = Path(__file__).resolve().parent
BASE = "8c66d49ef1588110eac015ce5d629c6a0eeee316"
REVISION = "5ab0385d58822ebfcbaaee29b397029a511a97a5"
SAVED = "final_audit/inventory/results/decisions.csv"
INPUTS = (*prior.INPUTS, SAVED, "final_audit/local_inventory/run.py")
# Earlier recording and version returned by the draft, using the existing NWB fixtures.
# "a" is A_B, "b" is A-B, and the incoming recording is always A_B in session 2.
EXTRA = {
    "complete": ("a", "a"),
    "known-other": ("b", "b"),
    "known-dropped": ("a", "a"),
    "known-cached": ("a", "a"),
    "missing-path": ("b", "b"),
    "staged-deletion": ("b", "b"),
    "missing-yaml": ("a", "a"),
    "missing-index": ("a", "a"),
    "missing-state": ("a", "a"),
    "newer-path": ("b", "b"),
    "newer-folder": ("a", "a"),
    "offline-only": ("b", "empty"),
    "newer-version": ("a", "b"),
    "stale-state": ("b", "b"),
}
UNSEEN = {"newer-path", "newer-folder", "offline-only", "stale-state"}
git = prior.git
make_git = prior.setup_git
ORIGINAL = tuple(prior.scenarios("revised"))


def scenarios(version):
    yield from ORIGINAL
    for name, (old, listing) in EXTRA.items():
        folder = "A-B" if name == "newer-folder" else "A+B"
        case = prior.edge.Case(name, folder, old, "next", name, listing, "", "")
        yield case, "default"
        yield case, "lookup"


def setup_git(root, old, name):
    saved = make_git(root, old, name)
    if name not in EXTRA:
        return saved
    rel = old.relative_to(root)
    git(root, "read-tree", "--empty")
    git(root, "add", "--", "dandiset.yaml")
    if name in ("missing-state", "stale-state"):
        state = root / ".dandi"
        state.mkdir()
        (state / "assets.json").write_text("[]")
        (state / "assets-state.json").write_text('{"timestamp":"2020-01-01"}')
        git(root, "add", "--", ".dandi")
    if name not in UNSEEN:
        git(root, "add", "--", rel)

    # Give HEAD the Dandiset tree inside this disposable clone only.
    git(root, "replace", git(root, "rev-parse", "HEAD^{tree}"), git(root, "write-tree"))
    head = git(root, "ls-tree", "-r", "--name-only", "HEAD").splitlines()
    assert "dandiset.yaml" in head and (str(rel) in head) == (name not in UNSEEN)
    assert head == git(root, "ls-files").splitlines()
    if name == "staged-deletion":
        git(root, "rm", "--cached", "--quiet", rel)
    if name in UNSEEN | {"missing-path", "staged-deletion"}:
        saved = old.rename(root.parent / "withheld.nwb")
        old.parent.rmdir()
    elif name == "missing-index":
        (root / ".git/index").unlink()
    elif name == "missing-yaml":
        (root / "dandiset.yaml").unlink()
    elif name == "missing-state":
        (root / ".dandi/assets.json").unlink()
    return saved


def worker(version):
    # Extend only the test fixtures in this subprocess. Both CLIs run unmodified.
    prior.INDEX = prior.INDEX.union(EXTRA)
    prior.HISTORY = prior.HISTORY.union(EXTRA)
    prior.scenarios = scenarios
    prior.setup_git = setup_git
    prior.worker(version)


def collect(cli, version, ref):
    with TemporaryDirectory(dir=HERE) as directory:
        stage = Path(directory)
        archive = subprocess.check_output(["git", "-C", cli, "archive", ref, "dandi"])
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            tar.extractall(stage, filter="data")
        env = {k: v for k, v in isolate(stage).items() if not k.startswith("GIT_")}
        env.update(
            FIXTURE_CLI=str(cli.resolve()),
            PYTHONPATH=os.pathsep.join((directory, str(ROOT))),
            DANDI_NO_ET="1",
            GIT_CEILING_DIRECTORIES=directory,
            GIT_ALLOW_PROTOCOL="",
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_NOSYSTEM="1",
        )
        return json.loads(
            subprocess.check_output(
                [sys.executable, "-B", __file__, "worker", version], cwd=stage, env=env
            )
        )


def check(rows):
    with (ROOT / SAVED).open() as f:
        original = {
            (r["case"], r["mode"]): r
            for r in csv.DictReader(f)
            if r["version"] == "revised"
        }
    assert len(original) == len(ORIGINAL) == 115
    decisions = {(r["version"], r["case"], r["mode"]): r for r in rows}
    assert len(decisions) == len(rows) == 286
    for (case, mode), saved in original.items():
        before = decisions["baseline", case, mode]
        after = decisions["revised", case, mode]
        assert before | {"version": "revised"} == saved, (saved, before)
        if case in ("local-named", "registered-head") and mode in ("default", "warn"):
            saved = saved | dict(
                outcome="reuse", local_lookup_hint="0", error="", warning=""
            )
        assert saved == after, (saved, after)

    # Only the two placements above and outcomes relative to the local Git
    # snapshot can change. Draft lookup still uses the same synthetic evidence.
    expected = {
        "complete": ("reuse", "reuse"),
        "known-other": ("subject_id", "subject_id"),
        "known-dropped": ("unverified", "reuse"),
        "known-cached": ("reuse", "reuse"),
        "missing-path": ("inventory", "inventory"),
        "staged-deletion": ("inventory", "inventory"),
        "missing-yaml": ("inventory", "inventory"),
        "missing-index": ("inventory", "inventory"),
        "missing-state": ("inventory", "reuse"),
        "newer-path": ("grouped", "subject_id"),
        "newer-folder": ("split", "reuse"),
        "offline-only": ("grouped", "grouped"),
        "newer-version": ("reuse", "reuse"),
        "stale-state": ("grouped", "subject_id"),
    }
    assert expected.keys() == EXTRA.keys()
    for case, (offline, lookup) in expected.items():
        for version in ("baseline", "revised"):
            default = decisions[version, case, "default"]
            requested = decisions[version, case, "lookup"]
            assert default["calls"] == "0"
            if version == "baseline":
                assert "inventory" in default["error"]
                assert default["outcome"] == (
                    "subject_id" if case == "known-other" else "inventory"
                )
            else:
                assert default["outcome"] == offline, default
                assert ("inventory" in default["error"]) == (offline == "inventory")
            assert requested["outcome"] == lookup, requested
            assert int(requested["calls"]) == (lookup != "inventory"), requested
            assert int(requested["draft_warning"]) == (
                case in UNSEEN - {"offline-only"}
            )
            if case == "newer-version":
                assert (
                    requested["previous"] == "A_B/1" and requested["draft"] == "A-B/1"
                )
        assert requested == decisions["baseline", case, "lookup"] | {
            "version": "revised"
        }
    print(f"Verified {len(rows)} decisions, including all 115 prior observations.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", type=Path)
    parser.add_argument("--out", type=Path, default=HERE / "results")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Enable assertions")
    data = args.out / "decisions.csv"
    proof = args.out / "provenance.json"
    inputs = {p: digest(ROOT / p) for p in INPUTS}
    if args.cli:
        if args.out.exists():
            parser.error("Use a new output directory")
        rows = collect(args.cli, "baseline", BASE) + collect(
            args.cli, "revised", REVISION
        )
        stream = io.StringIO()
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        check(list(csv.DictReader(io.StringIO(stream.getvalue()))))
        args.out.mkdir(parents=True)
        data.write_text(stream.getvalue())
        meta = dict(
            baseline=BASE,
            revision=REVISION,
            inputs=inputs,
            flags=prior.FLAGS,
            results=digest(data),
        )
        proof.write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n")
    meta = json.loads(proof.read_text())
    assert meta == dict(
        baseline=BASE,
        revision=REVISION,
        inputs=inputs,
        flags=prior.FLAGS,
        results=digest(data),
    )
    with data.open() as f:
        check(list(csv.DictReader(f)))


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "worker":
        worker(sys.argv[2])
    else:
        main()
