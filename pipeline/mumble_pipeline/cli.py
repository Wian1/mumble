"""`pipeline <command> --lang <code>` entry point (PLAN.md Section 11).

Commands:
  ingest          ingest + normalise + validate; write ids back, stage items, write the report
  validate        dry run of the same checks: writes only the report, exits 1 on any rejection
  import-tatoeba  turn a Tatoeba sentence-pairs TSV into a source CSV (cloze_target left empty)
  bootstrap-tatoeba  build a frequency-first source CSV from Tatoeba exports (ADR 0005)
  enrich          lemma, POS, frequency band, distractors and audio for the staged deck (ADR 0008)
  approve         write content/<lang>/review.csv: a decision for every flagged item
  publish         write content/<lang>/publish/deck.json; with --pocketbase, upload it too
  spot-check      sample N items' distractors to a CSV for a human check (Phase 4 gate)
"""

from __future__ import annotations

import argparse
import gc
import os
import sys
from pathlib import Path

from . import approve, bootstrap, ingest, publish, spotcheck, tatoeba
from .deck import DeckConfigError, load_deck
from .sources import SourceError

COMMANDS = (
    "ingest",
    "validate",
    "import-tatoeba",
    "bootstrap-tatoeba",
    "enrich",
    "approve",
    "publish",
    "spot-check",
)

REPO_CONTENT_DIR = Path(__file__).resolve().parents[2] / "content"
DEFAULT_CACHE_DIR = Path(__file__).resolve().parents[1] / "cache"
# Publish credentials come from the environment, never from flags (they would end up in shell
# history) or files in the repo.
PB_EMAIL_ENV, PB_PASSWORD_ENV = "MUMBLE_PB_EMAIL", "MUMBLE_PB_PASSWORD"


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
        if command == "enrich":
            p.add_argument(
                "--cache-dir",
                type=Path,
                default=DEFAULT_CACHE_DIR,
                help="holds the lexicon and voices/ (default: pipeline/cache)",
            )
            p.add_argument("--no-audio", action="store_true", help="set audio_ref, skip clips")
        if command == "publish":
            p.add_argument(
                "--pocketbase",
                metavar="URL",
                help=f"also upload to this PocketBase (credentials: ${PB_EMAIL_ENV}, "
                f"${PB_PASSWORD_ENV})",
            )
        if command == "spot-check":
            p.add_argument("--n", type=int, default=50, help="items to sample")
            p.add_argument("--seed", default="phase-4", help="sampling seed")
            p.add_argument("--out", type=Path, help="default: <lang>/build/spot_check.csv")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "import-tatoeba":
            return _import_tatoeba(args)
        if args.command == "bootstrap-tatoeba":
            return _bootstrap_tatoeba(args)
        if args.command == "enrich":
            return _enrich(args)
        if args.command == "approve":
            return _approve(args)
        if args.command == "publish":
            return _publish(args)
        if args.command == "spot-check":
            return _spot_check(args)
        return _ingest(args, write=args.command == "ingest")
    except publish.PublishError as e:
        print(f"pipeline publish: {e}:", file=sys.stderr)
        for problem in e.problems[:50]:
            print(f"  {problem}", file=sys.stderr)
        if len(e.problems) > 50:
            print(f"  ... and {len(e.problems) - 50} more", file=sys.stderr)
        return 1
    except (
        DeckConfigError,
        SourceError,
        tatoeba.TatoebaError,
        approve.ReviewError,
        FileNotFoundError,
    ) as e:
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


def _enrich(args: argparse.Namespace) -> int:
    # Heavy optional dependencies (spaCy, Piper, PyAV): imported only for this command.
    from . import enrich  # noqa: PLC0415
    from .audio import PiperSynthesizer, VoiceSettings, encode_mp3  # noqa: PLC0415
    from .lexicon import load_lexique  # noqa: PLC0415
    from .tagger import SpacyTagger  # noqa: PLC0415

    deck = load_deck(args.content_dir / args.lang / "deck.toml", args.lang)
    settings = deck.enrich
    if not (settings.lexicon and settings.tagger_model and settings.voice):
        raise DeckConfigError("deck.toml [enrich] needs lexicon, tagger_model and voice")
    lexicon_path = args.cache_dir / settings.lexicon
    voice_path = args.cache_dir / "voices" / f"{settings.voice}.onnx"
    for needed in (lexicon_path, *(() if args.no_audio else (voice_path,))):
        if not needed.is_file():
            raise FileNotFoundError(f"{needed} not found (see README.md, 'Enrich')")
    print(f"loading {lexicon_path.name} and {settings.tagger_model} ...")
    lexicon = load_lexique(lexicon_path)
    tagger = SpacyTagger(settings.tagger_model)
    model = tagger.model
    r = enrich.run(args.lang, args.content_dir, lexicon=lexicon, tagger=tagger)
    print(f"{r.items} items ({r.enriched} enriched, tagger {model})")
    print(f"{r.warnings} warning(s), {r.infos} note(s), {r.errors} error(s): {r.report_path}")
    print(f"wrote {r.enriched_path}")
    if args.no_audio:
        return 1 if r.errors else 0

    # Free the lexicon and tagger before synthesis: see enrich.generate_audio.
    del lexicon, tagger
    gc.collect()
    synth = PiperSynthesizer(voice_path, VoiceSettings(settings.voice, settings.length_scale))
    a = enrich.generate_audio(
        args.lang, args.content_dir, synthesize=synth, encode=encode_mp3, progress=print
    )
    print(f"audio: {a.generated} generated, {a.reused} reused, {a.failed} failed")
    print(f"next: pipeline approve --lang {args.lang}")
    return 1 if (r.errors or a.failed) else 0


def _approve(args: argparse.Namespace) -> int:
    r = approve.run(args.lang, args.content_dir)
    print(f"{r.flagged} flagged item(s): {r.decided} decided, {r.undecided} undecided")
    if r.cleared:
        print(f"{r.cleared} decision(s) cleared because the item's warnings changed")
    print(f"review file: {r.path}")
    if r.undecided:
        print("fill in `decision` (accept / edit / reject), then run publish")
    return 0


def _publish(args: argparse.Namespace) -> int:
    pb = None
    if args.pocketbase:
        from .pocketbase import PocketBase  # noqa: PLC0415

        email, password = os.environ.get(PB_EMAIL_ENV), os.environ.get(PB_PASSWORD_ENV)
        if not email or not password:
            print(f"pipeline publish: set {PB_EMAIL_ENV} and {PB_PASSWORD_ENV}", file=sys.stderr)
            return 2
        pb = PocketBase(args.pocketbase)
        pb.auth_superuser(email, password)
    r = publish.run(args.lang, args.content_dir, pocketbase=pb)
    state = "new version" if r.changed else "unchanged"
    print(f"deck_version {r.deck_version} ({state}): {r.active} active, {r.retired} retired")
    print(f"{r.rejected} rejected and {r.edited} edited in review")
    print(f"wrote {r.path}")
    if r.uploaded is not None:
        print("pocketbase: " + ", ".join(f"{k} {v}" for k, v in r.uploaded.items()))
    return 0


def _spot_check(args: argparse.Namespace) -> int:
    out = args.out or args.content_dir / args.lang / "build" / "spot_check.csv"
    n = spotcheck.write_sample(args.lang, args.content_dir, args.n, args.seed, out)
    print(f"wrote {n} items to {out}; mark each row's `verdict` ok / equivalent / other")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
