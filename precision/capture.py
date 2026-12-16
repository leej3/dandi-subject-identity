"""Verify the retained manifests, enrich the frozen tokens and check the CLI validators."""

from argparse import ArgumentParser
from collections import Counter
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

from audit.common import FIXTURE, sha

CLI = "89499b0c30ce25110b466f7b860583a5282d48b5"


def require(test, message):
    if not test:
        raise ValueError(message)


def identifier_state(objects, kind):
    selected = [v for v in objects or () if v.get("schemaKey") == kind]
    if not selected:
        return "absent"
    if len(selected) != 1:
        return "multiple"
    value = selected[0].get("identifier")
    if value is None or (isinstance(value, str) and not value.strip()):
        return "empty"
    return "usable" if isinstance(value, str) else "nonstring"


def beyond_root(path, participant, folders):
    """Describe one out-of-scope path without retaining labels or path strings."""
    from scripts.prepare import plus

    dirs = path.split("/")[:-1]
    candidates = [n for n, d in enumerate(dirs) if d.startswith("sub-") and d[4:]]
    if len(candidates) != 1:
        return ["multiple" if candidates else "none"]
    n = candidates[0]
    key = tuple(dirs[: n + 1])
    label = dirs[n][4:]
    relation = (
        "unknown"
        if not participant
        else (
            "exact"
            if label == participant
            else "normalized"
            if plus(label) == plus(participant)
            else "different"
        )
    )
    return [
        "below-root" if n == 0 else "inside-collection",
        folders.setdefault(key, len(folders) + 1),
        int(label.isascii() and label.isalnum()),
        relation,
    ]


def read_draft(path, expected, draft):
    import ijson
    from audit.prepare import Tokens, extract_asset, hint

    require(sha(path) == expected[1], f"Manifest hash changed in {path.stem}")
    bids, data, nested, folders = set(), [], [], {}
    counts, token = Counter(), Tokens()
    records = draft["records"]
    total = 0
    with path.open("rb") as stream:
        for asset in ijson.items(stream, "item"):
            total += 1
            name = asset["path"]
            if name.rsplit("/", 1)[-1] == "dataset_description.json":
                bids.add(name[: -len("dataset_description.json")])
            if not name.endswith(".nwb"):
                continue
            raw = extract_asset(asset)
            sid, session, root = raw[:3]
            idx = len(data)
            rec = records[idx]
            require(
                [token(v) for v in raw[:5]] == rec[:5] and rec[7] == raw[7],
                f"ID tokens differ in {path.stem} at row {idx}",
            )
            for field, schema, value in (
                ("wasAttributedTo", "Participant", sid),
                ("wasGeneratedBy", "Session", session),
            ):
                state = identifier_state(asset.get(field), schema)
                counts[schema + "_" + state] += 1
                require(
                    bool(value) == (state == "usable"),
                    f"Review metadata at {path.stem} row {idx}",
                )
            if not root:
                nested.append(beyond_root(name, sid, folders))
            data.append([name, sid, session])
    require(
        total == expected[0] and len(data) == len(records),
        f"Count mismatch in {path.stem}",
    )
    for idx, (row, rec) in enumerate(zip(data, records, strict=True)):
        name = row[0]
        status = "bids" if any(name.startswith(d) for d in bids) else hint(name, bids)
        require(status == rec[5], f"Path class changed at {path.stem} row {idx}")
        labels = draft["labels"]
        flags = [
            bool(a and b and labels[a][0] != labels[b][0])
            for a, b in ((rec[0], rec[3]), (rec[1], rec[4]))
        ]
        row.extend([status, *flags])
    return {"metadata": dict(counts), "outside": nested}, data


