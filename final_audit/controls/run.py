"""Compare organizer decisions on synthetic recordings in isolated destinations."""

import argparse
import csv
from functools import partial
from hashlib import sha256
import io
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = "89499b0c30ce25110b466f7b860583a5282d48b5"
INPUTS = (
    "experiments/pixi.lock",
    "experiments/support.py",
    "final_audit/controls/run.py",
)
FINDING = re.compile(r"\[(plain|ambiguous|archive) (conflict|unverified)\]")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def snapshot(root):
    return {
        str(p.relative_to(root)): digest(p) if p.is_file() else str(p.readlink())
        for p in root.glob("sub-*/**/*.nwb")
    }


def findings(text):
    return ", ".join(" ".join(match) for match in FINDING.findall(text))


def exercise(version):
    """Run the Click command, intercepting only HTTP responses and diagnostic logs."""
    attempted = []

    def offline(event, args):
        if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
            attempted.append(event)
            raise AssertionError("Unexpected network access")

    sys.addaudithook(offline)
    import dandi
    import requests
    from click.testing import CliRunner
    from dandi.cli.cmd_organize import organize
    from dandi.pynwb_utils import metadata_cache
    from experiments.support import make

    work = Path.cwd()
    assert Path(dandi.__file__).parents[1] == work
    assert Path(metadata_cache._memory.location).is_relative_to(work)
    rows = []

    def dataset(name):
        root = work / name
        root.mkdir()
        (root / "dandiset.yaml").write_text("identifier: DANDI:000001\n")
        return root

    def run(
        root,
        case,
        subject,
        session,
        *,
        rules=(),
        naming=False,
        draft=None,
        export=False,
    ):
        source = work / "inputs" / f"{case}.nwb"
        make(source, subject, session)
        original = digest(source)
        path = source
        if export:
            path = source.with_suffix(".json")
            row = dict(
                path=str(source),
                nwb_version="2.0.0",
                subject_id=subject,
                session_start_time="1990-01-01T00:00:00+00:00",
                external_file_objects=[],
            )
            path.write_text(json.dumps(row) + "\n")

        args = ["-f", "copy", "-J", "1", "-d", str(root)]
        if not naming:
            args.append("--required-field=session_id")
        for rule in rules:
            args.extend(["--identity-check", *rule.split()])
        if draft is not None:
            args.append("--archive-lookup")
        before = snapshot(root)
        log = io.StringIO()
        handler = logging.StreamHandler(log)
        handler.setLevel(logging.WARNING)
        logger = logging.getLogger("dandi")
        logger.addHandler(handler)
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps(
            dict(results=draft, count=len(draft or []), next=None)
        ).encode()
        try:
            with patch.object(requests, "get", return_value=response) as get:
                result = CliRunner().invoke(organize, [*args, str(path)])
        finally:
            logger.removeHandler(handler)
        if get.called:
            assert draft is not None and get.call_count == 1
            assert get.call_args.args[0].endswith(
                "/dandisets/000001/versions/draft/assets/"
            )
        assert not attempted and digest(source) == original
        after = snapshot(root)
        assert before.items() <= after.items()
        added = after.keys() - before.keys()
        assert result.exit_code in (0, 1), (case, result.output, result.exception)
        assert len(added) == int(result.exit_code == 0)
        target = next(iter(added), "")
        if target:
            assert after[target] == original
        failure = result.output + str(result.exception or "")
        messages = log.getvalue()
        errors, warnings = findings(failure), findings(messages)
        if naming and not target and not errors:
            if version == "revised":
                assert "occupied path" in failure and ".nwb" in failure, failure
                if "missing-" in case:
                    assert "Insufficient evidence" in failure, failure
                if case.endswith("-same"):
                    assert "same label" in failure, failure
                if case == "occupied":
                    assert "sub-AB_ses-2.nwb" in failure, failure
            else:
                assert "already exist" in failure, failure
        if version == "revised":
            for line in (failure + "\n" + messages).splitlines():
                if match := FINDING.search(line):
                    assert ".nwb" in line and "subject_id" in line, line
                    if match[2] == "conflict":
                        earlier = "A-B" if match[1] == "archive" else "XY"
                        assert repr(earlier) in line and repr(subject) in line, line
                    if case.startswith("mixed"):
                        prior = "ses-A" if match[2] == "unverified" else "ses-B"
                        assert prior in line, line
        rows.append(
            dict(
                version=version,
                case=case,
                rules=", ".join(rules),
                outcome="copied" if target else "stopped",
                destination=target,
                errors=errors,
                warnings=warnings,
                mock_calls=get.call_count,
            )
        )
        return failure

    for label, subject in (("plain", "AB"), ("ambiguous", "A_B")):
        root = dataset(label)
        run(root, label + "-first", subject, "1", naming=True)
        run(root, label + "-next", subject, "2", naming=True)
        run(root, label + "-same", subject, "1", naming=True)

    for case, first, new in (
        ("occupied", "1", "2"),
        ("missing-prior-session", None, "2"),
        ("missing-incoming-session", "1", None),
        ("wrong-subject", "1", "2"),
    ):
        root = dataset(case)
        file = root / "sub-AB/sub-AB.nwb"
        make(file, "XY" if case == "wrong-subject" else "AB", first)
        if case == "occupied":
            make(file.with_name("sub-AB_ses-2.nwb"), "AB", "2")
        run(root, case, "AB", new, naming=True)

    if version == "revised":
        root = dataset("conflict-with-warning")
        make(root / "sub-AB/sub-AB.nwb", "XY", "1")
        run(
            root,
            "conflict-with-warning",
            "AB",
            "2",
            naming=True,
            rules=("plain conflict warn",),
        )

    run(dataset("stale-time"), "stale-time", "A_B", None, export=True)
    root = dataset("git")
    subprocess.run(["git", "init", "--quiet", "--template=", root], check=True)
    (root / ".git/index").write_bytes(b"broken scratch index")
    failure = run(root, "git", "A_B", "2", draft=[])
    if version == "revised":
        assert "git ls-files" in failure
    root = dataset("secondary")
    make(root / "sub-AB/sub-AB_ses-D+1_ecephys.nwb", "XY", "D_1")
    run(root, "secondary", "AB", "D_1")

    def local(name, context, prior, *rules):
        folder = "sub-AB" if context == "plain" else "sub-A+B"
        root = dataset(name)
        (root / folder).mkdir()
        if prior in ("missing", "mixed"):
            (root / folder / f"{folder}_ses-A.nwb").symlink_to("missing.nwb")
        if prior in ("conflict", "mixed"):
            make(root / folder / f"{folder}_ses-B.nwb", "XY", "B")
        run(root, name, "AB" if context == "plain" else "A_B", "C", rules=rules)

    for context in ("plain", "ambiguous"):
        for prior, finding in (("missing", "unverified"), ("conflict", "conflict")):
            local(f"{context}-{prior}", context, prior)
            if version == "revised":
                local(
                    f"{context}-warn-{prior}",
                    context,
                    prior,
                    f"{context} {finding} warn",
                )
    local("mixed", "plain", "mixed")
    if version == "revised":
        local("mixed-warn-missing", "plain", "mixed", "plain unverified warn")
        local("mixed-warn-conflict", "plain", "mixed", "plain conflict warn")
        local(
            "mixed-warn-both",
            "plain",
            "mixed",
            "plain conflict warn",
            "plain unverified warn",
        )
        local("ambiguous-wrong-rule", "ambiguous", "missing", "plain unverified warn")

    def archive(name, participant, *rules):
        root = dataset(name)
        if name == "draft-plain":
            make(root / "sub-AB/sub-AB_ses-0.nwb", "AB", "0")
            subject, path = "AB", "sub-AB/sub-AB_ses-1.nwb"
        else:
            subject, path = "A_B", "sub-A+B/sub-A+B_ses-1.nwb"
        md = dict(path=path, wasGeneratedBy=[dict(schemaKey="Session", identifier="1")])
        if participant:
            md["wasAttributedTo"] = [
                dict(schemaKey="Participant", identifier=participant)
            ]
        run(
            root,
            name,
            subject,
            "2",
            draft=[dict(path=path, metadata=md)],
            rules=rules,
        )

    archive("draft-plain", "A-B")
    archive("draft-match", "A_B")
    archive("draft-conflict", "A-B")
    archive("draft-missing", None)
    if version == "revised":
        archive("draft-wrong-rule", "A-B", "ambiguous conflict warn")
        archive("draft-warn-missing", None, "archive unverified warn")
        archive("draft-warn-conflict", "A-B", "archive conflict warn")
    print(json.dumps(rows))


