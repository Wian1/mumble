"""Content schema (PLAN.md Section 4.1). Field names are kept exactly as in the plan."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

ItemStatus = Literal["active", "retired"]

# Source CSV/TSV columns (Section 11.1). `item_id` is optional on first ingest and written back.
# `cloze_start` / `cloze_end` are optional; they are only needed when `cloze_target` occurs more
# than once in `sentence` (Section 11.3).
REQUIRED_COLUMNS: tuple[str, ...] = (
    "sentence",
    "translation",
    "cloze_target",
    "tags",
    "source",
    "license",
)
OPTIONAL_COLUMNS: tuple[str, ...] = ("item_id", "cloze_start", "cloze_end")

# Tags in a source cell are separated by this character ("verb;present;food").
TAG_SEPARATOR = ";"


@dataclass(kw_only=True)
class Item:
    item_id: str
    deck_id: str
    sentence: str
    translation: str
    cloze_target: str
    cloze_start: int
    cloze_end: int
    # Filled by the enrich stage (Phase 4); null until then.
    lemma: str | None = None
    pos: str | None = None
    freq_rank: int | None = None
    band: int | None = None
    tags: list[str] = field(default_factory=list)
    distractors: list[str] = field(default_factory=list)
    audio_ref: str | None = None
    audio_word_ref: str | None = None
    source: str
    license: str
    status: ItemStatus = "active"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Item:
        return cls(**data)


def parse_tags(value: str) -> list[str]:
    return [t.strip() for t in value.split(TAG_SEPARATOR) if t.strip()]
