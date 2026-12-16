"""Test offline additions with incomplete copies, changing drafts and damaged evidence."""

from argparse import ArgumentParser
import csv
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid5, NAMESPACE_URL

from audit.common import record, sha, write_csv
from experiments.support import isolate, make, organize
from final_audit.annex.measure import export
from . import snapshot as snap

HERE = Path("final_audit/manifest")
CLI = "a1b9fd084bbe7841e86d6fc18c862beda1481e5f"
COMMAND = "python -m final_audit.manifest.cases"
METHODS = ("offline", "parse-only", "checked")
PREVIOUS = "sub-M+1/sub-M+1_ses-w000.nwb"
TARGET = PREVIOUS.replace("w000", "w001")
NEW = PREVIOUS.replace("w000", "w002")
LEGACY = PREVIOUS.replace("+", "-")
# Situation, parse-only outcome, checked outcome. Offline copies lack Git.
CASES = {
    "matching": ("match", "reuse", "reuse"),
    "matching-legacy": ("legacy", "reuse", "reuse"),
    "dropped-match": ("match", "reuse", "reuse"),
    "lag-legacy": ("legacy", "split", "reuse"),
    "lag-correction": ("match", "conflict", "reuse"),
    "lag-add": ("conflict", "false-reuse", "conflict"),
    "lag-edit": ("conflict", "false-reuse", "conflict"),
    "hidden-conflict": ("conflict", "conflict", "conflict"),
    "local-conflict": ("conflict", "conflict", "conflict"),
    "replaced-locally": ("conflict", "conflict", "conflict"),
    "post-capture-add": ("later-conflict", "false-reuse", "false-reuse"),
    "unreadable-replacement": ("unknown", "unverified", "unverified"),
    "missing-id": ("unknown", "unverified", "unverified"),
    "dropped-other-key": ("unknown", "unverified", "unverified"),
    "reserved": ("occupied", "occupied", "occupied"),
    "bare": ("integrity", "copy", "missing-receipt"),
    "wrong-project": ("integrity", "copy", "scope or hash"),
    "different-query": ("integrity", "copy", "wrong acquisition scope"),
    "different-server": ("integrity", "copy", "wrong acquisition scope"),
    "truncated-receipt": ("integrity", "copy", "damaged snapshot"),
    "wrong-source": ("integrity", "copy", "wrong acquisition scope"),
    "damaged-index": ("integrity", "copy", "scope or hash"),
    "damaged-receipt": ("integrity", "copy", "damaged receipt"),
    "interrupted": ("integrity", "copy", "interrupted command"),
    "lost-local-addition": ("integrity", "copy", "missing local path"),
    "invalid-empty-page": ("integrity", "copy", "incomplete API page"),
    "short-page": ("integrity", "copy", "incomplete API page"),
    "later-page": ("integrity", "copy", "incomplete API page"),
    "next-page": ("integrity", "copy", "incomplete API page"),
    "path-mismatch": ("integrity", "copy", "inconsistent API row"),
}
BAD = "malformed or duplicate path or asset ID"
for problem in ("unsafe-path", "duplicate-path", "duplicate-uuid"):
    CASES["export-" + problem] = ("match", BAD, "reuse")
    CASES["api-" + problem] = ("integrity", "copy", BAD)


def inputs(case, prior, original):
    """Provide independently variable exports, acquisition replies and later drafts."""

    def asset(path, participant="M_1", payload=prior):
        return dict(
            path=path,
            identifier=str(uuid5(NAMESPACE_URL, path + str(participant))),
            contentSize=payload.stat().st_size,
            digest={"dandi:sha2-256": sha(payload)},
            wasAttributedTo=[dict(schemaKey="Participant", identifier=participant)],
            wasGeneratedBy=[dict(schemaKey="Session", identifier=Path(path).stem[-4:])],
        )

    matching = [asset(PREVIOUS)]
    conflict = [asset(PREVIOUS, "M-1")]
    at_capture = matching
    if case in ("hidden-conflict", "lag-add", "lag-edit"):
        at_capture = conflict
    if case == "replaced-locally":
        at_capture = [asset(PREVIOUS, "M-1", original)]
    if case in ("matching-legacy", "lag-legacy"):
        at_capture = [asset(LEGACY)]
    if case in ("local-conflict", "lost-local-addition", "post-capture-add"):
        at_capture = []
    if case == "missing-id":
        at_capture = [asset(PREVIOUS, None)]
    if case == "reserved":
        at_capture = [asset(TARGET)]
    saved = {
        "lag-legacy": [],
        "lag-add": [],
        "lag-edit": matching,
        "lag-correction": conflict,
    }.get(case, at_capture)
    if case.startswith(("api-", "export-")):
        malformed = {
            "unsafe-path": [asset("../file.nwb")],
            "duplicate-path": matching + conflict,
            "duplicate-uuid": matching + [dict(matching[0], path=NEW)],
        }[case.split("-", 1)[1]]
        if case.startswith("api-"):
            at_capture = malformed
        else:
            saved = malformed
    rows = [
        dict(
            metadata=md,
            path=md["path"],
            asset_id=md["identifier"],
            size=md["contentSize"],
        )
        for md in at_capture
    ]
    page = dict(count=len(rows), results=rows, previous=None, next=None)
    if case == "invalid-empty-page":
        page.update(count=0, results={})
    if case == "short-page":
        page["count"] += 1
    if case in ("later-page", "next-page"):
        page["previous" if case == "later-page" else "next"] = "another page"
    if case == "path-mismatch":
        rows[0]["path"] = NEW
    return snap.pack(saved), snap.pack(page), conflict


