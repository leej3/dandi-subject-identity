"""Stream verified spellings to the CLI process without saving a name dictionary."""

import gzip
import json
from pathlib import Path
import sys

import ijson

from audit.common import FIXTURE, sha
from audit.prepare import Tokens, additions, extract_asset, plus


def reconstruct(directory):
    index = json.loads(Path("data/index.json").read_bytes())
    with gzip.open(FIXTURE) as f:
        for (i, draft), expected in zip(map(json.loads, f), sorted(index), strict=True):
            assert i == expected
            path = directory / (i + ".json")
            assert sha(path) == index[i][1]
            rows, roots = [], {}
            n = 0
            with path.open("rb") as source:
                for asset in ijson.items(source, "item"):
                    n += 1
                    p = asset["path"]
                    if p.startswith("sub-") and "/" in p:
                        roots[p.split("/")[0][4:]] = None
                    if p.endswith(".nwb"):
                        rows.append(extract_asset(asset))
            assert n == index[i][0]
            token = Tokens()
            for raw, record in zip(rows, draft["records"], strict=True):
                assert list(map(token, raw[:5])) == record[:5]
                assert raw[-1] == record[-1]
            assert [token(name) for name in roots if name] == draft["roots"]
            assert additions(rows, token, set(roots)) == draft["cases"]
            used = {plus(v).lower() for v in token.ids}
            for j, expected in enumerate(draft["sessions"]):
                name = "TrialSession" + str(j)
                while name.lower() in used:
                    name += "X"
                used.add(name.lower())
                assert token(name) == expected
            assert token.labels() == draft["labels"]

            # Extend the dictionary *after* verifying the original sampling.
            # Each staged CLI chooses which entities to register from these names.
            files = [r[5].rsplit("/", 1)[-1] for r in rows]
            for filename in files:
                if "." in filename[:-4]:
                    for part in filename[:-4].split("_"):
                        if part.startswith(("sub-", "ses-")):
                            token(part[4:])
            labels = token.labels()
            assert labels[: len(draft["labels"])] == draft["labels"]
            draft["labels"] = labels
            yield i, draft, ["", *token.ids], files


if __name__ == "__main__":
    for data in reconstruct(Path(sys.argv[1])):
        print(json.dumps(data, separators=(",", ":")))
