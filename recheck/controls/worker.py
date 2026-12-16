"""Drive real Click commands on disk. Replace the HTTP transport only."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from experiments.cases import CASES
from experiments.support import digest, peek
from followup.trials import WORKFLOWS, exercise
from followup.trials.exercise import original, snap

from .draft import Draft, asset


def dataset(root):
    root.mkdir(exist_ok=True, parents=True)
    (root / "dandiset.yaml").write_text("identifier: DANDI:000001\n")


def snapshot(root):
    return {p.relative_to(root).as_posix(): sha for p, sha in snap(root).items()}


def reason(detail):
    for fragment, label in [
        ("missing from this checkout", "git"),
        ("Cannot check the public draft", "draft"),
        ("draft metadata path", "path"),
        ("Multiple subject spellings", "aliases"),
    ]:
        if fragment in detail:
            return label
    return exercise.identify(detail)


def orphan(root, old):
    sha = digest(old)
    key = f"SHA256E-s{old.stat().st_size}--{sha}.nwb"
    p = root / "sub-A+B/sub-A+B_ses-1.nwb"
    p.parent.mkdir(parents=True)
    p.symlink_to(
        os.path.relpath(root / ".git/annex/objects/XY/ZZ" / key / key, p.parent)
    )


def git_hide(root, path):
    """Put the path in a disposable index without commits or git-annex."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(
        GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_ALLOW_PROTOCOL=""
    )
    for args in [
        ["init", "--quiet", "--template="],
        ["add", "--", path],
        ["update-index", "--skip-worktree", "--", path],
    ]:
        subprocess.run(["git", *args], cwd=root, env=env, check=True)


class Run:
    def __init__(self, arm, work, role):
        self.arm = arm
        self.role = role
        self.work = work
        self.home = work / arm
        self.inputs = work / "inputs"
        self.identities = json.loads((work / "ids.json").read_text())
        self.proof = {}
        self.hidden = {}

    def draft(self, root, before):
        name = root.name
        hidden = self.hidden.get(name, {})
        if name in ("partial-omission", "absent-folder"):
            folder = "A-B" if name == "partial-omission" else "A+B"
            omitted = root.parent / f"{name}-outside.nwb"
            hidden = {f"sub-{folder}/sub-{folder}_ses-4.nwb": digest(omitted)}
        records = []
        for path, sha in (before | hidden).items():
            if sha not in self.identities:
                if name.startswith("link-"):
                    sha = digest(self.inputs / "old.nwb")
                else:
                    continue
            subject, session = self.identities[sha]
            row = asset(path, subject, session, sha)
            md = row["metadata"]
            if name == "link-digest":
                md["digest"]["dandi:sha2-256"] = "f" * 64
            if name in ("link-unknown", "unknown"):
                del md["wasAttributedTo"]
            if name == "multiple":
                md["wasAttributedTo"].append(
                    dict(schemaKey="Participant", identifier="A-B")
                )
            if name == "wrong-path":
                md["path"] = "sub-A+B/elsewhere.nwb"
            if name == "session-unknown":
                del md["wasGeneratedBy"]
            if name != "no-record":
                records.append(row)
        return Draft(records, name), hidden

    def invoke(self, root, paths, arm, explicit=True, existing=None, mode="copy"):
        from click.testing import CliRunner
        from dandi.cli.cmd_organize import organize

        prior = existing or []
        inputs = [digest(p) for p in paths]
        supplied = [digest(p) for p in prior]
        before = snapshot(root)
        draft, hidden = self.draft(root, before)
        args = ["-J", "1", "-f", mode, "--dandiset-path", str(root)]
        if explicit:
            args.append("--required-field=session_id")
        if arm == "opt-in":
            args.append("--archive-lookup")
        with draft.intercept(), original.measure([root / p for p in before]):
            result = CliRunner().invoke(organize, [*args, *map(str, prior + paths)])
        count = original.COUNTS.copy()
        after = snapshot(root)
        assert before.items() <= after.items()
        added = {sha: p for p, sha in after.items() if p not in before}
        assert len(added) == len(after) - len(before)
        assert set(added) <= set(inputs + supplied)
        if result.exit_code:
            assert result.exit_code == 1 and before == after, (root, result.exception)
            cause = reason(result.output + str(result.exception))
            placement = "reject"
        else:
            assert set(inputs) <= set(added)
            cause = "ok"
            placement = ",".join(added[sha].split("/")[0][4:] for sha in inputs)
        key = f"{self.arm}-{self.role}-{len(self.proof):03d}"
        self.proof[key] = dict(
            root=root.relative_to(self.work).as_posix(),
            policy=arm,
            mode=mode,
            explicit=explicit,
            incoming=inputs,
            supplied=supplied,
            before=before,
            after=after,
            hidden=hidden,
            draft=draft.records,
            queries=draft.log,
            connections=count["connections"],
            warning=draft.warnings,
            exit=result.exit_code,
            reason=cause,
            placement=placement,
        )
        self.last_result = result
        return dict(
            arm=arm,
            exit=result.exit_code,
            reason=cause,
            placement=placement,
            incoming=len(inputs),
            added=len(added),
            files=len(after),
            session_labels=sum("_ses-" in p for p in after),
            preserved=1,
            old_opens=count["old_opens"],
            old_hdf5=count["old_hdf5"],
            requests=len(draft.log),
            missing_warning=draft.warnings,
            connections=count["connections"],
            proof=key,
        )

    def setup(self, root, paths, mode):
        self.invoke(root, paths, self.arm, mode=mode)
        return self.last_result

    def controls(self):
        for name, case in CASES.items():
            root = self.home / "cli" / name
            dataset(root)
            prior = []
            for i, (label, _, session) in enumerate(case.prior):
                p = root / f"sub-{label}/sub-{label}_ses-{session}.nwb"
                p.parent.mkdir(exist_ok=True)
                shutil.copyfile(self.inputs / name / f"old{i}.nwb", p)
                prior.append(p)
            paths = [
                self.inputs / name / f"new{i}.nwb" for i in range(len(case.incoming))
            ]
            row = self.invoke(
                root, paths, self.arm, existing=prior if case.include_prior else []
            )
            if name.endswith("-modality"):
                assert any(
                    p.name.endswith("_behavior.nwb") for p in root.rglob("*.nwb")
                )
            yield dict(case=name, **row)

    def cache(self, transfer):
        base = self.work / "release" / self.arm if transfer else self.home
        for state, mode, root in original.scenarios(base, transfer):
            if state == "annex":
                dataset(root)
                orphan(root, self.inputs / "old.nwb")
            old = next(root.rglob("*.nwb"), root / "sub-A+B/sub-A+B_ses-1.nwb")
            with original.measure([old]):
                prior = peek(old)
            assert not original.COUNTS
            if prior is not None:
                expected = self.identities[digest(old)]
                assert [prior["subject_id"], prior["session_id"]] == expected
            actual = (
                original.actual_mode(root.with_suffix(".nwb"), old)
                if mode == "auto"
                else mode
            )
            yield dict(
                state=state,
                mode=mode,
                effective_mode=actual,
                hit=int(prior is not None),
                **self.invoke(root, [self.inputs / "new.nwb"], self.arm),
            )

    def partial(self):
        for name in (
            "git-omission",
            "git-folder",
            "matching-paged",
            "unknown",
            "multiple",
            "wrong-path",
            "incomplete",
            "offline",
            "no-record",
            "link-match",
            "link-digest",
            "link-unknown",
            "session-match",
            "session-conflict",
            "session-unknown",
        ):
            root = self.home / "partial" / name
            dataset(root)
            incoming = "new"
            path = "sub-A+B/sub-A+B_ses-4.nwb"
            key = "collision"
            if name.startswith("link-"):
                orphan(root, self.inputs / "old.nwb")
            else:
                if name == "git-omission":
                    path = path.replace("A+B", "A-B")
                    visible = root / "sub-A-B/sub-A-B_ses-1.nwb"
                    visible.parent.mkdir()
                    shutil.copyfile(self.inputs / "old.nwb", visible)
                if name.startswith("session-"):
                    path = "sub-A-B/sub-A-B_ses-D-1.nwb"
                    key = "s1"
                    incoming = "s3" if name == "session-conflict" else "s2"
                if name in ("matching-paged", "multiple", "unknown"):
                    path = "sub-A-B/sub-A-B_ses-1.nwb"
                    key = "old"
                old = root / path
                old.parent.mkdir(exist_ok=True)
                shutil.copyfile(self.inputs / f"{key}.nwb", old)
                self.hidden[name] = {path: digest(old)}
                if name.startswith("git-"):
                    git_hide(root, path)
                old.unlink()
                if name != "git-omission":
                    old.parent.rmdir()
            row = self.invoke(root, [self.inputs / f"{incoming}.nwb"], self.arm)
            yield dict(case=name, **row)

    def scenarios(self):
        for workflow in WORKFLOWS:
            for row in exercise.scenarios(self.arm, self.home, self.inputs, workflow):
                if row["step"] == "inspect":
                    # The previous harness shares columns with a batch trial.
                    # Direct validation has neither an HTTP request nor a CLI exit.
                    row.pop("attempts")
                    row.update(requests=0, missing_warning=0, proof="")
                yield row


