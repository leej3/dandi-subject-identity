"""Run real Click trials against the staged proposal. No live queries by default."""

import argparse
from datetime import datetime, timezone
from importlib.metadata import version
import json
import logging
import os
from pathlib import Path
import platform
import shutil
import sys
from tempfile import TemporaryDirectory
from time import monotonic

from experiments.support import ROOT, SCRATCH, digest, isolate, make, organize
from followup.pin import stage, verify
from .fixtures import INDEX, prepare, select_cases, synthetic
from .observe import Monitor

NEGATIVES = (
    "offline",
    "digest",
    "ambiguous",
    "conflict",
    "unknown",
    "wrong-metadata-path",
    "prefix",
    "unuploaded",
    "unpublished",
    "forbidden",
    "paged",
    "duplicate",
    "redirect",
)


def snapshot(root):
    return {
        p.relative_to(root): os.readlink(p) if p.is_symlink() else digest(p)
        for p in root.glob("sub-*/*")
        if not p.is_dir()
    }


def trial(monitor, base, case, original, arm, flag):
    from dandi.organize import get_existing_labels

    incoming = original.with_name(f"{case.name}-{arm}-{int(flag)}.nwb")
    shutil.copyfile(original, incoming)
    root = base / case.name
    old = snapshot(root)
    assert len(old) == len(case.assets) and all(
        (root / p).is_symlink() and not (root / p).exists() for p in old
    )
    assert set(old) == {Path(a["path"]) for a in case.assets}
    assert get_existing_labels(root)["sub", None][case.folder.name[4:]] == {
        root / p for p in old
    }
    queries = []
    before = monitor.connections
    with monitor.observe(case, arm, flag, queries):
        start = monotonic()
        result = organize(root, [incoming], extra=("--archive-lookup",) if flag else ())
        elapsed = (monotonic() - start) * 1000
    after = snapshot(root)
    assert old.items() <= after.items() and digest(incoming) == digest(original)
    assert all(not (root / p).exists() for p in old)
    added = set(after) - set(old)
    reason = "reuse"
    if result.exit_code == 0:
        (added_path,) = added
        assert added_path.parent == case.folder and after[added_path] == digest(
            incoming
        )
        (root / added_path).unlink()  # Only the new scratch copy, after verification.
    else:
        detail = result.output + str(result.exception)
        reason = case.field if case.field in detail else "other"
        assert not added
    assert snapshot(root) == old
    pauses = sum(q["throttle_ms"] for q in queries)
    return dict(
        case=case.name,
        arm=arm,
        flag=int(flag),
        needed=case.field,
        priors=len(old),
        should_match=int(case.match and arm not in NEGATIVES),
        exit=result.exit_code,
        decision=reason,
        earlier_preserved=1,
        added=len(added),
        requests=len(queries),
        connections=monitor.connections - before,
        wall_ms=round(elapsed, 3),
        throttle_ms=round(pauses, 3),
        net_of_pause_ms=round(elapsed - pauses, 3),
        request_ms=round(sum(q["elapsed_ms"] for q in queries), 3),
    )


def exercise(base, manifests, live):
    from dandi.pynwb_utils import metadata_cache
    from pynwb import NWBHDF5IO
    from dandi.metadata.nwb import get_metadata

    assert Path(metadata_cache._memory.location).is_relative_to(base)
    cases = [synthetic(base)]
    if manifests:
        cases.extend(select_cases(manifests))
    annex = prepare(base, cases)
    monitor = Monitor()
    sys.addaudithook(monitor.hook)
    rows = []
    hashes = {}
    for case in cases:
        original = base / f"{case.name}.nwb"
        make(original, case.subject, case.session)
        hashes[case.name] = digest(original)
        with NWBHDF5IO(original, "r") as f:
            nwb = f.read()
            assert (
                nwb.subject.subject_id == case.subject
                and nwb.session_id == case.session
            )
        meta = get_metadata(original)
        assert (meta["subject_id"], meta.get("session_id")) == (
            case.subject,
            case.session,
        )
        if case.name == "synthetic":
            arms = ["positive", *NEGATIVES]
            hashes["synthetic-prior"] = digest(base / "prior.nwb")
        else:
            arms = ["live" if live else "manifest"]
        for flag, arm in [(False, "disabled"), *((True, a) for a in arms)]:
            row = trial(monitor, base, case, original, arm, flag)
            rows.append(row)
            print(case.name, arm, row["decision"], row["requests"], flush=True)
    return rows, monitor.calls, hashes, annex


def main():
    if not __debug__:
        raise ValueError("Run with Python assertions enabled")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cli", type=Path, required=True)
    p.add_argument("--manifests", type=Path)
    p.add_argument("--live", action="store_true")
    p.add_argument("--output", type=Path, default=SCRATCH / "archive-trials")
    args = p.parse_args()
    if args.live and not args.manifests:
        p.error("--live requires --manifests")
    out = args.output.resolve()
    if out.exists():
        p.error("Choose a fresh output directory")
    sources = stage(args.cli)
    start = datetime.now(timezone.utc).isoformat()
    with TemporaryDirectory(dir=SCRATCH, prefix="annex-probe-") as temp:
        base = Path(temp)
        os.environ.update(isolate(base / "home"))
        sys.path.insert(0, str(sources["proposal"]))
        logging.disable(logging.CRITICAL)
        import dandi

        assert Path(dandi.__file__).parent.parent == sources["proposal"]
        rows, calls, hashes, annex = exercise(base, args.manifests, args.live)
    out.mkdir(parents=True)
    from .check import write, report, check

    write(out / "trials.csv", rows)
    write(out / "requests.csv", calls)
    report(out)
    code = list(Path(__file__).parent.glob("*.py")) + [
        ROOT / p
        for p in (
            "followup/pin.py",
            "experiments/support.py",
            "lookup/acquire.py",
            "lookup/provenance.py",
            "experiments/pixi.toml",
            "experiments/pixi.lock",
            "experiments/annex/pixi.toml",
            "experiments/annex/pixi.lock",
        )
    ]
    index = json.loads(INDEX.read_bytes())
    meta = dict(
        command="pixi run --locked --manifest-path experiments/pixi.toml python -m followup.archive.run --cli CLI"
        + (" --manifests DIR" if args.manifests else "")
        + (" --live" if args.live else "")
        + " --output OUT",
        started=start,
        seed=None,
        flags=["--required-field=session_id", "-J 1", "-f copy"],
        limit=13,
        interval_seconds=1.01,
        timeout_seconds=10,
        baseline="72b3188abaeb2a2700b52585c76a557abb80e42d",
        pin=verify(args.cli),
        code={str(path.relative_to(ROOT)): digest(path) for path in code},
        manifests=(
            {
                d: index[d]
                for d in ("000246", "001092", "001250", "001460", "001538", "001706")
            }
            if args.manifests
            else {}
        ),
        index_sha256=digest(INDEX),
        fixtures_sha256=hashes,
        live=args.live,
        git_annex=annex,
        environment={
            k: version(k) for k in ("dandi", "requests", "click", "pynwb", "h5py")
        },
        python=platform.python_version(),
        os=platform.system(),
        cpu=platform.machine(),
        outputs={f.name: digest(f) for f in out.iterdir() if f.is_file()},
    )
    (out / "provenance.json").write_text(
        json.dumps(meta, indent=2, sort_keys=True) + "\n"
    )
    check(out)


if __name__ == "__main__":
    main()
