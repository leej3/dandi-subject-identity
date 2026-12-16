"""Run organize and upload against an in-memory draft, with all network access blocked."""

from argparse import ArgumentParser
from collections import Counter
import csv
from datetime import datetime, timezone
from fnmatch import fnmatchcase
from importlib.metadata import version
import io
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import parse_qsl, urlencode, urlsplit
from unittest.mock import patch

from experiments.support import isolate
from final_audit.annex.measure import export, git, path_for, sha

HERE = Path("final_audit/upload")
BASE = "8c66d49ef1588110eac015ce5d629c6a0eeee316"
SOURCES = [
    HERE / "run.py",
    Path("experiments/support.py"),
    Path("final_audit/annex/measure.py"),
]
API = "https://audit.invalid/api"
ASSETS = "/dandisets/000001/versions/draft/assets/"
SUB = "A_B"
NEW = (SUB, "2")
PLAIN = ("X", "2")
SESSION = ("X", "d_1")
FRESH = ("Z", "1")
BARE = ("N", "2")
SERIES = [(SUB, str(i)) for i in range(2, 54)]
INCOMING = [*SERIES, PLAIN, SESSION, FRESH, BARE]
INDIVIDUAL = {f"individual-{n + 1:02}": n for n in range(len(SERIES))}
CASES = {
    "new": [FRESH],
    "matched": [NEW],
    "plain": [PLAIN],
    "conflict": [NEW],
    "skip-validation": [NEW],
    "legacy": [NEW],
    "legacy-match": [NEW],
    "unrelated": [NEW],
    "plain-conflict": [PLAIN],
    "session": [SESSION],
    "missing-id": [NEW],
    "incomplete": [NEW],
    "truncated-replacement": [NEW],
    "unavailable": [NEW],
    "already-present": [NEW],
    "same-path-session": [BARE],
    "batch": SERIES,
    "batch-conflict": SERIES,
    "two-subjects": [NEW, PLAIN],
    "second-conflict": [NEW, PLAIN],
    "page-two": [NEW],
    **{case: [SERIES[idx]] for case, idx in INDIVIDUAL.items()},
}
WARN = {
    "conflict": ("conflict", "unverified", "inventory"),
    "missing-id": ("unverified", "conflict", "inventory"),
    "incomplete": ("inventory", "conflict", "unverified"),
    "truncated-replacement": ("inventory",),
}


def make(path, subject, session):
    from dandi.pynwb_utils import make_nwb_file
    from pynwb.file import Subject

    path.parent.mkdir(parents=True, exist_ok=True)
    when = datetime(2020, 1, 1, tzinfo=timezone.utc)
    make_nwb_file(
        path,
        subject=Subject(
            subject_id=subject,
            age="P30D",
            sex="U",
            species="Mus musculus",
            strain="C57BL/6J",
        ),
        session_id=session,
        session_description="Synthetic session",
        session_start_time=when,
        file_create_date=when,
        identifier=path.stem,
        experimenter=("Doe, Jane",),
        institution="Example institute",
    )


def target(repo, key):
    if key == BARE:
        return repo / "sub-N/sub-N.nwb"
    return path_for(repo, *key)


def setup(base):
    """Use a local clone with a private replacement tree instead of creating commits."""
    from click.testing import CliRunner
    from dandi.cli.cmd_organize import organize

    repo = base / "registered"
    cli = os.environ["SOURCE_REPO"]
    subprocess.run(
        [
            "git",
            "clone",
            "--quiet",
            "--local",
            "--shared",
            "--no-checkout",
            "--template=",
            cli,
            repo,
        ],
        env=dict(os.environ, GIT_ALLOW_PROTOCOL="file"),
        check=True,
    )
    git(repo, "remote", "remove", "origin")
    git(repo, "update-ref", "HEAD", BASE)
    git(repo, "read-tree", "--empty")
    (repo / "dandiset.yaml").write_text("identifier: DANDI:000001\n")
    for sid in (SUB, "X"):
        make(path_for(repo, sid, "1"), sid, "1")
    git(repo, "add", "dandiset.yaml", "sub-A+B", "sub-X")
    git(repo, "replace", git(repo, "rev-parse", "HEAD^{tree}"), git(repo, "write-tree"))
    assert not git(repo, "status", "--porcelain") and not git(repo, "remote")
    for i, (sid, session) in enumerate(INCOMING):
        path = base / "inputs" / f"new-{i}.nwb"
        make(path, sid, session)
        args = ["-J", "1", "-f", "copy", "-d", str(repo)]
        if (sid, session) != BARE:
            args.append("--required-field=session_id")
        result = CliRunner().invoke(organize, [*args, str(path)])
        assert result.exit_code == 0, (result.output, result.exception)
        assert sha(target(repo, (sid, session))) == sha(path)


