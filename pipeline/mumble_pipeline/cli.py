"""`pipeline <command> --lang <code>` entry point (PLAN.md Section 11)."""

from __future__ import annotations

import argparse
import sys

# Stage name -> phase that implements it. Stages are wired in as they land.
STAGES: dict[str, str] = {
    "ingest": "Phase 1",
    "normalise": "Phase 1",
    "validate": "Phase 1",
    "enrich": "Phase 4",
    "approve": "Phase 4",
    "publish": "Phase 4",
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pipeline", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for stage in STAGES:
        p = sub.add_parser(stage)
        p.add_argument("--lang", required=True, help="BCP-47 language code, e.g. fr")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    print(f"pipeline {args.command}: not implemented yet ({STAGES[args.command]})", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
