"""Compare the same synthetic replacements and upload selections on two CLI commits."""

from argparse import ArgumentParser
import csv
from io import StringIO
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from audit.common import record, sha, write_csv
from experiments.support import isolate, make, organize
from final_audit.annex.measure import export

HERE = Path("final_audit/current")
BEFORE = "3bd4356e5cd9a9b3794925e34e74e9a00bb7ffd5"
AFTER = "b63845d52f72e66cd758cc67dd078bb31f53bdd1"
COLUMNS = "revision case outcome manifest_requests subject_requests split_warnings"


def place():
    import responses
    from dandi.tests.test_organize_manifest import (
        ALLOW,
        API,
        FORCE,
        IDENTIFIED,
        PRIOR,
        TARGET,
        URL,
        asset,
        listing,
    )

    incoming = Path.cwd() / "later.nwb"
    make(incoming, "X_Y", "2")
    archived = Path.cwd() / "earlier.nwb"
    make(archived, "X-Y", "1")
    for case in ("different", "identical", "allow", "known", "replaced", "sandbox"):
        root = Path.cwd() / case
        root.mkdir()
        (root / "dandiset.yaml").write_text(IDENTIFIED)
        record = asset("X-Y")
        record["digest"]["dandi:sha2-256"] = sha(archived)
        if case in ("different", "identical", "allow", "known"):
            local = root / PRIOR
            make(local, "X_Y", "1")
            assert sha(local) != sha(archived)
            if case == "identical":
                record["digest"]["dandi:sha2-256"] = sha(local)
            if case != "known":
                del record["wasAttributedTo"]

        with responses.RequestsMock(assert_all_requests_are_fired=False) as server:
            server.get(URL, json=[] if case == "sandbox" else [record])
            if case == "allow":
                server.get(
                    API, json=listing(dict(asset("X-Y"), digest=record["digest"]))
                )
            if case == "replaced":
                # The live ID corrects a stale manifest. A later asset has the
                # old manifest's ID and digest but a different asset identifier.
                server.get(API, json=listing(dict(asset(), digest=record["digest"])))
                assert organize(root, [incoming], "dry").exit_code == 1
                assert organize(root, [incoming], "dry", [FORCE]).exit_code == 0
                server.replace(
                    responses.GET, URL, json=[dict(record, identifier="two")]
                )
            start = len(server.calls)
            env = {"DANDI_INSTANCE": "dandi-sandbox"} if case == "sandbox" else {}
            with patch.dict(os.environ, env):
                result = organize(
                    root, [incoming], extra=[ALLOW] if case == "allow" else []
                )
            urls = [c.request.url for c in list(server.calls)[start:]]
            assert all(u == URL or u.startswith(API) for u in urls), urls
            copied = (root / TARGET).exists()
            assert result.exit_code == (0 if copied else 1), result.exception
            if copied:
                assert sha(root / TARGET) == sha(incoming)
                outcome = "copied"
            else:
                outcome = "+".join(
                    sorted(
                        set(
                            re.findall(
                                r"\[\w+ (conflict|unverified|inventory)\]",
                                result.output + str(result.exception),
                            )
                        )
                    )
                )
                assert outcome, result.exception
            yield case, outcome, urls.count(URL), len(urls) - urls.count(URL), 0


def upload():
    """Run the check that builds the upload plan. Never invoke a transfer."""
    import pytest
    from dandi.tests.test_upload_identity import (
        NWBAsset,
        OTHER,
        TARGET,
        UploadValidationError,
        check_upload_inventory,
        page,
        remote,
        row,
    )

    for case in (
        "selection",
        "already-split",
        "same-folder",
        "conflict",
        "missing-session",
        "no-label",
    ):
        root = Path.cwd() / case
        root.mkdir()
        selected = [TARGET]
        draft = []
        if case == "selection":
            selected.append(OTHER)
        elif case == "already-split":
            draft = [row(OTHER), row(TARGET.replace("ses-2", "ses-3"))]
        elif case == "same-folder":
            draft = [row(TARGET.replace("ses-2", "ses-3"))]
        elif case == "conflict":
            draft = [row(OTHER, "M-1")]
        else:
            suffix = "_ses-day-1" if case == "missing-session" else ""
            selected = [f"sub-M+1/sub-M+1{suffix}.nwb"]
            draft = [row(selected[0])]
            draft[0]["metadata"]["wasGeneratedBy"] = [{"schemaKey": "Session"}]
        files = []
        for n, path in enumerate(selected):
            make(
                root / path, "M_1", "day_1" if case == "missing-session" else str(2 - n)
            )
            files.append(NWBAsset(root / path, root, path))
        with pytest.MonkeyPatch.context() as mp:
            target = remote.__wrapped__(root, mp)
            get = Mock(return_value=page(*draft))
            mp.setattr(target.client, "get", get)
            stream = StringIO()
            logger = logging.getLogger("dandi")
            handler = logging.StreamHandler(stream)
            logger.addHandler(handler)
            try:
                plan = check_upload_inventory(target, files, (), lambda *_: True)
                assert set(plan) == set(selected)
                outcome = "allowed"
            except UploadValidationError as exc:
                outcome = re.search(r"\[archive (conflict|unverified)\]", str(exc))[1]
            finally:
                logger.removeHandler(handler)
            get.assert_called_once()
            warnings = sum("split" in line for line in stream.getvalue().splitlines())
            yield case, outcome, 0, get.call_count, warnings


