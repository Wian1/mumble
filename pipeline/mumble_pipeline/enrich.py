"""Enrich stage (PLAN.md Section 11.4, ADR 0008).

Reads the staged deck (`build/items.jsonl`, written by ingest) and writes
- `build/enriched.jsonl`: the same items with `lemma`, `pos`, `freq_rank`, `band`,
  `distractors` and `audio_ref` filled in, in the same order;
- `build/enrich_report.csv`: one line per finding, for the approve step;
- `audio/<audio_ref>`: one clip per active sentence, generated only if missing
  (``generate_audio``, a second step).

Everything except the audio bytes is deterministic: same input, same lexicon, same tagger model
-> same output. Retired items are carried through untouched (they are never shown, and their
old enrichment, if any, stays as it was).
"""

from __future__ import annotations

import csv
import json
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

from .audio import Encoder, Synthesizer, VoiceSettings, audio_ref, ensure_clip
from .deck import DeckConfig, LanguagePaths, load_deck
from .distractors import Candidate, choose
from .ingest import load_staged
from .lexicon import FAMILY_OF_UPOS, UPOS_OF_FAMILY, Lexicon, band_of, lookup_key
from .schema import Item
from .tagger import Tagger, Token, tokens_in_span
from .text import is_whole_word

REPORT_COLUMNS = ("item_id", "severity", "field", "reason")


@dataclass(frozen=True)
class Finding:
    item_id: str
    # "error": publish refuses. "warning": the approve step must accept, edit or reject the
    # item. "info": logged only.
    severity: str
    field: str
    reason: str


@dataclass
class Analysis:
    item: Item
    candidate: Candidate | None
    findings: list[Finding]

    @property
    def offers_distractor(self) -> bool:
        """A cloze that is not a whole word (`hui` in `aujourd'hui`) or not a known word is
        never offered to other items: a fragment in a word bank is an obvious wrong answer and
        looks broken."""
        return (
            self.candidate is not None
            and self.item.status == "active"
            and not any(
                f.field in ("cloze_target", "lemma") and f.severity == "warning"
                for f in self.findings
            )
        )


@dataclass
class EnrichResult:
    items: int
    enriched: int
    warnings: int
    infos: int
    errors: int
    enriched_path: Path
    report_path: Path


def analyse(item: Item, tokens: list[Token], lexicon: Lexicon, band_size: int) -> Analysis:
    """Lemma, POS, rank and band of the cloze word in context."""
    findings: list[Finding] = []

    def warn(field: str, reason: str) -> None:
        findings.append(Finding(item.item_id, "warning", field, reason))

    def note(field: str, reason: str) -> None:
        findings.append(Finding(item.item_id, "info", field, reason))

    span = tokens_in_span(tokens, item.cloze_start, item.cloze_end)
    if not span:
        warn("cloze_target", "tagger found no word under the cloze span")
        return Analysis(item, None, findings)
    if len(span) > 1:
        warn("cloze_target", f"cloze spans {len(span)} tokens; using the first ({span[0].text!r})")
    token = span[0]
    # spaCy keeps the hyphen of an inverted subject on the pronoun: "Est-ce" -> "Est" + "-ce".
    # Only pronouns: "-end" in "week-end" is a fragment, not an inverted subject.
    inverted = token.text.startswith("-") and token.upos == "PRON"
    start = token.start + 1 if inverted else token.start
    partial = (start, token.end) != (item.cloze_start, item.cloze_end) and len(span) == 1
    if partial or not is_whole_word(item.sentence, item.cloze_start, item.cloze_end):
        warn("cloze_target", f"cloze {item.cloze_target!r} is only part of a word")

    upos, morph = token.upos, dict(token.morph)
    family = FAMILY_OF_UPOS.get(upos)  # None for PROPN, PUNCT, SYM, X
    # Tagger cross-check: short sentences fool spaCy (`rire` as a pronoun in "Il me fait rire",
    # `penses` as a noun, `attrapé` as a name). If the lexicon has no reading of this form in the
    # tagged class but does have others, take its most frequent reading (ADR 0008). A
    # capitalised word tagged PROPN is left alone: it may really be a name.
    is_name = upos == "PROPN" and item.cloze_target[:1].isupper()
    readings = lexicon.readings(item.cloze_target)
    if not is_name and readings and all(r.family != family for r in readings):
        best = readings[0]
        note("pos", f"tagger said {upos}; lexicon reading {best.lemma!r} ({best.family}) used")
        upos, family, morph = UPOS_OF_FAMILY[best.family], best.family, {}
    if family is None:
        warn("pos", f"cloze word tagged {upos}; no frequency or distractors for this class")
        enriched = replace(item, pos=upos, lemma=token.lemma or None)
        return Analysis(enriched, None, findings)

    # Lemma: the lexicon's reading of this form in this class; else the tagger's lemma. The
    # tagger's lemma is accepted silently when the lexicon knows it in the same class (spaCy
    # reads `du` as the preposition `de`, Lexique files `du` as an article).
    tagger_lemma = lookup_key(token.lemma or item.cloze_target)
    lemma = lexicon.lemma(item.cloze_target, family)
    if lemma is None:
        lemma = tagger_lemma
        if lexicon.rank(lemma, family) is None:
            warn("lemma", f"{item.cloze_target!r} as {family} not in the lexicon; using {lemma!r}")
    rank = lexicon.rank(lemma, family)
    if rank is None:
        rank = lexicon.best_rank(lemma)
        if rank is None:
            warn("freq_rank", f"lemma {lemma!r} has no frequency")
        else:
            note("freq_rank", f"lemma {lemma!r} is not a {family} in the lexicon; used its rank")
    band = band_of(rank, band_size)
    enriched = replace(item, lemma=lemma, pos=upos, freq_rank=rank, band=band)
    candidate = Candidate(
        form=lookup_key(item.cloze_target),
        lemma=lemma,
        family=family,
        freq_rank=rank,
        band=band,
        morph=morph,
    )
    return Analysis(enriched, candidate, findings)


