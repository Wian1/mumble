"""Validate stage (PLAN.md Section 11.3).

Deterministic. A row with any `error` is rejected with a reason; nothing is silently fixed.
`warning`s do not reject: they flag the row for the approve step (Section 11.5).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Literal

from .deck import DeckConfig
from .ids import content_hash, is_valid_item_id
from .langdetect import Detector, primary_subtag
from .schema import Item, parse_tags
from .sources import SourceRow
from .text import find_cloze, has_astral, normalise_text, word_count

Severity = Literal["error", "warning"]

# Fields that must be non-empty. `tags` is a required *column* but may be empty.
REQUIRED_VALUES = ("sentence", "translation", "cloze_target", "source", "license")


@dataclass(frozen=True)
class Issue:
    severity: Severity
    field: str
    reason: str


@dataclass
class CheckedRow:
    row: SourceRow
    item_id: str  # as given in the source; "" if the row has none yet
    item: Item | None  # normalised candidate; None if the row is too broken to build one
    digest: str
    issues: list[Issue] = field(default_factory=list)

    @property
    def accepted(self) -> bool:
        return self.item is not None and not any(i.severity == "error" for i in self.issues)

    def error(self, field_name: str, reason: str) -> None:
        self.issues.append(Issue("error", field_name, reason))

    def warn(self, field_name: str, reason: str) -> None:
        self.issues.append(Issue("warning", field_name, reason))


def _parse_offset(raw: str) -> int | None:
    raw = raw.strip()
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError:
        return -1  # reported as invalid by the caller


def _check_row(row: SourceRow, deck: DeckConfig, detector: Detector | None) -> CheckedRow:
    lang = deck.language
    item_id = row.get("item_id").strip()
    sentence = normalise_text(row.get("sentence"))
    translation = normalise_text(row.get("translation"))
    cloze_target = normalise_text(row.get("cloze_target"))
    source = normalise_text(row.get("source"))
    license_ = normalise_text(row.get("license"))

    checked = CheckedRow(
        row=row,
        item_id=item_id,
        item=None,
        digest=content_hash(lang, sentence, cloze_target),
    )
    values = {
        "sentence": sentence,
        "translation": translation,
        "cloze_target": cloze_target,
        "source": source,
        "license": license_,
    }

    if row.extra:
        checked.error("(row)", f"{len(row.extra)} more cell(s) than header columns")
    for name in REQUIRED_VALUES:
        if not values[name]:
            checked.error(name, f"{name} is empty")
    if item_id and not is_valid_item_id(lang, item_id):
        checked.error("item_id", f"item_id must look like {lang}_<id>; got {item_id!r}")

    if sentence:
        if has_astral(sentence):
            checked.error("sentence", "contains characters outside the BMP (e.g. emoji)")
        n = word_count(sentence)
        lo, hi = deck.validate.min_words, deck.validate.max_words
        if not lo <= n <= hi:
            checked.error("sentence", f"{n} words; allowed {lo} to {hi}")

    start, end = _check_cloze(checked, sentence, cloze_target)

    if detector is not None:
        _check_language(checked, detector, "sentence", sentence, lang)
        _check_language(checked, detector, "translation", translation, deck.base_language)

    if start is not None and end is not None:
        checked.item = Item(
            item_id=item_id,
            deck_id=deck.deck_id,
            sentence=sentence,
            translation=translation,
            cloze_target=cloze_target,
            cloze_start=start,
            cloze_end=end,
            tags=parse_tags(normalise_text(row.get("tags"))),
            source=source,
            license=license_,
        )
    return checked


def _check_cloze(checked: CheckedRow, sentence: str, target: str) -> tuple[int | None, int | None]:
    if not sentence or not target:
        return None, None
    raw_start, raw_end = checked.row.get("cloze_start"), checked.row.get("cloze_end")
    start, end = _parse_offset(raw_start), _parse_offset(raw_end)

    if start is None and end is None:
        hits = find_cloze(sentence, target)
        if not hits:
            checked.error("cloze_target", f"{target!r} does not occur in sentence as a word")
            return None, None
        if len(hits) > 1:
            checked.error(
                "cloze_target",
                f"{target!r} occurs {len(hits)} times; set cloze_start/cloze_end",
            )
            return None, None
        return hits[0], hits[0] + len(target)

    if start is None or end is None:
        checked.error("cloze_start", "cloze_start and cloze_end must be given together")
        return None, None
    if start < 0 or end < 0:
        checked.error("cloze_start", "cloze_start/cloze_end must be non-negative integers")
        return None, None
    if sentence[start:end] != target:
        checked.error(
            "cloze_start",
            f"sentence[{start}:{end}] is {sentence[start:end]!r}, not {target!r} "
            "(offsets refer to the normalised sentence)",
        )
        return None, None
    return start, end


def _check_language(
    checked: CheckedRow, detector: Detector, field_name: str, text: str, expected: str
) -> None:
    if not text:
        return
    detected, confidence = detector.detect(text)
    if detected != primary_subtag(expected):
        checked.warn(
            field_name,
            f"language detected as {detected!r} ({confidence:.2f}), expected {expected!r}",
        )


def validate_rows(
    rows: list[SourceRow], deck: DeckConfig, detector: Detector | None
) -> list[CheckedRow]:
    checked = [_check_row(row, deck, detector) for row in rows]

    # Duplicate item_id: we cannot tell which row is right, so every occurrence is rejected.
    by_id: dict[str, list[CheckedRow]] = defaultdict(list)
    for c in checked:
        if c.item_id:
            by_id[c.item_id].append(c)
    for dupes in by_id.values():
        if len(dupes) > 1:
            where = ", ".join(_where(d.row) for d in dupes)
            for d in dupes:
                d.error("item_id", f"duplicate item_id (rows: {where})")

    # Duplicate content: the first accepted row wins, later ones are rejected.
    first_by_digest: dict[str, CheckedRow] = {}
    for c in checked:
        if not c.accepted:
            continue
        original = first_by_digest.setdefault(c.digest, c)
        if original is not c:
            c.error("sentence", f"duplicate content of {_where(original.row)}")
    return checked


def _where(row: SourceRow) -> str:
    return f"{row.file.name}:{row.line}"
