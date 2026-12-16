"""Run two CLI revisions offline and score placements against complete local data."""

import argparse
import csv
import io
import json
import logging
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from unittest.mock import patch

from experiments.support import ROOT, digest, make, organize
from final_audit.checkout import run as previous
from recheck.edge import __main__ as edge

HERE = Path(__file__).resolve().parent
BASE = "1871cd982d55e086da84bf47e6487aa89e0be52a"
ORIGINAL = "final_audit/checkout/results/decisions.csv"
INPUTS = (*previous.INPUTS, ORIGINAL, "final_audit/inventory/run.py")
CASES = (*edge.CASES, *previous.NEW)
HIDDEN = {
    "hidden-other",
    "other-unlisted",
    "different-version",
    "transport-failure",
    "plain-hidden",
    "plain-unlisted",
}
HISTORY = {
    "local-head",
    "local-named",
    "local-cached",
    "local-dropped",
    "local-deleted",
    "local-missing",
    "registered-head",
}
INDEX = HISTORY | {"index", "local-index", "dropped", "cached", "stale", "missing"}
EMPTY = {"new", "empty", "stub", "identified"}
VISIBLE = {"indexed-visible", "git-unavailable-visible"}
FLAGS = {
    "default": "",
    "lookup": "--archive-lookup",
    "warn": "--identity-check ambiguous inventory warn",
    "plain-error": "--identity-check plain inventory error",
    "archive-warn": "--archive-lookup --identity-check archive inventory warn",
    "identity-warn": "--identity-check ambiguous unverified warn",
    "conflict-warn": "--identity-check ambiguous conflict warn",
}


def snapshot(root):
    return {
        p: os.readlink(p) if p.is_symlink() else digest(p) if p.is_file() else None
        for p in root.rglob("*")
        if ".git" not in p.relative_to(root).parts
    }


def git(root, *args):
    return subprocess.check_output(["git", "-C", root, *args], text=True).strip()


def setup_git(root, old, local):
    # The disposable clone shares existing objects. No new commits or downloads.
    if local in HISTORY:
        clone = root.parent / "clone"
        options = "--quiet --local --shared --no-checkout --template=".split()
        subprocess.run(
            ["git", "clone", *options, os.environ["FIXTURE_CLI"], clone],
            env=dict(os.environ, GIT_ALLOW_PROTOCOL="file"),
            check=True,
        )
        (clone / ".git").rename(root / ".git")
        git(root, "read-tree", BASE)
        git(root, "update-ref", "HEAD", BASE)
        assert not any(
            name.startswith("sub-")
            for name in git(root, "ls-tree", "--name-only", "HEAD").splitlines()
        )
    else:
        git(root, "init", "--quiet", "--template=")
    saved = old
    if local.endswith(("dropped", "cached")):
        git(root, "config", "--local", "annex.private", "true")
        key = f"SHA256E-s{old.stat().st_size}--{digest(old)}.nwb"
        obj = root / ".git/annex/objects/aa/bb" / key / key
        obj.parent.mkdir(parents=True)
        old.rename(obj)
        old.symlink_to(os.path.relpath(obj, old.parent))
        if local.endswith("cached"):
            from dandi.metadata.nwb import get_metadata

            assert get_metadata(old)["subject_id"] == "A_B"
        saved = obj.rename(root.parent / "withheld.nwb")
    rel = old.relative_to(root)
    git(root, "add", "--", rel, "dandiset.yaml")
    if local.endswith("missing"):
        (root / ".git/index").unlink()
    if local in ("stale", "local-deleted"):
        if local == "local-deleted":
            # Substitute a tree containing the synthetic recording in this clone only.
            git(
                root,
                "replace",
                git(root, "rev-parse", "HEAD^{tree}"),
                git(root, "write-tree"),
            )
            assert git(root, "ls-tree", "-r", "--name-only", "HEAD", rel) == str(rel)
        git(root, "rm", "--cached", "--quiet", rel)
        assert not git(root, "ls-files", "--", rel)
        saved = old.rename(root.parent / "withheld.nwb")
        old.parent.rmdir()
    return saved


