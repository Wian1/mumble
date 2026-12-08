"""Text normalisation (PLAN.md Section 11.2) and the small text helpers validate needs."""

from __future__ import annotations

import re
import unicodedata

# Typographic quotes -> ASCII. Learners type ASCII apostrophes on most keyboards, and French
# sources mix U+2019 and U+0027 freely (l\u2019homme / l'homme). Guillemets « » are kept: they are
# real French punctuation, not a smart-quote variant.
_QUOTES = str.maketrans(
    {
        "\u2018": "'",  # left single quotation mark
        "\u2019": "'",  # right single quotation mark (the common French apostrophe)
        "\u201b": "'",  # single high-reversed-9 quotation mark
        "\u02bc": "'",  # modifier letter apostrophe
        "\u201c": '"',  # left double quotation mark
        "\u201d": '"',  # right double quotation mark
        "\u201e": '"',  # double low-9 quotation mark
        "\u201f": '"',  # double high-reversed-9 quotation mark
    }
)

# Zero-width characters that sneak in from copy-paste and break matching without being visible.
_ZERO_WIDTH = re.compile("[\u200b\u200c\u200d\u2060\ufeff]")

# For str patterns Python's \s covers Unicode whitespace, including NBSP (U+00A0) and the narrow
# NBSP (U+202F) French typography puts before ? ! : ;
_WHITESPACE = re.compile(r"\s+")

# A word is a run of word characters, optionally joined by apostrophes or hyphens, so
# "l'homme", "aujourd'hui" and "est-ce" each count once and a lone "?" counts as nothing.
_WORD = re.compile(r"\w+(?:['\-]\w+)*")


def normalise_text(value: str) -> str:
    """NFC, ASCII quotes, no zero-width characters, single spaces, trimmed."""
    value = unicodedata.normalize("NFC", value)
    value = value.translate(_QUOTES)
    value = _ZERO_WIDTH.sub("", value)
    value = _WHITESPACE.sub(" ", value)
    return value.strip()


def word_count(value: str) -> int:
    return len(_WORD.findall(value))


def content_key(value: str) -> str:
    """Comparison key for duplicate detection: normalised and case-folded."""
    return normalise_text(value).casefold()


def has_astral(value: str) -> bool:
    """True if any code point is outside the Basic Multilingual Plane.

    Cloze offsets are stored as code-point indices (Python). The web client indexes strings in
    UTF-16 code units, which agree with code points only inside the BMP. Latin-script text never
    leaves the BMP; emoji do, so they are rejected rather than letting offsets drift.
    """
    return any(ord(ch) > 0xFFFF for ch in value)


def find_cloze(sentence: str, target: str) -> list[int]:
    """Start offsets where ``target`` occurs in ``sentence`` as a whole word (case-sensitive).

    A boundary is only required on an edge of ``target`` that is itself a word character, so a
    cloze on an elided form like ``l'`` still matches inside ``l'homme``.
    """
    if not target:
        return []
    pattern = re.escape(target)
    if re.match(r"\w", target[0]):
        pattern = r"(?<!\w)" + pattern
    if re.match(r"\w", target[-1]):
        pattern = pattern + r"(?!\w)"
    return [m.start() for m in re.finditer(pattern, sentence)]


# Words that attach to a neighbour with a hyphen without forming a compound: inverted subjects
# ("est-ce", "a-t-il", "dit-elle"), imperative clitics ("donne-moi", "allez-y"), demonstrative
# particles ("cette nuit-là", "ceux-ci") and "-même(s)" ("nous-mêmes").
HYPHEN_CLITICS = frozenset(
    (
        "je tu il elle on nous vous ils elles ce t moi toi le la les lui leur y en là ci même mêmes"
    ).split()
)
# Elided forms that end at an apostrophe and stay separate words ("l'homme", "jusqu'ici").
# "quelqu'un" and "aujourd'hui" are single words: their first part is not in this list.
ELISIONS = frozenset("c d j l m n s t qu jusqu lorsqu puisqu presqu".split())

_WORD_BEFORE = re.compile(r"(\w+)$")
_WORD_AFTER = re.compile(r"^(\w+)")


def is_whole_word(sentence: str, start: int, end: int) -> bool:
    """False if ``sentence[start:end]`` is only part of a hyphenated or apostrophe-joined word
    (French rules): "end" in "week-end", "hui" in "aujourd'hui", "un" in "quelqu'un"."""
    target = sentence[start:end].casefold()
    before, after = sentence[:start], sentence[end:]
    if after.startswith("-"):
        m = _WORD_AFTER.match(after[1:])
        if m and m.group(1).casefold() not in HYPHEN_CLITICS:
            return False
    if after.startswith("'") and not target.endswith("'"):
        if _WORD_AFTER.match(after[1:]):
            return False
    if before.endswith("-"):
        m = _WORD_BEFORE.search(before[:-1])
        if m and target not in HYPHEN_CLITICS and m.group(1).casefold() != "t":
            return False
    if before.endswith("'"):
        m = _WORD_BEFORE.search(before[:-1])
        if m and m.group(1).casefold() not in ELISIONS:
            return False
    return True
