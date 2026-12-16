"""Recheck the workflow inputs with the CLI's archive reader and rerun placement."""

from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from audit.common import record, sha
from experiments.support import isolate
from final_audit.annex.measure import export
from final_audit.inventory_workflows import run as workflows
from .census import HERE, PAIRS
from .run import CLI
from .snapshot import inventory, relevant


def check_ids(source):
    from final_audit.workflows.worker import deny_network

    sys.addaudithook(deny_network)
    from dandi.support import organize as reader

    assert Path(reader.__file__).resolve() == source / "dandi/support/organize.py"
    counts = Counter()
    for line in sys.stdin:
        md, subject, session = json.loads(line)
        result = reader.draft_identity(md)
        counts["direct"] += 1
        for key, value in (("subject_id", subject), ("session_id", session)):
            counts[key + "_disagreements"] += (result.get(key) or "") != (value or "")
        counts.update(result.keys())
    print(json.dumps(counts))


def run(cli, manifests, out):
    from regression.manifest import stream

    original = stream.extract_asset
    with TemporaryDirectory(dir=HERE) as tmp:
        base = Path(tmp).resolve()
        src = base / "reader"
        assert export(cli, CLI, src) == CLI
        env = dict(isolate(base / "home"), PYTHONPATH=str(src), DANDI_NO_ET="1")
        with subprocess.Popen(
            [
                cli / ".venv/bin/python",
                "-B",
                "-m",
                "final_audit.manifest.replay",
                "--reader",
                src,
            ],
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        ) as proc:

            def project(asset):
                # stream.reconstruct verifies every draft hash and token.
                # Use the same fields the adapter saves for direct recordings.
                path = asset["path"]
                if not relevant(path):
                    return original(asset)
                md = inventory([asset])[path]
                row = original(md)
                proc.stdin.write(json.dumps([md, *row[:2]], default=str) + "\n")
                return row

            with (
                patch.object(workflows, "REVISION", CLI),
                patch.object(stream, "extract_asset", project),
            ):
                workflows.run(cli, manifests, base / "results")
                workflows.verify(base / "results")
            proc.stdin.close()
            counts = json.loads(proc.stdout.read())
            assert proc.wait() == 0
        assert (base / "results/paired.csv").read_bytes() == PAIRS.read_bytes()
        stats = json.loads((base / "results/provenance.json").read_bytes())
        code = stats["parameters"]["code"]
        code["support/organize.py"] = sha(src / "dandi/support/organize.py")
    out.mkdir(parents=True)
    record(
        out,
        "python -m final_audit.manifest.replay --cli CLI --manifests DIR --out OUT",
        [*workflows.base.INPUTS, workflows.CONTROL, PAIRS],
        [],
        [
            *workflows.base.SOURCES,
            workflows.HERE / "run.py",
            HERE / "run.py",
            HERE / "census.py",
            HERE / "snapshot.py",
            HERE / "replay.py",
            "final_audit/annex/measure.py",
        ],
        cli=CLI,
        code=code,
        counts=counts,
        paired_sha256=stats["outputs"]["paired.csv"],
    )


def verify(out):
    saved = json.loads((out / "provenance.json").read_bytes())
    for group in ("inputs", "implementation"):
        for name, digest in saved[group].items():
            assert sha(name) == digest, name
    p = saved["parameters"]
    assert p["cli"] == CLI and p["paired_sha256"] == sha(PAIRS)
    assert p["counts"]["direct"] == 235581
    assert (
        not p["counts"]["subject_id_disagreements"]
        and not p["counts"]["session_id_disagreements"]
    )
    print("Verified the archive reader and all four paired workflows.", p["counts"])


if __name__ == "__main__":
    a = ArgumentParser(description=__doc__)
    for key in ("cli", "manifests", "reader"):
        a.add_argument("--" + key, type=Path)
    a.add_argument("--out", type=Path, default=HERE / "replay")
    args = a.parse_args()
    if not __debug__:
        a.error("Enable assertions")
    if args.reader:
        check_ids(args.reader)
    else:
        if args.cli or args.manifests:
            if not (args.cli and args.manifests) or args.out.exists():
                a.error("Supply a CLI, manifests and a fresh output directory")
            run(args.cli.resolve(), args.manifests, args.out)
        verify(args.out)
