from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from mumble_pipeline.deck import DeckConfig

FIXTURES = Path(__file__).parent / "fixtures"

DECK_TOML = """\
deck_id = "fr-test"
name = "French test deck"
language = "fr"
base_language = "en"

[validate]
min_words = 3
max_words = 25
"""

HEADER = "item_id,sentence,translation,cloze_target,tags,source,license\n"


class FakeDetector:
    """Calls anything with an English-looking marker word English, everything else French."""

    def detect(self, text: str) -> tuple[str, float]:
        english = {"the", "is", "a", "I", "you", "cat", "eats"}
        return ("en", 0.99) if english & set(text.replace(".", "").split()) else ("fr", 0.99)


@pytest.fixture
def deck() -> DeckConfig:
    return DeckConfig(deck_id="fr-test", name="t", language="fr", base_language="en")


@pytest.fixture
def content(tmp_path: Path) -> Path:
    """Empty content root with content/fr/deck.toml and an empty sources/ dir."""
    (tmp_path / "fr" / "sources").mkdir(parents=True)
    (tmp_path / "fr" / "deck.toml").write_text(DECK_TOML, encoding="utf-8")
    return tmp_path


@pytest.fixture
def sample(content: Path) -> Path:
    """Content root with the 200-row French sample as its only source. Returns the CSV path."""
    dest = content / "fr" / "sources" / "sample.csv"
    shutil.copy(FIXTURES / "fr_sample_200.csv", dest)
    return dest


def write_source(content: Path, body: str, name: str = "deck.csv") -> Path:
    path = content / "fr" / "sources" / name
    path.write_text(HEADER + body, encoding="utf-8")
    return path
