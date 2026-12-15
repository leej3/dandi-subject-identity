"""Optional remote check. Print a sanitized observation, never update source pins."""

from datetime import datetime, timezone
from hashlib import sha256
import json
import re
import subprocess

URL = "https://github.com/dandi/dandi-cli.git"
cmd = ["git", "ls-remote", URL, "refs/pull/1981/head", "refs/tags/*"]
response = subprocess.check_output(cmd)
refs = {name: rev for rev, name in (s.split() for s in response.decode().splitlines())}
stable = [key[10:] for key in refs if re.fullmatch(r"refs/tags/\d+\.\d+\.\d+", key)]
print(
    json.dumps(
        {
            "observed": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "command": cmd,
            "response_sha256": sha256(response).hexdigest(),
            "release_tag": refs["refs/tags/0.85.0"],
            "release_commit": refs["refs/tags/0.85.0^{}"],
            "pr_head": refs["refs/pull/1981/head"],
            "newest_stable_tag": max(
                stable, key=lambda t: tuple(map(int, t.split(".")))
            ),
        },
        indent=2,
    )
)
