"""Approve stage (PLAN.md Section 11.5, ADR 0008).

Every item with a *warning* (from validate or enrich) needs a decision from the deck owner before
publish. Until accounts exist (Phase 5) this is a file instead of a web screen:
`content/<lang>/review.csv`, one row per flagged item.

    item_id, sentence, cloze_target, warnings, decision, lemma, pos, distractors, note

- ``decision`` is ``accept``, ``edit`` or ``reject``; empty means undecided.
- ``edit`` publishes the item with the row's ``lemma``, ``pos`` and ``distractors``
  (`;`-separated) instead of the enriched values. Text changes (sentence, translation, cloze)
  belong in the source CSV: fix them there and re-run ingest and enrich.
- ``reject`` keeps the item out of the published deck (retired if it was published before).

Running approve again rewrites the file: flagged items keep their decision, edits and note as
long as their warnings are unchanged. If the warnings change, the decision is cleared, because it
was made about something else. Items no longer flagged drop out.
"""

from __future__ import annotations

import csv
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from .deck import LanguagePaths
from .enrich import load_findings, load_items
from .schema import TAG_SEPARATOR

COLUMNS = (
    "item_id",
    "sentence",
    "cloze_target",
    "warnings",
    "decision",
    "lemma",
    "pos",
    "distractors",
    "note",
)
DECISIONS = ("accept", "edit", "reject")
WARNING_SEPARATOR = " | "


class ReviewError(Exception):
    pass


@dataclass
class Review:
    item_id: str
    sentence: str
    cloze_target: str
    warnings: str
    decision: str = ""
    lemma: str = ""
    pos: str = ""
    distractors: str = ""
    note: str = ""

    def distractor_list(self) -> list[str]:
        return [d.strip() for d in self.distractors.split(TAG_SEPARATOR) if d.strip()]


@dataclass
class ApproveResult:
    flagged: int
    decided: int
    undecided: int
    cleared: int
    path: Path


def read_reviews(path: Path) -> dict[str, Review]:
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        missing = set(COLUMNS) - set(reader.fieldnames or ())
        if missing:
            raise ReviewError(f"{path}: missing column(s) {sorted(missing)}")
        reviews: dict[str, Review] = {}
        for line, row in enumerate(reader, start=2):
            r = Review(**{c: (row.get(c) or "").strip() for c in COLUMNS})
            if r.decision and r.decision not in DECISIONS:
                raise ReviewError(f"{path}:{line}: decision must be one of {DECISIONS}")
            reviews[r.item_id] = r
        return reviews


def flagged_items(paths: LanguagePaths) -> dict[str, list[str]]:
    """item_id -> warning texts, from validate and enrich, in a stable order."""
    out: dict[str, list[str]] = defaultdict(list)
    if paths.report_file.is_file():
        with paths.report_file.open(encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                if row["severity"] == "warning" and row["item_id"]:
                    out[row["item_id"]].append(f"{row['field']}: {row['reason']}")
    for x in load_findings(paths.enrich_report_file):
        if x.severity == "warning":
            out[x.item_id].append(f"{x.field}: {x.reason}")
    return out


def run(lang: str, content_dir: Path) -> ApproveResult:
    paths = LanguagePaths(content_dir / lang)
    if not paths.enriched_file.is_file():
        raise ReviewError(f"{paths.enriched_file} not found; run enrich first")
    items = {i.item_id: i for i in load_items(paths.enriched_file)}
    previous = read_reviews(paths.review_file)
    flagged = flagged_items(paths)

    rows: list[Review] = []
    cleared = 0
    for item_id in sorted(flagged):
        item = items.get(item_id)
        if item is None or item.status != "active":
            continue
        warnings = WARNING_SEPARATOR.join(flagged[item_id])
        row = Review(
            item_id=item_id,
            sentence=item.sentence,
            cloze_target=item.cloze_target,
            warnings=warnings,
            lemma=item.lemma or "",
            pos=item.pos or "",
            distractors=TAG_SEPARATOR.join(item.distractors),
        )
        old = previous.get(item_id)
        if old is not None:
            if old.warnings == warnings:
                row.decision, row.note = old.decision, old.note
                if old.decision == "edit":
                    row.lemma, row.pos, row.distractors = old.lemma, old.pos, old.distractors
            elif old.decision:
                cleared += 1
        rows.append(row)

    with paths.review_file.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(COLUMNS)
        for r in rows:
            writer.writerow([getattr(r, c) for c in COLUMNS])
    decided = sum(1 for r in rows if r.decision)
    return ApproveResult(
        flagged=len(rows),
        decided=decided,
        undecided=len(rows) - decided,
        cleared=cleared,
        path=paths.review_file,
    )