def execute(cli, revision, work):
    rows = []
    for version, ref in (("baseline", BASE), ("revised", revision)):
        stage = work / version
        source = subprocess.check_output(["git", "-C", cli, "archive", ref, "dandi"])
        with tarfile.open(fileobj=io.BytesIO(source)) as tar:
            tar.extractall(stage, filter="data")
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(
            HOME=str(stage),
            TMPDIR=str(stage),
            XDG_CACHE_HOME=str(stage),
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_NOSYSTEM="1",
            GIT_ALLOW_PROTOCOL="",
            PYTHONPATH=os.pathsep.join(map(str, (stage, ROOT))),
            PYTHONNOUSERSITE="1",
            DANDI_CACHE="",
            DANDI_NO_ET="1",
        )
        raw = subprocess.check_output(
            [sys.executable, "-B", __file__, "worker", version], cwd=stage, env=env
        )
        rows.extend(json.loads(raw))
    return rows


def check(rows):
    """Expected outputs are independent of the organizer's filename generator."""
    table = {(row["version"], row["case"]): row for row in rows}
    assert len(table) == len(rows)

    def expect(version, case, destination="", errors="", warnings="", calls=0):
        row = table.pop((version, case))
        assert row["outcome"] == ("copied" if destination else "stopped"), row
        assert row["destination"] == destination, row
        assert (row["errors"], row["warnings"]) == (errors, warnings), row
        assert int(row["mock_calls"]) == calls, row

    plain, ambiguous = "sub-AB/sub-AB", "sub-A+B/sub-A+B"
    plain_c, draft_2 = plain + "_ses-C.nwb", ambiguous + "_ses-2.nwb"
    old, new = partial(expect, "baseline"), partial(expect, "revised")
    for kind, path in (("plain", plain), ("ambiguous", ambiguous)):
        for revision in (old, new):
            revision(kind + "-first", path + ".nwb")
            revision(kind + "-same")
        old(kind + "-next")
        new(kind + "-next", path + "_ses-2.nwb")
        for prior, tag in (("missing", "unverified"), ("conflict", "conflict")):
            finding = f"{kind} {tag}"
            old(f"{kind}-{prior}", plain_c if kind == "plain" else "")
            new(f"{kind}-{prior}", errors=finding)
            new(f"{kind}-warn-{prior}", path + "_ses-C.nwb", warnings=finding)
    for revision in (old, new):
        for case in ("occupied", "missing-prior-session", "missing-incoming-session"):
            revision(case)
        revision("draft-match", draft_2, calls=1)
    for prior, tag in (
        ("missing", "archive unverified"),
        ("conflict", "archive conflict"),
    ):
        old("draft-" + prior, calls=1)
        new("draft-" + prior, errors=tag, calls=1)
        new("draft-warn-" + prior, draft_2, warnings=tag, calls=1)
    old("wrong-subject")
    new("wrong-subject", errors="plain conflict")
    old("secondary", plain + "_ses-D+1.nwb")
    new("secondary", errors="plain conflict")
    old("stale-time", ambiguous + "_ses-19900101.nwb")
    new("stale-time", ambiguous + "_ses-20200101.nwb")
    old("git", draft_2, calls=1)
    new("git")
    old("draft-plain", plain + "_ses-2.nwb")
    new("draft-plain", errors="archive conflict", calls=1)
    old("mixed", plain_c)
    new("mixed", errors="plain conflict, plain unverified")
    new("mixed-warn-missing", errors="plain conflict", warnings="plain unverified")
    new("mixed-warn-conflict", errors="plain unverified", warnings="plain conflict")
    new("mixed-warn-both", plain_c, warnings="plain unverified, plain conflict")
    new("ambiguous-wrong-rule", errors="ambiguous unverified")
    new("draft-wrong-rule", errors="archive conflict", calls=1)
    new("conflict-with-warning", warnings="plain conflict")
    assert not table, table


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", type=Path)
    parser.add_argument("--revision")
    parser.add_argument("--out", type=Path, default=HERE / "results")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    data, proof = args.out / "decisions.csv", args.out / "provenance.json"
    inputs = {p: digest(ROOT / p) for p in INPUTS}
    if args.verify:
        record = json.loads(proof.read_text())
        assert (
            record["baseline"] == BASE
            and record["inputs"] == inputs
            and record["rows"] == digest(data)
        )
        with data.open() as f:
            rows = list(csv.DictReader(f))
        check(rows)
    else:
        if not args.cli or not args.revision or args.out.exists():
            parser.error("Supply --cli, --revision and an unused --out directory")
        revision = subprocess.check_output(
            [
                "git",
                "-C",
                args.cli,
                "rev-parse",
                "--verify",
                args.revision + "^{commit}",
            ],
            text=True,
        ).strip()
        (ROOT / "scratch").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT / "scratch") as tmp:
            rows = execute(args.cli.resolve(), revision, Path(tmp))
        check(rows)
        args.out.mkdir(parents=True)
        with data.open("w") as f:
            writer = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        record = dict(
            baseline=BASE, revision=revision, inputs=inputs, rows=digest(data)
        )
        proof.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    print(f"Verified {len(rows)} organizer decisions.")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled.")
    if sys.argv[1:2] == ["worker"]:
        exercise(sys.argv[2])
    else:
        main()