def add_distractors(analyses: list[Analysis], lexicon: Lexicon, count: int) -> None:
    pool = [a.candidate for a in analyses if a.offers_distractor and a.candidate]
    for a in analyses:
        if a.candidate is None or a.item.status != "active":
            continue
        picked = choose(a.candidate, a.item.cloze_target, pool, count, lexicon.is_form_of)
        a.item = replace(a.item, distractors=picked)
        if len(picked) < 3:
            a.findings.append(
                Finding(
                    a.item.item_id,
                    "warning",
                    "distractors",
                    f"only {len(picked)} distractor(s) of the same class in this deck",
                )
            )


def run(
    lang: str,
    content_dir: Path,
    *,
    lexicon: Lexicon,
    tagger: Tagger,
) -> EnrichResult:
    """Enrich the staged deck: everything but the audio clips (see ``generate_audio``).

    ``audio_ref`` is set here, so the enriched deck names its clips even before they exist.
    """
    paths = LanguagePaths(content_dir / lang)
    deck = load_deck(paths.deck_file, lang)
    staged = list(load_staged(paths.items_file).values())
    if not staged:
        raise FileNotFoundError(f"no staged items in {paths.items_file}; run ingest first")

    active = [i for i in staged if i.status == "active"]
    tagged = dict(
        zip(
            (i.item_id for i in active),
            tagger.tag([i.sentence for i in active]),
            strict=True,
        )
    )
    analyses = [
        analyse(i, tagged[i.item_id], lexicon, deck.enrich.band_size)
        if i.status == "active"
        else Analysis(i, None, [])
        for i in staged
    ]
    add_distractors(analyses, lexicon, deck.enrich.distractor_count)
    voice = voice_settings(deck)
    for a in analyses:
        if a.item.status == "active":
            a.item = replace(a.item, audio_ref=audio_ref(voice, a.item.sentence))

    _write_items(paths.enriched_file, [a.item for a in analyses])
    findings = [f for a in analyses for f in a.findings]
    _write_report(paths.enrich_report_file, findings)
    return EnrichResult(
        items=len(analyses),
        enriched=sum(a.candidate is not None for a in analyses),
        warnings=sum(f.severity == "warning" for f in findings),
        infos=sum(f.severity == "info" for f in findings),
        errors=sum(f.severity == "error" for f in findings),
        enriched_path=paths.enriched_file,
        report_path=paths.enrich_report_file,
    )


@dataclass
class AudioResult:
    generated: int
    reused: int
    failed: int


def generate_audio(
    lang: str,
    content_dir: Path,
    *,
    synthesize: Synthesizer,
    encode: Encoder,
    progress: Callable[[str], None] | None = None,
) -> AudioResult:
    """Create every missing clip the enriched deck names; record failures in the report.

    A separate step from ``run`` on purpose: it needs only the enriched file, not the lexicon
    or tagger. With Lexique's ~400k objects still alive, Piper's ONNX Runtime threads stopped
    running in parallel on Windows (16x slower clips); measured, not understood (ADR 0008).
    """
    paths = LanguagePaths(content_dir / lang)
    items = [i for i in load_items(paths.enriched_file) if i.status == "active" and i.audio_ref]
    findings = [f for f in load_findings(paths.enrich_report_file) if f.field != "audio_ref"]
    result = AudioResult(0, 0, 0)
    for n, item in enumerate(items, 1):
        assert item.audio_ref is not None
        try:
            if ensure_clip(paths.audio_dir, item.audio_ref, item.sentence, synthesize, encode):
                result.generated += 1
            else:
                result.reused += 1
        except Exception as e:  # noqa: BLE001 - one bad sentence must not stop the deck
            result.failed += 1
            findings.append(Finding(item.item_id, "error", "audio_ref", f"audio failed: {e}"))
        if progress and n % 100 == 0:
            progress(f"audio {n}/{len(items)}")
    _write_report(paths.enrich_report_file, findings)
    return result


def voice_settings(deck: DeckConfig) -> VoiceSettings:
    return VoiceSettings(deck.enrich.voice, deck.enrich.length_scale)


def load_items(path: Path) -> list[Item]:
    """Items from a JSONL file, in file order."""
    with path.open(encoding="utf-8") as f:
        return [Item.from_dict(json.loads(line)) for line in f if line.strip()]


def load_findings(path: Path) -> list[Finding]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        return [Finding(**row) for row in csv.DictReader(f)]


def _write_items(path: Path, items: list[Item]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for item in items:
            f.write(json.dumps(item.to_dict(), ensure_ascii=False) + "\n")


def _write_report(path: Path, findings: list[Finding]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(REPORT_COLUMNS)
        for x in findings:
            writer.writerow((x.item_id, x.severity, x.field, x.reason))
