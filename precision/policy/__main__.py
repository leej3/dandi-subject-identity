"""Replay one hypothetical matching-label arrival per disagreeing plain folder."""

import argparse
from collections import Counter, defaultdict
import csv
import gzip
import io
import json
import logging
from pathlib import Path
import re
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

from audit.common import FIXTURE, record, sha, write_csv
from experiments.support import RELEASE, isolate

HERE = Path("precision/policy")
REVISED = "89499b0c30ce25110b466f7b860583a5282d48b5"
OLD = Path("results/new-subjects/paired.csv")
SOURCE = {
    "release": "ea1e824cc2aa8a6d80ce5fb25a965698aff1df26b41c6441de7551de57597663",
    "revised": json.loads(Path("regression/revision.json").read_bytes())["tracked"][
        "dandi/organize.py"
    ],
}
MODES = ("required-session", "default")
COLUMNS = (
    "dandiset literal_id occupants naming release no_ids readable "
    "calls_no_ids calls_readable folders files"
)


def cases(draft, names=None):
    """Include all direct alphanumeric folders with at least one different ID."""
    rows = draft["records"]
    ids = {r[0] for r in rows if r[0]}
    by_folder = defaultdict(list)
    for subject, _, folder, *_ in rows:
        if folder:
            by_folder[folder].append(subject)
    for folder, files in sorted(by_folder.items()):
        normalized, _, _, has_plus = draft["labels"][folder]
        plain = normalized == folder and not has_plus
        if names:
            assert plain == bool(re.fullmatch("[a-zA-Z0-9]+", names[folder]))
        people = set(files) - {0}
        if not plain or not people - {folder}:
            continue
        location = (
            "here" if folder in people else "elsewhere" if folder in ids else "absent"
        )
        yield folder, location, "multiple" if len(people) > 1 else "single", len(files)


def worker(arm):
    """Use an isolated CLI import. Keep filenames and identifier strings in memory."""

    def deny_network(event, args):
        if event in ("socket.connect", "socket.getaddrinfo", "socket.sendto"):
            raise RuntimeError("Unexpected network request")

    sys.addaudithook(deny_network)
    logging.disable(logging.CRITICAL)
    from dandi import organize as org

    assert sha(org.__file__) == SOURCE[arm]
    if arm == "release":
        import dandi

        assert dandi.__version__ == "0.85.0"
        assert RELEASE in Path(dandi.__file__).with_name("_version.py").read_text()

    for line in sys.stdin:
        draft, names, files, folders = json.loads(line)
        rows = draft["records"]
        existing = defaultdict(dict)
        paths = {}
        for key in draft["roots"]:
            existing["sub", None][names[key]] = set()
        for key, (row, filename) in enumerate(zip(rows, files, strict=True)):
            if not row[2]:
                continue
            sub = names[row[2]]
            path = Path("sub-" + sub, filename)
            assert path not in paths
            paths[path] = key
            if arm == "revised":
                org._register_recording(existing, sub, path)

        for folder in folders:
            label = names[folder]
            incoming = dict(
                path="incoming.nwb",
                subject_id=label,
                session_id=names[draft["sessions"][0]],
            )
            for mode in MODES:
                required = ["session_id"] if mode == "required-session" else []
                for evidence in ["none", "readable"] if arm == "revised" else ["none"]:
                    calls = []

                    def lookup(path):
                        calls.append(path)
                        if evidence == "none":
                            return {}
                        sid, ses, *_ = rows[paths[path]]
                        return dict(subject_id=names[sid], session_id=names[ses])

                    opts = {}
                    if arm == "revised":
                        opts.update(existing_labels=existing, lookup=lookup)
                    try:
                        (item,) = org.create_unique_filenames_from_metadata(
                            [incoming], required_fields=required, **opts
                        )
                    except org.OrganizeImpossibleError:
                        result = "refused"
                    else:
                        target = Path(item["dandi_path"])
                        assert target.parent == Path("sub-" + label)
                        result = "occupied-filename" if target in paths else "available"
                    print(result, len(calls))


