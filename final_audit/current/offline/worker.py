"""Run one organizer command in a new interpreter, sharing only the private home."""

import json
from pathlib import Path
import re
import sys
from time import perf_counter_ns

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from experiments.support import organize  # noqa: E402
from followup.timing import worker  # noqa: E402


def offline(event, args):
    if event in {"socket.getaddrinfo", "socket.connect", "socket.sendto"}:
        worker.metrics["network"] += 1
        raise RuntimeError("Network disabled in this experiment")
    worker.audit(event, args)


def block(*args, **kwargs):
    worker.metrics["network"] += 1
    raise RuntimeError("Unexpected HTTP request")


def main(root, source, *flags):
    sys.addaudithook(offline)
    worker.observe()
    from requests import Session
    from dandi.cli.cmd_organize import organize as command

    Session.send = block
    worker.old.update(map(str, root.glob("sub-*/*.nwb")))
    assert command.name == "organize"
    start = perf_counter_ns()
    result = organize(root, [source], extra=flags)
    elapsed = perf_counter_ns() - start
    message = result.output + str(result.exception)
    issues = set(re.findall(r"\[ambiguous (conflict|unverified|inventory)\]", message))
    assert result.exit_code == int(bool(issues)), message[-800:]
    if issues and not worker.old:
        raise AssertionError(message[-800:])
    if "inventory" in issues and len(worker.old) > 1:
        assert "--acknowledge-removal sub-M+1/sub-M+1_ses-w017.nwb" in message, message
    metrics = worker.metrics
    print(
        json.dumps(
            dict(
                outcome="+".join(sorted(issues)) or "copied",
                earlier=len(worker.old),
                calls=metrics["calls"],
                hits=metrics["hits"],
                opens=metrics["opens"] + metrics["hdf5"],
                network=metrics["network"],
                command_ns=elapsed,
            )
        )
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main(Path(sys.argv[1]), Path(sys.argv[2]), *sys.argv[3:])
