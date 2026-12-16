"""Compare filesystem and annex cache behavior using disposable private repositories."""

from argparse import ArgumentParser
from collections import Counter
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tarfile
from tempfile import TemporaryDirectory
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = "89499b0c30ce25110b466f7b860583a5282d48b5"
CACHE = "93cb66ee826298fac81e5b48e2208971e2a0efc4"
SIZES = (1, 5, 43, 100)
AMBIGUOUS = "M_1"
PLAIN = "M1"


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo, *args], text=True).strip()


def export(cli, revision, destination):
    commit = git(cli, "rev-parse", "--verify", f"{revision}^{{commit}}")
    with subprocess.Popen(
        ["git", "-C", cli, "archive", commit, "dandi"], stdout=subprocess.PIPE
    ) as proc:
        with tarfile.open(fileobj=proc.stdout, mode="r|") as tar:
            tar.extractall(destination, filter="data")
        assert proc.wait() == 0
    return commit


def dataset(repo):
    repo.mkdir()
    git(repo, "init", "-q", "--template=")
    git(repo, "config", "--local", "annex.private", "true")
    assert git(repo, "config", "--local", "annex.private") == "true"
    git(repo, "config", "--local", "user.email", "fixture@example.invalid")
    git(repo, "config", "--local", "user.name", "Synthetic fixture")
    git(repo, "annex", "init", "local-test")
    assert git(repo, "config", "--local", "annex.private") == "true"
    (repo / "dandiset.yaml").write_text("identifier: DANDI:000001\n")


def path_for(root, subject, session):
    sub = "sub-" + subject.replace("_", "+").replace("-", "+")
    return root / sub / f"{sub}_ses-{session.replace('_', '+').replace('-', '+')}.nwb"


def annex(repo, files):
    # All git-annex operations run in the Pixi environment, without remotes.
    git(
        repo,
        "annex",
        "add",
        "--backend=SHA256E",
        "--",
        *(p.relative_to(repo) for p in files),
    )
    for p in files:
        assert p.is_symlink() and p.is_file()
        assert p.resolve().name == f"SHA256E-s{p.stat().st_size}--{sha(p)}.nwb"


def drop(repo, files):
    assert repo.is_relative_to(HERE) and not git(repo, "remote")
    keys = [p.readlink() for p in files]
    git(repo, "annex", "drop", "--force", "--", *(p.relative_to(repo) for p in files))
    for p, k in zip(files, keys, strict=True):
        assert p.readlink() == k and not p.exists()


def invoke(python, source, home, repo, **job):
    home.mkdir(exist_ok=True)
    env = dict(
        os.environ,
        HOME=str(home),
        XDG_CACHE_HOME=str(home),
        TMPDIR=str(home),
        PYTHONPATH=os.pathsep.join([str(source), str(ROOT)]),
        DANDI_NO_ET="1",
        DANDI_CACHE="ignore" if job.pop("ignore", False) else "",
        PYTHONHASHSEED="0",
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONNOUSERSITE="1",
    )
    payload = json.dumps(dict(job, root=str(repo), source=str(source)))
    start = perf_counter_ns()
    data = subprocess.check_output(
        [python, HERE / "worker.py"], cwd=home, env=env, text=True, input=payload
    )
    return json.loads(data), perf_counter_ns() - start


def make_sources(base, python, source, count, plain):
    identities = [
        (s, f"w{i:03}")
        for i in range(count)
        for s in ([AMBIGUOUS, PLAIN] if plain else [AMBIGUOUS])
    ]
    identities += [("M-1", "conflict"), (AMBIGUOUS, "D_1"), (AMBIGUOUS, "D-1")]
    files = {(s, t): base / "inputs" / s / f"{t}.nwb" for s, t in identities}
    versions, _ = invoke(
        python,
        source,
        base / "generator",
        base,
        create=[(str(p), s, t) for (s, t), p in files.items()],
    )
    return files, versions


def rows_for(repo, files, subject):
    for f in files:
        path = str(f.relative_to(repo))
        md = dict(
            path=path,
            digest={"dandi:sha2-256": sha(f)},
            wasAttributedTo=[dict(schemaKey="Participant", identifier=subject)],
            wasGeneratedBy=[
                dict(
                    schemaKey="Session",
                    identifier=f.stem.split("_ses-")[-1].replace("+", "_"),
                )
            ],
        )
        yield dict(path=path, metadata=md)


