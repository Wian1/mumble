"""Deterministic distractors for the P1 word bank (PLAN.md Section 11.4, ADR 0008).

Rule: same POS family, similar frequency band, same deck, and not a substring or inflection of
the answer. Candidates are the cloze words of the deck's other items, so every distractor is a
word the learner meets in this deck.

A candidate is rejected if
- its family differs from the answer's;
- it is a form of the answer's lemma, by the tagger *or* by the lexicon (`était` for `est`);
- after folding case and diacritics, either word contains the other (`a`/`à`, `le`/`les`): the
  web client applies the same test and would drop it;
- exactly one of the two is elided (`l'` vs `le`): an elided form only fits before a vowel, so
  the mismatch gives the answer away.

"Similar band": candidates within ``BAND_WINDOW`` bands are used first. Only if there are fewer
than ``count`` of those does the window widen, nearest bands first. Small classes (numbers,
subordinating conjunctions, rarer adverbs) would otherwise often have no distractors at all.

Within a window, candidates are ranked by how many agreement features they share with the
answer (person, number, tense...), then by closeness in frequency rank, then alphabetically, so
the bank looks grammatically plausible and the output is stable.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

BAND_WINDOW = 1


def fold(word: str) -> str:
    """Lower case, no diacritics, ligatures expanded; mirrors `@mumble/core`'s comparison key."""
    s = unicodedata.normalize("NFD", word.casefold())
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    return s.replace("œ", "oe").replace("æ", "ae")


def is_elided(word: str) -> bool:
    return word.endswith("'")


@dataclass(frozen=True)
class Candidate:
    form: str  # as it would appear mid-sentence (lower case)
    lemma: str
    family: str
    freq_rank: int | None
    band: int | None
    morph: dict[str, str] = field(default_factory=dict, hash=False, compare=False)


def match_case(word: str, answer: str) -> str:
    """Capitalise ``word`` if the answer is capitalised (sentence-initial)."""
    if answer[:1].isupper() and not answer.isupper():
        return word[:1].upper() + word[1:]
    return word


def choose(
    answer: Candidate,
    answer_text: str,
    pool: Iterable[Candidate],
    count: int,
    is_form_of: Callable[[str, str], bool],
) -> list[str]:
    """Up to ``count`` distractors for ``answer``; ``answer_text`` is the cloze as written."""
    target = fold(answer.form)
    seen: set[str] = {target}
    ranked: list[tuple[tuple[int, int, float, str], str]] = []
    for c in pool:
        key = fold(c.form)
        if key in seen:
            continue
        if c.family != answer.family:
            continue
        if c.lemma == answer.lemma or is_form_of(c.form, answer.lemma):
            continue
        if key in target or target in key:
            continue
        if is_elided(c.form) != is_elided(answer.form):
            continue
        seen.add(key)
        agreement = sum(1 for k, v in answer.morph.items() if c.morph.get(k) == v)
        distance = (
            abs(c.freq_rank - answer.freq_rank)
            if c.freq_rank is not None and answer.freq_rank is not None
            else float("inf")
        )
        gap = abs(c.band - answer.band) if c.band is not None and answer.band is not None else 0
        window = 0 if gap <= BAND_WINDOW else gap
        ranked.append(((window, -agreement, distance, c.form), c.form))
    ranked.sort()
    return [match_case(form, answer_text) for _, form in ranked[:count]]
