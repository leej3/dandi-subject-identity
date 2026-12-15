"""Fresh-process CLI and persistent cache trials on one policy per process."""

from collections import Counter
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import sys
import time

from cases import CASES
from support import ROOT, digest, make, organize, peek

COUNTS = Counter()
OLD = set()


def record(path, kind):
    if isinstance(path, (str, bytes, os.PathLike)):
        p = Path(os.fsdecode(path)).absolute()
        if p.suffix == ".nwb":
            category = "old" if p in OLD else "new"
            COUNTS[f"{category}_{kind}"] += 1


def hook(event, args):
    if event == "open":
        record(args[0], "opens")
    if event in ("socket.connect", "socket.getaddrinfo"):
        COUNTS["connections"] += 1
        raise RuntimeError("Unexpected network access in an offline trial")


@contextmanager
def measure(paths):
    OLD.clear()
    OLD.update(paths)
    COUNTS.clear()
    yield
    assert COUNTS["connections"] == 0


def generate(base, names):
    for name in names:
        case = CASES[name]
        for k, (label, subject, session) in enumerate(case.prior):
            make(base / name / f"old{k}.nwb", subject, session)
        for k, (subject, session) in enumerate(case.incoming):
            path = base / name / f"new{k}.nwb"
            make(path, subject, session)
            if name.endswith("-modality"):
                from pynwb import NWBHDF5IO
                from pynwb.behavior import SpatialSeries

                with NWBHDF5IO(path, mode="r+") as io:
                    nwb = io.read()
                    nwb.add_acquisition(
                        SpatialSeries(
                            name="position",
                            data=[[0.0, 0.0], [1.0, 1.0]],
                            rate=1.0,
                            reference_frame="origin",
                        )
                    )
                    io.write(nwb, cache_spec=False)
    for key, s, t in [
        ("one", "A", "1"),
        ("two", "A", "2"),
        ("old", "A_B", "1"),
        ("changed", "A-B", "1"),
        ("new", "A_B", "2"),
    ]:
        make(base / f"{key}.nwb", s, t)


def dataset(root):
    root.mkdir(parents=True, exist_ok=True)
    (root / "dandiset.yaml").write_text("{}\n")


def trial(policy, fixtures, folder, name):
    case = CASES[name]
    root = folder / name
    dataset(root)
    old = {}
    for k, (label, subject, session) in enumerate(case.prior):
        p = root / f"sub-{label}" / f"sub-{label}_ses-{session}.nwb"
        p.parent.mkdir(exist_ok=True)
        shutil.copyfile(fixtures / name / f"old{k}.nwb", p)
        old[p] = digest(p)
    incoming = [fixtures / name / f"new{k}.nwb" for k in range(len(case.incoming))]
    inputs = [*old, *incoming] if case.include_prior else incoming
    with measure(old):
        result = organize(root, inputs)
    row = dict(
        case=name,
        policy=policy,
        exit=result.exit_code,
        reason="ok",
        placement="",
        priors_preserved=1,
        new_files=0,
    )
    row.update(
        {
            k: COUNTS[k]
            for k in ("old_opens", "new_opens", "old_hdf5", "new_hdf5", "connections")
        }
    )
    after = {p: digest(p) for p in root.rglob("*.nwb")}
    assert old.items() <= after.items(), name
    added = {sha: p for p, sha in after.items() if p not in old}
    row["new_files"] = len(after) - len(old)
    if result.exit_code:
        detail = result.output + str(result.exception)
        assert result.exit_code == 1 and old == after, (name, detail)
        row["reason"] = next(
            (s for s in ("session_id", "subject_id", "already exist") if s in detail),
            "",
        )
        assert row["reason"], (name, detail)
        row["placement"] = "reject"
    else:
        if name.endswith("-modality"):
            assert all(
                added[digest(p)].name.endswith("_behavior.nwb") for p in incoming
            )
        labels = [added[digest(p)].parent.name[4:] for p in incoming]
        row["placement"] = ",".join(labels)
        assert len(added) == row["new_files"]
        assert set(added) <= {digest(p) for p in inputs}
    return row


MODES = ("copy", "move", "symlink", "hardlink")


