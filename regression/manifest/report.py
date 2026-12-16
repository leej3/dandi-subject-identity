"""Rebuild paired counts from the saved replay, without the CLI or manifests."""

from argparse import ArgumentParser
from collections import Counter
import csv
import gzip
from io import StringIO
import json
from pathlib import Path

from audit.common import FIXTURE, sha
from .capture import BASE, ROOT, SOURCES


def read(path):
    with gzip.open(path, "rt") if path.suffix == ".gz" else path.open() as f:
        return list(csv.DictReader(f))


def table(columns, rows):
    f = StringIO()
    writer = csv.writer(f, lineterminator="\n")
    writer.writerow(columns.split())
    writer.writerows(rows)
    return f.getvalue()


def checked(out, tables):
    info = json.loads((out / "capture.json").read_text())
    assert info["inputs"] == {str(k): sha(k) for k in SOURCES}
    assert info["reference"] == tables
    paths = {}
    for name, ref in tables.items():
        prior = BASE / ref
        assert sha(prior) == info["results"]["prior"][name]
        revised = out / name if (out / name).exists() else prior
        assert sha(revised) == info["results"]["proposal"][name]
        paths[name] = revised
    for arm in ("prior", "proposal"):
        label = arm + "-parsing.csv"
        assert sha(out / label) == info["results"][arm][label]
    return paths


def parsing(out):
    coverage = read(BASE / "sessions/coverage.csv")
    prior = read(out / "prior-parsing.csv")
    current = read(out / "proposal-parsing.csv")
    assert len(coverage) == len(current) == 982
    for a, b, c in zip(coverage, prior, current, strict=True):
        assert a["dandiset"] == b["dandiset"] == c["dandiset"]
        assert a["nwb"] == b["nwb"] == c["nwb"]
        assert a["direct"] == b["root_nwb"] == c["root_nwb"]
        for k in b.keys() - {"dandiset", "nwb", "root_nwb"}:
            assert b[k] == "0"
    rows = []
    for scope, prefix in [("all", ""), ("direct", "root_")]:
        for field in ("nwb", "changed", "subject", "session", "recovered_session"):
            counts = [int(r[prefix + field]) for r in current]
            rows.append((scope, field, sum(v > 0 for v in counts), sum(counts)))
    return table("scope field drafts files", rows)


def affected(out, decisions):
    """Check whether the recorded IDs can name the existing folders at all."""
    changed = {
        r["dandiset"]: r
        for r in read(out / "proposal-parsing.csv")
        if int(r["root_changed"])
    }
    details = []
    with gzip.open(FIXTURE) as f:
        for i, draft in map(json.loads, f):
            if i not in changed:
                continue
            rows = [r for r in draft["records"] if r[2]]
            ids = {r[0] for r in rows if r[0]}
            folders = {r[2] for r in rows}

            def normalized(keys):
                return {draft["labels"][k][0] for k in keys}

            matches = normalized(ids) & normalized(folders)
            for row in decisions:
                if row["dandiset"] == i:
                    details.append(
                        [
                            i,
                            changed[i]["root_changed"],
                            len(ids),
                            len(folders),
                            len(matches),
                            row["scenario"],
                            row["order"],
                            row["readable"],
                            row["trials"],
                        ]
                    )
    return table(
        "dandiset changed_files ids folders shared_normalized_labels scenario order readable trials",
        details,
    )


