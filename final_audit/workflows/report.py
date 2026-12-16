"""Check the original decisions against the saved controls and total each workflow."""

from collections import Counter, defaultdict
import csv
from pathlib import Path

HISTORICAL = Path("regression/manifest/results/summary/paired.csv")
PLACEMENTS = Path("precision/policy/results/placements.csv")
GROUPS = Path("precision/results/file_groups.csv")
KEY = "kind scenario order evidence"
METRICS = "trials prior_checked checked prior_calls calls"
COLUMNS = (
    KEY + " trials prior_reuse reuse split separate wrong unknown prior_refusals "
    "refusals conflict unverified collision alias skipped warnings prior_checked checked prior_calls calls"
)


def read(path):
    with path.open() as stream:
        yield from csv.DictReader(stream)


def totals(table):
    """Check exposure to the same original cases before comparing outcomes."""
    prior, observed = Counter(), Counter()
    for r in read(HISTORICAL):
        prior[*(r[k] for k in KEY.split()), r["revised"]] += int(r["trials"])
    for r in read(PLACEMENTS):
        for mask, key in (("none", "no_ids"), ("readable", "readable")):
            prior["alphanumeric", "mismatch", r["naming"], mask, r[key]] += int(
                r["folders"]
            )
    for r in read(GROUPS):
        if r["folder"] == "outside":
            continue
        warnings = [x for x in ("session", "subject") if r[x + "_check"] == "warn"]
        state = {"path_error": "path-error", "bids": "excluded"}.get(
            r["layout"], "+".join(warnings) or "clear"
        )
        if r["layout"] == "hint":
            prior["layout", "spelling", "direct", "readable", "hint"] += int(r["nwbs"])
        prior["layout", "validation", "direct", "readable", state] += int(r["nwbs"])

    groups = defaultdict(Counter)
    missing, overrides = Counter(), Counter()
    for r in read(table):
        key = tuple(r[k] for k in KEY.split())
        n, a, b, c, d = (int(r[k]) for k in METRICS.split())
        assert a <= min(n, c) and b <= min(n, d)
        if key[:2] == ("layout", "membership"):
            assert r["prior"] == "parent-and-filename"
            assert r["final"] in {"parent-only", "parent-and-filename"}
        elif key[0].startswith("warn-"):
            assert key[2] == "required-session" and r["prior"] == "available"
            assert r["reason"] == key[0] or r["final"] == "refused"
            overrides[key] += n
        elif key[:2] == ("alphanumeric", "missing"):
            missing[key[2:]] += n
        else:
            observed[*key, r["prior"]] += n
        if key[0] in ("layout", "session") or key[1] == "batch":
            continue
        g = groups[key]
        g.update({k: int(r[k]) for k in METRICS.split()})
        g["prior_reuse"] += n * (r["prior"] == "reuse")
        g["prior_refusals"] += n * (r["prior"] in ("blocked", "refused"))
        if r["final"] in ("blocked", "refused"):
            g["refusals"] += n
            g[r["reason"]] += n
        elif r["final"] in ("grouped", "mixed", "wrong-session"):
            g["wrong"] += n
        elif key[0] == "alphanumeric" or key[0].startswith("warn-"):
            g["unknown" if key[1] == "missing" else "wrong"] += n
            g["warnings"] += n * r["reason"].startswith("warn-")
        else:
            g[r["final"]] += n
    assert prior == observed, (prior - observed, observed - prior)
    assert missing == {
        (a, b): 2 for a in ("default", "required-session") for b in ("none", "readable")
    }
    assert overrides == {
        (policy, case, "required-session", mode): n
        for policy in ("warn-unverified", "warn-conflict")
        for case, n in (("mismatch", 101), ("missing", 2))
        for mode in ("none", "readable")
    }
    for key, counts in sorted(groups.items()):
        assert (
            sum(
                counts[k]
                for k in "reuse split separate wrong unknown refusals skipped".split()
            )
            == counts["trials"]
        )
        assert (
            sum(counts[k] for k in "unverified conflict collision alias".split())
            == counts["refusals"]
        ), (key, counts)
        yield (*key, *(counts[k] for k in COLUMNS.split()[4:]))