def remote_rows(repo, case):
    from dandi.support.digests import get_digest

    rows = []
    size = path_for(repo, *NEW).stat().st_size

    def add(sid, session, folder=None, *, present=False):
        label = folder or sid
        path = path_for(repo, label, session).relative_to(repo).as_posix()
        if folder:
            path = path.replace(path.split("/")[0], "sub-" + folder)
        date = "2026-12-01T00:00:00Z"
        key = str(len(rows) + 1)
        md = dict(
            path=path,
            wasAttributedTo=[dict(schemaKey="Participant", identifier=sid)]
            if sid
            else [],
            wasGeneratedBy=[dict(schemaKey="Session", identifier=session)],
        )
        if present:
            md["digest"] = {
                "dandi:dandi-etag": get_digest(repo / path, digest="dandi-etag")
            }
        rows.append(
            dict(
                asset_id=key,
                blob=key,
                path=path,
                size=size,
                created=date,
                modified=date,
                metadata=md,
            )
        )

    add(SUB, "1", "A-B" if case == "legacy-match" else None)
    add("X", "1")
    if case in {"conflict", "batch-conflict", "skip-validation"}:
        add("A-B", "99")
    elif case == "legacy":
        add("A-B", "99", "A-B")
    elif case == "unrelated":
        add("AxxB", "99")
        add("A-B", "98")
        rows[-1]["path"] = rows[-1]["metadata"]["path"] = "sub-A+B/extra/nested.nwb"
    elif case in {"plain-conflict", "second-conflict"}:
        add("Y", "99", "X")
    elif case == "session":
        add("X", "d-1", "X")
        rows[-1]["path"] = rows[-1]["metadata"]["path"] = (
            "sub-X/sub-X_ses-d+1_ecephys.nwb"
        )
    elif case == "missing-id":
        add(None, "99", "A+B")
    elif case == "already-present":
        add(*NEW, present=True)
    elif case == "truncated-replacement":
        add("A-B", "2")
    elif case == "same-path-session":
        add("N", "1")
        rows[-1]["path"] = rows[-1]["metadata"]["path"] = "sub-N/sub-N.nwb"
    elif case in INDIVIDUAL:
        for subject, session in SERIES[: INDIVIDUAL[case]]:
            add(subject, session)
    elif case == "page-two":
        for i in range(999):
            add(SUB, f"m{i:04}")
        add("A-B", "z")
    return sorted(rows, key=lambda r: r["path"])


