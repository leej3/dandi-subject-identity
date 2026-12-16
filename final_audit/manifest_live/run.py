"""Compare the public JSON-LD snapshot with draft 001203. Offline by default."""

from argparse import ArgumentParser
from collections import Counter
from datetime import datetime
from email.utils import parsedate_to_datetime
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re

from .fetch import API, S3, acquire, listing, subject_glob

HERE = Path(__file__).parent
SAVED = HERE / "results.json"
FIELDS = (
    "path",
    "identifier",
    "contentSize",
    "digest",
    "wasAttributedTo",
    "wasGeneratedBy",
    "wasDerivedFrom",
)
PROJECTION = ("path", "asset_id", "size")
SOURCE = ("fetch.py", "run.py")
MISSING = object()


def digest(data):
    return sha256(data).hexdigest()


def signature(records, fields):
    """Ignore list order between assets and retain field presence within each record."""
    values = [
        {k: records[path][k] for k in fields if k in records[path]}
        for path in sorted(records)
    ]
    return digest(json.dumps(values, sort_keys=True, separators=(",", ":")).encode())


def index(records):
    result = {}
    for row in records:
        path = row["path"]
        if not isinstance(path, str) or not path or path in result:
            raise ValueError("Missing or duplicate path")
        result[path] = row
    return result


def page(data):
    rows = data["results"]
    if (
        data["next"] is not None
        or data["previous"] is not None
        or len(rows) != data["count"]
    ):
        raise ValueError("Incomplete result set")
    return index(rows)


def differences(a, b):
    return dict(
        Counter(
            key
            for path in a.keys() & b.keys()
            for key in a[path].keys() | b[path].keys()
            if a[path].get(key, MISSING) != b[path].get(key, MISSING)
        )
    )


def usable(md, key, kind):
    records = [item for item in md.get(key, []) if item.get("schemaKey") == kind]
    return len(records) == 1 and bool((records[0].get("identifier") or "").strip())


def summarize(data, headers):
    manifest = index(data["manifest"])
    full = page(data["complete"])
    meta = {p: asset["metadata"] for p, asset in full.items()}
    short = page(data["minimal"])
    scope = page(data["subject"])
    scope_short = page(data["subject_minimal"])
    pattern = re.escape(subject_glob(full.values())).replace(r"\*", ".*")
    hits = {p: row for p, row in full.items() if re.fullmatch(pattern, p, re.I)}
    nwbs = {
        p: row
        for p, row in manifest.items()
        if re.fullmatch(r"sub-[^/]+/[^/]+[.]nwb", p)
    }
    modified = parsedate_to_datetime(headers["manifest"]["headers"]["last-modified"])
    info = data["info"]
    translated = {
        p: dict(path=p, asset_id=md["identifier"], size=md["contentSize"])
        for p, md in manifest.items()
    }
    return dict(
        manifest_rows=len(manifest),
        unique_asset_ids=len({md["identifier"] for md in manifest.values()}),
        api_rows=len(full),
        metadata_paths_disagree=sum(p != md["path"] for p, md in meta.items()),
        api_only=len(full.keys() - manifest.keys()),
        manifest_only=len(manifest.keys() - full.keys()),
        manifest_metadata_hash=signature(manifest, FIELDS),
        api_metadata_hash=signature(meta, FIELDS),
        metadata_differences=differences(manifest, meta),
        api_fields_absent_from_manifest=dict(
            Counter(
                key
                for p in full.keys() & manifest.keys()
                for key in meta[p].keys() - manifest[p].keys()
            )
        ),
        manifest_path_id_size_hash=signature(translated, PROJECTION),
        minimal_path_id_size_hash=signature(short, PROJECTION),
        api_path_id_size_hash=signature(full, PROJECTION),
        minimal_rows=len(short),
        scoped_rows=len(scope),
        scoped_minimal_rows=len(scope_short),
        scope_matches_all=hits == scope,
        scoped_minimal_matches=scope_short
        == {
            p: {k: v for k, v in row.items() if k != "metadata"}
            for p, row in scope.items()
        },
        minimal_matches=short
        == {
            p: {k: v for k, v in row.items() if k != "metadata"}
            for p, row in full.items()
        },
        nwb_rows=len(nwbs),
        subject_folders=len({p.split("/")[0] for p in nwbs}),
        participant_ids=sum(
            usable(md, "wasAttributedTo", "Participant") for md in nwbs.values()
        ),
        session_records=sum(
            any(
                record.get("schemaKey") == "Session"
                for record in md.get("wasGeneratedBy", [])
            )
            for md in nwbs.values()
        ),
        session_ids=sum(
            usable(md, "wasGeneratedBy", "Session") for md in nwbs.values()
        ),
        available_fields={k: sum(k in md for md in manifest.values()) for k in FIELDS},
        unique_sha256=len({md["digest"]["dandi:sha2-256"] for md in manifest.values()}),
        checksums=dict(
            Counter(key for md in manifest.values() for key in md["digest"])
        ),
        asset_rows_modified_after_object=sum(
            datetime.fromisoformat(row["modified"]) > modified for row in full.values()
        ),
        version_modified=info["modified"],
        version_asset_count=info["asset_count"],
        advertised_manifest=info["metadata"]["manifestLocation"],
    )


