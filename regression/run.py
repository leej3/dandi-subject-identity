"""Use the same test drivers and substitute only the pinned staging functions."""

import argparse
from pathlib import Path
import sys

from regression import pin


def main():
    p = argparse.ArgumentParser()
    p.add_argument("task", choices=["weekly", "controls", "archive"])
    p.add_argument("--cli", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--reps", type=int, default=5)
    p.add_argument("--live", action="store_true")
    p.add_argument("--public", action="store_true")
    p.add_argument("--repo", type=Path)
    p.add_argument("--manifests", type=Path)
    args = p.parse_args()
    if not __debug__ or args.out.exists():
        p.error("Use enabled assertions and a new directory")
    if args.task == "weekly":
        from recheck import weekly

        weekly.stage = pin.stage
        weekly.verify = pin.verify
        weekly.PREVIOUS = pin.PREVIOUS
        weekly.ORGANIZE = pin.ORGANIZE
        weekly.run(args)
    elif args.task == "archive":
        from recheck import archive

        archive.stage = pin.stage
        archive.verify = pin.verify
        if args.live and not args.public:
            p.error("Live probes use the public cases only")
        archive.main(args)
    else:
        from recheck.controls import __main__ as controls

        from recheck.controls import check

        check.HERE = Path(__file__).resolve().parent / "results"
        controls.stage = pin.stage
        controls.verify = pin.verify
        sys.argv = [sys.argv[0], "--cli", str(args.cli), "--out", str(args.out)]
        controls.main()
        import json
        from audit.common import sha

        meta = args.out / "provenance.json"
        data = json.loads(meta.read_bytes())
        data["command"] = "python -m regression.run controls --cli CLI --out OUT"
        data["code_and_references"].update(
            {
                f: sha(f)
                for f in [
                    "regression/run.py",
                    "regression/pin.py",
                    "regression/revision.json",
                ]
            }
        )
        meta.write_text(json.dumps(data, sort_keys=True, indent=2) + "\n")
    pin.verify(args.cli)


if __name__ == "__main__":
    main()
