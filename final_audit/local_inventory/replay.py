"""Check whether the latest CLI changed the four non-Git workflows or public cases."""

from argparse import ArgumentParser
import json
from pathlib import Path

from final_audit.inventory_workflows import run as workflows
from final_audit.public import replay as public

REVISION = "7f05857b26057c715b69ee683a081eed010b152f"
HERE = Path(__file__).parent / "replay"


def verify(root):
    # The two runs emitted identical rows. Keep one copy of the table and
    # verify it against the independent hash from each run.
    reference = workflows.HERE / "results"
    workflows.verify(reference)
    previous = json.loads((reference / "provenance.json").read_text())
    current = json.loads((root / "workflows.json").read_text())
    assert current["parameters"]["revision"] == REVISION
    for field in ("inputs", "implementation", "outputs"):
        assert current[field] == previous[field]
    public.REVISION = REVISION
    public.compare(root / "public")
    print("Both CLI revisions produced identical tables for all four workflows.")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("cli", "manifests", "repo"):
        parser.add_argument("--" + name, type=Path)
    parser.add_argument("--out", type=Path, default=HERE)
    parser.set_defaults(live=False, public=True)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Enable assertions")
    if args.cli or args.manifests or args.repo:
        if not (args.cli and args.manifests and args.out != HERE):
            parser.error("Set --cli, --manifests and a new --out directory")
        root = args.out
        if args.repo:
            public.REVISION = REVISION
            args.out = root / "public"
            if args.out.exists():
                parser.error("Use a fresh replay directory")
            public.run(args)
            public.compare(args.out)
        else:
            workflows.REVISION = REVISION
            table = root / "workflows"
            if table.exists() or (root / "workflows.json").exists():
                parser.error("Use a fresh workflow directory")
            workflows.run(args.cli, args.manifests, table)
            workflows.verify(table)
            assert (table / "paired.csv").read_bytes() == (
                workflows.HERE / "results/paired.csv"
            ).read_bytes()
            (root / "workflows.json").write_bytes(
                (table / "provenance.json").read_bytes()
            )
    else:
        verify(args.out)