def tree(root):
    return {
        str(p.relative_to(root)): str(p.readlink())
        if p.is_symlink()
        else sha(p)
        if p.is_file()
        else "/"
        for p in root.rglob("*")
    }


def classify(result, before, root, incoming, truth):
    after = tree(root)
    if result.exit_code:
        assert before == after
        msg = result.output + str(result.exception)
        assert result.exit_code == 1, msg
        if "already exists in the public draft" in msg:
            return "occupied"
        match = re.search(
            r"\[(?:ambiguous|archive) (conflict|inventory|unverified)\]", msg
        )
        assert match, msg
        return match[1]
    expected = TARGET.replace("+", "-") if truth == "legacy" else TARGET
    placed = [p for p in after.keys() - before.keys() if p.endswith(".nwb")]
    assert placed in ([expected], [TARGET]), placed
    path = placed[0]
    assert after == {**before, str(Path(path).parent): "/", path: sha(incoming)}
    if path != expected:
        return "split"
    if truth.endswith("conflict"):
        return "false-reuse"
    return "reuse" if truth in ("match", "legacy") else "copy"


def trial(case, method, writes, prior, incoming, local, original):
    root = Path.cwd() / case / method / "copy"
    root.mkdir(parents=True)
    metadata = root / "dandiset.yaml"
    metadata.write_text("identifier: DANDI:000001\n")
    saved, page, changed = inputs(case, prior, original)
    (root / "assets.jsonld").write_bytes(saved)
    store = snap.Snapshot(root.parent / "state")
    capture = "none"
    path = root / PREVIOUS
    if case == "replaced-locally":
        path.parent.mkdir()
        shutil.copy2(original, path)
    before = tree(root)
    writes.clear()
    try:
        if method == "checked" and case != "bare":
            identifier = "000002" if case == "wrong-source" else "000001"
            url = snap.listing_url(identifier)
            if case == "different-query":
                url = snap.listing_url(identifier, "m+1")
            if case == "different-server":
                url = url.replace("api.dandiarchive.org", "archive.example.org")
            capture = store.capture(root, url, page, saved)
        if case == "unreadable-replacement":
            path.parent.mkdir()
            path.write_bytes(b"damaged NWB contents")
        if case.startswith("dropped-"):
            path.parent.mkdir()
            digest = sha(prior if case == "dropped-match" else local)
            key = f"SHA256E-s{prior.stat().st_size}--{digest}.nwb"
            path.symlink_to(f"../.git/annex/objects/aB/cD/{key}/{key}")
        if case == "replaced-locally":
            shutil.copy2(prior, path)
        if case in ("local-conflict", "lost-local-addition"):
            if method == "checked":
                assert store.add(root, [local]).exit_code == 0
            else:
                path.parent.mkdir()
                shutil.copy2(local, root / NEW)
            assert sha(root / NEW) == sha(local)
            if case == "lost-local-addition":
                (root / NEW).unlink()
                path.parent.rmdir()
        if case == "wrong-project":
            metadata.write_text("identifier: DANDI:000002\n")
        if method == "checked":
            if case == "damaged-index":
                store.index.write_bytes(b"{}")
            if case == "truncated-receipt":
                store.state.write_bytes(b"{")
            if case == "damaged-receipt":
                value = json.loads(store.state.read_bytes())
                value["value"]["local"].append(NEW)
                store.state.write_bytes(snap.pack(value))
            if case == "interrupted":
                with patch.object(snap, "feed", side_effect=InterruptedError):
                    try:
                        store.add(root, [incoming])
                    except InterruptedError:
                        pass
        before = tree(root)
        writes.clear()
        if case == "post-capture-add":
            # A fresh listing would expose this ID before any copy.
            fresh = snap.feed(root, [incoming], snap.inventory(changed))
            assert classify(fresh, before, root, incoming, "conflict") == "conflict"
        if method == "offline":
            result = organize(root, [incoming])
        elif method == "parse-only":
            result = snap.feed(root, [incoming], snap.inventory(json.loads(saved)))
        else:
            result = store.add(root, [incoming])
        decision = classify(result, before, root, incoming, CASES[case][0])
    except snap.Uncertain as exc:
        decision = str(exc)
    if decision not in ("copy", "reuse", "split", "false-reuse"):
        assert tree(root) == before
        assert not any(p.is_relative_to(root) for p in writes), writes
    return capture, decision


