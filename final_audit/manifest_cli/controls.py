"""Change one public response or local recording at a time. No production calls."""

import gzip
from io import StringIO
import json
import logging
from pathlib import Path

from .worker import (
    ALLOW,
    AMBIGUOUS,
    FORCE,
    FOLDER,
    PUBLIC,
    Service,
    command,
    path_for,
    public_metadata,
    sha,
    snapshot,
    target,
)

# Each case starts with an isolated cache and no Git inventory.
# Each tuple gives the command's option, expected decision and expected traffic.
WARN_CONFLICT = "--identity-check archive conflict warn"
WARN_UNVERIFIED = "--identity-check archive unverified warn"
WARN_INVENTORY = "--identity-check archive inventory warn"
CASES = {
    "rollback": [
        ("", "conflict", "manifest"),
        (FORCE, "copied", "subject"),
        ("", "copied", "manifest"),
        ("", "conflict", "manifest"),
    ],
    "truncated": [
        ("", "conflict", "manifest"),
        (FORCE, "conflict+inventory", "subject"),
        (FORCE + " " + WARN_INVENTORY, "conflict", "subject"),
    ],
    "paged": [(FORCE, "copied", "subject+subject"), ("", "copied", "manifest")],
    "scope": [(ALLOW, "copied", "failure+subject"), ("", "inventory", "failure")],
    "saved-conflict": [
        (FORCE, "conflict", "subject"),
        ("", "conflict+inventory", "manifest"),
        (WARN_INVENTORY, "conflict", "conditional"),
        (ALLOW, "conflict", "conditional+subject"),
    ],
    "warning-conflict": [(WARN_CONFLICT, "false-reuse", "manifest")],
    "warning-unverified": [(WARN_UNVERIFIED, "copied", "manifest")],
    "warning-inventory": [
        ("--identity-check ambiguous inventory warn", "split", "failure")
    ],
    "warning-both": [
        (WARN_CONFLICT, "unverified", "manifest"),
        ("--identity-check ambiguous unverified warn", "conflict", "conditional"),
    ],
    "no-coverage": [
        ("", "inventory", "failure"),
        (ALLOW, "copied", "failure+subject"),
        (FORCE, "inventory", "subject"),
    ],
    "cached": [("", "copied", "manifest"), ("", "copied", "failure")],
    "changed": [("", "copied", "manifest"), ("", "conflict", "manifest")],
    "correction": [
        ("", "conflict", "manifest"),
        (FORCE, "copied", "subject"),
        ("", "copied", "conditional"),
    ],
    "missing-id": [
        ("", "unverified", "manifest"),
        (ALLOW, "copied", "conditional+subject"),
    ],
    "missing-folder": [("", "split", "manifest")],
    "draft-edit": [
        ("", "false-reuse", "manifest"),
        (ALLOW, "false-reuse", "conditional"),
        (FORCE, "conflict", "subject"),
    ],
    "missing-local": [("", "copied", "manifest"), ("", "inventory+unverified", "")],
    "dropped": [("", "copied", "manifest")],
    "dropped-mismatch": [("", "unverified", "manifest")],
    "unreadable": [("", "unverified", "manifest")],
    "embargoed": [("", "inventory", "")],
}


def change_manifest(server, case):
    rows = json.loads(server.manifest)
    modified = 0
    for row in rows:
        if not row["path"].startswith(FOLDER + "/"):
            continue
        if not row["path"].endswith(".nwb"):
            continue
        if case in ("missing-id", "warning-unverified"):
            row["wasAttributedTo"] = []
        elif case != "missing-folder":
            row["wasAttributedTo"][0]["identifier"] = PUBLIC.replace("_", "-")
        modified += 1
    assert modified == 2
    if case == "missing-folder":
        rows = [r for r in rows if not r["path"].startswith(FOLDER + "/")]
    server.manifest = json.dumps(rows).encode()
    server.etag = '"modified"'


