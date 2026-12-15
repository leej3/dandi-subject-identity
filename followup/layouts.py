"""Exercise actual git-annex backends and Git directories, with synthetic HTTP responses."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from experiments.support import SCRATCH, digest, isolate, organize, make
from .pin import stage, verify, ORGANIZE

REL = "sub-A+B/sub-A+B_ses-1.nwb"
KINDS = ("SHA256E", "SHA256", "SHA512E", "MD5E")


def create(work):
    def git(*args):
        return subprocess.check_output(
            ["git", "-C", str(root), *args], text=True
        ).strip()

    os.environ.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    for directory in ("nested", "external"):
        root = work / directory
        root.mkdir()
        extra = (
            []
            if directory == "nested"
            else ["--separate-git-dir", str(work / "git-data")]
        )
        git("init", "-q", *extra)
        git("config", "--local", "annex.private", "true")
        git("config", "user.name", "Fixture")
        git("config", "user.email", "fixture@example.invalid")
        assert git("config", "--get", "annex.private") == "true"
        git("annex", "init", "fixture")
        (root / "dandiset.yaml").write_text("identifier: DANDI:000000\n")
        for n, backend in enumerate(KINDS, 1):
            p = root / REL.replace("ses-1", f"ses-{n}")
            p.parent.mkdir(exist_ok=True)
            p.write_bytes((work / "earlier.nwb").read_bytes())
            git("annex", "add", "--backend=" + backend, "--", str(p.relative_to(root)))
            key = git("annex", "lookupkey", str(p.relative_to(root)))
            assert key.startswith(backend + "-") and p.is_symlink()
            git("annex", "drop", "--force", "--", str(p.relative_to(root)))
            assert not p.exists() and p.is_symlink()
    print(git("annex", "version", "--raw"))


def probe(work):
    import dandi.organize
    import requests

    assert digest(Path(dandi.organize.__file__)) == ORGANIZE
    old = work / "earlier.nwb"
    incoming = work / "second.nwb"
    make(old, "A_B", "1")
    make(incoming, "A_B", "9")
    version = subprocess.check_output(
        [
            "pixi",
            "run",
            "--locked",
            "--manifest-path",
            "experiments/annex/pixi.toml",
            "python",
            "-m",
            "followup.layouts",
            "--create",
            str(work),
        ],
        text=True,
    ).strip()
    results = []
    for directory in ("nested", "external"):
        root = work / directory
        folder = (root / REL).parent
        original = {
            p.name: os.readlink(p) for p in folder.iterdir() if p.suffix == ".nwb"
        }
        assert len(original) == len(KINDS)
        for p in folder.glob("*.nwb"):
            p.unlink()
        for n, backend in enumerate(KINDS, 1):
            rel = REL.replace("ses-1", f"ses-{n}")
            prior = root / rel
            prior.symlink_to(original[prior.name])
            assert not prior.exists()
            key = prior.resolve().name
            if backend.startswith("SHA256"):
                assert digest(old) in key

            def respond(url, **kwargs):
                assert (
                    url.endswith("/000000/versions/draft/assets/")
                    and kwargs["params"]["path"] == rel
                )
                res = requests.Response()
                res.status_code = 200
                res._content = json.dumps(
                    dict(
                        next=None,
                        results=[
                            dict(
                                path=rel,
                                metadata=dict(
                                    path=rel,
                                    digest={"dandi:sha2-256": digest(old)},
                                    wasAttributedTo=[
                                        dict(schemaKey="Participant", identifier="A_B")
                                    ],
                                ),
                            )
                        ],
                    )
                ).encode()
                return res

            for flag in (False, True):
                with patch("requests.get", side_effect=respond) as calls:
                    result = organize(
                        root, [incoming], extra=["--archive-lookup"] if flag else []
                    )
                written = set(folder.glob("*.nwb")) - {prior}
                if result.exit_code == 0:
                    assert len(written) == 1
                    new = written.pop()
                    assert digest(new) == digest(incoming)
                    new.unlink()
                else:
                    assert not written and "subject_id" in result.output + str(
                        result.exception
                    )
                assert os.readlink(prior) == original[prior.name]
                results.append(
                    dict(
                        directory=directory,
                        backend=backend,
                        flag=flag,
                        inside=prior.resolve().is_relative_to(
                            (root / ".git/annex/objects").resolve()
                        ),
                        mock_gets=calls.call_count,
                        exit=result.exit_code,
                    )
                )
            prior.unlink()
    return dict(
        annex=version,
        earlier_sha=digest(old),
        incoming_sha=digest(incoming),
        trials=results,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", type=Path)
    parser.add_argument("--out", type=Path, default=SCRATCH / "layouts.json")
    parser.add_argument("--create", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Enable assertions")
    if args.create:
        if not args.create.resolve().is_relative_to(SCRATCH):
            parser.error("Expected scratch directory")
        create(args.create)
        return
    if args.out.exists():
        parser.error("Provide fresh output")
    if os.environ.get("LAYOUT_WORKER"):
        results = probe(Path(os.environ["LAYOUT_WORKER"]))
        results.update(
            pin=verify(args.cli),
            seed=0,
            command="python -m followup.layouts --cli CLI --out FILE",
            inputs={
                k: digest(Path(k))
                for k in (
                    "followup/layouts.py",
                    "followup/pin.py",
                    "experiments/support.py",
                    "experiments/pixi.lock",
                    "experiments/annex/pixi.lock",
                )
            },
        )
        args.out.write_text(json.dumps(results, indent=2) + "\n")
    else:
        source = stage(args.cli)["proposal"]
        with TemporaryDirectory(dir=SCRATCH) as tmp:
            env = isolate(Path(tmp) / "home")
            env.update(PYTHONPATH=str(source), LAYOUT_WORKER=tmp)
            subprocess.run(
                [sys.executable, "-m", "followup.layouts", *sys.argv[1:]],
                env=env,
                check=True,
            )


if __name__ == "__main__":
    main()
