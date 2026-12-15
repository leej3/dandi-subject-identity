"""Use actual NWBs and the installed Click command. No live HTTP requests."""

from collections import defaultdict
from functools import partial
import json
import os
from pathlib import Path
import shutil
import sys

from experiments.support import ROOT, digest, make, organize, peek
from experiments.cases import CASES

# The frozen runner is also an executable script with sibling imports.
sys.path.insert(0, str(ROOT / "experiments"))
import worker as original  # noqa: E402

from . import WORKFLOWS  # noqa: E402


def generate(folder):
    original.generate(folder, CASES)
    for tag, subject, session in [
        ("other", "B", "1"),
        ("later", "B", "2"),
        ("fifth", "A-B", "5"),
        ("collision", "A-B", "4"),
        ("s1", "A_B", "D_1"),
        ("s2", "A_B", "D_1"),
        ("s3", "A_B", "D-1"),
    ]:
        make(folder / f"{tag}.nwb", subject, session)
    from pynwb import NWBHDF5IO
    from pynwb.behavior import SpatialSeries

    for tag in ("s2", "s3"):
        with NWBHDF5IO(folder / f"{tag}.nwb", mode="r+") as io:
            data = io.read()
            data.add_acquisition(
                SpatialSeries(
                    name="position",
                    data=[[0.0, 0.0], [1.0, 1.0]],
                    rate=1.0,
                    reference_frame="origin",
                )
            )
            io.write(data, cache_spec=False)


def block(session, request, **kwargs):
    import requests

    original.COUNTS["attempts"] += 1
    raise requests.ConnectionError("offline trial")


def snap(root):
    return {
        p: digest(p) if p.is_file() else p.readlink().as_posix()
        for p in root.rglob("*.nwb")
    }


def identify(msg):
    for field in ("subject_id", "session_id", "already exist"):
        if field in msg:
            return field
    raise AssertionError(msg)


def invoke(root, paths, arm, explicit=True, existing=None):
    from click.testing import CliRunner
    from dandi.cli.cmd_organize import organize as command

    before = snap(root)
    args = ["-J", "1", "-f", "copy", "--dandiset-path", str(root)]
    if explicit:
        args.append("--required-field=session_id")
    if arm == "opt-in":
        args.append("--archive-lookup")
    with original.measure(before):
        result = CliRunner().invoke(
            command, [*args, *map(str, existing or []), *map(str, paths)]
        )
    counts = original.COUNTS.copy()
    after = snap(root)
    assert before.items() <= after.items()
    reason = "ok"
    added = {s: p for p, s in after.items() if p not in before}
    if result.exit_code:
        assert result.exit_code == 1 and after == before, (
            result.output,
            result.exception,
        )
        reason = identify(result.output + str(result.exception))
        labels = "reject"
    else:
        assert len(added) == len(after) - len(before)
        assert set(added) <= {digest(p) for p in [*(existing or []), *paths]}
        labels = ",".join(added[digest(p)].parent.name[4:] for p in paths)
    return dict(
        arm=arm,
        exit=result.exit_code,
        reason=reason,
        placement=labels,
        incoming=len(paths),
        added=len(added),
        files=len(after),
        session_labels=sum("_ses-" in p.name for p in after),
        preserved=1,
        old_opens=counts["old_opens"],
        old_hdf5=counts["old_hdf5"],
        attempts=counts["attempts"],
        connections=counts["connections"],
    )


def run_cache(arm, base, fixtures, transfer=False):
    for state, mode, root in original.scenarios(base, transfer):
        if state == "annex":
            (root / "dandiset.yaml").write_text("identifier: DANDI:000001\n")
        old = next(root.rglob("*.nwb"), root / "sub-A+B/sub-A+B_ses-1.nwb")
        with original.measure([old]):
            cached = peek(old)
        assert not original.COUNTS
        if cached:
            assert cached["subject_id"] == ("A-B" if state == "different" else "A_B")
        effective = (
            original.actual_mode(root.with_suffix(".nwb"), old)
            if mode == "auto"
            else mode
        )
        result = invoke(root, [fixtures / "new.nwb"], arm)
        assert result["attempts"] == int(arm == "opt-in" and state == "annex"), (
            state,
            result,
        )
        if arm != "release":
            assert bool(result["exit"]) == (
                state in ("annex", "empty", "changed", "different")
            )
            if old.is_file():
                assert (result["old_hdf5"] == 0) == bool(cached)
        yield dict(
            state=state,
            mode=mode,
            effective_mode=effective,
            hit=int(cached is not None),
            **result,
        )