class Trial:
    def __init__(self, base, python, source, inputs, rows, subject, rep=1):
        self.python, self.source, self.base = python, source, base
        self.repo, self.home = base / "repo", base / "home"
        self.inputs, self.rows, self.subject, self.rep = inputs, rows, subject, rep
        dataset(self.repo)

    def populate(self, n):
        files = []
        for i in range(n):
            session = f"w{i:03}"
            path = path_for(self.repo, self.subject, session)
            path.parent.mkdir(exist_ok=True)
            shutil.copyfile(self.inputs[self.subject, session], path)
            files.append(path)
        annex(self.repo, files)
        return files

    def step(
        self,
        name,
        session,
        *,
        subject=None,
        refuse=False,
        home=None,
        iterations=1,
        retain=False,
        **options,
    ):
        subject = subject or self.subject
        sessions = (
            [session]
            if iterations == 1
            else [f"w{i:03}" for i in range(1, iterations + 1)]
        )
        inputs = [self.inputs[subject, s] for s in sessions]
        targets = [path_for(self.repo, subject, s) for s in sessions]
        before = set(self.repo.glob("sub-*/*.nwb"))
        records, wall = invoke(
            self.python,
            self.source,
            home or self.home,
            self.repo,
            inputs=list(map(str, inputs)),
            prior_id=self.subject,
            **options,
        )
        expected = set() if refuse else set(targets)
        after = set(self.repo.glob("sub-*/*.nwb"))
        assert after == before | expected, (
            name,
            len(before),
            len(expected),
            len(after),
        )
        for f, t in zip(inputs, targets, strict=True):
            if t in expected:
                assert sha(t) == sha(f)
                if not retain:
                    t.unlink()
        assert len(records) == iterations
        for i, obs in enumerate(records):
            assert obs["exit"] == int(refuse), (name, obs)
            assert obs["prior"] == len(before) + i
            assert obs["mock_gets"] == int(options.get("flag", False))
            self.rows.append(
                dict(
                    test=name,
                    label="plain" if self.subject == PLAIN else "plus",
                    rep=self.rep,
                    step=i + 1,
                    process_ns=wall if iterations == 1 else "",
                    **obs,
                )
            )
        return records[-1]

    def cold_to_drop(self, n, commit):
        paths = self.populate(n)
        checked = not (self.subject == PLAIN and commit in {BASE, CACHE})
        for test, session in (("cold", "w100"), ("warm", "w101"), ("dropped", "w102")):
            if test == "dropped":
                drop(self.repo, paths)
            blocked = checked and commit == BASE and test == "dropped"
            obs = self.step(test, session, refuse=blocked)
            assert obs["metadata_reads"] == n * (checked and test == "cold")
            assert obs["sha256_reads"] == n * (
                checked and test == "cold" and commit != BASE
            )
            assert obs["stat_hits"] == n * (checked and test == "warm")
            assert obs["annex_hits"] == n * (
                checked and test == "dropped" and not blocked
            )
            if not obs["metadata_reads"]:
                assert obs["hdf5_opens"] == obs["payload_opens"] == 0
            for path in paths:
                assert path.is_symlink() and path.exists() == (test != "dropped")
        print(commit[:8], self.subject, n, self.rep, "complete", flush=True)


def controls(base, python, source, files, rows, commit):
    # Every worker starts in a new process except the growing sequence.
    with TemporaryDirectory(dir=base) as tmp:
        trial = Trial(Path(tmp), python, source, files, rows, AMBIGUOUS)
        paths = trial.populate(1)
        draft = list(rows_for(trial.repo, paths, AMBIGUOUS))
        trial.step("locked-conflict", "conflict", subject="M-1", refuse=True)
        drop(trial.repo, paths)
        assert (
            trial.step("dropped-conflict", "conflict", subject="M-1", refuse=True)[
                "annex_hits"
            ]
            == 1
        )
        assert (
            trial.step("cached-and-listed", "w100", flag=True, rows=draft)["annex_hits"]
            == 1
        )
        assert (
            trial.step("disabled", "w101", ignore=True, refuse=True)["annex_hits"] == 0
        )
        # Keep the verified SHA-256 and path, change only the archived participant ID.
        participant = draft[0]["metadata"]["wasAttributedTo"][0]
        participant["identifier"] = "M-1"
        trial.step(
            "disagreement", "w102", flag=True, rows=draft, refuse=commit != CACHE
        )
        participant["identifier"] = AMBIGUOUS
        # Use a new home to start without either cache.
        empty = trial.base / "empty"
        trial.step("no-cache", "w100", home=empty, refuse=True)
        obs = trial.step("draft-match", "w101", home=empty, flag=True, rows=draft)
        assert obs["annex_hits"] == 0 and obs["payload_opens"] == 0
        trial.step(
            "draft-conflict",
            "conflict",
            home=empty,
            subject="M-1",
            flag=True,
            rows=draft,
            refuse=True,
        )
        draft[0]["metadata"]["digest"]["dandi:sha2-256"] = "0" * 64
        trial.step(
            "draft-digest", "w102", home=empty, flag=True, rows=draft, refuse=True
        )
        # No archive-only ID should have been promoted into the local cache.
        trial.step("after-draft", "w101", home=empty, refuse=True)
        print("Dropped and archive controls complete", flush=True)
        trial.step("growth", "w001", iterations=52, retain=True)
        growth = rows[-52:]
        assert sum(r["stat_hits"] for r in growth) == 1326
        assert sum(r["annex_hits"] for r in growth) == 52
        assert not any(r["payload_opens"] or r["hdf5_opens"] for r in growth)
    with TemporaryDirectory(dir=base) as tmp:
        trial = Trial(Path(tmp), python, source, files, rows, AMBIGUOUS)
        path = path_for(trial.repo, AMBIGUOUS, "D_1")
        path = path.with_name(path.stem + "_behavior.nwb")
        path.parent.mkdir()
        shutil.copyfile(files[AMBIGUOUS, "D_1"], path)
        annex(trial.repo, [path])
        trial.step("locked-session", "D_1")
        drop(trial.repo, [path])
        assert trial.step("dropped-session", "D_1")["annex_hits"] == 1
        assert (
            trial.step("dropped-session-conflict", "D-1", refuse=True)["annex_hits"]
            == 1
        )
    print("Growth and session controls complete", flush=True)


