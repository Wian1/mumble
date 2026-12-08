"""Frequency lexicon for the enrich stage (PLAN.md Section 11.4, ADR 0008).

French uses Lexique 4.15 (New et al., CC BY-SA 4.0): one row per (word form, lemma, category)
with frequencies per million words from a 316M-word subtitle corpus.

Word classes are compared as *families*, a coarse level both Lexique's `cgram` and spaCy's
Universal POS tags map onto. Lexique splits `être`/`avoir` into VER and AUX and spaCy tags them
AUX or VERB depending on use; both land in family VER, so the auxiliary and the full verb share
one frequency and one rank.
"""

from __future__ import annotations

import csv
import unicodedata
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

# Lexique `cgram` -> family.
FAMILY_OF_CGRAM: dict[str, str] = {
    "VER": "VER",
    "AUX": "VER",
    "NOM": "NOM",
    "ADJ": "ADJ",
    "ADJ:num": "NUM",
    "ADJ:pos": "DET",
    "ADJ:dem": "DET",
    "ADJ:ind": "DET",
    "ADJ:int": "DET",
    "ART:def": "DET",
    "ART:ind": "DET",
    "ADV": "ADV",
    "PRE": "PRE",
    "CON": "CON",
    "PRO:per": "PRO",
    "PRO:ind": "PRO",
    "PRO:pos": "PRO",
    "PRO:int": "PRO",
    "PRO:rel": "PRO",
    "PRO:dem": "PRO",
    "ONO": "INTJ",
}

# Universal POS (what the tagger gives and what `item.pos` stores) -> family. PROPN, PUNCT, SYM
# and X have no family: names are not in a frequency list and are never cloze-worthy.
FAMILY_OF_UPOS: dict[str, str] = {
    "VERB": "VER",
    "AUX": "VER",
    "NOUN": "NOM",
    "ADJ": "ADJ",
    "NUM": "NUM",
    "DET": "DET",
    "ADV": "ADV",
    "ADP": "PRE",
    "CCONJ": "CON",
    "SCONJ": "CON",
    "PRON": "PRO",
    "INTJ": "INTJ",
}


# Family -> the UPOS stored on the item when the lexicon overrides the tagger's class. CON is
# stored as CCONJ: the lexicon does not tell coordinating from subordinating.
UPOS_OF_FAMILY: dict[str, str] = {
    "VER": "VERB",
    "NOM": "NOUN",
    "ADJ": "ADJ",
    "NUM": "NUM",
    "DET": "DET",
    "ADV": "ADV",
    "PRE": "ADP",
    "CON": "CCONJ",
    "PRO": "PRON",
    "INTJ": "INTJ",
}


def lookup_key(form: str) -> str:
    """Key for matching a word against Lexique: NFC, lower case, ligatures expanded.

    Lexique spells `œil` as `oeil`. Accents are kept: `a` and `à` are different words.
    """
    s = unicodedata.normalize("NFC", form).casefold()
    return s.replace("œ", "oe").replace("æ", "ae")


@dataclass(frozen=True)
class Reading:
    """One way to read a word form: its lemma, family and how often the form is used that way."""

    lemma: str
    family: str
    form_freq: float


class Lexicon:
    def __init__(self, rows: Iterable[tuple[str, str, str, float, float]]) -> None:
        """``rows``: (form, lemma, cgram, form_freq, spelling_freq), frequencies per million.

        ``form_freq`` is how often the form is used *in that category*; ``spelling_freq`` is how
        often the spelling occurs at all. In Lexique 4.15 the categories of some very common
        spellings add up to far less than the spelling's total (`la`: 67 of 14,962 per
        million), which would rank the article `la` around 1,500th. Where that happens, each
        category is scaled up by its share of what was assigned (ADR 0008). Lemma frequencies
        are then summed from the corrected form frequencies; Lexique's own `FreqLemme` is the
        same sum and carries the same gap.
        """
        by_spelling: dict[str, list[tuple[str, str, float]]] = defaultdict(list)
        spelling_freq: dict[str, float] = {}
        for form, lemma, cgram, form_freq, total in rows:
            family = FAMILY_OF_CGRAM.get(cgram)
            if family is None or not form or not lemma:
                continue
            by_spelling[form].append((lemma, family, form_freq))
            spelling_freq[form] = max(spelling_freq.get(form, 0.0), total)

        readings: dict[str, dict[tuple[str, str], float]] = defaultdict(dict)
        family_freq: dict[tuple[str, str], float] = defaultdict(float)
        for form, entries in by_spelling.items():
            assigned = sum(f for _, _, f in entries)
            scale = spelling_freq[form] / assigned if 0 < assigned < spelling_freq[form] else 1.0
            per_form = readings[lookup_key(form)]
            for lemma, family, f in entries:
                key = (lemma, family)
                per_form[key] = per_form.get(key, 0.0) + f * scale
                family_freq[key] += f * scale
        self._readings: dict[str, list[Reading]] = {
            form: sorted(
                (Reading(lemma, family, f) for (lemma, family), f in by_lemma.items()),
                key=lambda r: (-r.form_freq, r.lemma, r.family),
            )
            for form, by_lemma in readings.items()
        }
        ordered = sorted(family_freq.items(), key=lambda kv: (-kv[1], kv[0][0], kv[0][1]))
        self._rank = {key: i + 1 for i, (key, _) in enumerate(ordered)}

    def __len__(self) -> int:
        return len(self._rank)

    def readings(self, form: str) -> list[Reading]:
        """Every reading of ``form``, most frequent first."""
        return self._readings.get(lookup_key(form), [])

    def lemma(self, form: str, family: str) -> str | None:
        """Most frequent lemma of ``form`` within ``family``, or None if Lexique has none."""
        for r in self.readings(form):
            if r.family == family:
                return r.lemma
        return None

    def rank(self, lemma: str, family: str) -> int | None:
        """Frequency rank of (lemma, family): 1 is the most frequent. None if unknown."""
        return self._rank.get((lemma, family))

    def best_rank(self, lemma: str) -> int | None:
        """Best rank of ``lemma`` in any family (for a word the tagger and Lexique class
        differently, e.g. `quel`: ADJ for spaCy, ADJ:int for Lexique)."""
        ranks = [r for (lem, _), r in self._rank.items() if lem == lemma]
        return min(ranks) if ranks else None

    def is_form_of(self, form: str, lemma: str) -> bool:
        """True if any reading of ``form`` has ``lemma`` (in any family)."""
        return any(r.lemma == lemma for r in self.readings(form))


LEXIQUE_COLUMNS = ("1_Mot", "4_Lemme", "5_Cgram", "10_FreqMot", "11_FreqOrtho")


def _number(value: str) -> float:
    try:
        return float(value) if value else 0.0
    except ValueError:
        return 0.0


def load_lexique(path: Path) -> Lexicon:
    """Read Lexique 4.x's tab-separated table (``Lexique4.15.txt``)."""
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
        header = next(reader)
        try:
            idx = [header.index(c) for c in LEXIQUE_COLUMNS]
        except ValueError:
            raise ValueError(f"{path}: not a Lexique 4 table (need {LEXIQUE_COLUMNS})") from None
        rows = (
            (r[idx[0]], r[idx[1]], r[idx[2]], _number(r[idx[3]]), _number(r[idx[4]]))
            for r in reader
            if len(r) > max(idx)
        )
        return Lexicon(rows)


def band_of(rank: int | None, band_size: int) -> int | None:
    """Section 8.1: band 1 is ranks 1 to ``band_size``."""
    return None if rank is None else (rank - 1) // band_size + 1