def worker(source):
    """Run the actual path checks with archive metadata as input, without reading NWBs."""
    sys.path.insert(0, str(source))
    from dandi import organize as org

    require(
        Path(org.__file__).resolve() == source / "dandi/organize.py", "Wrong CLI import"
    )
    root = Path.cwd()
    for line in sys.stdin:
        draft, rows = json.loads(line)
        errors = Counter()
        for idx, (name, subject, session, status, sub_diff, ses_diff) in enumerate(
            rows
        ):
            if status == "bids":
                continue
            path = root / name
            findings = org.validate_organized_path(name, path, root)
            codes = {x.id for x in findings}
            hint = "DANDI.NON_BIDS_LABEL" in codes
            codes.discard("DANDI.NON_BIDS_LABEL")
            require(
                bool(codes) == (status == "outside")
                and hint == (status not in ("outside", "ok")),
                f"CLI layout mismatch in {draft}, row {idx}",
            )
            if codes:
                errors["+".join(sorted(codes))] += 1
                continue
            warnings = org.validate_organized_path_metadata(
                name, dict(subject_id=subject, session_id=session), path, root
            )
            expected = set()
            if sub_diff:
                expected.add("DANDI.METADATA_MISMATCH_SUBJECT_ID")
            if ses_diff:
                expected.add("DANDI.METADATA_MISMATCH_SESSION_ID")
            require(
                {x.id for x in warnings} == expected,
                f"CLI warnings differ in {draft}, row {idx}",
            )
        print(json.dumps(dict(errors)), flush=True)


def run(manifests, cli, output):
    require(not output.exists(), "Choose a new output file")
    index = json.loads(Path("data/index.json").read_bytes())
    require(len(index) == 982, "Wrong snapshot")
    supplement = {}
    Path("scratch").mkdir(exist_ok=True)
    with TemporaryDirectory(dir="scratch") as temp:
        stage = Path(temp).resolve()
        with subprocess.Popen(
            ["git", "-C", cli, "archive", "--format=tar", CLI, "dandi"],
            stdout=subprocess.PIPE,
        ) as git:
            with tarfile.open(fileobj=git.stdout, mode="r|") as t:
                t.extractall(stage, filter="data")
            require(git.wait() == 0, "Could not stage pinned CLI")
        pin = json.loads(Path("regression/revision.json").read_bytes())
        require(
            sha(stage / "dandi/organize.py") == pin["tracked"]["dandi/organize.py"],
            "Unexpected CLI code",
        )
        cmd = [
            "pixi",
            "run",
            "--locked",
            "--manifest-path",
            "experiments/pixi.toml",
            "python",
            "-m",
            "precision.capture",
            "--worker",
            stage,
        ]
        env = dict(
            os.environ,
            DANDI_NO_ET="1",
            DANDI_CACHE="ignore",
            PYTHONDONTWRITEBYTECODE="1",
            XDG_CACHE_HOME=str(stage / "cache"),
            DANDI_LOG_LEVEL="ERROR",
        )
        with subprocess.Popen(
            cmd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
        ) as proc:
            with gzip.open(FIXTURE) as stream:
                for num, ((i, draft), expected) in enumerate(
                    zip(map(json.loads, stream), sorted(index), strict=True), 1
                ):
                    require(i == expected, "Draft membership mismatch")
                    summary, rows = read_draft(
                        manifests / (i + ".json"), index[i], draft
                    )
                    if rows:
                        print(
                            json.dumps([i, rows], separators=(",", ":")),
                            file=proc.stdin,
                            flush=True,
                        )
                        summary["errors"] = json.loads(proc.stdout.readline())
                        supplement[i] = summary
                    if num % 200 == 0:
                        print(num, "drafts checked", flush=True)
            proc.stdin.close()
            require(proc.wait() == 0, "CLI validation failed")
    obj = dict(
        cli=CLI, index=sha("data/index.json"), fixture=sha(FIXTURE), drafts=supplement
    )
    with (
        output.open("xb") as f,
        gzip.GzipFile(filename="", mode="wb", fileobj=f, mtime=0) as zipped,
    ):
        zipped.write(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode())
    print(len(index), "drafts checked,", len(supplement), "with NWBs,", sha(output))


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--worker", type=Path, help="internal validator")
    p.add_argument("--manifests", type=Path)
    p.add_argument("--cli", type=Path)
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    if args.worker:
        worker(args.worker)
    elif args.manifests and args.cli and args.output:
        run(args.manifests, args.cli, args.output)
    else:
        p.error("Supply --manifests, --cli and a fresh --output")
