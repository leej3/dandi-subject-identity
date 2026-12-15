"""Exercise the revised command with mixtures of cached, readable and dropped files."""

import argparse
import csv
import json
import logging
from pathlib import Path
from importlib.metadata import version as package_version
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import sleep
from unittest.mock import patch

from experiments import support
from followup.pin import stage, verify

SIZES = (5, 43, 100)
SUBJECT = "A_B"


def fixtures(base):
    from .archive.fixtures import Case, SHA, prepare

    inputs = {}
    prior = []
    for i in range(max(SIZES)):
        path = base / f"source-{i}.nwb"
        support.make(path, SUBJECT, str(i))
        inputs[path.name] = support.digest(path)
        prior.append(
            dict(
                path=f"sub-A+B/sub-A+B_ses-{i}.nwb",
                contentSize=path.stat().st_size,
                digest={SHA: inputs[path.name]},
                wasAttributedTo=[dict(schemaKey="Participant", identifier=SUBJECT)],
            )
        )
    cases = [
        Case("mixed", "000000", prior[4:5], SUBJECT),
        *(Case(f"dropped-{n}", "000000", prior[:n], SUBJECT) for n in SIZES),
    ]
    version = prepare(base, cases)
    for i in range(4):
        shutil.copyfile(base / f"source-{i}.nwb", base / "mixed" / prior[i]["path"])
    incoming = base / "incoming.nwb"
    support.make(incoming, SUBJECT, "next")
    inputs[incoming.name] = support.digest(incoming)
    sleep(0.05)
    return cases, inputs, version


def trial(base, case, mode):
    from dandi.metadata.nwb import get_metadata
    from dandi.pynwb_utils import metadata_cache
    from .archive.observe import mock
    from .archive.run import snapshot
    from .timing.worker import invoke

    root = base / case.name
    source = base / "incoming.nwb"
    uid = support.digest(source)
    earlier = snapshot(root)
    absent = {a["path"]: a for a in case.assets}
    readable = sorted(root / p for p in earlier if (root / p).is_file())
    assert len(earlier) == len(readable) + len(absent)
    assert all((root / p).is_symlink() and not (root / p).exists() for p in absent)
    assert Path(metadata_cache._memory.location).is_relative_to(base)
    metadata_cache.clear()
    for path in readable[:2]:
        assert get_metadata(path)["subject_id"] == SUBJECT
    with patch("dandi.metadata.nwb.get_metadata", get_metadata.__wrapped__):
        assert [support.peek(p) is not None for p in readable] == [
            True,
            True,
            False,
            False,
        ][: len(readable)]
    requests = []
    conflict = {"first-conflict": 1, "last-conflict": len(absent)}.get(mode)

    def respond(url, **kwargs):
        p = kwargs["params"]["path"]
        requests.append(p)
        assert (
            url
            == "https://api.dandiarchive.org/api/dandisets/000000/versions/draft/assets/"
        )
        assert p in absent and kwargs["params"]["metadata"] == "true"
        return mock("conflict" if len(requests) == conflict else "positive", absent[p])

    job = dict(
        action="click",
        arm="disabled" if mode == "off" else "enabled",
        tree=root,
        incoming=source,
        label="A+B",
        prior=len(earlier),
        cache="prepared",
    )
    with patch("requests.get", respond):
        metrics = invoke(job)
    assert len(requests) == len(set(requests)) and set(requests) <= absent.keys()
    after = snapshot(root)
    assert earlier.items() <= after.items() and support.digest(source) == uid
    assert all(not (root / p).exists() for p in absent)
    new = set(after) - set(earlier)
    assert len(new) == int(mode == "match")
    if new:
        (path,) = new
        assert path == Path("sub-A+B/sub-A+B_ses-next.nwb") and after[path] == uid
        (root / path).unlink()
    assert snapshot(root) == earlier
    return dict(
        folder=case.name,
        mode=mode,
        priors=len(earlier),
        dropped=len(absent),
        cache_hits=metrics["hits"],
        local_reads=metrics["misses"],
        opens=metrics["opens"],
        hdf5=metrics["hdf5"],
        mock_gets=len(requests),
        network=metrics["network"],
        exit=metrics["exit"],
        added=len(new),
        preserved=1,
    )


def run(base, out):
    from .timing.worker import audit, observe

    sys.addaudithook(audit)
    logging.disable(logging.CRITICAL)
    observe()
    cases, inputs, annex = fixtures(base)
    rows = []
    for case in cases:
        for mode in ("off", "match", "first-conflict", "last-conflict"):
            if mode == "last-conflict" and len(case.assets) == 1:
                continue
            row = trial(base, case, mode)
            rows.append(row)
            print(row, flush=True)
    with (out / "trials.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return dict(
        fixtures=inputs,
        git_annex=annex,
        python=sys.version.split()[0],
        environment={
            k: package_version(k)
            for k in ("pynwb", "h5py", "requests", "click", "fscacher", "joblib")
        },
    )


