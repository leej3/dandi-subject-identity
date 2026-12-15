"""Replay the frozen analysis using only the Python standard library."""

import csv, gzip, io, json
from collections import Counter, defaultdict
from pathlib import Path


def analyze(i, row):
    paths = row["paths"]
    n = sum(paths.values())
    organized = n - paths.get("outside", 0)
    c = dict(
        dandiset=i,
        assets=row["assets"],
        nwb=n,
        organized=organized,
        hint=organized - paths.get("ok", 0),
        hint_sub=sum(v for k, v in paths.items() if "subject" in k),
        hint_ses=sum(v for k, v in paths.items() if "session" in k),
    )
    folders = defaultdict(list)
    all_ids, root_ids = {}, {}
    for subject, key, folder, match, num in row["groups"]:
        all_ids[subject] = key
        if folder:
            root_ids[subject] = key
            folders[folder].append((subject, key, match, num))
    for name, values in [("root_batch_reject", root_ids), ("batch_reject", all_ids)]:
        c[name] = int(len(set(values.values())) < len(values))
    counts = Counter()
    for group in folders.values():
        counts["multiple_ids"] += len(group) > 1
        by_key = Counter(key for _, key, match, _ in group if match)
        counts["collision_orders"] += sum(v * (v - 1) for v in by_key.values())
        for _, _, match, num in group:
            if match:
                counts["stricter"] += num
                if len(group) == 1 and num > 1:
                    counts["repeat_folder"] += 1
                    counts["followup_files"] += num - 1
    for k in (
        "multiple_ids",
        "collision_orders",
        "stricter",
        "repeat_folder",
        "followup_files",
    ):
        c[k] = counts[k]
    return c


def main():
    data = json.loads(gzip.decompress(Path("data/features.json.gz").read_bytes()))
    index = json.loads(Path("data/index.json").read_text())
    if data.keys() != index.keys() or any(
        v["assets"] != index[i][0] for i, v in data.items()
    ):
        raise ValueError("Snapshot and manifest inventory differ")
    rows = [analyze(i, data[i]) for i in sorted(data)]
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=rows[0], lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    expected = Path("results/public-drafts.csv").read_text()
    if out.getvalue() != expected:
        import difflib

        raise ValueError(
            "\n".join(
                list(
                    difflib.unified_diff(
                        expected.splitlines(), out.getvalue().splitlines(), n=0
                    )
                )[:12]
            )
        )
    print(f"{len(rows)} drafts match the archived results")
    for k in list(rows[0])[1:]:
        vals = [r[k] for r in rows if r[k]]
        print(k, len(vals), "drafts, total", sum(vals))


if __name__ == "__main__":
    main()