def trial(base, files, case, version, mode):
    from recheck.controls.draft import Draft, asset

    root, old, saved, source = edge.setup(base, case, files)
    env = {}
    if case.name in VISIBLE:
        old.parent.mkdir()
        shutil.copyfile(saved, old.with_name(old.stem + "_run-2.nwb"))
    if case.local == "no-git":
        (base / "bin").mkdir()
        (base / "bin/cp").symlink_to(shutil.which("cp"))
        env["PATH"] = str(base / "bin")
    if case.local == "stub" or case.local.startswith("local-"):
        (root / "dandiset.yaml").write_text(
            "name: Local experiment\n"
            if case.local in ("stub", "local-named")
            else "{}\n"
        )
    if case.local in INDEX:
        saved = setup_git(root, old, case.local)
    if case.local in EMPTY:
        shutil.rmtree(old.parent)
        if case.local in ("new", "empty"):
            (root / "dandiset.yaml").unlink()
        if case.local == "new":
            root.rmdir()
        saved = None
    elif case.local == "unregistered":
        (root / "dandiset.yaml").unlink()

    if case.local == "stale":
        (root / ".dandi").mkdir()
        (root / ".dandi/assets.json").write_text("[]")
        (root / ".dandi/assets-state.json").write_text('{"timestamp":"2020-01-01"}')

    records = []
    listing = case.listing if saved else "empty"
    if listing in files:
        item = files[listing]
        identity = edge.inspect(item)
        records.append(asset(old.relative_to(root).as_posix(), *identity, digest(item)))
        listing = "/".join(identity)
    draft = Draft(records, case.listing)
    args = FLAGS[mode].split()
    before = snapshot(root)
    log = io.StringIO()
    handler = logging.StreamHandler(log)
    logger = logging.getLogger("dandi")
    logger.addHandler(handler)
    try:
        with patch.dict(os.environ, env), draft.intercept():
            result = organize(root, [source], extra=args)
    finally:
        logger.removeHandler(handler)
    after = snapshot(root)
    assert not draft.log or mode in ("lookup", "archive-warn")
    assert before.items() <= after.items()
    if saved:
        assert digest(saved) == digest(files[case.old])
    message = result.output + str(result.exception)
    if result.exit_code:
        assert result.exit_code == 1 and before == after, message
        reasons = {
            "stale": "Regenerate",
            "subject_id": "Conflicting subject_id",
            "session_id": "Conflicting session_id",
            "inventory": " inventory]",
            "unverified": " unverified]",
            "git": "Cannot check Git",
            "tracked": "missing from this checkout",
            "offline": "Synthetic transport failure",
        }
        outcome = next((k for k, text in reasons.items() if text in message), None)
        assert outcome, (case, message)
    else:
        (added,) = [p for p in after.keys() - before.keys() if p.suffix == ".nwb"]
        assert after[added] == digest(files[case.incoming])
        outcome = (
            edge.score(old, edge.inspect(saved), added, edge.inspect(added))
            if saved
            else "new"
        )
    return dict(
        version=version,
        case=case.name,
        incoming="/".join(edge.inspect(files[case.incoming])),
        previous="/".join(edge.inspect(saved)) if saved else "",
        draft=listing,
        mode=mode,
        calls=len(draft.log),
        draft_warning=draft.warnings,
        outcome=outcome,
        error=tags(message),
        warning=tags(log.getvalue()),
        local_lookup_hint=int(
            "--archive-lookup" in message + log.getvalue()
            and mode not in ("lookup", "archive-warn")
        ),
    )


def tags(text):
    return ", ".join(
        re.findall(r"\[([a-z]+ (?:unverified|conflict|inventory))\]", text)
    )


def controls():
    for case in CASES:
        if case.name + "-visible" in VISIBLE:
            yield case._replace(name=case.name + "-visible")
    for local in sorted(EMPTY | INDEX | {"unregistered"}):
        earlier = "b" if local in ("stale", "local-deleted") else "a"
        yield edge.Case(local, "A+B", earlier, "next", local, earlier, "", "")
    yield edge.Case(
        "plain-repeat", "X", "plain", "plain-next", "visible", "plain", "", ""
    )
    yield edge.Case(
        "plain-omitted", "X", "misfiled", "plain-next", "omitted", "misfiled", "", ""
    )


