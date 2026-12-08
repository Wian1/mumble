"""Bootstrap a source CSV from Tatoeba, frequency-first (ADR 0005).

Selection is deterministic and needs no model or extra licence:

1. Candidates: target/base pairs where **both** sentences are owned by a self-declared native
   speaker (Tatoeba skill level 5) of their language, with a word count in bounds, no digits,
   no characters outside the BMP. Content duplicates are dropped (lowest id wins).
2. Word-form frequency is counted over **every** target-language Tatoeba sentence. Only lowercase
   occurrences count, which keeps names ("Tom") out. Single letters and forms that are mostly
   elided ("qu'", "jusqu'") are skipped.
3. Walking forms from most to least frequent, each form gets the unused candidate where it occurs
   exactly once and whose *other* words are the most frequent (most comprehensible context).
   Ties: fewer words, then lower Tatoeba id.

Forms are not lemmas: "suis" and "est" are separate items. The enrich stage (Phase 4) adds lemma,
frequency rank and band from a proper frequency list.
"""

from __future__ import annotations

import bz2
import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from .tatoeba import Pair, TatoebaError
from .text import content_key, find_cloze, has_astral, normalise_text, word_count

# Tatoeba file names use ISO 639-3 codes.
ISO639_3 = {
    "fr": "fra",
    "en": "eng",
    "es": "spa",
    "de": "deu",
    "it": "ita",
    "pt": "por",
    "nl": "nld",
}
NATIVE_SKILL = "5"
TOKEN = re.compile(r"[^\W\d_]+")


@dataclass(frozen=True)
class Selection:
    pair: Pair
    cloze_target: str
    rank: int  # rank of the cloze form in the Tatoeba-derived frequency list


def _open(directory: Path, name: str) -> TextIO:
    plain, packed = directory / name, directory / f"{name}.bz2"
    if plain.is_file():
        return plain.open(encoding="utf-8", newline="")
    if packed.is_file():
        return bz2.open(packed, "rt", encoding="utf-8", newline="")
    raise TatoebaError(f"missing Tatoeba export: {plain} (or .bz2)")


def _tsv(f: TextIO) -> Iterator[list[str]]:
    for line in f:
        line = line.rstrip("\r\n")
        if line:
            yield line.split("\t")


def iso3(lang: str) -> str:
    base = lang.split("-", 1)[0].lower()
    if base not in ISO639_3:
        raise TatoebaError(f"no Tatoeba code known for {lang!r}")
    return ISO639_3[base]


def native_speakers(directory: Path, lang3: str) -> set[str]:
    with _open(directory, "user_languages.csv") as f:
        return {
            cells[2]
            for cells in _tsv(f)
            if len(cells) >= 3 and cells[0] == lang3 and cells[1] == NATIVE_SKILL
        }


def read_detailed(directory: Path, lang3: str) -> Iterator[tuple[str, str, str]]:
    """(id, text, owner) from `<lang3>_sentences_detailed.tsv`."""
    with _open(directory, f"{lang3}_sentences_detailed.tsv") as f:
        for cells in _tsv(f):
            if len(cells) >= 4:
                yield cells[0], cells[2], cells[3]


def count_forms(texts: Iterable[str]) -> dict[str, int]:
    """Rank lowercase word forms by frequency (1 = most frequent)."""
    counts: Counter[str] = Counter()
    elided: Counter[str] = Counter()
    for text in texts:
        text = normalise_text(text)
        for m in TOKEN.finditer(text):
            form = m.group()
            if form != form.lower():
                continue
            counts[form] += 1
            if text[m.end() : m.end() + 1] == "'":
                elided[form] += 1
    forms = [f for f, c in counts.items() if len(f) >= 2 and elided[f] * 2 <= c]
    forms.sort(key=lambda f: (-counts[f], f))
    return {f: i for i, f in enumerate(forms, start=1)}


def _context_rank(token: str, sentence_initial: bool, ranks: dict[str, int]) -> int:
    """How hard a context word is. Higher is harder.

    - Lowercase single letters and elision fragments (l', j', qu') are unranked: cost 0.
    - A capitalised word counts as its lowercase form only at the start of the sentence.
      Anywhere else it is a name or acronym ("Ziri", "SDF") and costs the maximum, so
      sentences built around names are avoided as context.
    """
    if token == token.lower():
        return ranks.get(token, 0)
    if sentence_initial and token.lower() in ranks:
        return ranks[token.lower()]
    return len(ranks) + 1


def select(candidates: list[Pair], ranks: dict[str, int], n: int) -> list[Selection]:
    """Pick up to ``n`` (sentence, cloze form) items, most frequent forms first."""
    by_form: dict[str, list[int]] = defaultdict(list)
    context: list[list[tuple[str, int]]] = []
    for i, pair in enumerate(candidates):
        text = normalise_text(pair.target_text)
        tokens = [(t, _context_rank(t, j == 0, ranks)) for j, t in enumerate(TOKEN.findall(text))]
        context.append(tokens)
        for form in {t for t, _ in tokens if t in ranks}:
            if len(find_cloze(text, form)) == 1:
                by_form[form].append(i)

    def score(i: int, form: str) -> tuple[int, int, int]:
        hardest_other = max((r for t, r in context[i] if t != form), default=0)
        return hardest_other, len(context[i]), int(candidates[i].target_id)

    used: set[int] = set()
    chosen: list[Selection] = []
    for form, rank in sorted(ranks.items(), key=lambda kv: kv[1]):
        if len(chosen) >= n:
            break
        options = [i for i in by_form.get(form, ()) if i not in used]
        if not options:
            continue
        best = min(options, key=lambda i: score(i, form))
        used.add(best)
        chosen.append(Selection(candidates[best], form, rank))
    return chosen


def load_candidates(
    directory: Path, lang: str, base_lang: str, min_words: int, max_words: int
) -> tuple[list[Pair], dict[str, int]]:
    """Return (candidates, form ranks) from the Tatoeba exports in ``directory``."""
    t3, b3 = iso3(lang), iso3(base_lang)
    target_natives = native_speakers(directory, t3)
    base_natives = native_speakers(directory, b3)

    all_target: list[str] = []
    target: dict[str, str] = {}
    for sid, text, owner in read_detailed(directory, t3):
        all_target.append(text)
        if owner in target_natives:
            target[sid] = text
    ranks = count_forms(all_target)

    links: dict[str, list[str]] = defaultdict(list)
    with _open(directory, f"{t3}-{b3}_links.tsv") as f:
        for cells in _tsv(f):
            if len(cells) == 2 and cells[0] in target:
                links[cells[0]].append(cells[1])
    wanted = {b for bs in links.values() for b in bs}
    base = {
        sid: text
        for sid, text, owner in read_detailed(directory, b3)
        if sid in wanted and owner in base_natives
    }

    candidates: list[Pair] = []
    seen: set[str] = set()
    for sid in sorted(links, key=int):
        text = normalise_text(target[sid])
        translations = sorted((b for b in links[sid] if b in base), key=int)
        if not translations or not min_words <= word_count(text) <= max_words:
            continue
        if any(c.isdigit() for c in text) or has_astral(text) or "\t" in text:
            continue
        key = content_key(text)
        if key in seen:
            continue
        seen.add(key)
        candidates.append(Pair(sid, target[sid], translations[0], base[translations[0]]))
    return candidates, ranks