class Draft:
    """Answer only prepared GETs for the configured test instance."""

    def __init__(self, repo, case):
        self.case = case
        self.rows = remote_rows(repo, case)
        self.events = []
        self.metadata_rows = 0
        self.unexpected = []

    def listing(self, query):
        status = 200
        if "glob" in query:
            kind = "subject"
            pattern = query["glob"].lower()
            assert query["metadata"] == "true"
            assert pattern in {
                "sub-a*b/*.nwb",
                "sub-x/*.nwb",
                "sub-z/*.nwb",
                "sub-n/*.nwb",
            }
            rows = [r for r in self.rows if fnmatchcase(r["path"].lower(), pattern)]
            if self.case == "truncated-replacement":
                assert (
                    len(rows) == 2 and rows[-1]["path"] == "sub-A+B/sub-A+B_ses-2.nwb"
                )
                rows = rows[:-1]
            if self.case == "unavailable":
                status = 403
        else:
            kind = "path"
            rows = [r for r in self.rows if r["path"].startswith(query["path"])]
            rows = [{k: v for k, v in r.items() if k != "metadata"} for r in rows]
        size = int(query.get("page_size", 100))
        p = int(query.get("page", 1))
        end = p * size
        following = None
        if len(rows) > end:
            following = API + ASSETS + "?" + urlencode(dict(query, page=p + 1))
        count = len(rows) + int(
            kind == "subject" and self.case in {"incomplete", "truncated-replacement"}
        )
        results = rows[end - size : end]
        if kind == "subject" and status == 200:
            self.metadata_rows += len(results)
        data = dict(
            count=count if p == 1 else None,
            next=following,
            results=results,
        )
        return kind, status, data

    def send(self, request, **kwargs):
        import requests
        from dandischema import models

        try:
            assert request.method == "GET" and request.url.startswith(API + "/")
            parsed = urlsplit(request.url)
            path = parsed.path.removeprefix("/api")
            query = dict(parse_qsl(parsed.query))
            status = 200
            if path == "/info/":
                kind, data = "info", {"schema_version": models.get_schema_version()}
            else:
                assert request.headers.get("Authorization") == "token synthetic"
                if path == "/auth/token":
                    kind, data = "auth", {}
                elif path == ASSETS:
                    kind, status, data = self.listing(query)
                else:
                    kind = "metadata"
                    self.metadata_rows += 1
                    (data,) = (
                        r["metadata"]
                        for r in self.rows
                        if path == ASSETS + r["asset_id"] + "/"
                    )
            self.events.append(kind)
            response = requests.Response()
            response.status_code = status
            response.request = request
            response.url = request.url
            response.headers["Content-Type"] = "application/json"
            response._content = json.dumps(data).encode()
            return response
        except Exception:
            self.unexpected.append(request.method)
            raise


def trial(repo, version, case, warn):
    from click.testing import CliRunner
    from dandi.cli.cmd_upload import upload
    from dandi.consts import DandiInstance
    from dandi.files.bases import NWBAsset
    import requests

    instance = DandiInstance("audit", None, API)
    draft = Draft(repo, case)
    paths = [target(repo, key) for key in CASES[case]]
    writes = []

    def stop(asset, remote, metadata, **kwargs):
        assert remote.client.api_url == API and remote.identifier == "000001"
        assert metadata["path"] == asset.path
        writes.append(asset.path)
        draft.events.append("write")
        yield {"status": "done"}

    logs = io.StringIO()
    logger = logging.getLogger("dandi")
    handler = logging.StreamHandler(logs)
    logger.addHandler(handler)
    flags = ["--identity-check", "archive", warn, "warn"] if warn else []
    if case in {"truncated-replacement", "same-path-session"}:
        flags.extend(["--existing", "force"])
    if case == "skip-validation":
        flags.extend(["--validation", "skip"])
    args = ["-J", "1", "-i", "audit", *flags, *map(str, paths)]
    try:
        with (
            patch("dandi.dandiapi.get_instance", return_value=instance) as resolve,
            patch(
                "dandi.files.bases._get_latest_nwb_inspector_version", return_value=None
            ),
            patch.object(requests.Session, "send", draft.send),
            patch.object(NWBAsset, "iter_upload", stop),
        ):
            result = CliRunner().invoke(upload, args)
            resolve.assert_called_once_with("audit")
    finally:
        logger.removeHandler(handler)
    assert not draft.unexpected, (case, draft.unexpected, result.output[-900:])
    counts = Counter(draft.events)
    assert counts["info"] == counts["auth"] == 1
    assert draft.events[:2] == ["info", "auth"]
    output = result.output + str(result.exception)

    def tags(text):
        return ",".join(
            sorted(
                set(re.findall(r"\[archive (conflict|unverified|inventory)\]", text))
            )
        )

    error = tags(output) if result.exit_code else ""
    warning = tags(logs.getvalue())
    assert result.exit_code == int(bool(error)), (
        case,
        output[-1300:],
        logs.getvalue()[-800:],
    )
    if error == "conflict":
        field, expected, other = {
            "session": ("session_id", "d_1", "d-1"),
            "same-path-session": ("session_id", "2", "1"),
            "plain-conflict": ("subject_id", "X", "Y"),
            "second-conflict": ("subject_id", "X", "Y"),
        }.get(case, ("subject_id", "A_B", "A-B"))
        assert field in output and repr(expected) in output and repr(other) in output
        assert any(row["path"] in output for row in draft.rows)
    if case == "truncated-replacement" and warn:
        assert error == "conflict", (case, error, warning, draft.events, output[-600:])
        assert "sub-A+B/sub-A+B_ses-2.nwb" in output
    assert sorted(writes) == (
        []
        if error or case == "already-present"
        else sorted(p.relative_to(repo).as_posix() for p in paths)
    ), (case, writes)
    return dict(
        version=version,
        case=case,
        warn=warn,
        selected=len(paths),
        error=error,
        warning=warning,
        split_advisory=logs.getvalue().count("could split its recordings"),
        intents=len(writes),
        info=counts["info"],
        auth=counts["auth"],
        paths=counts["path"],
        subjects=counts["subject"],
        details=counts["metadata"],
        metadata_rows=draft.metadata_rows,
        asset_gets=counts["path"] + counts["subject"] + counts["metadata"],
        before_first_write=draft.events.index("write") - 2 if writes else "",
    )