def scenarios(version):
    for case in (*CASES, *controls()):
        modes = ["default", "lookup"]
        if case.local in (
            "new",
            "empty",
            "stub",
            "unregistered",
        ) or case.local.startswith("local-"):
            modes.remove("lookup")
        if version == "revised" and case.local not in ("new", "empty", "stale-json"):
            modes.append("warn")
        if version == "revised":
            if case.name in ("plain-repeat", "plain-omitted"):
                modes.append("plain-error")
            if case.name == "transport-failure":
                modes.append("archive-warn")
            if case.name == "local-differs":
                modes.append("conflict-warn")
            if case.name in ("dropped", "hidden-other"):
                modes.append("identity-warn")
        for mode in modes:
            yield case, mode


def worker(version):
    attempts = []

    def guard(event, args):
        if event in ("socket.connect", "socket.getaddrinfo", "socket.sendto"):
            attempts.append(event)
            raise RuntimeError("Offline experiment")

    sys.addaudithook(guard)
    import dandi
    from dandi.pynwb_utils import metadata_cache

    stage = Path.cwd()
    assert stage == Path(dandi.__file__).parents[1]
    assert Path(metadata_cache._memory.location).is_relative_to(stage)
    files = edge.fixtures(stage / "inputs")
    for name, session in (("plain", "1"), ("plain-next", "2")):
        p = stage / "inputs" / (name + ".nwb")
        make(p, "X", session)
        files[name] = p
        edge.FILES[name] = edge.inspect(p)
    expected = {k: digest(p) for k, p in files.items()}
    rows = [
        trial(stage / case.name / mode, files, case, version, mode)
        for case, mode in scenarios(version)
    ]
    assert not attempts and expected == {k: digest(p) for k, p in files.items()}
    print(json.dumps(rows))


def collect(cli, version, ref):
    with tempfile.TemporaryDirectory(dir=HERE) as directory:
        stage = Path(directory)
        source = subprocess.check_output(["git", "-C", cli, "archive", ref, "dandi"])
        with tarfile.open(fileobj=io.BytesIO(source)) as tar:
            tar.extractall(stage, filter="data")
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(
            HOME=directory,
            FIXTURE_CLI=str(Path(cli).resolve()),
            XDG_CACHE_HOME=directory,
            TMPDIR=directory,
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_NOSYSTEM="1",
            GIT_ALLOW_PROTOCOL="",
            GIT_CEILING_DIRECTORIES=directory,
            PYTHONPATH=os.pathsep.join((directory, str(ROOT))),
            PYTHONNOUSERSITE="1",
            PYTHONHASHSEED="0",
            DANDI_CACHE="",
            DANDI_NO_ET="1",
        )
        return json.loads(
            subprocess.check_output(
                [sys.executable, "-B", __file__, "worker", version], cwd=stage, env=env
            )
        )


