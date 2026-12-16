"""Repeat the ten public cases offline using the organizer with inventory checks."""

from argparse import ArgumentParser
from pathlib import Path

from final_audit.public import replay

REVISION = "8c66d49ef1588110eac015ce5d629c6a0eeee316"

if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.set_defaults(public=True, live=False)
    for option in ("cli", "manifests", "repo"):
        parser.add_argument("--" + option, type=Path)
    parser.add_argument("--out", type=Path, default=Path(__file__).parent / "public")
    args = parser.parse_args()
    replay.REVISION = REVISION
    if not __debug__:
        parser.error("Enable assertions")
    if args.cli or args.manifests or args.repo:
        if not (args.cli and args.manifests and args.repo) or args.out.exists():
            parser.error("Supply --cli, --manifests, --repo and a fresh --out")
        replay.run(args)
    replay.compare(args.out)