def capture(args):
    from regression.manifest.stream import reconstruct

    payload, trials = [], []
    for i, draft, names, files in reconstruct(args.manifests):
        selected = list(cases(draft, names))
        if selected:
            payload.append(json.dumps([draft, names, files, [r[0] for r in selected]]))
            for _, where, mix, count in selected:
                trials.extend((i, where, mix, mode, count) for mode in MODES)

    python = subprocess.check_output(
        [
            "pixi",
            "run",
            "--locked",
            "--manifest-path",
            "experiments/pixi.toml",
            "python",
            "-c",
            "import sys; print(sys.executable)",
        ],
        text=True,
    ).strip()
    with TemporaryDirectory(dir=HERE) as tmp:
        base = Path(tmp).resolve()
        archive = subprocess.check_output(
            ["git", "-C", args.cli, "archive", "--format=tar", REVISED, "dandi"]
        )
        with tarfile.open(fileobj=io.BytesIO(archive)) as tf:
            tf.extractall(base / "source", filter="data")

        def run(arm):
            env = isolate(base / arm)
            env.update(
                DANDI_NO_ET="1",
                PYTHONPATH=str(base / "source") if arm == "revised" else "",
            )
            result = subprocess.check_output(
                [python, "-m", "precision.policy", "--worker", arm],
                env=env,
                input="\n".join(payload),
                text=True,
            )
            return [s.split() for s in result.splitlines()]

        released = run("release")
        revised = run("revised")

    folders, files = Counter(), Counter()
    for trial, (old, n), (none, a), (readable, b) in zip(
        trials, released, revised[::2], revised[1::2], strict=True
    ):
        assert n == "0"
        key = (*trial[:-1], old, none, readable, a, b)
        folders[key] += 1
        files[key] += trial[-1]
    out = args.out
    out.mkdir(parents=True)
    table = out / "placements.csv"
    write_csv(table, COLUMNS, [(*k, v, files[k]) for k, v in sorted(folders.items())])
    record(
        out,
        "python -m precision.policy --cli CLI --manifests DIR --out OUT",
        [FIXTURE, "data/index.json", OLD, "regression/revision.json"],
        [table],
        [
            HERE / "__main__.py",
            "regression/manifest/stream.py",
            "experiments/support.py",
            "experiments/pixi.toml",
            "experiments/pixi.lock",
            "audit/prepare.py",
            "scripts/prepare.py",
        ],
        release=RELEASE,
        revised=REVISED,
        organize=SOURCE,
        naming=MODES,
    )


def verify(out):
    """Check recorded decisions against the full frozen token inventory."""
    proof = json.loads((out / "provenance.json").read_bytes())
    for name in ("inputs", "implementation", "outputs"):
        for path, digest in proof[name].items():
            assert sha(out / path if name == "outputs" else path) == digest, path
    assert proof["parameters"]["organize"] == SOURCE
    expected, files = Counter(), Counter()
    with gzip.open(FIXTURE) as stream:
        for i, draft in map(json.loads, stream):
            for _, where, mix, count in cases(draft):
                expected[i, where, mix] += 1
                files[i, where, mix] += count
    with OLD.open() as f:
        prior = Counter()
        for row in csv.DictReader(f):
            if row["scenario"] == "plain-first" and row["order"] == "primary":
                assert row["release"] == row["complete"] == "grouped"
                assert row["check_all"] == "refused"
                prior[row["dandiset"]] += int(row["trials"])
    with (out / "placements.csv").open() as f:
        rows = list(csv.DictReader(f))
    for mode in MODES:
        actual, counts, status, absent = Counter(), Counter(), Counter(), Counter()
        for r in rows:
            if r["naming"] != mode:
                continue
            n = int(r["folders"])
            k = r["dandiset"], r["literal_id"], r["occupants"]
            actual[k] += n
            counts[k] += int(r["files"])
            if k[1] == "absent":
                absent[k[0]] += n
            assert r["release"] == r["no_ids"] == r["readable"]
            assert r["calls_no_ids"] == r["calls_readable"] == "0"
            status[r["release"]] += n
        assert actual == expected and files == counts and prior == absent
        if mode == "required-session":
            assert status["available"] == sum(expected.values())
        print(mode, dict(status), sum(counts.values()), "earlier NWBs")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--cli", type=Path)
    p.add_argument("--manifests", type=Path)
    p.add_argument("--out", default=HERE / "results", type=Path)
    p.add_argument("--verify", action="store_true")
    p.add_argument("--worker", choices=SOURCE, help=argparse.SUPPRESS)
    args = p.parse_args()
    if not __debug__:
        p.error("Enable assertions")
    if args.worker:
        worker(args.worker)
    else:
        if not args.verify:
            if not args.cli or not args.manifests or args.out.exists():
                p.error("Supply --cli, --manifests and an unused --out")
            capture(args)
        verify(args.out)