def defaults(arm, base, fixtures):
    for kind, names in [("plain", ("one", "two")), ("ambiguous", ("old", "new"))]:
        paths = [fixtures / f"{name}.nwb" for name in names]
        for plan in ("separate", "batch"):
            root = base / "defaults" / kind / plan
            original.dataset(root)
            if plan == "separate":
                assert invoke(root, paths[:1], arm, False)["exit"] == 0
            result = invoke(
                root, paths[1:] if plan == "separate" else paths, arm, False
            )
            yield dict(kind=kind, plan=plan, **result)


def scenarios(arm, base, fixtures, workflow):
    from dandi.organize import validate_organized_path

    paths = {p.stem: p for p in fixtures.glob("*.nwb")}
    paths["repeat"] = fixtures / "hyphen-same-session-modality/new0.nwb"
    # Score against the original NWB IDs, separately from the CLI cache.
    import h5py

    ids = {}
    for p in paths.values():
        with h5py.File(p, "r") as handle:
            ids[digest(p)] = handle["general/subject/subject_id"].asstr()[()]

    def dataset(name, prior=()):
        root = base / "workflows" / workflow / name
        original.dataset(root)
        for key, label, suffix in prior:
            p = root / f"sub-{label}" / f"sub-{label}{suffix}.nwb"
            p.parent.mkdir(exist_ok=True)
            if key == "bad":
                p.write_bytes(b"invalid NWB")
            elif key == "missing":
                p.symlink_to("missing-target")
            else:
                shutil.copyfile(paths[key], p)
        return root

    def score(root, name, step, keys, full=False, hidden=None, incoming=None):
        before = snap(root)
        row = invoke(
            root,
            incoming or [paths[k] for k in keys],
            arm,
            existing=list(before) if full else None,
        )
        after = snap(root)

        def by_folder(snapshot):
            groups = defaultdict(set)
            for p, sha in snapshot.items():
                if sha in ids:
                    groups[p.parent].add(ids[sha])
            return groups

        groups = by_folder(after)
        prior = by_folder(before)
        shadow = by_folder(hidden or {})
        subjects = defaultdict(set)
        for folder, members in groups.items():
            for sid in members:
                subjects[sid].add(folder)
        new = [p for p in after if p not in before]
        session_clash = name.startswith("different-session") and any(
            p.name.split("_ses-")[1].split("_")[0]
            == q.name.split("_ses-")[1].split(".")[0]
            and p.parent == q.parent
            for p in new
            for q in before
        )
        false_reuse = any(prior[p.parent] - {ids[after[p]]} for p in new)
        hidden_conflict = any(shadow[p.parent] - {ids[after[p]]} for p in new)
        return dict(
            workflow=workflow,
            case=name,
            step=step,
            wrong_folder=int(false_reuse),
            hidden_conflict=int(hidden_conflict),
            session_clash=int(session_clash),
            mixed=sum(len(s) > 1 for s in groups.values()),
            split=sum(len(s) > 1 for s in subjects.values()),
            hints=0,
            warnings=0,
            **row,
        )

    old = ("old", "A-B", "_ses-1")
    new = ("new", "A-B", "_ses-2")
    other = ("collision", "A-B", "_ses-4")
    if workflow == "existing-layouts":
        for name, prior in [
            ("legacy", [old, new]),
            ("mixed", [old, other]),
            ("mismatch", [("old", "Z", "_ses-1")]),
        ]:
            root = dataset(name, prior)
            before = snap(root)
            errors = []
            with original.measure(before):
                for p in before:
                    rel = p.relative_to(root).as_posix()
                    errors.extend(validate_organized_path(rel, p, root))
                    if arm != "release":
                        from dandi.organize import validate_organized_path_metadata
                        from dandi.pynwb_utils import get_nwb_identifiers

                        errors.extend(
                            validate_organized_path_metadata(
                                rel, get_nwb_identifiers(p), p, root
                            )
                        )
            counters = original.COUNTS.copy()
            assert snap(root) == before
            static = score(
                dataset(name + "-batch"), name, "scratch", [p[0] for p in prior]
            )
            yield dict(
                static,
                step="inspect",
                incoming=0,
                added=0,
                files=len(before),
                placement="unchanged",
                reason="validation",
                exit="",
                session_labels=len(before),
                mixed=int(name == "mixed"),
                split=0,
                old_opens=counters["old_opens"],
                old_hdf5=counters["old_hdf5"],
                attempts=counters["attempts"],
                connections=counters["connections"],
                hints=sum(str(e.id) == "DANDI.NON_BIDS_LABEL" for e in errors),
                warnings=sum("MISMATCH" in str(e.id) for e in errors),
            )
            yield static

    elif workflow == "returning-subjects":
        for label in ("A-B", "A+B"):
            for name, keys in (
                ("recording", ["repeat"]),
                ("session", ["s1", "s2"]),
                ("new-session", ["new"]),
            ):
                for full in (False, True):
                    variant = f"{name}-{'legacy' if label == 'A-B' else 'plus'}"
                    step = "full" if full else "incoming"
                    root = dataset(variant + step, [("old", label, "_ses-1")])
                    held = []
                    if name != "new-session":
                        for k in keys:
                            # Materialize the original layout, then remove one recording
                            # or the entire second session before invoking the CLI.
                            ses = (
                                "1"
                                if name == "recording"
                                else "D-1"
                                if label == "A-B"
                                else "D+1"
                            )
                            suffix = "_behavior" if k in ("repeat", "s2") else ""
                            p = (
                                root
                                / f"sub-{label}"
                                / f"sub-{label}_ses-{ses}{suffix}.nwb"
                            )
                            shutil.copyfile(paths[k], p)
                            staging = base / "held" / variant / step
                            staging.mkdir(parents=True, exist_ok=True)
                            held.append(p.rename(staging / p.name))
                    yield score(root, variant, step, keys, full, incoming=held)
        for name, prior, keys in [
            ("ambiguous-session", [("s1", "A+B", "_ses-D+1")], ["s2"]),
            ("different-session", [("s1", "A+B", "_ses-D+1")], ["s3"]),
            ("different-session-legacy", [("s1", "A-B", "_ses-D-1")], ["s3"]),
            ("mixed-priors", [old, other], ["new"]),
            ("partial-visible", [old, ("missing", "A-B", "_ses-5")], ["new"]),
            ("partial-omission", [old, other], ["new"]),
            ("absent-folder", [("collision", "A+B", "_ses-4")], ["new"]),
            ("unreadable", [old, ("bad", "A-B", "_ses-5")], ["new"]),
            ("conflicting-batch", [old], ["new", "collision"]),
        ]:
            root = dataset(name, prior)
            hidden = {}
            if name in ("partial-omission", "absent-folder"):
                for p, sha in snap(root).items():
                    if p.name.endswith("ses-4.nwb"):
                        hidden[p] = sha
                        p.rename(root.parent / f"{name}-outside.nwb")
                        if name == "absent-folder":
                            p.parent.rmdir()
            yield score(root, name, "incoming", keys, hidden=hidden)

    elif workflow == "new-subjects":
        for name, prior, first, later in [
            ("unrelated-mixed", [old, other], "other", "later"),
            ("unrelated-unreadable", [("bad", "A-B", "_ses-X")], "other", "later"),
            ("legacy-collision", [old], "collision", "fifth"),
            ("plus-collision", [("old", "A+B", "_ses-1")], "collision", "fifth"),
        ]:
            root = dataset(name, prior)
            first_row = score(root, name, "first", [first])
            yield first_row
            if not first_row["exit"]:
                yield score(root, name, "later", [later])

    elif workflow == "new-dandisets":
        for case, inputs in [
            ("ordinary", ["old", "other", "repeat", "new", "later"]),
            ("collision", ["old", "repeat", "new", "collision"]),
        ]:
            for name, sequence in [(case, inputs), (case + "-reverse", inputs[::-1])]:
                root = dataset(name)
                for i, key in enumerate(sequence):
                    yield score(root, name, str(i + 1), [key])
                yield score(dataset(name + "-batch"), name, "batch", sequence)


