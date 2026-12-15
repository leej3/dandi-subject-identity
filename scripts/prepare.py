"""Extract non-identifying comparison features from public DANDI drafts."""

from pathlib import Path
import argparse, hashlib, json, re, urllib.request, gzip
from collections import Counter
import ijson

# Adapted from dandi-cli 7ef60307, Copyright 2019-2026 DANDI developers,
# Apache-2.0. Only the filename grammar and subject substitutions are used.
LABEL = r"[^_*\\/<>:|\"'?%@;.]+"
NAME = re.compile(
    rf"sub-{LABEL}(_ses-{LABEL})?(_(tis|slice|cell|desc|probe|obj)-{LABEL})*(_[a-z]+(\+[a-z]+)*)?\.nwb"
)


def plus(s):
    return re.sub(r"[^0-9a-zA-Z+]", "+", s)


def dash(s):
    return re.sub(r"[_*\\/<>:|\"'?%@;,\s.]", "-", s)


def hint(path, dirs):
    if path.count("/") != 1 or any(path.startswith(d) for d in dirs):
        return "outside"
    folder, name = path.split("/")
    if not NAME.fullmatch(name) or folder != name[:-4].split("_")[0]:
        return "outside"
    fields = {}
    for part in name[:-4].split("_"):
        m = re.fullmatch(r"([a-z]+)-(.+)", part)
        if m:
            fields.setdefault(m[1], m[2])
    bad = {k for k, v in fields.items() if plus(v) != v}
    return ("subject" if "sub" in bad else "") + (
        "session" if "ses" in bad else ""
    ) or ("other" if bad else "ok")


def extract(path):
    folders, subjects, keys = {}, {}, {}
    observations = Counter()
    dirs = set()
    paths = []
    count = 0
    with path.open("rb") as handle:
        for a in ijson.items(handle, "item"):
            count += 1
            p = a["path"]
            if p.split("/")[-1] == "dataset_description.json":
                dirs.add(p[: -len("dataset_description.json")])
            if not p.endswith(".nwb"):
                continue
            paths.append(p)
            ids = [
                str(v["identifier"])
                for v in a.get("wasAttributedTo") or []
                if v.get("schemaKey") == "Participant" and v.get("identifier")
            ]
            if len(ids) != 1:
                continue
            s = ids[0]
            f = 0
            match = False
            if p.count("/") == 1 and p.startswith("sub-"):
                label = p.split("/")[0][4:]
                f = folders.setdefault(label, len(folders) + 1)
                match = (
                    plus(label) == plus(s)
                    and dash(label) == dash(s)
                    and label != plus(s)
                )
            observations[
                subjects.setdefault(s, len(subjects)),
                keys.setdefault(plus(s).lower(), len(keys)),
                f,
                int(match),
            ] += 1
    return dict(
        assets=count,
        paths=Counter(hint(p, dirs) for p in paths),
        groups=[[*k, n] for k, n in sorted(observations.items())],
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifests", type=Path, default=Path("scratch/manifests"))
    parser.add_argument(
        "--capture", type=Path, help="API listing for initial capture into scratch"
    )
    args = parser.parse_args()
    args.manifests.mkdir(exist_ok=True, parents=True)
    Path("scratch").mkdir(exist_ok=True)
    if args.capture:
        api = json.loads(args.capture.read_text())
        assert not api["next"] and len(api["results"]) == api["count"]
        index = {
            r["identifier"]: [r["draft_version"]["asset_count"], None]
            for r in api["results"]
        }
    else:
        index = json.loads(Path("data/index.json").read_text())
    out = {}
    for i, (expected, digest) in sorted(index.items()):
        if not re.fullmatch("[0-9]{6}", i):
            raise ValueError(i)
        path = args.manifests / (i + ".json")
        if not path.exists():
            url = f"https://dandiarchive.s3.amazonaws.com/dandisets/{i}/draft/assets.jsonld"
            with urllib.request.urlopen(url, timeout=180) as response:
                path.write_bytes(response.read())
        with path.open("rb") as h:
            sha = hashlib.file_digest(h, "sha256").hexdigest()
        if digest and sha != digest:
            raise ValueError(
                f"{i} manifest changed. Use the archived features for the December analysis."
            )
        index[i][1] = sha
        row = extract(path)
        if row["assets"] != expected:
            raise ValueError(f"{i} count differs")
        out[i] = row
    Path("scratch/index.json").write_text(json.dumps(index, indent=1) + "\n")
    blob = json.dumps(out, separators=(",", ":"), sort_keys=True).encode()
    Path("scratch/features.json.gz").write_bytes(gzip.compress(blob, mtime=0))
    if not args.capture and blob != gzip.decompress(
        Path("data/features.json.gz").read_bytes()
    ):
        raise ValueError("Different extracted features")
    print(len(out), "drafts verified")


if __name__ == "__main__":
    main()
