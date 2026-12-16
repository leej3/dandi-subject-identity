"""Offline experiment. This adapter is outside the CLI and accepts one writer only."""

from hashlib import sha256
import json
import re
from urllib.parse import urlencode
from unittest.mock import patch

from experiments.support import organize

FIELDS = (
    "path",
    "identifier",
    "contentSize",
    "digest",
    "wasAttributedTo",
    "wasGeneratedBy",
    "wasDerivedFrom",
)
SERVER = "https://api.dandiarchive.org/api"


class Uncertain(ValueError):
    """There is no verified snapshot for this local working directory."""


def pack(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def relevant(path):
    return path.startswith("sub-") and path.count("/") == 1 and path.endswith(".nwb")


def inventory(records):
    if not isinstance(records, list):
        raise Uncertain("shape")
    seen = set()
    index = {}
    for item in records:
        p = item.get("path")
        if (
            not isinstance(p, str)
            or not isinstance(item.get("identifier"), str)
            or not item["identifier"].strip()
            or item["identifier"] in seen
            or p in index
            or "\x00" in p
            or "\\" in p
            or any(t in {"", ".", ".."} for t in p.split("/"))
        ):
            raise Uncertain("malformed or duplicate path or asset ID")
        seen.add(item["identifier"])
        index[p] = {k: item.get(k) for k in FIELDS}
    return index


def listing_url(identifier, scope=None):
    """Bind the one-page experiment to the actual metadata query it covers."""
    query = {}
    if scope is not None:
        if not scope.strip("+") or scope != scope.lower():
            raise Uncertain("wrong acquisition scope")
        query["glob"] = "sub-" + re.sub(r"\++", "*", scope) + "/*.nwb"
    query.update(metadata="true", order="path", page_size=1000)
    return f"{SERVER}/dandisets/{identifier}/versions/draft/assets/?" + urlencode(query)


def current(raw):
    """Independent input to this one-page experiment, supplied by the caller."""
    page = json.loads(raw)
    rows = page["results"]
    if (
        not isinstance(rows, list)
        or page["next"] is not None
        or page["previous"] is not None
        or type(page["count"]) is not int
        or page["count"] != len(rows)
    ):
        raise Uncertain("incomplete API page")
    if any(
        row["metadata"]["path"] != row["path"]
        or row["metadata"]["identifier"] != row["asset_id"]
        or row["metadata"]["contentSize"] != row["size"]
        for row in rows
    ):
        raise Uncertain("inconsistent API row")
    return inventory([r["metadata"] for r in rows])


def local(root):
    from dandi.organize import get_existing_labels

    existing = get_existing_labels(root).get(("sub", None), {})
    return {
        p.relative_to(root).as_posix() for group in existing.values() for p in group
    }


def binding(root):
    from dandi.support.organize import draft_identifier

    st = root.stat()
    return [
        SERVER,
        draft_identifier(root),
        "draft",
        str(root.resolve()),
        st.st_dev,
        st.st_ino,
    ]


def save(path, value):
    value = dict(value=value, hash=sha256(pack(value)).hexdigest())
    replace(path, value)


def replace(path, value):
    temp = path.with_suffix(".pending")
    temp.write_bytes(pack(value))
    temp.replace(path)


class Snapshot:
    """Store a checked baseline and the paths seen locally, outside the Dandiset."""

    def __init__(self, folder):
        self.state = folder / "receipt.json"
        self.index = folder / "paths.json"

    def capture(self, root, url, api, body=None, *, scope=None):
        if self.state.exists():
            raise Uncertain("existing receipt")
        key = binding(root)
        if url != listing_url(key[1], scope):
            raise Uncertain("wrong acquisition scope")
        try:
            checked = current(api)
        except (
            json.JSONDecodeError,
            UnicodeError,
            TypeError,
            KeyError,
            AttributeError,
        ) as exc:
            raise Uncertain("malformed API page") from exc
        source = "api"
        if body is not None:
            try:
                supplied = inventory(json.loads(body))
            except (ValueError, AttributeError):
                supplied = None
            if supplied == checked:
                checked = supplied
                source = "matched"
            else:
                # Never merge a conflicting or incomplete export into the current list.
                source = "api-fallback"
        paths = {k: v for k, v in checked.items() if relevant(k)}
        self.state.parent.mkdir(mode=0o700, parents=True)
        replace(self.index, paths)
        save(
            self.state,
            dict(
                key=key,
                scope=scope,
                source_url=url,
                response_sha256=sha256(api).hexdigest(),
                checksum=sha256(self.index.read_bytes()).hexdigest(),
                local=sorted(local(root)),
                pending=False,
            ),
        )
        return source

    def open(self, root):
        if not self.state.exists():
            raise Uncertain("missing-receipt")
        try:
            return self._load(root)
        except (
            json.JSONDecodeError,
            UnicodeError,
            TypeError,
            KeyError,
            OSError,
        ) as exc:
            raise Uncertain("damaged snapshot") from exc

    def _load(self, root):
        envelope = json.loads(self.state.read_bytes())
        receipt = envelope["value"]
        if envelope["hash"] != sha256(pack(receipt)).hexdigest():
            raise Uncertain("damaged receipt")
        blob = self.index.read_bytes()
        if (
            receipt["key"] != binding(root)
            or receipt["source_url"] != listing_url(receipt["key"][1], receipt["scope"])
            or sha256(blob).hexdigest() != receipt["checksum"]
        ):
            raise Uncertain("scope or hash")
        if receipt["pending"]:
            raise Uncertain("interrupted command")
        paths = local(root)
        if set(receipt["local"]) - paths:
            raise Uncertain("missing local path")
        return receipt, paths, json.loads(blob)

    def add(self, root, files):
        receipt, before, index = self.open(root)
        # Write the marker before the copy. A crash requires reconciliation.
        receipt.update(pending=True, local=sorted(before))
        save(self.state, receipt)
        result = feed(root, files, index, scope=receipt["scope"])
        after = local(root)
        if before <= after and (result.exit_code == 0 or before == after):
            receipt.update(pending=False, local=sorted(after))
            save(self.state, receipt)
        return result


def feed(root, files, index, *, scope=None):
    """Inject the snapshot at the draft iterator, never at the decision point."""
    from dandi import organize as org
    from dandi.metadata.nwb import get_metadata
    from dandi.support.organize import DraftInventoryError, draft_identity

    def listing(identifier, label):
        if scope is not None and scope != label:
            raise DraftInventoryError("Saved inventory covers a different subject.")
        for path, md in index.items():
            if org._sanitize_label(path.partition("/")[0][4:]).lower() == label:
                yield path, md

    include = org._include_draft_recordings

    def merge(root, subjects, labels, evidence):
        include(root, subjects, labels, evidence)
        # The organizer normally prefers a readable local file. In this
        # experiment a known ID at capture must also agree with that file.
        for subject in subjects:
            for name, md in listing(None, subject):
                path = root / name
                if not path.is_file():
                    continue
                # A different local recording can have the same path. A saved
                # ID can contradict a known local ID but cannot supply a missing
                # field for a replacement we have not independently identified.
                try:
                    local_ids = get_metadata(path)
                except Exception:
                    # The CLI will report unreadable or incomplete evidence.
                    continue
                evidence[path] = {
                    field: value
                    for field, value in draft_identity(md).items()
                    if isinstance(local_ids.get(field), str)
                    and local_ids[field].strip()
                }

    with (
        patch.object(org, "draft_recordings", listing),
        patch.object(org, "_include_draft_recordings", merge),
    ):
        # Exercise the existing merge and path reservation machinery without
        # proposing a public CLI option or making a request.
        return organize(root, files, extra=["--archive-lookup"])