def nested():
    """Observe destination selection if a nested project loses its only marker."""
    from contextlib import chdir
    import responses
    from click.testing import CliRunner
    from dandi.cli.cmd_organize import organize as command
    from dandi.tests.test_organize_manifest import IDENTIFIED, TARGET, URL

    for case in ("marker", "lost-explicit", "lost-implicit"):
        parent = Path.cwd() / case
        child = parent / "new"
        child.mkdir(parents=True)
        (parent / "dandiset.yaml").write_text(IDENTIFIED)
        incoming = Path.cwd() / "later.nwb"
        runner = CliRunner()
        with (
            responses.RequestsMock(assert_all_requests_are_fired=False) as server,
            chdir(child),
        ):
            server.get(URL, json=[])
            assert runner.invoke(command, ["--init-inventory"]).exit_code == 0
            assert not server.calls
            if case != "marker":
                Path(".dandi/organize-id").unlink()
            options = ["-d", str(child)] if case == "lost-explicit" else []
            result = runner.invoke(
                command,
                [
                    *options,
                    "-J",
                    "1",
                    "-f",
                    "copy",
                    "--required-field=session_id",
                    str(incoming),
                ],
            )
            assert all(c.request.url == URL for c in server.calls)
            if result.exit_code:
                assert "organize-id" in result.output + str(result.exception)
                assert not (parent / TARGET).exists() and not (child / TARGET).exists()
                outcome = "inventory"
            else:
                (dest,) = [d for d in (parent, child) if (d / TARGET).is_file()]
                assert sha(dest / TARGET) == sha(incoming)
                outcome = "child" if dest == child else "parent"
            yield case, outcome, len(server.calls), 0, 0


def worker():
    attempts = []

    def block(event, args):
        if event in {"socket.getaddrinfo", "socket.connect", "socket.sendto"}:
            attempts.append(event)
            raise RuntimeError("No network in audit")

    sys.addaudithook(block)
    import dandi

    assert Path(dandi.__file__).resolve().parent == Path.cwd() / "dandi"
    rows = [*place(), *upload()]
    if os.environ["MEASURED"] == AFTER:
        rows.extend(nested())
    assert not attempts
    print(json.dumps(rows))


def run(cli, out):
    rows = []
    for revision in (BEFORE, AFTER):
        with TemporaryDirectory(dir=HERE) as tmp:
            base = Path(tmp).resolve()
            assert export(cli, revision, base) == revision
            env = isolate(base / "home")
            for key in list(env):
                if key.startswith(("DANDI_", "FSCACHER_", "GIT_")):
                    del env[key]
            env.update(
                DANDI_NO_ET="1",
                MEASURED=revision,
                GIT_CEILING_DIRECTORIES=str(base),
                PYTHONPATH=str(Path.cwd()),
            )
            results = subprocess.check_output(
                [
                    cli / ".venv/bin/python",
                    "-B",
                    "-m",
                    "final_audit.current.changes",
                    "--worker",
                ],
                env=env,
                cwd=base,
                text=True,
            )
            rows.extend([revision[:8], *r] for r in json.loads(results))
    out.mkdir(parents=True)
    csv_path = out / "decisions.csv"
    write_csv(csv_path, COLUMNS, rows)
    record(
        out,
        "python -m final_audit.current.changes --cli CLI --out OUT",
        [],
        [csv_path],
        [HERE / "changes.py", "experiments/support.py", "final_audit/annex/measure.py"],
        before=BEFORE,
        after=AFTER,
    )


def verify(out):
    saved = json.loads((out / "provenance.json").read_text())
    assert saved["parameters"] == dict(before=BEFORE, after=AFTER)
    for section in ("implementation", "outputs"):
        for path, digest in saved[section].items():
            assert sha(out / path if section == "outputs" else path) == digest, path
    with (out / "decisions.csv").open() as f:
        rows = list(csv.DictReader(f))
    observed = {
        (r["revision"], r["case"]): (
            r["outcome"],
            int(r["manifest_requests"]),
            int(r["subject_requests"]),
            int(r["split_warnings"]),
        )
        for r in rows
    }
    expected = {}
    for pin in (BEFORE[:8], AFTER[:8]):
        current = pin == AFTER[:8]
        for case in ("different", "identical", "allow", "known", "replaced", "sandbox"):
            result = "conflict" if case == "known" else "copied"
            if current:
                result = {
                    "different": "unverified",
                    "allow": "conflict",
                    "replaced": "conflict+inventory",
                    "sandbox": "inventory",
                }.get(case, result)
            expected[pin, case] = (
                result,
                int(not (current and case == "sandbox")),
                int(current and case == "allow"),
                0,
            )
        for case in (
            "selection",
            "already-split",
            "same-folder",
            "conflict",
            "missing-session",
            "no-label",
        ):
            result = {"conflict": "conflict", "missing-session": "unverified"}.get(
                case, "allowed"
            )
            warn = case == "already-split" or (case == "selection" and current)
            expected[pin, case] = (result, 0, 1, int(warn))
    expected[AFTER[:8], "marker"] = ("child", 0, 0, 0)
    expected[AFTER[:8], "lost-explicit"] = ("inventory", 0, 0, 0)
    expected[AFTER[:8], "lost-implicit"] = ("parent", 1, 0, 0)
    assert len(rows) == len(expected) and observed == expected, observed
    print("Verified", len(rows), "organizer and upload decisions")


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--worker", action="store_true", help="Internal worker")
    p.add_argument("--cli", type=Path)
    p.add_argument("--out", type=Path, default=HERE / "changes")
    a = p.parse_args()
    if not __debug__:
        p.error("Enable assertions")
    if a.worker:
        worker()
    else:
        if a.cli:
            if a.out.exists():
                p.error("Supply a fresh --out directory.")
            run(a.cli.resolve(), a.out)
        verify(a.out)