def read_capture(directory):
    """Check compressed and decompressed bodies before comparing JSON."""
    data = {}
    headers = {}
    urls = {
        "manifest": S3,
        "complete": listing(),
        "conditional": S3,
        "minimal": listing(False),
        "info": API + "info/",
    }
    for name in (
        "manifest",
        "complete",
        "conditional",
        "subject",
        "subject_minimal",
        "minimal",
        "info",
    ):
        stats = json.loads((directory / f"{name}.headers.json").read_bytes())
        if name.startswith("subject"):
            urls[name] = listing(
                name == "subject", glob=subject_glob(data["complete"]["results"])
            )
        if stats.pop("url") != urls[name]:
            raise ValueError(f"Unexpected URL for {name}")
        path = directory / f"{name}.json"
        decoded = path.read_bytes() if stats["status"] == 200 else b""
        if stats["headers"].get("content-encoding") == "gzip":
            body = path.with_suffix(".json.gz").read_bytes()
            assert gzip.decompress(body) == decoded
        else:
            body = decoded
        assert (
            len(body) == stats["bytes_received"]
            and digest(body) == stats["body_sha256"]
        )
        assert (
            len(decoded) == stats["decoded_bytes"]
            and digest(decoded) == stats["decoded_sha256"]
        )
        if name == "manifest":
            stats["gzip_level6_local_bytes"] = len(
                gzip.compress(decoded, compresslevel=6, mtime=0)
            )
        headers[name] = stats
        if decoded:
            data[name] = json.loads(decoded)
    return dict(
        comparison=summarize(data, headers),
        requests=headers,
        code={p: digest((HERE / p).read_bytes()) for p in SOURCE},
    )


def verify(saved):
    data = json.loads(saved.read_bytes())
    assert data["code"] == {p: digest((HERE / p).read_bytes()) for p in SOURCE}
    calls = data["requests"]
    assert len(calls) == 7
    etag = calls["manifest"]["headers"]["etag"]
    assert calls["conditional"]["sent_if_none_match"] == etag
    for name, stats in calls.items():
        assert stats["elapsed_ns"] >= stats["time_to_headers_ns"] > 0
        if name == "conditional" and stats["status"] == 304:
            assert stats["bytes_received"] == stats["decoded_bytes"] == 0
            assert stats["headers"]["etag"] == etag
        else:
            assert stats["status"] == 200
            if "content-length" in stats["headers"]:
                assert stats["bytes_received"] == int(
                    stats["headers"]["content-length"]
                )
    result = data["comparison"]
    if saved == SAVED:
        assert (
            result["api_only"]
            == result["manifest_only"]
            == result["metadata_paths_disagree"]
            == 0
        )
        assert (
            result["api_rows"]
            == result["version_asset_count"]
            == result["manifest_rows"]
            == 706
        )
        assert (
            result["unique_asset_ids"]
            == result["asset_rows_modified_after_object"]
            == 706
        )
        assert result["checksums"] == {"dandi:dandi-etag": 706, "dandi:sha2-256": 706}
        assert result["unique_sha256"] == 692
        assert result["session_records"] == 83
        assert result["available_fields"]["wasDerivedFrom"] == 0
        assert result["subject_folders"] == 81
        assert result["scoped_rows"] == result["scoped_minimal_rows"] == 2
        assert result["api_metadata_hash"] == result["manifest_metadata_hash"]
        assert (
            result["api_path_id_size_hash"]
            == result["minimal_path_id_size_hash"]
            == result["manifest_path_id_size_hash"]
        )
        assert (
            result["scope_matches_all"]
            and result["minimal_matches"]
            and result["scoped_minimal_matches"]
        )
        assert (
            result["metadata_differences"]
            == result["api_fields_absent_from_manifest"]
            == {"datePublished": 706, "publishedBy": 706}
        )
        assert (
            result["nwb_rows"],
            result["participant_ids"],
            result["session_ids"],
        ) == (83, 83, 82)
    print(
        f"Checked {len(calls)} responses, {result['manifest_rows']} manifest paths and {result['api_rows']} API paths."
    )


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument(
        "--capture", type=Path, help="Read a saved raw response directory."
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Make up to seven public GETs into a new --capture directory.",
    )
    parser.add_argument("--out", type=Path, default=SAVED)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Enable assertions")
    if args.live and (
        not args.capture
        or args.capture.exists()
        or args.out == SAVED
        or args.out.exists()
    ):
        parser.error("Supply new paths for --capture and --out")
    if args.live:
        acquire(args.capture)
    if args.capture:
        result = read_capture(args.capture)
        if args.out.exists():
            assert json.loads(args.out.read_bytes()) == result
        else:
            args.out.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")
    verify(args.out)
