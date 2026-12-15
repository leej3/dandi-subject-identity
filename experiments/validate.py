"""Validate synthetic fixtures against three source controls in fresh processes."""

import argparse
import csv
import importlib.metadata
import json
import platform
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from cases import CASES
from support import (
    BASE,
    DIFF,
    ORGANIZE,
    RELEASE,
    ROOT,
    SCRATCH,
    UNTRACKED,
    digest,
    isolate,
    stage,
)


def run(sources, work, names):
    def launch(role, policy):
        env = isolate(work / ("release" if role == "transfer" else policy) / "home")
        env["PYTHONPATH"] = str(sources[policy])
        subprocess.run(
            [sys.executable, "experiments/worker.py", role, policy, work, *names],
            env=env,
            cwd=ROOT,
            check=True,
        )

    launch("make", "release")
    rows = {"cli": [], "cache": [], "defaults": []}
    sensitive = not (work / "FIXTURES").exists()
    errors = []
    for index, policy in enumerate(sources):
        parent = work / policy
        parent.mkdir(exist_ok=True)
        launch("cli", policy)
        version = subprocess.check_output(
            [
                "pixi",
                "run",
                "--locked",
                "--manifest-path",
                "experiments/annex/pixi.toml",
                "missing",
                parent / "annex-none",
                work / "fixtures/old.nwb",
            ],
            text=True,
            cwd=ROOT,
        ).strip()
        launch("probe", policy)
        for key in rows:
            rows[key].extend(json.loads((parent / f"{key}.json").read_text()))
        for record in rows["cli"]:
            if record["policy"] != policy:
                continue
            name = record["case"]
            expected = CASES[name].expected[index]
            if not sensitive and name in ("case", "case-batch") and policy == "release":
                expected = expected.replace("mice", "Mice")
            if record["placement"] != expected:
                errors.append((name, policy, expected, record["placement"]))
    launch("transfer", "proposal")
    rows["cache"].extend(json.loads((work / "proposal/transfer.json").read_text()))
    if errors:
        raise ValueError(
            f"Unexpected placements (case, policy, expected, actual): {errors}"
        )
    inputs = {
        str(p.relative_to(work)): digest(p)
        for p in sorted((work / "fixtures").rglob("*.nwb"))
    }
    tokens = {k: json.loads((work / k / "version.json").read_text()) for k in sources}
    return rows, inputs, version, sensitive, tokens


def main():
    if not __debug__:
        raise RuntimeError("Enable Python assertions for the CLI trials")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--cli", type=Path, required=True, help="Pinned local proposal checkout"
    )
    parser.add_argument("--case", action="append", choices=CASES)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    names = list(dict.fromkeys(args.case or CASES))
    out = args.out or ROOT / (
        "scratch/cli-subset" if args.case else "results/experiments"
    )
    sources = stage(args.cli.resolve())
    with TemporaryDirectory(dir=SCRATCH) as tmp:
        rows, inputs, version, sensitive, tokens = run(sources, Path(tmp), names)
    out.mkdir(parents=True, exist_ok=True)
    outputs = {}
    for key, table in rows.items():
        path = out / f"{key}.csv"
        with path.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=table[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(table)
        outputs[path.name] = digest(path)
        print(f"{len(table)} trials passed in {path.name}")
    source_files = [
        p
        for name in ("experiments", "experiments/annex")
        for p in (ROOT / name).iterdir()
        if p.suffix in (".py", ".toml", ".lock") and p.name != "check.py"
    ]
    meta = {
        "command": "pixi run --locked validate-cli --cli <pinned-checkout>"
        + "".join(" --case " + case for case in args.case or [])
        + (" --out <output>" if args.out else ""),
        "version_tokens": tokens,
        "refs": json.loads((ROOT / "experiments/revisions.json").read_text()),
        "cases": names,
        "modes": ["copy", "move", "symlink", "hardlink", "auto"],
        "baseline_revision": "72b3188abaeb2a2700b52585c76a557abb80e42d",
        "session_omitted": "defaults.csv",
        "session_required": True,
        "jobs": 1,
        "seed": None,
        "fixtures": "Shared synthetic inputs. PyNWB assigns fresh object UUIDs.",
        "release_revision": RELEASE,
        "pr": BASE,
        "proposal_base": BASE,
        "diff_command": "git diff --no-ext-diff --binary --full-index HEAD",
        "diff_sha256": DIFF,
        "untracked_sha256": UNTRACKED,
        "proposal_organize_sha256": ORGANIZE,
        "cli_sha256": {k: digest(p / "dandi/organize.py") for k, p in sources.items()},
        "code_sha256": {
            str(p.relative_to(ROOT)): digest(p)
            for p in sorted(
                source_files
                + [ROOT / "lookup/__init__.py", ROOT / "experiments/revisions.json"]
            )
        },
        "environment": {
            d: importlib.metadata.version(d)
            for d in ("dandi", "h5py", "pynwb", "hdmf", "click", "fscacher", "joblib")
        },
        "python": platform.python_version(),
        "os": platform.system(),
        "cpu": platform.machine(),
        "pixi": subprocess.check_output(["pixi", "--version"], text=True).strip(),
        "git-annex": version,
        "case_sensitive": sensitive,
        "input_sha256": inputs,
        "output_sha256": outputs,
    }
    (out / "provenance.json").write_text(
        json.dumps(meta, indent=2, sort_keys=True) + "\n"
    )


if __name__ == "__main__":
    main()
