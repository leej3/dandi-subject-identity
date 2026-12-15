"""Shared subject evidence rules and exact availability scenarios."""

from dataclasses import dataclass
import re

STRATEGIES = {
    "input": (),
    "cache": ("cache",),
    "local": ("local",),
    "archive": ("archive",),
    "cache-archive": ("cache", "archive"),
    "cache-local-archive": ("cache", "local", "archive"),
    "complete": ("complete",),
}

CONFLICT = object()


def resolve(expected, keys, strategy, get):
    """Check every earlier recording. Stop at the first unresolved one.

    The caller must enumerate every relevant file, even unavailable ones.
    get(source, key) must return a verified ID, None or CONFLICT. Providers
    should surface any contradiction they already know about, even on a hit.
    """
    sources = ("input", *STRATEGIES[strategy])
    if expected is None or expected == "":
        return "missing"
    seen = False
    for key in keys:
        seen = True
        for source in sources:
            value = get(source, key)
            if value is None or value == "":
                continue
            if value is CONFLICT or value != expected:
                return "conflict"
            break
        else:
            return "missing"
    return "match" if seen else "missing"


@dataclass(frozen=True)
class Asset:
    dandiset: str
    version: str
    path: str
    sha256: str


def archive_id(asset: Asset, scope, rows):
    """Check the actual response scope and exact asset against trusted inputs.

    A path prefix can match other assets. The caller must provide all pages
    of the query (or a complete index of the requested path) and validate
    the API endpoint. No inference from an unverified name, time or size.
    """
    if scope != (asset.dandiset, asset.version):
        return None
    if not (
        all(scope) and asset.path and re.fullmatch("[0-9a-f]{64}", asset.sha256 or "")
    ):
        return None
    exact = [row for row in rows if row.get("path") == asset.path]
    if not exact:
        return None
    if len(exact) > 1:
        return CONFLICT
    md = exact[0].get("metadata") or {}
    digest = (md.get("digest") or {}).get("dandi:sha2-256")
    if not digest or not md.get("path"):
        return None
    if md["path"] != asset.path or digest != asset.sha256:
        return CONFLICT
    participants = [
        p.get("identifier")
        for p in md.get("wasAttributedTo") or ()
        if p.get("schemaKey") == "Participant"
    ]
    if len(participants) > 1:
        return CONFLICT
    if participants and isinstance(participants[0], str) and participants[0].strip():
        return participants[0]
    return None


def restore(
    n, strategy, cache=0.5, local=0.9, archive=0.5, overlap=None, clustered=False
):
    """Expected recovery for one eligible repeat under a coverage assumption.

    Availability is per file, or shared by all files if clustered. Local
    availability is independent of cache and archive availability. Overlap
    is the joint probability of cache and archive hits.
    """
    if overlap is None:
        overlap = cache * archive
    if n < 0 or not all(0 <= p <= 1 for p in (cache, local, archive, overlap)):
        raise ValueError("Invalid recording count or coverage")
    if not (cache + archive - 1 - 1e-14 <= overlap <= min(cache, archive)):
        raise ValueError("Infeasible cache and archive overlap")
    union = min(1.0, cache + archive - overlap)
    coverage = {
        "input": 0,
        "cache": cache,
        "local": local,
        "archive": archive,
        "cache-archive": union,
        "cache-local-archive": 1 - (1 - union) * (1 - local),
        "complete": 1,
    }[strategy]
    if not n:
        return 0
    return coverage if clustered else coverage**n
