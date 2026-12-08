"""Tatoeba sentence pairs -> source CSV (PLAN.md Section 11.1, ADR 0003).

Input is Tatoeba's "sentence pairs" download: tab-separated, no header,
`target_id  target_text  translation_id  translation_text`.

The output CSV has an empty `cloze_target` on every row. Choosing the cloze word is a content
decision for a human, so `ingest` rejects these rows ("cloze_target is empty") until it is filled.
"""

from __future__ import annotations

import csv
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

LICENSE = "CC-BY-2.0-FR"
OUTPUT_COLUMNS = ("item_id", "sentence", "translation", "cloze_target", "tags", "source", "license")


class TatoebaError(Exception):
    pass


@dataclass(frozen=True)
class Pair:
    target_id: str
    target_text: str
    translation_id: str
    translation_text: str

    @property
    def source(self) -> str:
        return f"tatoeba:{self.target_id}:{self.translation_id}"


def read_pairs(path: Path) -> Iterator[Pair]:
    """Yield pairs, keeping only the first translation of each target sentence."""
    seen: set[str] = set()
    with path.open(encoding="utf-8-sig", newline="") as f:
        for n, line in enumerate(f, start=1):
            line = line.rstrip("\r\n")
            if not line:
                continue
            cells = line.split("\t")
            if len(cells) != 4:
                raise TatoebaError(f"{path}:{n}: expected 4 tab-separated cells, got {len(cells)}")
            pair = Pair(*cells)
            if not (pair.target_id.isdigit() and pair.translation_id.isdigit()):
                raise TatoebaError(f"{path}:{n}: sentence ids must be numeric")
            if pair.target_id in seen:
                continue
            seen.add(pair.target_id)
            yield pair


def write_source_csv(pairs: Iterator[Pair], out: Path, limit: int | None = None) -> int:
    """Write pairs with an empty `cloze_target` for a person to fill in."""

    def rows() -> Iterator[tuple[Pair, str]]:
        for n, pair in enumerate(pairs):
            if limit is not None and n >= limit:
                return
            yield pair, ""

    return write_rows(rows(), out)


def write_rows(rows: Iterable[tuple[Pair, str]], out: Path) -> int:
    """Write (pair, cloze_target) rows as a new source CSV. Never overwrites."""
    if out.exists():
        raise TatoebaError(f"{out} already exists; refusing to overwrite a source file")
    out.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with out.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(OUTPUT_COLUMNS)
        for pair, cloze in rows:
            writer.writerow(
                ("", pair.target_text, pair.translation_text, cloze, "", pair.source, LICENSE)
            )
            count += 1
    return count