def scenarios(base, transfer=False):
    if transfer:
        for mode in MODES:
            yield "transfer", mode, base / f"transfer-{mode}"
        return
    for state in ("normal", "primed", "changed"):
        for mode in MODES:
            yield state, mode, base / f"{state}-{mode}"
    yield "default", "auto", base / "auto"
    yield "different", "copy", base / "different"
    for state in ("cold", "annex", "partial", "empty"):
        yield state, "none", base / f"{state}-none"


def actual_mode(src, old):
    if old.is_symlink():
        return "symlink"
    if not src.exists():
        return "move"
    return "hardlink" if old.samefile(src) else "copy"


def setup(base, fixtures, transfer=False):
    from dandi.metadata.nwb import get_metadata

    for state, mode, root in scenarios(base, transfer):
        if state == "annex":
            # Prepared in a separate Pixi project with a private Git repository.
            continue
        dataset(root)
        if state in ("partial", "empty", "cold"):
            if state != "partial":
                (root / "sub-A+B").mkdir()
            if state == "cold":
                shutil.copyfile(
                    fixtures / "old.nwb", root / "sub-A+B/sub-A+B_ses-1.nwb"
                )
            continue
        src = base / (root.name + ".nwb")
        original = fixtures / ("changed.nwb" if state == "different" else "old.nwb")
        shutil.copyfile(original, src)
        time.sleep(0.03)
        result = organize(root, [src], mode)
        assert result.exit_code == 0, (mode, result.output, result.exception)
        (old,) = root.rglob("*.nwb")
        assert digest(old) == digest(original)
        assert mode == "auto" or actual_mode(src, old) == mode
        if state in ("primed", "changed", "different", "transfer"):
            time.sleep(0.03)
            prior = "A-B" if state == "different" else "A_B"
            assert get_metadata(old)["subject_id"] == prior
            assert peek(old)["subject_id"] == prior
        if state == "changed":
            shutil.copyfile(fixtures / "changed.nwb", old)


def probe(policy, fixtures, state, mode, root):
    from dandi.metadata.nwb import get_metadata
    from lookup import resolve

    files = list(root.rglob("*.nwb"))
    old = files[0] if files else root / "sub-A+B/sub-A+B_ses-1.nwb"
    before = digest(old) if old.exists() else None
    expected = "A-B" if state in ("changed", "different") else "A_B"
    with measure([old]):
        candidate = peek(old)
        outcome = resolve(
            "A_B",
            [old],
            "cache",
            lambda source, p: (candidate or {}).get("subject_id")
            if source == "cache"
            else None,
        )
    assert not COUNTS, (state, mode, COUNTS)
    hit = candidate is not None
    if hit:
        assert candidate["subject_id"] == expected
    if state in ("primed", "different"):
        assert hit
    if state == "different":
        assert outcome == "conflict"
    if state in ("changed", "cold", "annex", "partial", "empty"):
        assert not hit
    with measure([old]):
        result = organize(root, [fixtures / "new.nwb"])
    row = dict(
        policy=policy,
        state=state,
        mode=mode,
        effective_mode=actual_mode(root.with_suffix(".nwb"), old)
        if mode == "auto"
        else mode,
        cache_resolution=outcome,
        hit=int(hit),
        peek_opens=0,
        exit=result.exit_code,
        cli_old_opens=COUNTS["old_opens"],
        cli_old_hdf5=COUNTS["old_hdf5"],
        cli_connections=COUNTS["connections"],
    )
    assert not row["cli_old_opens"] and not row["cli_old_hdf5"]
    assert (digest(old) if old.exists() else None) == before
    if state == "annex":
        assert old.is_symlink()
    assert (result.exit_code == 0) == (policy == "release" or state == "partial"), (
        row,
        result.output,
    )
    if result.exit_code:
        assert "subject_id" in result.output + str(result.exception)
    new = set(root.rglob("*.nwb")) - set(files)
    assert len(new) == int(result.exit_code == 0)
    if new:
        (target,) = new
        assert digest(target) == digest(fixtures / "new.nwb")
        row["folder"] = target.parent.name[4:]
    else:
        row["folder"] = "reject"
    if state == "partial" and policy != "release":
        # The incoming file now exists in the omitted folder. Its path differs
        # from that of the missing asset.
        assert not old.exists()
    with measure([old]):
        try:
            observed = get_metadata(old)["subject_id"]
            status = "correct" if observed == expected else "wrong"
        except (OSError, ValueError, RuntimeError) as exc:
            status = type(exc).__name__
    assert (status == "correct") == (before is not None), (state, status)
    assert (COUNTS["old_opens"] == COUNTS["old_hdf5"] == 0) == hit
    row.update(
        getter=status,
        getter_opens=COUNTS["old_opens"],
        getter_hdf5=COUNTS["old_hdf5"],
        getter_connections=COUNTS["connections"],
    )
    return row