def worker(mode):
    network = []

    def guard(event, args):
        if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
            network.append(event)
            raise RuntimeError("This study must stay offline")

    sys.addaudithook(guard)
    import dandi
    import requests

    base = Path.cwd()
    assert Path(dandi.__file__).resolve().parent == base / os.environ["STAGE"] / "dandi"
    if mode == "organize":
        with patch.object(requests.Session, "send", side_effect=AssertionError) as send:
            setup(base)
            send.assert_not_called()
        packages = [
            "requests",
            "click",
            "pynwb",
            "nwbinspector",
            "fscacher",
            "dandischema",
        ]
        print(
            json.dumps(
                dict(
                    organized=len(INCOMING),
                    requests=send.call_count,
                    python=sys.version.split()[0],
                    versions={k: version(k) for k in packages},
                )
            )
        )
    else:
        repo = base / "registered"
        before = {p: sha(p) for p in repo.glob("sub-*/*.nwb")}
        rows = [trial(repo, mode, name, "") for name in CASES]
        if mode == "revised":
            rows.extend(
                trial(repo, mode, name, warning)
                for name in WARN
                for warning in WARN[name]
            )
        assert before == {p: sha(p) for p in repo.glob("sub-*/*.nwb")}
        print(json.dumps(rows))
    assert not network


def invoke(cli, base, stage, mode):
    env = isolate(base / mode)
    for k in list(env):
        if k.startswith(("GIT_", "DANDI_")) or k.endswith("_API_KEY"):
            del env[k]
    env.update(
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
        GIT_ALLOW_PROTOCOL="",
        GIT_CEILING_DIRECTORIES=str(base),
        DANDI_CACHE="",
        DANDI_NO_ET="1",
        PYTHONPATH=os.pathsep.join((str(base / stage), str(Path.cwd()))),
        STAGE=stage,
        AUDIT_API_KEY="synthetic",
        SOURCE_REPO=str(cli),
    )
    return json.loads(
        subprocess.check_output(
            [
                cli / ".venv/bin/python",
                "-B",
                "-m",
                "final_audit.upload.run",
                "--worker",
                mode,
            ],
            cwd=base,
            env=env,
            text=True,
        )
    )


def run(cli, revision, out):
    with TemporaryDirectory(dir=HERE) as d:
        base = Path(d).resolve()
        refs = {
            "prior": export(cli, BASE, base / "prior"),
            "revised": export(cli, revision, base / "revised"),
        }
        setup = invoke(cli, base, "revised", "organize")
        rows = [r for stage in refs for r in invoke(cli, base, stage, stage)]
    prior = {r["case"]: r["asset_gets"] for r in rows if r["version"] == "prior"}
    for r in rows:
        r["additional_gets"] = r["asset_gets"] - prior[r["case"]]
    out.mkdir(parents=True)
    table = out / "trials.csv"
    with table.open("w") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    meta = dict(
        commits=refs,
        setup=setup,
        hashes={str(p): sha(p) for p in SOURCES},
        outputs={table.name: sha(table)},
    )
    (out / "provenance.json").write_text(
        json.dumps(meta, sort_keys=True, indent=2) + "\n"
    )


