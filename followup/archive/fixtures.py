"""Select public test cases in memory. Keep identities out of recorded results."""

from dataclasses import dataclass
import json
from pathlib import Path
import re
import subprocess

from experiments.support import ROOT, digest, make
from lookup.acquire import select, participant

INDEX = ROOT / "data/index.json"
INDEX_HASH = "4482a953d2b84387e94caebd626df2a8adf52bb8f0e33893518fc912722590e0"
SHA = "dandi:sha2-256"


@dataclass
class Case:
    name: str
    draft: str
    assets: list
    subject: str
    session: str = "NewVisit"
    field: str = "subject_id"
    match: bool = True

    @property
    def folder(self):
        return Path(self.assets[0]["path"]).parent


def identifier(md, relation, kind):
    ids = [
        v.get("identifier")
        for v in md.get(relation) or []
        if v.get("schemaKey") == kind
    ]
    return ids[0] if len(ids) == 1 else None


def session(md):
    return identifier(md, "wasGeneratedBy", "Session")


def select_cases(directory):
    assert digest(INDEX) == INDEX_HASH
    index = json.loads(INDEX.read_bytes())

    def objects(d):
        p = directory / f"{d}.json"
        assert digest(p) == index[d][1]
        items = json.loads(p.read_bytes())
        assert len(items) == index[d][0]
        return [a for a in items if a["path"].endswith(".nwb")]

    for number in ("001460", "001706", "001092"):
        assets = objects(number)
        subject = participant(assets[0])
        assert all(participant(a) == subject for a in assets)
        yield Case("repeat-" + number, number, assets, subject)

    for number in ("000246", "001250"):
        first, other = select(directory, index, number, True)
        yield Case(
            "different-" + number, number, [first], participant(other), match=False
        )
        if number == "001250":
            yield Case("mixed", number, [first, other], participant(first), match=False)
    for a in objects("001538"):
        sid = session(a)
        if not sid:
            continue
        label = re.sub("[^A-Za-z0-9+]", "+", sid)
        if "+" in label and f"_ses-{label}_" in a["path"]:
            changed = label.replace("+", "_", 1)
            if changed == sid:
                changed = label.replace("+", "-", 1)
            for name, value in [("session-match", sid), ("session-conflict", changed)]:
                yield Case(
                    name,
                    "001538",
                    [a],
                    participant(a),
                    value,
                    "session_id",
                    value == sid,
                )
            return
    raise ValueError("No session fixture found")


def synthetic(base):
    source = base / "prior.nwb"
    make(source, "A_B", "1")
    md = dict(
        path="sub-A+B/sub-A+B_ses-1.nwb",
        local=str(source),
        contentSize=source.stat().st_size,
        digest={SHA: digest(source)},
        wasAttributedTo=[dict(schemaKey="Participant", identifier="A_B")],
        wasGeneratedBy=[dict(schemaKey="Session", identifier="1")],
    )
    return Case("synthetic", "000000", [md], "A_B")


def prepare(base, cases):
    repos = {}
    for case in cases:
        rows = []
        for a in case.assets:
            assert (
                len(Path(a["path"]).parts) == 2
                and Path(a["path"]).parent == case.folder
            )
            assert case.folder.name.startswith("sub-") and a["path"].endswith(".nwb")
            assert re.fullmatch("[0-9a-f]{64}", a["digest"][SHA])
            rows.append(
                {k: a[k] for k in ("path", "digest", "contentSize", "local") if k in a}
            )
        repos[str(base / case.name)] = rows
    result = subprocess.run(
        [
            "pixi",
            "run",
            "--locked",
            "--manifest-path",
            "experiments/annex/pixi.toml",
            "python",
            str(Path(__file__).with_name("annex.py")),
        ],
        input=json.dumps(repos),
        capture_output=True,
        text=True,
        check=True,
        cwd=ROOT,
    )
    for case in cases:
        (base / case.name / "dandiset.yaml").write_text(
            f"identifier: DANDI:{case.draft}\n"
        )
    return result.stdout.strip()
