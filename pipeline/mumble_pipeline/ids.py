"""`item_id` generation and content hashing (PLAN.md Section 4.3).

The hash is used for two things only:
1. duplicate-content detection, and
2. minting an id for a row that has none.

It is never used to re-identify an existing row: once an id is written back to the source, the
`item_id` column is authoritative and editing the sentence keeps the id.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Container

from .text import content_key

HASH_CHARS = 12  # 48 bits: collision odds stay negligible for decks of tens of thousands of rows


def content_hash(language: str, sentence: str, cloze_target: str) -> str:
    payload = "\x1f".join((language, content_key(sentence), content_key(cloze_target)))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def generate_item_id(language: str, digest: str, taken: Container[str]) -> str:
    """`<lang>_<hash prefix>`, with a `-2`, `-3`... suffix if that id is already taken.

    A collision is expected, not just theoretical: edit row A's sentence away from "X" (A keeps
    its old hash-derived id), then add a new row with sentence "X". The new row hashes to A's id,
    so it must get a different one.
    """
    base = f"{language}_{digest[:HASH_CHARS]}"
    candidate, n = base, 2
    while candidate in taken:
        candidate, n = f"{base}-{n}", n + 1
    return candidate


def is_valid_item_id(language: str, item_id: str) -> bool:
    return re.fullmatch(re.escape(language) + r"_[0-9A-Za-z]+(?:-[0-9]+)?", item_id) is not None
