"""Exact coverage scenarios on paired, newly blocked correct reuses."""

from collections import Counter, defaultdict
import csv

from . import STRATEGIES, restore

SCENARIOS = ("recording", "session", "new-session")


def read_histograms(blocked, snapshot, paired, dandiset=None, scenario=None):
    """Reconcile the archive-stratified histograms with the paired comparison."""

    def selected(row):
        return (
            row["order"] == "primary"
            and row["scenario"] in SCENARIOS
            and (not dandiset or row["dandiset"] == dandiset)
            and (not scenario or row["scenario"] == scenario)
        )

    def read(path, by_archive):
        result = Counter()
        with path.open(newline="") as f:
            for row in csv.DictReader(f):
                if not selected(row):
                    continue
                n, ok, count = (int(row[k]) for k in ("files", "eligible", "count"))
                if n < 0 or ok not in (0, 1) or (ok and not n) or count <= 0:
                    raise ValueError("Invalid exposure or count")
                key = (row["scenario"], row["dandiset"], n, ok)
                if by_archive:
                    m = int(row["archive_files"])
                    if not 0 <= m <= n:
                        raise ValueError("Impossible archive coverage")
                    if row["check"] not in ("subject", "session", "both"):
                        raise ValueError("Unknown evidence field")
                    key += (m, row["check"])
                result[key] += count
        return result

    stratified = read(snapshot, True)
    collapsed = Counter()
    groups = defaultdict(Counter)
    by_draft = defaultdict(Counter)
    for (name, draft, n, ok, m, field), count in stratified.items():
        collapsed[name, draft, n, ok] += count
        groups[name][n, ok, m, field] += count
        per = by_draft[name, draft]
        per["blocked"] += count
        per["eligible"] += ok * count
        if ok and n == m:
            per["participant_only"] += (field == "subject") * count
            per["archive"] += count
    if collapsed != read(blocked, False):
        raise ValueError("Snapshot rows differ from paired blocked rows")
    with paired.open(newline="") as f:
        for row in csv.DictReader(f):
            if (
                selected(row)
                and row["release"] == "reuse"
                and row["proposal"] == "blocked"
            ):
                counts = by_draft[row["scenario"], row["dandiset"]]
                counts["new"] += int(row["trials"])
                if row["complete"] == "reuse":
                    counts["restored"] += int(row["trials"])
    if any(
        c["blocked"] > c["new"] or c["restored"] != c["eligible"]
        for c in by_draft.values()
    ):
        raise ValueError("Evidence blocks do not reconcile with paired transitions")
    return {
        name: groups[name] for name in SCENARIOS if not scenario or name == scenario
    }, by_draft


def by_dandiset(by_draft):
    for (scenario, draft), counts in sorted(by_draft.items()):
        yield dict(
            scenario=scenario,
            dandiset=draft,
            all_new_blocks=counts["new"],
            excluded=counts["new"] - counts["blocked"],
            blocked=counts["blocked"],
            eligible=counts["eligible"],
            participant_only=counts["participant_only"],
            archive=counts["archive"],
            still_blocked=counts["blocked"] - counts["archive"],
        )


def assumptions():
    """Predefined illustrative cases. Overlap varies within feasible bounds."""
    for c in (0, 0.5, 0.9, 0.99, 1):
        for a in (0, 0.5, 0.9, 0.99, 1):
            for joint in sorted({max(0, c + a - 1), c * a, min(c, a)}):
                for local in (0, 0.9, 1):
                    for clustered in (False, True):
                        yield dict(
                            cache=c,
                            archive=a,
                            local=local,
                            overlap=joint,
                            clustered=clustered,
                        )


def sensitivity(name, hist):
    total = sum(hist.values())
    bins = Counter()
    for (n, ok, _, _), count in hist.items():
        if ok:
            bins[n] += count
    for settings in assumptions():

        def recovered(strategy, params):
            return sum(
                count * restore(n, strategy, **params) for n, count in bins.items()
            )

        c = recovered("cache", settings)
        cl = recovered("cache-local-archive", dict(settings, archive=0, overlap=0))
        for strategy in STRATEGIES:
            found = recovered(strategy, settings)
            extra = None
            if strategy == "cache-archive":
                extra = found - c
            if strategy == "cache-local-archive":
                extra = found - cl
            yield dict(
                scenario=name,
                strategy=strategy,
                unit="folder" if settings["clustered"] else "recording",
                cache=settings["cache"],
                local=settings["local"],
                archive=settings["archive"],
                overlap=round(settings["overlap"], 6),
                blocked=total,
                eligible=sum(bins.values()),
                expected_reuse=round(found, 6),
                still_blocked=round(total - found, 6),
                archive_increment="" if extra is None else round(extra, 6),
            )


def required(name, hist):
    """Find the least union coverage for a target fraction of all blocks."""
    total = sum(hist.values())
    eligible = sum(count for (_, ok, _, _), count in hist.items() if ok)
    for unit in ("recording", "folder"):
        for target in (0.5, 0.9, 0.95, 0.99):
            threshold = None
            if total and eligible >= total * target:
                lo, hi = 0.0, 1.0
                for _ in range(48):
                    mid = (lo + hi) / 2
                    found = sum(
                        count * mid ** (n if unit == "recording" else 1)
                        for (n, ok, _, _), count in hist.items()
                        if ok
                    )
                    if found >= total * target:
                        hi = mid
                    else:
                        lo = mid
                threshold = round(hi, 10)
            yield dict(
                scenario=name,
                unit=unit,
                target=target,
                blocked=total,
                eligible=eligible,
                required_coverage=threshold,
            )


def optimistic(name, hist):
    """Count files with recorded archive fields as already posted and trusted."""
    total = sum(hist.values())
    eligible = {(n, m, field): count for (n, ok, m, field), count in hist.items() if ok}
    covered = Counter()
    for (n, m, field), count in eligible.items():
        if n == m:
            covered[field] += count
    for c in (0, 0.5, 0.9, 0.99, 1):
        for clustered in (False, True):
            cached = joint = 0
            for (n, m, _), count in eligible.items():
                cached += count * restore(n, "cache", cache=c, clustered=clustered)
                joint += count * (
                    1
                    if m == n
                    else restore(n - m, "cache", cache=c, clustered=clustered)
                )
            yield dict(
                scenario=name,
                unit="folder" if clustered else "recording",
                cache=c,
                blocked=total,
                needs_session=sum(
                    count
                    for (_, _, _, field), count in hist.items()
                    if field != "subject"
                ),
                earlier_files=sum(n * count for (n, m, _), count in eligible.items()),
                archive_fields=sum(m * count for (n, m, _), count in eligible.items()),
                cache_alone=round(cached, 6),
                participant_only=covered["subject"],
                archive_alone=sum(covered.values()),
                cache_then_archive=round(joint, 6),
                archive_increment=round(joint - cached, 6),
                still_blocked=round(total - joint, 6),
            )
