"""Measure real CLI calls without changing the evidence or assignment logic."""

from collections import Counter
from functools import wraps
import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns as clock
from unittest.mock import patch

from experiments import support

metrics = Counter()
old = set()


def is_old(path):
    return isinstance(path, (str, bytes, os.PathLike)) and os.fsdecode(path) in old


def audit(event, args):
    if event == "open" and is_old(args[0]):
        metrics["opens"] += 1
    elif event in ("socket.connect", "socket.getaddrinfo"):
        metrics["network"] += 1
        raise RuntimeError("This benchmark is offline")


def observe():
    import dandi
    import dandi.metadata.nwb as nwb
    import dandi.organize as org
    import h5py
    from dandi.pynwb_utils import metadata_cache

    if Path(dandi.__file__).parent.parent != Path(os.environ["PYTHONPATH"]):
        raise RuntimeError("Unexpected CLI import")
    if not Path(metadata_cache._memory.location).is_relative_to(Path.home()):
        raise RuntimeError("The metadata cache must be isolated")

    assign = org._assign_labels
    get = nwb.get_metadata
    hdf5 = h5py.File.__init__

    @wraps(assign)
    def timed_assign(*args, **kw):
        start = clock()
        try:
            return assign(*args, **kw)
        finally:
            metrics["labels_ns"] += clock() - start

    @wraps(get)
    def timed_get(path, *args, **kw):
        if not is_old(path):
            return get(path, *args, **kw)
        before = metrics["opens"] + metrics["hdf5"]
        start = clock()
        try:
            return get(path, *args, **kw)
        finally:
            metrics["getter_ns"] += clock() - start
            metrics["calls"] += 1
            read = metrics["opens"] + metrics["hdf5"] > before
            metrics["misses" if read else "hits"] += 1

    @wraps(hdf5)
    def traced_file(self, name, *args, **kw):
        if is_old(getattr(name, "name", name)):
            metrics["hdf5"] += 1
        hdf5(self, name, *args, **kw)

    org._assign_labels = timed_assign
    nwb.get_metadata = timed_get
    h5py.File.__init__ = traced_file


def invoke(job):
    from dandi.pynwb_utils import metadata_cache
    from dandi.metadata.nwb import get_metadata

    tree = Path(job["tree"])
    incoming = Path(job["incoming"])
    candidates = sorted((tree / ("sub-" + job["label"])).glob("*.nwb"))
    if len(candidates) != job["prior"]:
        raise RuntimeError("Incomplete starting layout")
    old.clear()
    old.update(map(str, candidates))
    if job["action"] == "prime":
        for path in [incoming, *candidates]:
            get_metadata(str(path))
            with patch("dandi.metadata.nwb.get_metadata", get_metadata.__wrapped__):
                if support.peek(path) is None:
                    raise RuntimeError("Failed to prime organized path")
        return {"primed": len(candidates)}
    if job["action"] == "click" and job["cache"] == "cold":
        # Never clear an existing user cache. observe() checked that this
        # process is using its private temporary home.
        metadata_cache.clear()
    extra = ["--archive-lookup"] if job["arm"] == "enabled" else []
    metrics.clear()
    if job["action"] == "process":
        from click.testing import CliRunner
        from dandi.cli.command import main

        result = CliRunner().invoke(
            main,
            [
                "organize",
                "-J",
                "1",
                "-f",
                "copy",
                "--dandiset-path",
                str(tree),
                "--required-field=session_id",
                *extra,
                str(incoming),
            ],
        )
    else:
        start = clock()
        result = support.organize(tree, [incoming], extra=extra)
        metrics["wall_ns"] = clock() - start
    if result.exit_code and "Cannot verify subject_id" not in result.output:
        raise RuntimeError((result.output, repr(result.exception)))
    if metrics["network"]:
        raise RuntimeError("Attempted network access")
    return dict(
        exit=result.exit_code,
        **{
            k: metrics[k]
            for k in (
                "wall_ns",
                "labels_ns",
                "getter_ns",
                "calls",
                "hits",
                "misses",
                "opens",
                "hdf5",
                "network",
            )
        },
    )


if __name__ == "__main__":
    sys.addaudithook(audit)
    observe()
    for line in sys.stdin:
        print(json.dumps(invoke(json.loads(line))), flush=True)
