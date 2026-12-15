"""Synthetic replicas of observed sizes. No manifest paths, participant IDs or payloads."""

from dataclasses import dataclass
import csv
import gzip
import json
from pathlib import Path
from statistics import quantiles, median
from time import sleep

from experiments import support


@dataclass(frozen=True)
class Case:
    workflow: str
    name: str
    total: int
    prior: int
    incoming: int
    label: str = "Test-1"
    original: str = "Test_1"
    added: str = "Test_1"

    @property
    def collision(self):
        return self.prior > 0 and self.original != self.added

    @property
    def ambiguous(self):
        return "-" in self.label or "+" in self.label


def cases():
    """Base typical/large sizes on the pinned baseline, with integer rounding."""
    with open("results/public-drafts.csv") as f:
        sizes = [int(r["nwb"]) for r in csv.DictReader(f) if int(r["nwb"])]
    with gzip.open("data/features.json.gz") as f:
        repeats = [
            n
            for d in json.load(f).values()
            for _, _, folder, match, n in d["groups"]
            if folder and match and n > 1
        ]

    def p95(values):
        return round(quantiles(values, n=100, method="inclusive")[94])

    size, big = int(median(sizes)), p95(sizes)
    typical, dense = int(median(repeats)), p95(repeats)
    fresh = {"label": "Test+1"}
    plain = {"label": "Test1", "original": "Test1", "added": "Test1"}
    yield Case("existing-layouts", "in-place", typical, typical, typical)
    yield Case("existing-layouts", "from-scratch", 0, 0, typical, **fresh)
    yield Case("returning-subjects", "plain", size, typical, 1, **plain)
    yield Case("returning-subjects", "legacy", size, typical, 1)
    yield Case("returning-subjects", "unavailable", size, typical, 1)
    yield Case("returning-subjects", "large-tree", big, typical, 1)
    yield Case("returning-subjects", "dense", size, dense, 1)
    yield Case("returning-subjects", "batch", size, typical, typical)
    yield Case("new-subjects", "unseen", size, 0, 1, **plain)
    yield Case("new-subjects", "collision", size, typical, 1, added="Test-1")
    yield Case("new-dandisets", "initial", 0, 0, 1, **fresh)
    yield Case("new-dandisets", "second", 1, 1, 1, **fresh)
    yield Case("new-dandisets", "grown", size, typical, 1, **fresh)


def build(case, folder: Path):
    """Only unrelated filenames are stubs. Candidate and incoming files are real NWBs."""
    tree = folder / "target"
    tree.mkdir(parents=True)
    for i in range(case.total - case.prior):
        other = f"sub-Other{i // 5}"
        path = tree / other / f"{other}_ses-S{i}.nwb"
        path.parent.mkdir(exist_ok=True)
        path.touch()
    paths, digests = [], {}
    # Use the growth checkpoints as independent paired trials.
    for i in range(case.prior):
        name = f"sub-{case.label}"
        path = tree / name / f"{name}_ses-S{i}.nwb"
        support.make(path, case.original, f"S{i}")
        digests[path] = support.digest(path)
    if case.name == "unavailable":
        # Simulate a visible path whose content isn't materialized.
        last = max(digests)
        last.unlink()
        last.symlink_to("missing-content")
    if case.name == "in-place":
        paths = list(digests)
    else:
        for i in range(case.incoming):
            p = folder / f"input{i}.nwb"
            support.make(p, case.added, f"N{i}")
            paths.append(p)
    sleep(0.02)  # Let fscacher's 10 ms modification guard elapse.
    return tree, paths, digests


def arms(case):
    """Skip duplicated scopes when both would check exactly the same paths."""
    yield "ambiguous", "input"
    if not case.prior or case.name == "in-place":
        yield "all", "cache-local-archive"
        return
    if not case.ambiguous:
        yield "ambiguous", "cache-local-archive"
    scope = "ambiguous" if case.ambiguous else "all"
    for strategy in (
        "cache",
        "local",
        "archive",
        "archive-pages",
        "cache-archive",
        "cache-local-archive",
        "complete",
    ):
        yield scope, strategy
