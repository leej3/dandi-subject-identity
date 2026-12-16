"""Run the same 17 paired trials with two explicitly changed expectations."""

from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import sys

from audit.common import sha, write_csv
from experiments.support import isolate, organize, SCRATCH
from recheck.edge import __main__ as edge
from regression import pin


def stale(case, flag, base, files):
    from recheck.controls.draft import Draft

    root, old, prior, source = edge.setup(base, case, files)
    before = edge.snap(root)
    draft = Draft([], case.listing)
    with draft.intercept():
        result = organize(root, [source], extra=["--archive-lookup"] if flag else [])
    detail = result.output + str(result.exception)
    assert result.exit_code == 1 and "subject_id" in detail and "Regenerate" in detail
    assert not draft.log and edge.snap(root) == before
    assert edge.inspect(prior) == edge.FILES[case.old]
    return dict(
        case=case.name,
        prior=case.old,
        incoming=case.incoming,
        local=case.local,
        draft=case.listing,
        flag=int(flag),
        mock_gets=0,
        git_warning=0,
        exit=1,
        prior_preserved=1,
        added=0,
        old_path=old.relative_to(root).as_posix(),
        new_path="",
        outcome="stale-subject_id",
    )


def main(args):
    builds = pin.stage(args.cli)
    with TemporaryDirectory(dir=SCRATCH) as tmp:
        tmp = Path(tmp)
        os.environ.update(isolate(tmp / "home"))
        sys.path.insert(0, str(builds["proposal"]))
        from dandi import organize as org

        assert sha(org.__file__) == pin.ORGANIZE

        def guard(event, params):
            if event in ("socket.connect", "socket.getaddrinfo", "socket.sendto"):
                raise AssertionError("Unexpected network access")

        sys.addaudithook(guard)
        files = edge.fixtures(tmp / "inputs")
        hashes = {k: sha(p) for k, p in files.items()}
        rows = []
        for c in edge.CASES:
            if c.name == "dotted-prefix":
                c = c._replace(default="session_id", opt_in="session_id")
            trial = stale if c.name == "json-stale" else edge.trial
            for flag in [False, True]:
                rows.append(trial(c, flag, tmp / c.name / str(flag), files))
        assert hashes == {k: sha(p) for k, p in files.items()}
    args.out.mkdir(parents=True)
    write_csv(args.out / "cases.csv", " ".join(rows[0]), [r.values() for r in rows])
    (args.out / "fixtures.json").write_text(json.dumps(hashes, indent=2) + "\n")
    print(len(rows), "offline cases passed")


if __name__ == "__main__":
    p = ArgumentParser()
    p.add_argument("--cli", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    main(p.parse_args())