def report(path):
    with path.open(newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == len({(r["folder"], r["mode"]) for r in rows}) == 15
    assert {int(r["priors"]) for r in rows} == set(SIZES)
    lines = [
        "# How many lookups does a dropped folder need?",
        "",
        "With `--archive-lookup`, the revised CLI reused a five-recording folder with two verified cache hits, two local metadata reads and one simulated archive response.",
        "It refused the addition when we omitted the flag or supplied a conflicting response.",
        "All earlier files and link targets stayed unchanged.",
        "",
        "| Folder | Archive test | Cache hits | Local reads | Simulated GETs | Exit | Added |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in rows:
        mode = row["mode"]
        n = int(row["dropped"])
        assert (
            int(row["mock_gets"])
            == {"off": 0, "match": n, "first-conflict": 1, "last-conflict": n}[mode]
        )
        assert int(row["added"]) == int(mode == "match") and int(row["exit"]) == int(
            mode != "match"
        )
        assert int(row["network"]) == 0 and int(row["preserved"]) == 1
        if mode == "match":
            assert (
                int(row["cache_hits"])
                == int(row["local_reads"])
                == (2 if row["folder"] == "mixed" else 0)
            )
        lines.append(
            "| "
            + " | ".join(
                row[k]
                for k in (
                    "folder",
                    "mode",
                    "cache_hits",
                    "local_reads",
                    "mock_gets",
                    "exit",
                    "added",
                )
            )
            + " |"
        )
    lines += [
        "",
        "With every recording dropped, the command issued one GET per file until it reached a mismatch or checked every recording.",
        "The conflict controls change the participant on the first or last request, independent of path order.",
        "The mixed folder has only one dropped file.",
        "On refusal, the number of local reads can vary with the order in which the CLI checks paths.",
        "",
        "Each row represents one invocation using an ambiguous subject label, a fresh session, copy mode and one worker.",
        "We cleared the isolated cache before each invocation, then primed two organized paths for the mixed case only.",
        "We counted a metadata call as a hit only when it did not open the earlier NWB file.",
        "The [raw counts](trials.csv) distinguish metadata reads from repeated file opens.",
        "We compared the digest and placement of each successful copy and checked all earlier file digests and link targets after every call.",
        "",
        "We used temporary private git-annex repositories and generated dropped links from SHA-256 digests of synthetic NWB files.",
        "The CLI exercised its real metadata cache and local reader while the test supplied synthetic HTTP responses.",
        "A socket guard prevented network access.",
        "These counts describe the selected cases and cannot estimate network latency or the frequency of dropped files.",
        "",
        "## Reproduce from the audit root",
        "",
        "The [runner](../../mixed.py) uses the local pinned CLI checkout.",
        "The offline verification command checks the saved outcomes, hashes and report without importing that checkout.",
        "",
        "```sh",
        'pixi run --locked --manifest-path experiments/pixi.toml python -m followup.mixed --cli "$CLI" --out scratch/mixed',
        "pixi run --locked python -m followup.mixed --verify --out followup/results/mixed",
        "```",
    ]
    return "\n".join(lines) + "\n"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cli", type=Path)
    p.add_argument("--out", type=Path, default=support.SCRATCH / "mixed")
    p.add_argument("--verify", action="store_true")
    p.add_argument("--worker", type=Path, help=argparse.SUPPRESS)
    args = p.parse_args()
    if not __debug__:
        p.error("Enable assertions")
    out = args.out
    if args.verify:
        meta = json.loads((out / "provenance.json").read_bytes())
        for key, h in meta["inputs"].items():
            assert support.digest(Path(key)) == h, key
        for key, h in meta["outputs"].items():
            assert support.digest(out / key) == h, key
        assert report(out / "trials.csv") == (out / "README.md").read_text()
        print("Verified all 15 mixed and fully dropped trials")
        return
    if args.worker:
        result = run(args.worker, out)
        (args.worker / "meta.json").write_text(json.dumps(result))
        return
    if not args.cli:
        p.error("Supply --cli")
    out.mkdir(parents=True, exist_ok=True)
    source = stage(args.cli)["proposal"]
    with TemporaryDirectory(dir=support.SCRATCH) as tmp:
        base = Path(tmp)
        env = support.isolate(base / "home")
        env["PYTHONPATH"] = str(source)
        subprocess.run(
            [sys.executable, "-m", "followup.mixed", "--worker", base, "--out", out],
            check=True,
            env=env,
        )
        meta = json.loads((base / "meta.json").read_bytes())
    (out / "README.md").write_text(report(out / "trials.csv"))
    inputs = [
        "followup/mixed.py",
        "followup/pin.py",
        "followup/timing/worker.py",
        "experiments/support.py",
        "experiments/pixi.lock",
        "experiments/pixi.toml",
        "experiments/annex/pixi.lock",
        "experiments/annex/pixi.toml",
        "lookup/acquire.py",
        "lookup/provenance.py",
        *(
            "followup/archive/" + name + ".py"
            for name in ("annex", "fixtures", "observe", "run")
        ),
    ]
    meta.update(
        command="pixi run --locked --manifest-path experiments/pixi.toml python -m followup.mixed --cli CLI --out OUT",
        seed=0,
        sizes=SIZES,
        flags=["-J 1", "-f copy", "--required-field=session_id"],
        baseline="72b3188abaeb2a2700b52585c76a557abb80e42d",
        pin=verify(args.cli),
        inputs={k: support.digest(Path(k)) for k in inputs},
        outputs={k: support.digest(out / k) for k in ("trials.csv", "README.md")},
    )
    (out / "provenance.json").write_text(
        json.dumps(meta, sort_keys=True, indent=2) + "\n"
    )


if __name__ == "__main__":
    main()
