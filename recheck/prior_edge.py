"""Did the previously audited CLI exhibit the same two readable-file failures?"""

import argparse
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from audit.common import write_csv, sha
from experiments.support import SCRATCH, isolate, organize
from recheck.edge.__main__ import CASES, fixtures, setup, snap, inspect, score
from recheck.pin import stage, PREVIOUS


def guard(event, args):
    if event in ("socket.connect", "socket.getaddrinfo"):
        raise RuntimeError("Offline control")


def main(args):
    sys.path.insert(0, str(stage(args.cli)["prior"]))
    with TemporaryDirectory(dir=SCRATCH) as tmp:
        base = Path(tmp)
        os.environ.update(isolate(base / "home"))
        sys.addaudithook(guard)
        import dandi.organize as org

        assert sha(org.__file__) == PREVIOUS["dandi/organize.py"]
        files = fixtures(base / "inputs")
        rows = []
        for c in CASES:
            if c.name not in (
                "dotted-prefix",
                "json-stale",
                "json-current",
                "session-control",
            ):
                continue
            root, old, saved, source = setup(base / c.name, c, files)
            before = snap(root)
            result = organize(root, [source])
            after = snap(root)
            assert before.items() <= after.items()
            if result.exit_code:
                assert after == before
                msg = result.output + str(result.exception)
                if "metadata_excs" in msg:
                    status = "metadata_excs-unbound"
                elif "session_id" in msg:
                    status = "rejected-session"
                else:
                    raise RuntimeError(msg)
            else:
                (added,) = after.keys() - before.keys()
                status = score(old, inspect(saved), added, inspect(added))
            rows.append([c.name, result.exit_code, status])
        print(rows)
        write_csv(args.out, "case exit outcome", rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--cli", type=Path)
    p.add_argument("--out", type=Path)
    main(p.parse_args())