def worker():
    network = []
    writes = []

    def deny(event, args):
        if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
            network.append(event)
            raise RuntimeError(event)
        if event == "open" and args[2] & (
            os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC
        ):
            if isinstance(args[0], (str, bytes)):
                writes.append(Path(os.fsdecode(args[0])).absolute())
        if event in {
            "os.mkdir",
            "os.remove",
            "os.rmdir",
            "os.rename",
            "os.link",
            "os.symlink",
        }:
            writes.extend(
                Path(os.fsdecode(p)).absolute()
                for p in args[:2]
                if isinstance(p, (str, bytes))
            )

    sys.addaudithook(deny)
    import dandi
    from dandi.pynwb_utils import metadata_cache
    from importlib.metadata import version

    assert Path(dandi.__file__).parents[1] == Path.cwd()
    assert Path(metadata_cache._memory.location).is_relative_to(Path.home())
    files = [Path.cwd() / f"w00{i}.nwb" for i in range(4)]
    for f, subject in zip(files, ["M_1", "M_1", "M-1", "M-1"], strict=True):
        make(f, subject, "w000" if f == files[-1] else f.stem)
    originals = list(map(sha, files))
    rows = [
        [case, values[0], method, *trial(case, method, writes, *files)]
        for case, values in CASES.items()
        for method in METHODS
    ]
    assert not network and list(map(sha, files)) == originals
    versions = {name: version(name) for name in ("pynwb", "h5py", "click", "fscacher")}
    print(json.dumps(dict(rows=rows, packages=versions, network_attempts=len(network))))


def run(cli, out):
    with TemporaryDirectory(dir=HERE) as temp:
        base = Path(temp).resolve()
        assert export(cli, CLI, base) == CLI
        env = isolate(base / "home")
        env.update(PYTHONPATH=str(Path.cwd()), DANDI_NO_ET="1")
        results = json.loads(
            subprocess.check_output(
                [
                    cli / ".venv/bin/python",
                    "-B",
                    "-m",
                    "final_audit.manifest.cases",
                    "worker",
                ],
                cwd=base,
                env=env,
                text=True,
            )
        )
    out.mkdir(parents=True)
    path = out / "cases.csv"
    write_csv(path, "case situation method capture decision", results.pop("rows"))
    record(
        out,
        COMMAND + " --cli CLI --out OUT",
        [],
        [path],
        [
            HERE / "cases.py",
            HERE / "snapshot.py",
            "experiments/support.py",
            "final_audit/annex/measure.py",
        ],
        cli=CLI,
        **results,
    )


def verify(out):
    saved = json.loads((out / "provenance.json").read_bytes())
    assert (
        saved["parameters"]["cli"] == CLI
        and saved["parameters"]["network_attempts"] == 0
    )
    for name, digest in saved["implementation"].items():
        assert sha(name) == digest
    path = out / "cases.csv"
    assert saved["outputs"][path.name] == sha(path)
    with path.open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == len(CASES) * len(METHODS)
    for i, row in enumerate(rows):
        case = list(CASES)[i // len(METHODS)]
        method = METHODS[i % len(METHODS)]
        truth, raw, checked = CASES[case]
        assert (row["case"], row["situation"], row["method"]) == (case, truth, method)
        offline = "conflict" if case == "local-conflict" else "inventory"
        expected = dict(zip(METHODS, (offline, raw, checked), strict=True))[method]
        assert row["decision"] == expected, (row, expected)
        if method == "checked" and (
            case.startswith("lag-") or case.startswith("export-")
        ):
            assert row["capture"] == "api-fallback"
    print(f"Verified {len(rows)} offline decisions in {len(CASES)} scenarios.")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    if sys.argv[1:] == ["worker"]:
        worker()
        sys.exit()
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--cli", type=Path)
    parser.add_argument("--out", type=Path, default=HERE / "controls")
    args = parser.parse_args()
    if args.cli:
        if args.out.exists():
            parser.error("Choose a new output directory.")
        run(args.cli.resolve(), args.out)
    verify(args.out)