def compare(out, tables):
    paths = checked(out, tables)
    triples = Counter()
    changed = Counter()

    def pair(draft, kind, scenario, order, evidence, initial, prior, revised, n=1):
        key = (kind, scenario, order, evidence, initial, prior, revised)
        triples[key] += n
        if prior != revised:
            changed[draft, *key] += n

    # Trial order within a draft is stable because the raw subject, session,
    # direct folder and order ranks were all retained.
    first = read(BASE / "prior/ordered.csv.gz")
    before = read(BASE / "native/ordered.csv.gz")
    now = read(paths["ordered.csv.gz"])
    assert len(first) == len(before) == len(now) == 56848
    for rows, path in [
        (before, BASE / "native/decisions.csv"),
        (now, paths["decisions.csv"]),
    ]:
        assert Counter(tuple(row.values())[:7] for row in rows) == Counter(
            {tuple(row.values())[:7]: int(row["trials"]) for row in read(path)}
        )
    for a, b, c in zip(first, before, now, strict=True):
        assert all(
            a[k] == b[k] == c[k] for k in ("dandiset", "scenario", "order", "release")
        )
        for evidence in ("none", "readable", "optimistic"):
            for kind, key in [
                ("subject", evidence),
                ("session", "session_" + evidence),
            ]:
                pair(
                    a["dandiset"],
                    kind,
                    a["scenario"],
                    a["order"],
                    evidence,
                    a[key],
                    b[key],
                    c[key],
                )

    def batch(path):
        return {
            r["dandiset"]: r["outcome"]
            for r in read(path)
            if r["scenario"] == "root-batch"
        }

    a, b, c = map(
        batch,
        [BASE / "prior/native.csv", BASE / "native/native.csv", paths["native.csv"]],
    )
    assert len(a) == 618 and a.keys() == b.keys() == c.keys()
    for i in sorted(a):
        pair(i, "layout", "root-batch", "batch", "batch", a[i], b[i], c[i])

    for name in ("arrivals.csv", "paired.csv", "batches.csv"):
        assert sha(BASE / tables[name]) == sha(Path("followup/results") / tables[name])
    for b, c in zip(
        read(BASE / tables["arrivals.csv"]), read(paths["arrivals.csv"]), strict=True
    ):
        assert all(
            b[k] == c[k]
            for k in ("dandiset", "scenario", "order", "evidence", "historical")
        )
        pair(
            b["dandiset"],
            "arrival",
            b["scenario"],
            b["order"],
            b["evidence"],
            b["actual"],
            b["actual"],
            c["actual"],
        )

    # Growth does not consume historical filenames. Require agreement per
    # draft and step, including callback counts and batch consistency.
    for name in ("paired.csv", "batches.csv"):
        assert sha(paths[name]) == sha(BASE / tables[name])
    for row in read(paths["paired.csv"]):
        for mode in ("none", "readable"):
            value = row[mode]
            pair(
                row["dandiset"],
                "growth",
                row["scenario"],
                row["order"],
                mode,
                value,
                value,
                value,
                int(row["trials"]),
            )
    for row in read(paths["batches.csv"]):
        value = "consistent" if row["consistent"] == "1" else "incomplete"
        pair(
            row["dandiset"],
            "growth",
            "batch",
            row["order"],
            row["evidence"],
            value,
            value,
            value,
        )

    initial = read(BASE / "sessions/prior.csv")
    prior = read(BASE / "sessions/proposal.csv")
    revised = read(paths["proposal.csv"])
    assert (
        len(initial) == len(prior) == 23
        and sum(int(r["trials"]) for r in revised) == 596
    )
    for a, b, c in zip(initial, prior, revised, strict=True):
        assert all(a[k] == b[k] == c[k] for k in ("dandiset", "trials"))
        pair(
            a["dandiset"],
            "challenge",
            "recording",
            "primary",
            "readable",
            a["outcome"],
            b["outcome"],
            c["outcome"],
            int(a["trials"]),
        )

    columns = "kind scenario order evidence initial prior revised trials"
    return {
        "paired.csv": table(columns, ((*k, n) for k, n in sorted(triples.items()))),
        "changes.csv": table(
            "dandiset " + columns, ((*k, n) for k, n in sorted(changed.items()))
        ),
        "parsing.csv": parsing(out),
        "affected.csv": affected(out, read(paths["decisions.csv"])),
    }


def verify(out, tables):
    for name, text in compare(out, tables).items():
        assert (out / "summary" / name).read_text() == text, name
    print("Verified both CLIs, historical controls, parser counts and paired outcomes.")


if __name__ == "__main__":
    from .__main__ import TABLES

    if not __debug__:
        raise SystemExit("Enable assertions")
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "results")
    out = parser.parse_args().out
    rendered = compare(out, TABLES)
    (out / "summary").mkdir(exist_ok=True)
    for name, text in rendered.items():
        path = out / "summary" / name
        if not path.exists():
            path.write_text(text)
    verify(out, TABLES)
