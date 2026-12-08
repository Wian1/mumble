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
class DeckConfig:
    deck_id: str
    name: str
    language: str
    base_language: str
    validate: ValidateSettings = field(default_factory=ValidateSettings)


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
        deck = DeckConfig(
            deck_id=str(data["deck_id"]),
            name=str(data["name"]),
            language=str(data["language"]),
            base_language=str(data["base_language"]),
            validate=settings,
        )
    except KeyError as e:
        raise DeckConfigError(f"{path}: missing key {e.args[0]!r}") from None
    if deck.language != expected_language:
        raise DeckConfigError(
            f"{path}: language is {deck.language!r} but --lang is {expected_language!r}"
        )
    if not 1 <= settings.min_words <= settings.max_words:
        raise DeckConfigError(f"{path}: need 1 <= min_words <= max_words")
    return deck
