"""Timed adapters. Never download data or fetch a live draft."""

from collections import Counter, defaultdict
import io
import json
from time import perf_counter_ns

from experiments.support import peek
from lookup import Asset, archive_id, resolve

SCOPE = ("000000", "draft")
PAGE_SIZE = 20
METRICS = (
    "cache_hits",
    "cache_misses",
    "opens",
    "unavailable",
    "read_bytes",
    "queries",
    "pages",
    "replay_bytes",
    "api_calls",
    "retries",
    "network_bytes",
    "fallbacks",
)


class Reader(io.FileIO):
    """Count actual HDF5 file-object reads, including repeated logical reads."""

    def readinto(self, buffer):
        n = super().readinto(buffer)
        self.metrics["read_bytes"] += n
        return n


def payloads(case, root, digests):
    """Encode sanitized, successful responses once, outside the timer."""
    rows = {}
    for path, digest in sorted(digests.items()):
        rel = path.relative_to(root).as_posix()
        rows[path] = {
            "path": rel,
            "metadata": {
                "path": rel,
                "digest": {"dandi:sha2-256": digest},
                "wasAttributedTo": [
                    {"schemaKey": "Participant", "identifier": case.original}
                ],
            },
        }

    def pages(records):
        return [
            json.dumps(
                {
                    "next": "next" if i + PAGE_SIZE < len(records) else None,
                    "results": records[i : i + PAGE_SIZE],
                },
                separators=(",", ":"),
            ).encode()
            for i in range(0, len(records), PAGE_SIZE)
        ]

    return {
        None: pages(list(rows.values())),
        **{p: pages([row]) for p, row in rows.items()},
    }


class Check:
    """Run one subject check per candidate even for multi-file additions."""

    def __init__(self, case, tree, paths, digests, pages, scope, strategy):
        self.case = case
        self.root = tree
        self.inputs = set(paths)
        self.digests = digests
        self.pages = pages
        self.index = defaultdict(list)
        self.scope = scope
        self.strategy = strategy
        self.count = Counter()
        self.decision = "skip"
        self.ns = 0

    def get(self, source, path):
        if source == "input":
            return self.case.added if path in self.inputs else None
        if source == "complete":
            return self.case.original
        if source == "cache":
            value = (peek(path) or {}).get("subject_id")
            self.count["cache_hits" if value else "cache_misses"] += 1
            return value
        if self.strategy.startswith("cache-"):
            self.count["fallbacks"] += 1
        if source == "local":
            import h5py

            try:
                stream = Reader(path, "r")
            except FileNotFoundError:
                self.count["unavailable"] += 1
                return None
            with stream as reader:
                reader.metrics = self.count
                self.count["opens"] += 1
                with h5py.File(reader, "r") as f:
                    return f["general/subject/subject_id"].asstr()[()]
        if source != "archive":
            raise ValueError(source)
        rel = path.relative_to(self.root).as_posix()
        if rel not in self.index:
            key = None if self.strategy == "archive-pages" else path
            self.count["queries"] += 1
            for body in self.pages[key]:
                self.count["pages"] += 1
                self.count["replay_bytes"] += len(body)
                for row in json.loads(body)["results"]:
                    self.index[row["path"]].append(row)
        return archive_id(
            Asset(*SCOPE, rel, self.digests[path]), SCOPE, self.index[rel]
        )

    def run(self, expected, candidates):
        start = perf_counter_ns()
        if candidates and (self.scope == "all" or self.case.ambiguous):
            strategy = "archive" if self.strategy == "archive-pages" else self.strategy
            self.decision = resolve(expected, sorted(candidates), strategy, self.get)
        self.ns = perf_counter_ns() - start

    def wrap(self, assign):
        """Supply verified subject rows only to the proposal's label checker."""

        def checking(metadata, labels):
            from dandi.organize import _sanitize_label, _legacy_sanitize_label

            expected = metadata[0]["subject_id"]
            existing = labels.get(("sub", None), {})
            # All fixtures use exact proposed or exact legacy spellings.
            candidates = existing.get(_sanitize_label(expected))
            if candidates is None:
                candidates = existing.get(_legacy_sanitize_label(expected), set())
            if set(candidates) != self.digests.keys() or any(
                row["subject_id"] != self.case.added for row in metadata
            ):
                raise AssertionError(
                    "CLI did not find the benchmark subject or all priors"
                )
            self.run(expected, candidates)
            if self.decision in ("missing", "conflict"):
                from dandi.organize import OrganizeImpossibleError

                raise OrganizeImpossibleError("Subject evidence " + self.decision)
            supplied = []
            if self.decision == "match" and self.case.ambiguous:
                supplied = [
                    {"path": str(p), "subject_id": expected}
                    for p in candidates
                    if p not in self.inputs
                ]
            # The CLI mutates the incoming dictionaries as usual. The prior rows
            # are discarded before filename generation and file operations.
            return assign(metadata + supplied, labels)

        return checking

    def result(self):
        return dict(
            decision=self.decision,
            resolver_ns=self.ns,
            **{key: self.count[key] for key in METRICS},
        )
