"""Publish stage (PLAN.md Section 11.6, ADR 0008).

Turns the enriched deck plus the owner's review decisions into a published deck:

- `content/<lang>/publish/deck.json`: the released deck. It is what the web app ships today, and
  it is the publish history: the next publish compares against it to decide the version and to
  retire items that disappeared.
- optionally, the `deck` and `item` collections in PocketBase (upsert by `item_id`, audio
  uploaded as a file), for content sync in Phase 5.

Rules:
- Refuses while any flagged item is undecided, the review file is stale, enrich reported an
  error, or an active item has no audio clip or fewer than 3 distractors.
- `deck_version` increments only when the published content changes, so re-running publish is
  harmless. Each item records the version in which it last changed (`item_versions`), which is
  what sync needs to pull "items newer than my version".
- Items are never deleted. An item that was published before and is now missing or rejected is
  published again with `status = retired`.
- Learner data (`review_log`) is never read or written.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .approve import WARNING_SEPARATOR, flagged_items, read_reviews
from .deck import DeckConfig, LanguagePaths, load_deck
from .enrich import load_findings, load_items
from .pocketbase import FilePart, PocketBase, quote_filter_value
from .schema import Item

MIN_DISTRACTORS = 3  # Section 4.1


class PublishError(Exception):
    def __init__(self, problems: list[str]) -> None:
        super().__init__(f"{len(problems)} problem(s) block publish")
        self.problems = problems


@dataclass
class PublishResult:
    deck_version: int
    changed: bool
    active: int
    retired: int
    rejected: int
    edited: int
    path: Path
    uploaded: dict[str, int] | None = None


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def load_published(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def build(deck: DeckConfig, paths: LanguagePaths) -> tuple[list[Item], dict[str, int], list[str]]:
    """Items to publish (enriched order, then previously published ones now retired), counts,
    and blocking problems."""
    problems: list[str] = []
    items = load_items(paths.enriched_file)
    reviews = read_reviews(paths.review_file)
    flagged = flagged_items(paths)
    errors = [f for f in load_findings(paths.enrich_report_file) if f.severity == "error"]
    problems += [f"{f.item_id}: {f.field}: {f.reason}" for f in errors]

    by_id = {i.item_id: i for i in items}
    for item_id, warnings in sorted(flagged.items()):
        item = by_id.get(item_id)
        if item is None or item.status != "active":
            continue
        review = reviews.get(item_id)
        if review is None or review.warnings != WARNING_SEPARATOR.join(warnings):
            problems.append(f"{item_id}: review.csv is out of date; run `pipeline approve`")
        elif not review.decision:
            problems.append(f"{item_id}: undecided in review.csv ({review.warnings})")

    out: list[Item] = []
    counts = {"rejected": 0, "edited": 0}
    for item in items:
        review = reviews.get(item.item_id) if item.item_id in flagged else None
        if item.status == "active" and review is not None:
            if review.decision == "reject":
                counts["rejected"] += 1
                continue
            if review.decision == "edit":
                counts["edited"] += 1
                item = replace(
                    item,
                    lemma=review.lemma or None,
                    pos=review.pos or None,
                    distractors=review.distractor_list(),
                )
        if item.status == "active":
            if len(item.distractors) < MIN_DISTRACTORS:
                problems.append(
                    f"{item.item_id}: fewer than {MIN_DISTRACTORS} distractors; "
                    "edit them in review.csv or reject the item"
                )
            if not item.audio_ref or not (paths.audio_dir / item.audio_ref).is_file():
                problems.append(f"{item.item_id}: audio clip missing ({item.audio_ref})")
        out.append(item)

    # Anything published before and not in this release stays, as retired.
    previous = load_published(paths.published_deck_file)
    if previous:
        present = {i.item_id for i in out}
        for data in previous["items"]:
            if data["item_id"] not in present:
                out.append(replace(Item.from_dict(data), status="retired"))
    return out, counts, problems


def run(
    lang: str,
    content_dir: Path,
    *,
    now: datetime | None = None,
    pocketbase: PocketBase | None = None,
) -> PublishResult:
    paths = LanguagePaths(content_dir / lang)
    deck = load_deck(paths.deck_file, lang)
    items, counts, problems = build(deck, paths)
    if problems:
        raise PublishError(problems)

    previous = load_published(paths.published_deck_file) or {}
    prev_items = {d["item_id"]: d for d in previous.get("items", [])}
    prev_versions: dict[str, int] = previous.get("item_versions", {})
    credits = [c.__dict__ for c in deck.credits]
    payload = {
        "name": deck.name,
        "credits": credits,
        "items": [i.to_dict() for i in items],
    }
    content_hash = hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()[:16]
    changed = content_hash != previous.get("content_hash")
    version = int(previous.get("deck_version", 0)) + (1 if changed else 0)
    published_at = (
        (now or datetime.now(UTC)).isoformat(timespec="seconds").replace("+00:00", "Z")
        if changed
        else previous["published_at"]
    )
    item_versions = {
        i.item_id: (
            prev_versions.get(i.item_id, version)
            if _canonical(prev_items.get(i.item_id)) == _canonical(i.to_dict())
            else version
        )
        for i in items
    }

    document = {
        "deck_id": deck.deck_id,
        "name": deck.name,
        "language": deck.language,
        "base_language": deck.base_language,
        "deck_version": version,
        "published_at": published_at,
        "content_hash": content_hash,
        "credits": credits,
        "item_versions": item_versions,
        "items": [i.to_dict() for i in items],
    }
    _write_deck(paths.published_deck_file, document)

    uploaded = upload(pocketbase, document, paths.audio_dir) if pocketbase else None
    return PublishResult(
        deck_version=version,
        changed=changed,
        active=sum(i.status == "active" for i in items),
        retired=sum(i.status == "retired" for i in items),
        rejected=counts["rejected"],
        edited=counts["edited"],
        path=paths.published_deck_file,
        uploaded=uploaded,
    )


def _write_deck(path: Path, document: dict[str, Any]) -> None:
    """Pretty enough to diff: one item per line."""
    path.parent.mkdir(parents=True, exist_ok=True)
    head = {k: v for k, v in document.items() if k != "items"}
    lines = [json.dumps(head, ensure_ascii=False, indent=2)[:-2] + ",", '  "items": [']
    items = document["items"]
    for n, item in enumerate(items):
        comma = "," if n < len(items) - 1 else ""
        lines.append("    " + json.dumps(item, ensure_ascii=False) + comma)
    lines += ["  ]", "}"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def upload(pb: PocketBase, document: dict[str, Any], audio_dir: Path) -> dict[str, int]:
    """Upsert the deck and its items. Unchanged items (same item version) are skipped."""
    deck_id = document["deck_id"]
    flt = f"deck_id={quote_filter_value(deck_id)}"
    deck_fields = {
        k: document[k]
        for k in (
            "deck_id",
            "name",
            "language",
            "base_language",
            "deck_version",
            "published_at",
            "content_hash",
            "credits",
        )
    }
    existing_deck = next(iter(pb.list_all("deck", flt)), None)
    pb.save("deck", deck_fields, record_id=existing_deck["id"] if existing_deck else None)

    existing = {r["item_id"]: r for r in pb.list_all("item", flt)}
    stats = {"created": 0, "updated": 0, "unchanged": 0, "audio": 0}
    for data in document["items"]:
        fields = {**data, "deck_version": document["item_versions"][data["item_id"]]}
        record = existing.get(data["item_id"])
        if record is not None and record.get("deck_version") == fields["deck_version"]:
            if record.get("audio") or not data.get("audio_ref"):
                stats["unchanged"] += 1
                continue
        files: dict[str, FilePart] = {}
        ref = data.get("audio_ref")
        needs_audio = record is None or record.get("audio_ref") != ref or not record.get("audio")
        # A retired item's clip may have been cleaned up; its record keeps whatever it had.
        if ref and needs_audio and (audio_dir / ref).is_file():
            files["audio"] = FilePart(ref, (audio_dir / ref).read_bytes(), "audio/mpeg")
            stats["audio"] += 1
        pb.save("item", fields, record_id=record["id"] if record else None, files=files or None)
        stats["updated" if record else "created"] += 1
    return stats
