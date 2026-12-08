"""Per-language deck configuration: `content/<lang>/deck.toml`."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_DETECT_CANDIDATES = ("fr", "en", "es", "it", "pt", "de", "nl")


class DeckConfigError(Exception):
    pass


@dataclass(frozen=True)
class ValidateSettings:
    min_words: int = 3
    max_words: int = 25
    # Languages the detector chooses between. The target and base language are always added.
    detect_candidates: tuple[str, ...] = DEFAULT_DETECT_CANDIDATES


@dataclass(frozen=True)
class EnrichSettings:
    """ADR 0008. File names are looked up in the pipeline cache directory."""

    lexicon: str = ""  # frequency table, e.g. Lexique4.15.txt
    tagger_model: str = ""  # spaCy pipeline, e.g. fr_core_news_md
    voice: str = ""  # Piper voice, e.g. fr_FR-siwis-medium
    length_scale: float = 1.0
    band_size: int = 500  # Section 8.1
    distractor_count: int = 4  # stored per item; the word bank shows 3 of them


@dataclass(frozen=True)
class Credit:
    what: str
    source: str
    license: str
    url: str = ""


@dataclass(frozen=True)
class DeckConfig:
    deck_id: str
    name: str
    language: str
    base_language: str
    validate: ValidateSettings = field(default_factory=ValidateSettings)
    enrich: EnrichSettings = field(default_factory=EnrichSettings)
    credits: tuple[Credit, ...] = ()


@dataclass(frozen=True)
class LanguagePaths:
    root: Path

    @property
    def deck_file(self) -> Path:
        return self.root / "deck.toml"

    @property
    def sources_dir(self) -> Path:
        return self.root / "sources"

    @property
    def build_dir(self) -> Path:
        return self.root / "build"

    @property
    def items_file(self) -> Path:
        return self.build_dir / "items.jsonl"

    @property
    def report_file(self) -> Path:
        return self.build_dir / "validation_report.csv"

    @property
    def enriched_file(self) -> Path:
        return self.build_dir / "enriched.jsonl"

    @property
    def enrich_report_file(self) -> Path:
        return self.build_dir / "enrich_report.csv"

    @property
    def audio_dir(self) -> Path:
        return self.root / "audio"

    @property
    def review_file(self) -> Path:
        return self.root / "review.csv"

    @property
    def publish_dir(self) -> Path:
        return self.root / "publish"

    @property
    def published_deck_file(self) -> Path:
        return self.publish_dir / "deck.json"


def load_deck(path: Path, expected_language: str) -> DeckConfig:
    if not path.is_file():
        raise DeckConfigError(f"deck config not found: {path}")
    with path.open("rb") as f:
        data = tomllib.load(f)
    try:
        v = data.get("validate", {})
        settings = ValidateSettings(
            min_words=int(v.get("min_words", ValidateSettings.min_words)),
            max_words=int(v.get("max_words", ValidateSettings.max_words)),
            detect_candidates=tuple(v.get("detect_candidates", DEFAULT_DETECT_CANDIDATES)),
        )
        e = data.get("enrich", {})
        enrich = EnrichSettings(
            lexicon=str(e.get("lexicon", "")),
            tagger_model=str(e.get("tagger_model", "")),
            voice=str(e.get("voice", "")),
            length_scale=float(e.get("length_scale", EnrichSettings.length_scale)),
            band_size=int(e.get("band_size", EnrichSettings.band_size)),
            distractor_count=int(e.get("distractor_count", EnrichSettings.distractor_count)),
        )
        credits = tuple(
            Credit(
                what=str(c["what"]),
                source=str(c["source"]),
                license=str(c["license"]),
                url=str(c.get("url", "")),
            )
            for c in data.get("credits", [])
        )
        deck = DeckConfig(
            deck_id=str(data["deck_id"]),
            name=str(data["name"]),
            language=str(data["language"]),
            base_language=str(data["base_language"]),
            validate=settings,
            enrich=enrich,
            credits=credits,
        )
    except KeyError as e:
        raise DeckConfigError(f"{path}: missing key {e.args[0]!r}") from None
    if deck.language != expected_language:
        raise DeckConfigError(
            f"{path}: language is {deck.language!r} but --lang is {expected_language!r}"
        )
    if not 1 <= settings.min_words <= settings.max_words:
        raise DeckConfigError(f"{path}: need 1 <= min_words <= max_words")
    if enrich.band_size < 1 or enrich.distractor_count < 3 or enrich.length_scale <= 0:
        raise DeckConfigError(
            f"{path}: need band_size >= 1, distractor_count >= 3 (Section 4.1), length_scale > 0"
        )
    return deck
