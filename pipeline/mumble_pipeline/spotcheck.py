"""Spot-check sample for the Phase 4 gate (PLAN.md Section 13): "spot-check of 50 distractors
shows no answer-equivalent options".

Draws a reproducible random sample of active items from the published deck (or the enriched
deck if nothing is published yet) and writes a CSV a human fills in. An option is
*answer-equivalent* if it would also be a correct fill for the gap given the sentence and its
translation, which the word bank shows together.
"""

from __future__ import annotations

import csv
import hashlib
from pathlib import Path

from .deck import LanguagePaths
from .enrich import load_items
from .publish import load_published
from .schema import Item

COLUMNS = (
    "item_id",
    "band",
    "pos",
    "gapped_sentence",
    "translation",
    "answer",
    "options",
    "verdict",
)


def sample(items: list[Item], n: int, seed: str) -> list[Item]:
    """Deterministic: order by a seeded hash of the id, take the first ``n``."""
    active = [i for i in items if i.status == "active"]
    key = lambda i: hashlib.sha256(f"{seed}:{i.item_id}".encode()).hexdigest()  # noqa: E731
    return sorted(active, key=key)[:n]


def write_sample(lang: str, content_dir: Path, n: int, seed: str, out: Path) -> int:
    paths = LanguagePaths(content_dir / lang)
    published = load_published(paths.published_deck_file)
    if published:
        items = [Item.from_dict(d) for d in published["items"]]
    else:
        items = load_items(paths.enriched_file)
    chosen = sample(items, n, seed)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(COLUMNS)
        for i in chosen:
            gapped = i.sentence[: i.cloze_start] + "____" + i.sentence[i.cloze_end :]
            writer.writerow(
                (
                    i.item_id,
                    i.band,
                    i.pos,
                    gapped,
                    i.translation,
                    i.cloze_target,
                    "; ".join(i.distractors),
                    "",
                )
            )
    return len(chosen)