def main():
    role, arm, target = sys.argv[1:]
    work = Path(target)
    sys.addaudithook(original.hook)
    import dandi
    from dandi.pynwb_utils import metadata_cache
    import h5py
    import requests

    assert Path(dandi.__file__).parent.parent == Path(os.environ["PYTHONPATH"])
    assert Path(metadata_cache._memory.location).is_relative_to(work)
    init = h5py.File.__init__

    def trace(self, name, *args, **kwargs):
        original.record(
            (
                name
                if isinstance(name, (str, bytes, os.PathLike))
                else getattr(name, "name", name)
            ),
            "hdf5",
        )
        init(self, name, *args, **kwargs)

    def block(*args, **kwargs):
        raise AssertionError("Unexpected HTTP request")

    h5py.File.__init__ = trace
    requests.Session.send = block
    if role == "make":
        exercise.generate(work / "inputs")
        ids = {}
        for p in (work / "inputs").rglob("*.nwb"):
            with h5py.File(p, "r") as f:
                ids[digest(p)] = [
                    f["general/subject/subject_id"].asstr()[()],
                    f["general/session_id"].asstr()[()],
                ]
        (work / "ids.json").write_text(json.dumps(ids))
        return
    run = Run(arm, work, role)
    # Reuse the frozen sequences. Only their test harness is adapted.
    original.dataset = dataset
    original.organize = run.setup
    exercise.invoke = run.invoke
    if role == "seed":
        for target in ("default", "opt-in"):
            original.setup(run.home / target, run.inputs, transfer=True)
        rows = {}
    elif role == "exercise":
        rows = dict(
            cli=list(run.controls()),
            defaults=list(exercise.defaults(arm, run.home, run.inputs)),
            scenarios=list(run.scenarios()),
            partial=list(run.partial()),
        )
        original.setup(run.home, run.inputs)
    else:
        rows = {"cache": list(run.cache(role == "transfer"))}
    (run.home / f"{role}.json").write_text(json.dumps(dict(rows=rows, proof=run.proof)))


if __name__ == "__main__":
    main()
