"""Count draft and subject inventories that necessarily span more than one page."""

from collections import Counter
import csv
import gzip
import json
from pathlib import Path

from audit.common import FIXTURE, sha

HERE = Path("final_audit/manifest")
PAGE = 1000


def main():
    for path, verification in [
        (FIXTURE, HERE / "replay/provenance.json"),
        (HERE / "census/drafts.csv", HERE / "census/provenance.json"),
    ]:
        saved = json.loads(verification.read_bytes())
        group, key = (
            ("inputs", str(path)) if path == FIXTURE else ("outputs", path.name)
        )
        assert sha(path) == saved[group][key]

    with (HERE / "census/drafts.csv").open() as src:
        drafts = {r["draft"]: r for r in csv.DictReader(src)}
    large = [int(r["direct"]) for r in drafts.values() if int(r["assets"]) > PAGE]
    folders = []
    with gzip.open(FIXTURE) as src:
        for draft, layout in map(json.loads, src):
            # The third token represents the parent folder, zero elsewhere.
            counts = Counter(r[2] for r in layout["records"] if r[2])
            assert sum(counts.values()) == int(drafts[draft]["direct"])
            folders.extend(counts.values())
    big = [n for n in folders if n > PAGE]
    assert len(drafts) == 982 and len(folders) == 20424 and sum(folders) == 235581
    print(
        f"{len(large)} drafts exceed {PAGE} assets and contain {sum(large)} direct recordings."
    )
    print(f"{len(big)} folders exceed {PAGE} direct recordings and contain {sum(big)}.")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main()