def main():
    role, arm, folder, *workflows = sys.argv[1:]
    work = Path(folder)
    base = work / arm
    fixtures = work / "inputs"
    sys.addaudithook(original.hook)
    import h5py
    import requests
    import dandi
    from dandi.pynwb_utils import metadata_cache

    assert Path(metadata_cache._memory.location).is_relative_to(work)
    assert Path(dandi.__file__).parent.parent == Path(os.environ["PYTHONPATH"])
    init = h5py.File.__init__

    def traced(self, name, *args, **kwargs):
        original.record(getattr(name, "name", name), "hdf5")
        init(self, name, *args, **kwargs)

    h5py.File.__init__ = traced
    requests.Session.send = block
    if role == "make":
        generate(fixtures)
        return
    if role == "exercise":
        if arm == "opt-in":
            original.organize = partial(organize, extra=["--archive-lookup"])
        rows = {}
        if tuple(workflows) == WORKFLOWS:
            rows["cli"] = []
            for name in CASES:
                result = original.trial(arm, fixtures, base, name)
                assert not original.COUNTS["attempts"]
                rows["cli"].append(result)
            rows["defaults"] = list(defaults(arm, base, fixtures))
            original.setup(base, fixtures)
            if arm == "release":
                for target in ("default", "opt-in"):
                    original.setup(base / target, fixtures, transfer=True)
        rows["scenarios"] = [
            r for w in workflows for r in scenarios(arm, base, fixtures, w)
        ]
    elif role == "cache":
        rows = {"cache": list(run_cache(arm, base, fixtures))}
    elif role == "transfer":
        rows = {"cache": list(run_cache(arm, work / "release" / arm, fixtures, True))}
    (base / f"{role}.json").write_text(json.dumps(rows))


if __name__ == "__main__":
    main()