def check(rows):
    by_key = {(row["version"], row["case"], row["mode"]): row for row in rows}
    expected = {
        (version, case.name, mode): case
        for version in ("baseline", "revised")
        for case, mode in scenarios(version)
    }
    assert len(rows) == len(by_key)
    assert by_key.keys() == expected.keys()
    for key, row in by_key.items():
        requested = row["mode"] in ("lookup", "archive-warn")
        blocked = expected[key].local in ("stale-json", "tracked", "no-git")
        assert int(row["calls"]) == int(requested and not blocked), row
        absent = expected[key].local in ("omitted", "stale")
        listed = row["draft"] not in ("offline", "empty")
        assert int(row["draft_warning"]) == int(requested and absent and listed), row
    with (ROOT / ORIGINAL).open() as f:
        for old in csv.DictReader(f):
            mode = "lookup" if old["flag"] == "1" else "default"
            row = by_key["baseline", old["case"], mode]
            assert row["outcome"] == old["outcome"] and int(row["calls"]) == int(
                old["mock_gets"]
            ), row

    def get(case, mode="default"):
        return by_key["revised", case, mode]

    def placed(version, mode, outcome):
        return {
            case
            for (v, case, m), r in by_key.items()
            if (v, m, r["outcome"]) == (version, mode, outcome)
        }

    assert placed("baseline", "default", "grouped") == HIDDEN | {
        "plain-omitted",
        "local-deleted",
        "stale",
    }
    assert placed("revised", "default", "grouped") == {"plain-omitted"}
    assert placed("baseline", "default", "split") == {
        "hidden-repeat",
        "repeat-unlisted",
    }
    assert not placed("revised", "default", "split")
    for version, count in (("baseline", 13), ("revised", 3)):
        assert len(placed(version, "default", "reuse")) == count
        assert placed(version, "lookup", "grouped") == {
            "other-unlisted",
            "plain-unlisted",
            "different-version",
        }
        assert placed(version, "lookup", "split") == {"repeat-unlisted"}
        assert len(placed(version, "lookup", "reuse")) == 9
    for case in HIDDEN:
        current = get(case)
        assert (
            current["outcome"] == "inventory"
            and current["error"] == "ambiguous inventory"
        ), current
        assert int(current["local_lookup_hint"]) == 1
        warned = get(case, "warn")
        assert (
            warned["outcome"] == "grouped"
            and "ambiguous inventory" in warned["warning"]
        ), warned
    for case in ("new", "empty"):
        assert get(case)["outcome"] == "new", get(case)
    for case in (
        "unregistered stub identified local-index local-named registered-head index missing cached "
        "stale local-deleted local-missing readable-agrees hidden-repeat"
    ).split():
        assert get(case)["outcome"] == "inventory", get(case)
    for case in ("plain-repeat", "local-head", "local-cached"):
        assert get(case)["outcome"] == "reuse", get(case)
    assert get("local-dropped")["error"] == "ambiguous unverified"
    assert get("plain-omitted", "plain-error")["error"] == "plain inventory"
    for case in ("indexed", "git-unavailable", *VISIBLE):
        for mode in ("default", "lookup"):
            row = get(case, mode)
            assert "inventory" in row["error"] and int(row["calls"]) == 0, row
            if case in VISIBLE:
                assert row["error"].startswith("ambiguous conflict"), row
                assert row["outcome"] == "subject_id", row
    for case in ("session-control", "local-differs"):
        assert "conflict" in get(case)["error"], get(case)
        assert "conflict" in get(case, "warn")["error"], get(case, "warn")
    for case, mode, finding in (
        ("local-differs", "conflict-warn", "ambiguous conflict"),
        ("dropped", "identity-warn", "ambiguous unverified"),
    ):
        row = get(case, mode)
        assert "inventory" in row["error"] and finding in row["warning"], row
    assert "inventory" in get("hidden-other", "identity-warn")["error"]
    assert "unverified" in get("dropped", "warn")["error"]
    assert "archive inventory" in get("transport-failure", "lookup")["error"]
    warned = get("transport-failure", "archive-warn")
    assert warned["warning"] == "archive inventory" and warned["outcome"] == "grouped"
    for case in ("plain-omitted", "stale", "hidden-other", "plain-hidden"):
        assert "archive conflict" in get(case, "lookup")["error"], get(case, "lookup")
    for case in (
        "readable-agrees index missing registered-head dropped cached hidden-repeat"
    ).split():
        assert get(case, "lookup")["outcome"] == "reuse", get(case, "lookup")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "results")
    parser.add_argument("--cli", type=Path)
    parser.add_argument("--revision")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Enable assertions")
    out = args.out
    inputs = {name: digest(ROOT / name) for name in INPUTS}
    data = out / "decisions.csv"
    proof = out / "provenance.json"
    if args.cli:
        if not args.revision or out.exists():
            parser.error("Supply --revision and an unused output directory")
        ref = git(args.cli, "rev-parse", "--verify", args.revision + "^{commit}")
        rows = collect(args.cli, "baseline", BASE) + collect(args.cli, "revised", ref)
        check(rows)
        out.mkdir(parents=True)
        with data.open("w") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        meta = dict(
            baseline=BASE,
            revision=ref,
            flags=FLAGS,
            inputs=inputs,
            results=digest(data),
        )
        proof.write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n")
    meta = json.loads(proof.read_text())
    assert (
        meta["inputs"] == inputs
        and meta["flags"] == FLAGS
        and meta["results"] == digest(data)
        and meta["baseline"] == BASE
    )
    with data.open() as f:
        rows = list(csv.DictReader(f))
    check(rows)
    print(
        f"Verified {len(rows)} decisions and the 19 pairs in the earlier checkout study."
    )


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "worker":
        worker(sys.argv[2])
    else:
        main()