def verify(out):
    table = out / "trials.csv"
    meta = json.loads((out / "provenance.json").read_text())
    assert meta["outputs"] == {table.name: sha(table)}
    assert meta["hashes"] == {str(p): sha(p) for p in SOURCES}
    assert meta["commits"]["prior"] == BASE != meta["commits"]["revised"]
    assert (
        meta["setup"]["organized"] == len(INCOMING) == 56
        and meta["setup"]["requests"] == 0
    )
    with table.open() as f:
        rows = list(csv.DictReader(f))
    expected = [(stage, case, "") for stage in ("prior", "revised") for case in CASES]
    expected.extend(("revised", case, warn) for case in WARN for warn in WARN[case])
    conflicts = {
        "conflict",
        "plain-conflict",
        "skip-validation",
        "session",
        "legacy",
        "second-conflict",
        "page-two",
        "batch-conflict",
        "same-path-session",
    }
    incomplete = {"unavailable", "truncated-replacement", "incomplete"}
    for row, (stage, case, warn) in zip(rows, expected, strict=True):
        assert (row["version"], row["case"], row["warn"]) == (stage, case, warn)
        n = len(CASES[case])
        assert int(row["selected"]) == n and row["info"] == row["auth"] == "1"
        prior_details = int(
            case in {"already-present", "truncated-replacement", "same-path-session"}
        )
        if stage == "prior":
            finding = ""
            paths, subjects, details = n, 0, prior_details
        else:
            if case in conflicts:
                finding = "conflict"
            elif case in incomplete:
                finding = "inventory"
            elif case == "missing-id":
                finding = "unverified"
            else:
                finding = ""
            subjects = (
                2 if case in {"page-two", "two-subjects", "second-conflict"} else 1
            )
            paths = int(warn == "inventory" and case in incomplete)
            details = int(paths and case == "truncated-replacement")
            if case in INDIVIDUAL:
                assert int(row["metadata_rows"]) == INDIVIDUAL[case] + 1
            if case == "page-two":
                assert int(row["metadata_rows"]) == 1001
            if case == "unrelated":
                assert int(row["metadata_rows"]) == 3
        warning = warn if warn == finding else ""
        error = "" if warning else finding
        if case == "truncated-replacement" and warning:
            error = "conflict"
        assert (row["warning"], row["error"]) == (warning, error), row
        assert int(row["split_advisory"]) == int(
            stage == "revised" and case == "legacy-match"
        ), row
        assert int(row["intents"]) == (0 if error or case == "already-present" else n)
        assert (int(row["paths"]), int(row["subjects"]), int(row["details"])) == (
            paths,
            subjects,
            details,
        )
        assert int(row["asset_gets"]) == paths + subjects + details
        assert (
            int(row["additional_gets"])
            == paths + subjects + details - n - prior_details
        )
        if int(row["intents"]):
            assert int(row["before_first_write"]) == (
                1 if stage == "prior" and n > 1 else int(row["asset_gets"])
            )
        else:
            assert not row["before_first_write"]
    print(
        f"Verified {len(rows)} offline upload decisions, their request counts and write intents."
    )


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--cli", type=Path)
    parser.add_argument("--revision")
    parser.add_argument("--out", type=Path, default=HERE / "results")
    parser.add_argument("--worker", choices=["prior", "revised", "organize"])
    args = parser.parse_args()
    if not __debug__:
        parser.error("Enable assertions")
    if args.worker:
        worker(args.worker)
    else:
        if args.cli or args.revision:
            if args.out.exists() or not (args.cli and args.revision):
                parser.error("Supply --cli, --revision and a fresh --out")
            run(args.cli.resolve(), args.revision, args.out)
        verify(args.out)