def run(args):
    if not __debug__:
        raise RuntimeError("Enable Python assertions")
    assert not args.out.exists() and args.reps > 0
    assert all(1 <= n <= 100 for n in args.sizes)
    args.cli = args.cli.resolve()
    for tool in ("git", "git-annex"):
        assert Path(shutil.which(tool)).is_relative_to(ROOT / "experiments/annex/.pixi")
    for key in tuple(os.environ):
        if key.startswith("GIT_"):
            del os.environ[key]
    os.environ.update(
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
        GIT_TERMINAL_PROMPT="0",
        GIT_ALLOW_PROTOCOL="",
    )
    python = args.cli / ".venv/bin/python"
    with TemporaryDirectory(dir=HERE, prefix=".work-") as work:
        base = Path(work)
        os.environ.update(HOME=work, TMPDIR=work, XDG_CACHE_HOME=work)
        source = base / "src"
        target = export(args.cli, args.ref, source)
        sources = {target: source}
        if args.with_baseline:
            assert target not in (BASE, CACHE)
            sources[BASE] = base / "baseline"
            export(args.cli, BASE, sources[BASE])
        assert not (target == BASE and args.controls)
        files, versions = make_sources(base, python, source, 103, args.plain)
        tools = dict(
            git=git(base, "--version"),
            annex=git(base, "annex", "version", "--raw"),
            **versions,
        )
        rows = {commit: [] for commit in sources}
        # Alternate the starting revision between paired trials to reduce timing drift.
        order = list(sources)
        for s in [AMBIGUOUS, PLAIN] if args.plain else [AMBIGUOUS]:
            for n in args.sizes:
                for rep in range(1, args.reps + 1):
                    for commit in order:
                        with TemporaryDirectory(dir=base) as tmp:
                            trial = Trial(
                                Path(tmp),
                                python,
                                sources[commit],
                                files,
                                rows[commit],
                                s,
                                rep,
                            )
                            trial.cold_to_drop(n, commit)
                    order.reverse()
        if args.controls:
            controls(base, python, source, files, rows[target], target)
        sizes = [p.stat().st_size for p in files.values()]

    for commit, records in rows.items():
        out = args.out
        if args.with_baseline:
            out /= "baseline" if commit == BASE else "final"
        paired = next((c for c in sources if c != commit), None)
        save(args, out, records, commit, tools, sizes, target, paired)


def save(args, out, rows, commit, tools, sizes, generator, paired):
    out.mkdir(parents=True)
    table = out / "observations.csv"
    with table.open("w", newline="") as fp:
        w = csv.DictWriter(fp, rows[0].keys(), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    proof = dict(
        cli=commit,
        sizes=args.sizes,
        reps=args.reps,
        plain=args.plain,
        controls=args.controls and commit != BASE,
        generator_cli=generator,
        paired_cli=paired,
        versions=tools,
        system=platform.system(),
        machine=platform.machine(),
        min_bytes=min(sizes),
        max_bytes=max(sizes),
        observations=sha(table),
        scripts={
            str(p.relative_to(ROOT)): sha(p)
            for p in (
                HERE / "measure.py",
                HERE / "worker.py",
                ROOT / "experiments/support.py",
            )
        },
        annex_lock=sha(ROOT / "experiments/annex/pixi.lock"),
    )
    (out / "capture.json").write_text(
        json.dumps(proof, sort_keys=True, indent=2) + "\n"
    )
    print(Counter(row["test"] for row in rows))


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--cli", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--ref", default="HEAD")
    p.add_argument("--sizes", type=int, nargs="+", default=SIZES)
    p.add_argument("--reps", type=int, default=1)
    p.add_argument("--plain", action="store_true")
    p.add_argument("--controls", action="store_true")
    p.add_argument(
        "--with-baseline",
        action="store_true",
        help="Alternate paired trials against the pre-cache CLI and save both under --out",
    )
    run(p.parse_args())