def prepare(root, server, case, step):
    page = json.loads(gzip.decompress(server.subject))
    old = page["results"][0]
    path = root / old["path"]
    if case == "embargoed":
        file = root / "dandiset.yaml"
        file.write_text(file.read_text().replace("OpenAccess", "EmbargoedAccess"))
    if case in ("no-coverage", "warning-inventory", "scope") or (
        case == "cached" and step == 2
    ):
        server.down = True
        server.api_down = step == 3
    if case == "rollback":
        if step == 1:
            server.original = server.manifest, server.etag
        if step == 3:
            server.manifest, server.etag = server.original
        if step in (1, 4):
            change_manifest(server, case)
    if case == "truncated" and step == 1:
        change_manifest(server, case)
        page["count"] += 1
        server.subject = gzip.compress(json.dumps(page).encode(), mtime=0)
    if case == "paged" and step == 1:
        first, second = page["results"]
        follow = server.api + "&page=2"
        server.subject = gzip.compress(
            json.dumps(dict(page, results=[first], next=follow)).encode(), mtime=0
        )
        page.pop("count")
        server.next_body = gzip.compress(
            json.dumps(dict(page, results=[second], previous=server.api)).encode(),
            mtime=0,
        )
    if (
        step == 1
        and case
        in (
            "correction",
            "missing-id",
            "missing-folder",
            "warning-unverified",
            "warning-conflict",
            "warning-both",
        )
    ) or (step == 2 and case == "changed"):
        change_manifest(server, case)
    if (
        case in ("draft-edit", "saved-conflict", "warning-conflict", "warning-both")
        and step == 1
    ):
        # The digest still identifies the same content after a metadata edit.
        old["metadata"]["wasAttributedTo"][0]["identifier"] = PUBLIC.replace("_", "-")
        server.subject = gzip.compress(json.dumps(page).encode(), mtime=0)
    if case == "missing-local" and step == 2:
        target(root, Path("w001.nwb"), False).unlink()
    if case.startswith("dropped"):
        digest = (
            old["metadata"]["digest"]["dandi:sha2-256"]
            if case == "dropped"
            else "0" * 64
        )
        key = f"SHA256E-s{old['size']}--{digest}.nwb"
        path.parent.mkdir()
        path.symlink_to(f"../.git/annex/objects/ab/CD/{key}/{key}")
    if case in ("unreadable", "warning-both") and step == 1:
        path.parent.mkdir()
        path.write_bytes(b"corrupt replacement")


def trial(case, capture, base):
    server = Service(capture)
    root = Path.cwd() / "control"
    root.mkdir()
    (root / "dandiset.yaml").write_text(public_metadata(capture))
    rows = []
    for step, (flag, _, _) in enumerate(CASES[case], 1):
        prepare(root, server, case, step)
        before = snapshot(root)
        subject = AMBIGUOUS if case == "scope" and step == 2 else PUBLIC
        incoming = base / "inputs" / subject / f"w{step:03}.nwb"
        logger = logging.getLogger("dandi.support.identity")
        log = StringIO()
        handler = logging.StreamHandler(log)
        logger.addHandler(handler)
        try:
            obs = command(server, root, incoming, flag.split())
        finally:
            logger.removeHandler(handler)
        obs["warning"] = ""
        if flag.endswith(" warn"):
            warning = " ".join(flag.split()[-3:-1])
            assert "[" + warning + "]" in log.getvalue(), log.getvalue()
            obs["warning"] = warning
        else:
            assert not log.getvalue(), log.getvalue()
        after = snapshot(root)
        if obs["outcome"] == "copied":
            path = target(root, incoming, False)
            if not path.exists():
                path = path_for(root, PUBLIC, incoming.stem)
                obs["outcome"] = "split"
            elif case in (
                "draft-edit",
                "warning-conflict",
                "saved-conflict",
                "warning-both",
            ):
                obs["outcome"] = "false-reuse"
            assert path not in before and after == {**before, path: sha(incoming)}
        else:
            assert before == after
        rows.append(dict(case=case, step=step, flag=flag, **obs))
    return rows


def check(rows):
    assert len(rows) == sum(map(len, CASES.values()))
    for case, expected in CASES.items():
        selected = [r for r in rows if r["case"] == case]
        for step, (row, (flag, outcome, traffic)) in enumerate(
            zip(selected, expected, strict=True), 1
        ):
            assert int(row["step"]) == step and row["flag"] == flag
            assert row["outcome"] == outcome, row
            assert row["warning"] == (
                " ".join(flag.split()[-3:-1]) if flag.endswith(" warn") else ""
            )
            assert all(
                int(row[k]) == traffic.split("+").count(k)
                for k in ("manifest", "conditional", "failure", "subject")
            ), row
    print(f"Verified {len(rows)} controls across {len(CASES)} scenarios.")
