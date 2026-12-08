"""ingest -> normalise -> validate, then id write-back and staging (Sections 4.3, 11.1-11.3).

Output, under `content/<lang>/build/`:
- `items.jsonl`: one `Item` per line, the staged deck that enrich (Phase 4) will read.
- `validation_report.csv`: every error and warning, one line per issue.

Staging rules:
- An accepted row becomes an `active` item.
- A rejected row that was staged before keeps its previous staged version, so a bad edit does not
  retire the item or lose its content. The report says so.
- A previously staged id that no longer appears in any source row is `retired`, never deleted.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path

from .deck import DeckConfig, LanguagePaths, load_deck
from .ids import generate_item_id
from .langdetect import Detector, LangidDetector, primary_subtag
from .schema import Item
from .sources import SourceError, SourceFile, find_sources, read_source, write_back_ids
from .validate import CheckedRow, validate_rows

REPORT_COLUMNS = ("file", "line", "item_id", "severity", "field", "reason")


@dataclass
class IngestResult:
    rows: int
    accepted: int
    rejected: int
    warned: int
    new_ids: int
    kept_previous: int
    retired: int
    report_path: Path
    items_path: Path | None


def default_detector(deck: DeckConfig) -> LangidDetector:
    candidates = (*deck.validate.detect_candidates, deck.language, deck.base_language)
    return LangidDetector(tuple(primary_subtag(c) for c in candidates))


def load_staged(path: Path) -> dict[str, Item]:
    if not path.is_file():
        return {}
    items: dict[str, Item] = {}
    with path.open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                item = Item.from_dict(json.loads(line))
                items[item.item_id] = item
    return items


def run(
    lang: str,
    content_dir: Path,
    *,
    write: bool = True,
    detector: Detector | None = None,
    use_detector: bool = True,
) -> IngestResult:
    """Run ingest. With ``write=False`` (the `validate` command) only the report is written."""
    paths = LanguagePaths(content_dir / lang)
    deck = load_deck(paths.deck_file, lang)
    source_paths = find_sources(paths.sources_dir)
    if not source_paths:
        raise SourceError(f"no .csv/.tsv source files in {paths.sources_dir}")
    sources: list[SourceFile] = [read_source(p) for p in source_paths]

    if detector is None and use_detector:
        detector = default_detector(deck)
    rows = [row for s in sources for row in s.rows]
    checked = validate_rows(rows, deck, detector)
    previous = load_staged(paths.items_file)

    # Mint ids for accepted rows that have none. Ids already in any source row (even rejected
    # ones) or ever staged (even retired ones) are never reused.
    taken = {c.item_id for c in checked if c.item_id} | set(previous)
    new_ids: dict[Path, dict[int, str]] = {s.path: {} for s in sources}
    for c in checked:
        if c.accepted and not c.item_id:
            c.item_id = generate_item_id(lang, c.digest, taken)
            taken.add(c.item_id)
            new_ids[c.row.file][c.row.line] = c.item_id
        if c.item is not None:
            c.item.item_id = c.item_id

    staged: list[Item] = []
    kept: set[str] = set()  # a duplicated id must still keep its previous version only once
    for c in checked:
        if c.accepted:
            staged.append(c.item)
        elif c.item_id in previous and c.item_id not in kept:
            staged.append(previous[c.item_id])
            kept.add(c.item_id)
            c.warn("(row)", "rejected; previous staged version kept")
    present = {c.item_id for c in checked if c.item_id}
    retired = [previous[i] for i in sorted(previous) if i not in present]
    for item in retired:
        item.status = "retired"
    staged.extend(retired)

    _write_report(paths.report_file, checked, paths.root)
    items_path = None
    if write:
        for s in sources:
            write_back_ids(s, new_ids[s.path])
        _write_items(paths.items_file, staged)
        items_path = paths.items_file

    accepted = sum(c.accepted for c in checked)
    return IngestResult(
        rows=len(checked),
        accepted=accepted,
        rejected=len(checked) - accepted,
        warned=sum(any(i.severity == "warning" for i in c.issues) for c in checked),
        new_ids=sum(len(v) for v in new_ids.values()),
        kept_previous=len(kept),
        retired=len(retired),
        report_path=paths.report_file,
        items_path=items_path,
    )


def _write_report(path: Path, checked: list[CheckedRow], root: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(REPORT_COLUMNS)
        for c in checked:
            for issue in c.issues:
                writer.writerow(
                    (
                        c.row.file.relative_to(root).as_posix(),
                        c.row.line,
                        c.item_id,
                        issue.severity,
                        issue.field,
                        issue.reason,
                    )
                )


def _write_items(path: Path, items: list[Item]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for item in items:
            f.write(json.dumps(item.to_dict(), ensure_ascii=False, sort_keys=False) + "\n")
