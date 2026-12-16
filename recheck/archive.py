"""Measure dropped links, public draft queries and simulated response batching."""

import argparse
from datetime import datetime, timezone
from fnmatch import fnmatchcase
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import re
import sys
import tempfile
from time import monotonic, sleep
from unittest.mock import patch

from audit.common import write_csv
from experiments import support
from followup import independent, mixed
from followup.archive.fixtures import select_cases, prepare, Case, SHA, session
from followup.archive.observe import subject
from followup.archive.run import snapshot
from recheck.pin import stage, verify


class Warnings(logging.Handler):
    def emit(self, record):
        if "missing recordings from the public draft" in record.getMessage():
            self.count += 1


def main(args):
    src = stage(args.cli)["proposal"]
    sys.path.insert(0, str(src))
    os.environ["PYTHONPATH"] = str(src)
    out = args.out
    assert not out.exists()
    with tempfile.TemporaryDirectory(dir=support.SCRATCH) as tmp:
        base = Path(tmp)
        os.environ.update(support.isolate(base / "home"))
        import requests
        from dandi.metadata.nwb import get_metadata
        from dandi.pynwb_utils import metadata_cache
        import dandi.organize as org
        from followup.timing import worker as w

        assert Path(org.__file__).parent.parent == src
        assert Path(metadata_cache._memory.location).is_relative_to(base)
        handler = Warnings()
        logging.getLogger("dandi").addHandler(handler)
        w.observe()
        calls = 0
        allowed = False

        def guard(event, params):
            if event in ("socket.connect", "socket.getaddrinfo") and allowed:
                return
            w.audit(event, params)

        sys.addaudithook(guard)
        started = datetime.now(timezone.utc).isoformat()
        fixtures = {}
        if args.public:
            cases = list(select_cases(args.manifests))
            annex = prepare(base, cases)
            # Preserve the exact link text from a separately pinned Git tree.
            groups = independent.source(args.repo, args.manifests)
            assert sum(map(len, groups.values())) == 83
            row, link = next(g for g in groups.values() if len(g) == 2)[0]
            sid = subject(row)
            assert "_" in sid
            for match in [True, False]:
                c = Case(
                    "001203-" + ("same" if match else "different"),
                    "001203",
                    [row],
                    sid if match else sid.replace("_", "-", 1),
                    "SyntheticDay99",
                    match=match,
                )
                root = base / c.name
                dest = root / row["path"]
                dest.parent.mkdir(parents=True)
                dest.symlink_to(link)
                (root / "dandiset.yaml").write_text("identifier: DANDI:001203\n")
                cases.append(c)
        else:
            cases, fixtures, annex = mixed.fixtures(base)
        rows = []
        public_get = requests.get
        for case in cases:
            root = base / case.name
            previous = snapshot(root)
            available = sorted(root / p for p in previous if (root / p).is_file())
            assert len(previous) == len(available) + len(case.assets)
            if args.public:
                path = args.manifests / (case.draft + ".json")
                manifest = json.loads(path.read_bytes())
                assert (
                    len(manifest)
                    == json.loads(Path("data/index.json").read_bytes())[case.draft][0]
                )
                source = base / (case.name + ".nwb")
                support.make(source, case.subject, case.session)
                fixtures[case.name] = support.digest(source)
                modes = ["off", "live" if args.live else "replay"]
            else:
                manifest = case.assets
                source = base / "incoming.nwb"
                modes = ["off", "match", "first-conflict"]
                if len(manifest) > 1:
                    modes.append("last-conflict")
            uid = support.digest(source)
            pattern = (
                "sub-" + re.sub("[^a-z0-9]+", "*", case.subject.lower()) + "/*.nwb"
            )
            scope = {
                a["path"]: a
                for a in manifest
                if fnmatchcase(a["path"].lower(), pattern)
            }
            assert 0 < len(scope) <= 100 and all(
                a["path"] in scope for a in case.assets
            )
            for mode in modes:
                metadata_cache.clear()
                for old in available[:2]:
                    assert get_metadata(old)["subject_id"] == case.subject
                w.old.clear()
                w.old.update(map(str, available))
                w.metrics.clear()
                handler.count = 0
                stats = dict(
                    gets=0,
                    assets=0,
                    wire_bytes=0,
                    body_bytes=0,
                    retries=0,
                    request_ms=0,
                    matched_links=0,
                    response_hash="",
                )
                if mode == "live":
                    sleep(1.05)

                def get(url, **kw):
                    nonlocal allowed, calls
                    assert (
                        url
                        == f"https://api.dandiarchive.org/api/dandisets/{case.draft}/versions/draft/assets/"
                    )
                    assert kw == dict(
                        params=dict(
                            glob=pattern,
                            metadata="true",
                            order="path",
                            page_size="1000",
                        ),
                        timeout=10,
                        allow_redirects=False,
                    )
                    assert mode != "off" and stats["gets"] == 0
                    stats["gets"] += 1
                    if mode == "live":
                        assert (
                            args.public
                            and calls < 10
                            and case.draft
                            in {
                                "001460",
                                "001706",
                                "001092",
                                "000246",
                                "001250",
                                "001538",
                                "001203",
                            }
                        )
                        calls += 1
                        allowed = True
                        start = monotonic()
                        try:
                            response = public_get(url, **kw)
                        finally:
                            allowed = False
                        stats["request_ms"] = round(1000 * (monotonic() - start), 3)
                        stats["wire_bytes"] = response.raw.tell()
                        stats["retries"] = len(response.raw.retries.history)
                        assert not response.history
                    else:
                        page = [
                            dict(path=p, metadata=dict(md))
                            for p, md in sorted(scope.items())
                        ]
                        if mode.endswith("-conflict"):
                            item = page[0 if mode == "first-conflict" else -1]
                            item["metadata"]["wasAttributedTo"] = [
                                dict(schemaKey="Participant", identifier="A-B")
                            ]
                        response = requests.Response()
                        response.status_code = 200
                        response._content = json.dumps(
                            dict(count=len(page), results=page, next=None)
                        ).encode()
                    stats.update(
                        body_bytes=len(response.content),
                        response_hash=sha256(response.content).hexdigest(),
                    )
                    assert response.status_code == 200
                    page = response.json()
                    records = {a["path"]: a["metadata"] for a in page["results"]}
                    stats["assets"] = len(records)
                    assert page["next"] is None and len(records) == page["count"]
                    assert set(records) == scope.keys(), (
                        "Live paths differ from the frozen sample"
                    )
                    for a in case.assets:
                        md = records[a["path"]]
                        same = (
                            md["path"] == a["path"]
                            and md["digest"][SHA] == a["digest"][SHA]
                            and subject(md) == subject(a)
                            and session(md) == session(a)
                        )
                        stats["matched_links"] += int(same)
                    assert stats["matched_links"] == len(case.assets) - int(
                        mode.endswith("-conflict")
                    )
                    return response

                with patch("requests.get", get):
                    t = monotonic()
                    result = support.organize(
                        root,
                        [source],
                        extra=[] if mode == "off" else ["--archive-lookup"],
                    )
                    elapsed = round(1000 * (monotonic() - t), 3)
                after = snapshot(root)
                new = set(after) - set(previous)
                assert previous.items() <= after.items() and uid == support.digest(
                    source
                )
                ok = case.match and mode in ("live", "replay", "match")
                assert stats["gets"] == int(mode != "off")
                assert result.exit_code == int(not ok) and len(new) == int(ok), (
                    case.name,
                    mode,
                    result.exit_code,
                    len(new),
                    stats["assets"],
                    type(result.exception).__name__,
                )
                if ok:
                    (p,) = new
                    assert p.parent == case.folder and after[p] == uid
                    (root / p).unlink()
                else:
                    assert any(
                        k in result.output + str(result.exception)
                        for k in (
                            "subject_id",
                            "session_id",
                            "Multiple subject spellings",
                        )
                    )
                assert snapshot(root) == previous
                rows.append(
                    dict(
                        case=case.name,
                        mode=mode,
                        links=len(case.assets),
                        should_reuse=int(case.match),
                        exit=result.exit_code,
                        added=len(new),
                        warn=handler.count,
                        elapsed_ms=elapsed,
                        hits=w.metrics["hits"],
                        misses=w.metrics["misses"],
                        **stats,
                    )
                )
                print(
                    case.name,
                    mode,
                    stats["gets"],
                    stats["assets"],
                    result.exit_code,
                    elapsed,
                    flush=True,
                )
        assert calls == (10 if args.live else 0)
    verify(args.cli)
    out.mkdir(parents=True)
    write_csv(out / "trials.csv", " ".join(rows[0]), [r.values() for r in rows])
    (out / "run.json").write_text(
        json.dumps(
            dict(
                started=started,
                live_gets=calls,
                git_annex=annex,
                independent=independent.COMMIT if args.public else None,
                fixtures=fixtures,
            ),
            indent=2,
        )
        + "\n"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for option in ["cli", "manifests", "repo", "out"]:
        p.add_argument("--" + option, type=Path)
    p.add_argument("--public", action="store_true")
    p.add_argument("--live", action="store_true")
    args = p.parse_args()
    assert __debug__ and (not args.live or args.public)
    main(args)
