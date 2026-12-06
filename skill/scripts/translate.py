"""Human CLI over the arena-grown solver: translate a SQL script file between dialects.

Wraps `solve.translate` (the verbatim cand-30 champion of campaign sqltr-c1) with a plain
command line: `python scripts/translate.py --from postgres --to trino script.sql` prints the
translated script to stdout. Read from stdin with `-` as the file name.

Exit codes: 0 - translated (unrecognized constructs pass through untranslated, see SKILL.md);
2 - usage error (unknown dialect pair, unreadable file). The solver itself never fails hard.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# `from solve import ...` resolves to the champion snapshot next to this file, whatever the cwd
sys.path.insert(0, str(Path(__file__).resolve().parent))

from solve import translate  # noqa: E402 - path insert must come first

# CLI dialect name -> solver direction; Greenplum is handled as PostgreSQL inside the solver
DIRECTIONS = {
    ("postgres", "trino"): "gp2trino",
    ("greenplum", "trino"): "gp2trino",
    ("trino", "postgres"): "trino2gp",
    ("trino", "greenplum"): "trino2gp",
}
SOURCE_DIALECTS = ("postgres", "greenplum", "trino")


def parse_args(argv: list[str]) -> argparse.Namespace:
    """Parse `--from D --to D FILE` and reject unknown dialect pairs with exit code 2."""
    parser = argparse.ArgumentParser(
        description="Translate a SQL script between PostgreSQL/Greenplum and Trino (Iceberg)."
    )
    parser.add_argument("--from", dest="source", required=True, choices=SOURCE_DIALECTS,
                        help="dialect of the input script")
    parser.add_argument("--to", dest="target", required=True, choices=SOURCE_DIALECTS,
                        help="dialect of the output script")
    parser.add_argument("file", help="SQL script file, or `-` to read stdin")
    args = parser.parse_args(argv)
    if (args.source, args.target) not in DIRECTIONS:
        parser.error(f"unsupported pair: {args.source} -> {args.target} "
                     "(supported: postgres/greenplum <-> trino)")
    return args


def main(argv: list[str] | None = None) -> int:
    """Run the CLI: read the script, translate, print. Returns the process exit code."""
    args = parse_args(argv if argv is not None else sys.argv[1:])
    try:
        script = sys.stdin.read() if args.file == "-" else Path(args.file).read_text(encoding="utf-8")
    except OSError as err:
        print(f"cannot read {args.file}: {err}", file=sys.stderr)
        return 2
    sys.stdout.write(translate(script, DIRECTIONS[(args.source, args.target)]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
