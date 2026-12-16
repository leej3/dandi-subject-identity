"""Repeat the growing-folder comparison with adjacent, alternating trials."""

from argparse import ArgumentParser
import json
import os
from pathlib import Path
import shutil
from statistics import median
from tempfile import TemporaryDirectory

from measure import AMBIGUOUS, HERE, ROOT, Trial, drop, export, make_sources, sha

STAGES = ("final", "regression")


def check_growth(path):
    data = json.loads(path.read_text())
    assert data["runner"] == sha(HERE / "growth.py")
    for stage in STAGES:
        assert data["inputs"][stage] == sha(HERE / stage / "capture.json")
    by_stage = {stage: [] for stage in STAGES}
    assert len(data["runs"]) == 8
    for i, row in enumerate(data["runs"]):
        assert row["stage"] == STAGES[(i + i // 2) % 2]
        assert row["stat_hits"] == 1326 and row["annex_hits"] == 52
        assert row["earlier_opens"] == row["network"] == row["mock_gets"] == 0
        assert row["additions"] == 52
        by_stage[row["stage"]].append(row["command_ns"] / 1e9)
    for stage, sample in by_stage.items():
        print(
            stage,
            [round(x, 3) for x in sample],
            "median",
            round(median(sample), 3),
            "s",
        )
    print(
        "Median paired difference in seconds",
        round(median(b - a for a, b in zip(*by_stage.values(), strict=True)), 3),
    )


def run(cli, out):
    assert not out.exists()
    for tool in ("git", "git-annex"):
        assert Path(shutil.which(tool)).is_relative_to(ROOT / "experiments/annex/.pixi")
    for key in tuple(os.environ):
        if key.startswith("GIT_"):
            del os.environ[key]
    os.environ.update(
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
        GIT_TERMINAL_PROMPT="0",
        GIT_ALLOW_PROTOCOL="",
    )
    inputs = {s: HERE / s / "capture.json" for s in STAGES}
    data = dict(
        runner=sha(HERE / "growth.py"),
        inputs={k: sha(p) for k, p in inputs.items()},
        runs=[],
    )
    with TemporaryDirectory(dir=HERE, prefix=".work-") as work:
        base = Path(work)
        os.environ.update(HOME=work, TMPDIR=work, XDG_CACHE_HOME=work)
        python = cli.resolve() / ".venv/bin/python"
        for stage, p in inputs.items():
            commit = json.loads(p.read_text())["cli"]
            assert export(cli, commit, base / stage) == commit
        files, versions = make_sources(base, python, base / "regression", 54, False)
        data["versions"] = versions
        order = list(STAGES)
        for _ in range(4):
            for stage in order:
                with TemporaryDirectory(dir=base) as tmp:
                    rows = []
                    trial = Trial(
                        Path(tmp), python, base / stage, files, rows, AMBIGUOUS
                    )
                    links = trial.populate(1)
                    trial.step("cold", "w053")
                    drop(trial.repo, links)
                    rows.clear()
                    trial.step("growth", "w001", iterations=52, retain=True)
                    result = dict(
                        stage=stage,
                        additions=len(rows),
                        earlier_opens=sum(
                            r["payload_opens"] + r["hdf5_opens"] for r in rows
                        ),
                    )
                    for key in (
                        "command_ns",
                        "stat_hits",
                        "annex_hits",
                        "network",
                        "mock_gets",
                    ):
                        result[key] = sum(row[key] for row in rows)
                    print(stage, result["command_ns"] / 1e9, flush=True)
                    data["runs"].append(result)
            order.reverse()
    out.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    check_growth(out)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable Python assertions")
    p = ArgumentParser(description=__doc__)
    p.add_argument("--cli", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    run(args.cli, args.out)