def defaults(policy, fixtures, base):
    """Control for the usual omission of a non-varying session field."""
    from click.testing import CliRunner
    from dandi.cli.cmd_organize import organize as command

    for kind, paths in [
        ("plain", [fixtures / "one.nwb", fixtures / "two.nwb"]),
        ("ambiguous", [fixtures / "old.nwb", fixtures / "new.nwb"]),
    ]:
        for plan in ("separate", "batch"):
            root = base / "defaults" / kind / plan
            dataset(root)
            invocations = [[p] for p in paths] if plan == "separate" else [paths]
            before = {}
            for incoming in invocations:
                result = CliRunner().invoke(
                    command,
                    [
                        "-J",
                        "1",
                        "-f",
                        "copy",
                        "--dandiset-path",
                        str(root),
                        *map(str, incoming),
                    ],
                )
                after = {p: digest(p) for p in root.rglob("*.nwb")}
                assert before.items() <= after.items()
                if result.exit_code:
                    assert result.exit_code == 1 and after == before
                    assert plan == "separate" and len(before) == 1
                    message = result.output + str(result.exception)
                    reason = (
                        "subject_id"
                        if kind == "ambiguous" and policy != "release"
                        else "already exist"
                    )
                    assert reason in message, message
                else:
                    assert len(after) == (2 if plan == "batch" else 1)
                    assert set(after.values()) == {digest(p) for p in incoming}
                    reason = "ok"
                before = after
            yield dict(
                policy=policy,
                kind=kind,
                plan=plan,
                exit=result.exit_code,
                reason=reason,
                files=len(after),
                session_labels=sum("_ses-" in p.name for p in after),
            )


def main():
    role, policy, work, *names = sys.argv[1:]
    work = Path(work)
    fixtures, base = work / "fixtures", work / policy
    sys.path.append(str(ROOT))
    sys.addaudithook(hook)
    import h5py
    import dandi
    from dandi.pynwb_utils import metadata_cache

    assert Path(metadata_cache._memory.location).is_relative_to(work)
    assert Path(dandi.__file__).parent.parent == Path(os.environ["PYTHONPATH"])
    original = h5py.File.__init__

    def traced(self, name, *args, **kwargs):
        record(getattr(name, "name", name), "hdf5")
        original(self, name, *args, **kwargs)

    h5py.File.__init__ = traced
    if role == "make":
        generate(fixtures, names)
    elif role == "cli":
        (base / "version.json").write_text(
            json.dumps(
                dict(version=dandi.__version__, cache_tokens=metadata_cache._tokens)
            )
        )
        rows = [trial(policy, fixtures, base, name) for name in names]
        (base / "cli.json").write_text(json.dumps(rows))
        (base / "defaults.json").write_text(
            json.dumps(list(defaults(policy, fixtures, base)))
        )
        setup(base, fixtures)
        if policy == "release":
            setup(base, fixtures, transfer=True)
    elif role == "probe":
        rows = [probe(policy, fixtures, *args) for args in scenarios(base)]
        (base / "cache.json").write_text(json.dumps(rows))
    elif role == "transfer":
        rows = [
            probe(policy, fixtures, *args)
            for args in scenarios(work / "release", transfer=True)
        ]
        (base / "transfer.json").write_text(json.dumps(rows))
    else:
        raise ValueError(role)


if __name__ == "__main__":
    main()
