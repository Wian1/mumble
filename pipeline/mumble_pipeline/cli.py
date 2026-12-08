"""`pipeline <command> --lang <code>` entry point (PLAN.md Section 11).

Commands:
  ingest          ingest + normalise + validate; write ids back, stage items, write the report
  validate        dry run of the same checks: writes only the report, exits 1 on any rejection
  import-tatoeba  turn a Tatoeba sentence-pairs TSV into a source CSV (cloze_target left empty)
  bootstrap-tatoeba  build a frequency-first source CSV from Tatoeba exports (ADR 0005)
  enrich, approve, publish   Phase 4
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import bootstrap, ingest, tatoeba
from .deck import DeckConfigError, load_deck
from .sources import SourceError

# Stages that exist in the plan but are not implemented yet, and the phase that delivers them.
PENDING: dict[str, str] = {
    "enrich": "Phase 4",
    "approve": "Phase 4",
    "publish": "Phase 4",
}
COMMANDS = ("ingest", "validate", "import-tatoeba", "bootstrap-tatoeba", *PENDING)

REPO_CONTENT_DIR = Path(__file__).resolve().parents[2] / "content"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pipeline", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="command", required=True)
    for command in COMMANDS:
        p = sub.add_parser(command)
        p.add_argument("--lang", required=True, help="BCP-47 language code, e.g. fr")
        p.add_argument(
            "--content-dir",
            type=Path,
            default=REPO_CONTENT_DIR,
            help="content root holding <lang>/deck.toml (default: the repo's content/)",
        )
        if command in ("ingest", "validate"):
            p.add_argument(
                "--no-detect",
                action="store_true",
                help="skip language detection (no language warnings)",
            )
        if command == "import-tatoeba":
            p.add_argument("--pairs", type=Path, required=True, help="Tatoeba pairs TSV")
            p.add_argument("--out", type=Path, help="default: <lang>/sources/tatoeba.csv")
            p.add_argument("--limit", type=int, help="maximum rows to write")
        if command == "bootstrap-tatoeba":
            p.add_argument(
                "--tatoeba-dir",
                type=Path,
                required=True,
                help="dir with <lang3>_sentences_detailed.tsv[.bz2] for both languages, "
                "<t3>-<b3>_links.tsv[.bz2] and user_languages.csv",
            )
            p.add_argument("--items", type=int, default=1500, help="rows to select")
            p.add_argument("--max-words", type=int, default=12, help="candidate sentence cap")
            p.add_argument("--out", type=Path, help="default: <lang>/sources/tatoeba.csv")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command in PENDING:
        print(
            f"pipeline {args.command}: not implemented yet ({PENDING[args.command]})",
            file=sys.stderr,
        )
        return 2
    try:
        if args.command == "import-tatoeba":
            return _import_tatoeba(args)
        if args.command == "bootstrap-tatoeba":
            return _bootstrap_tatoeba(args)
        return _ingest(args, write=args.command == "ingest")
    except (DeckConfigError, SourceError, tatoeba.TatoebaError) as e:
        print(f"pipeline {args.command}: {e}", file=sys.stderr)
        return 2


def _ingest(args: argparse.Namespace, *, write: bool) -> int:
    r = ingest.run(args.lang, args.content_dir, write=write, use_detector=not args.no_detect)
    print(f"{r.rows} rows: {r.accepted} accepted, {r.rejected} rejected, {r.warned} with warnings")
    if write:
        print(f"{r.new_ids} new item_id(s) written back to sources")
        print(f"{r.kept_previous} rejected row(s) kept their previous version, {r.retired} retired")
        print(f"staged: {r.items_path}")
    print(f"report: {r.report_path}")
    return 1 if (not write and r.rejected) else 0


def _import_tatoeba(args: argparse.Namespace) -> int:
    out = args.out or args.content_dir / args.lang / "sources" / "tatoeba.csv"
    n = tatoeba.write_source_csv(tatoeba.read_pairs(args.pairs), out, limit=args.limit)
    print(f"wrote {n} rows to {out}; fill in cloze_target before ingest")
    return 0


def _bootstrap_tatoeba(args: argparse.Namespace) -> int:
    root = args.content_dir / args.lang
    deck = load_deck(root / "deck.toml", args.lang)
    out = args.out or root / "sources" / "tatoeba.csv"
    if out.exists():
        raise tatoeba.TatoebaError(f"{out} already exists; refusing to overwrite a source file")
    candidates, ranks = bootstrap.load_candidates(
        args.tatoeba_dir,
        deck.language,
        deck.base_language,
        min_words=max(deck.validate.min_words, 4),
        max_words=min(args.max_words, deck.validate.max_words),
    )
    chosen = bootstrap.select(candidates, ranks, args.items)
    n = tatoeba.write_rows(((s.pair, s.cloze_target) for s in chosen), out)
    last = chosen[-1].rank if chosen else 0
    print(f"{len(candidates)} candidate pairs, {len(ranks)} ranked forms")
    print(f"wrote {n} rows to {out} (cloze forms ranked 1 to {last})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
