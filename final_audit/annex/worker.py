"""Exercise an isolated CLI export in a fresh process without contacting any host."""

from collections import Counter
import json
import logging
import os
from pathlib import Path
import sys
from time import perf_counter_ns

if not __debug__:
    raise RuntimeError("Enable Python assertions")
job = json.load(sys.stdin)
root = Path(job["root"])
events = Counter()
earlier = {}


def monitor(event, args):
    if event in {
        "socket.connect",
        "socket.getaddrinfo",
        "socket.sendto",
    }:
        events["network"] += 1
        raise RuntimeError("Unexpected network activity")
    if event == "open" and args[0] in earlier:
        events["payload_opens"] += 1


sys.addaudithook(monitor)


def install():
    import h5py
    import requests
    from dandi.metadata import nwb
    from dandi.support.digests import Digester

    def prior(path):
        filename = getattr(path, "filepath", path)
        return (
            earlier.get(os.fspath(filename))
            if isinstance(filename, (Path, str))
            else None
        )

    # Count real reads separately from stat-keyed hits and annex ID lookups.
    extract = nwb._get_pynwb_metadata
    digest = Digester.__call__
    get = nwb.get_metadata
    hdf = h5py.File.__init__

    def track_extract(path, *args, **kwargs):
        if prior(path):
            events["metadata_reads"] += 1
        return extract(path, *args, **kwargs)

    def track_digest(self, path):
        if prior(path) and "sha256" in self.digests:
            events["sha256_reads"] += 1
            events["sha256_bytes"] += os.stat(path).st_size
        return digest(self, path)

    def track_hdf(self, path, *args, **kwargs):
        if prior(path) or prior(getattr(path, "name", "")):
            events["hdf5_opens"] += 1
        return hdf(self, path, *args, **kwargs)

    def capture(getter, kind):
        def monitored(path, *args, **kwargs):
            start = events["metadata_reads"]
            result = getter(path, *args, **kwargs)
            record = prior(path)
            if record and result:
                assert record == (result.get("subject_id"), result.get("session_id")), (
                    kind,
                    record,
                )
                if start == events["metadata_reads"]:
                    events[kind] += 1
            return result

        return monitored

    def draft(self, request, **kwargs):
        # Intercept requests at the transport boundary. The CLI prepares its own query.
        events["mock_gets"] += 1
        assert (
            job.get("flag")
            and request.method == "GET"
            and request.url.startswith(
                "https://api.dandiarchive.org/api/dandisets/000001/versions/draft/assets/?"
            )
        )
        data = dict(count=len(job["rows"]), results=job["rows"], next=None)
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps(data).encode()
        return response

    requests.Session.send = draft
    nwb.get_metadata = capture(get, "stat_hits")
    if hasattr(nwb, "get_cached_annex_ids"):
        nwb.get_cached_annex_ids = capture(nwb.get_cached_annex_ids, "annex_hits")
    nwb._get_pynwb_metadata = track_extract
    Digester.__call__ = track_digest
    h5py.File.__init__ = track_hdf


def invoke():
    from click.testing import CliRunner
    from dandi.cli.command import main

    install()
    results = []
    for source in job["inputs"]:
        paths = list(root.glob("sub-*/*.nwb"))
        earlier.clear()
        for path in paths:
            session = path.stem.split("_ses-")[-1].split("_")[0].replace("+", "_")
            earlier[str(path)] = earlier[str(path.resolve())] = (
                job["prior_id"],
                session,
            )
        events.clear()
        logger = logging.getLogger()
        handlers = set(logger.handlers)
        begin = perf_counter_ns()
        result = CliRunner().invoke(
            main,
            [
                "organize",
                "-J",
                "1",
                "-f",
                "copy",
                "-d",
                str(root),
                "--required-field=session_id",
                *(["--archive-lookup"] if job.get("flag") else []),
                source,
            ],
        )
        code = result.exit_code
        if code and (
            code != 1
            or not any(
                t in result.output.lower()
                for t in (
                    "subject",
                    "session",
                    "identifier",
                    "identity",
                    "recording",
                )
            )
        ):
            raise RuntimeError((result.output, repr(result.exception)))
        command_ns = perf_counter_ns() - begin
        # Each invocation installs a new file handler. Release it between additions.
        for handler in set(logger.handlers) - handlers:
            logger.removeHandler(handler)
            handler.close()
        assert not events["network"]
        results.append(
            dict(
                command_ns=command_ns,
                prior=len(paths),
                exit=code,
                **{
                    k: events[k]
                    for k in (
                        "stat_hits",
                        "annex_hits",
                        "metadata_reads",
                        "sha256_reads",
                        "sha256_bytes",
                        "payload_opens",
                        "hdf5_opens",
                        "mock_gets",
                        "network",
                    )
                },
            )
        )
    return results


def run():
    from experiments.support import make
    from dandi.pynwb_utils import metadata_cache
    import dandi

    assert Path(dandi.__file__).resolve().parents[1] == Path(job["source"])
    assert Path(metadata_cache._memory.location).is_relative_to(Path.home())
    if "create" in job:
        from importlib.metadata import version

        for file, subject, session in job["create"]:
            make(Path(file), subject, session)
        return dict(
            python=sys.version.split()[0],
            dandi=dandi.__version__,
            **{
                name: version(name)
                for name in ("fscacher", "h5py", "pynwb", "hdmf", "joblib", "click")
            },
        )
    return invoke()


print(json.dumps(run()))
