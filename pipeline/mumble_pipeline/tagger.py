"""Part-of-speech tagging of the cloze word (PLAN.md Section 11.4, ADR 0008).

The tagger reads the whole sentence (POS depends on context: `la` is an article in `la maison`
and a pronoun in `je la vois`) and reports the token(s) under the cloze span. spaCy is imported
lazily so the rest of the pipeline, and its tests, do not need it installed.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Protocol

# Morphological features that make a distractor fit the same slot (ADR 0008).
AGREEMENT_FEATURES = ("Gender", "Number", "Person", "Tense", "Mood", "VerbForm", "PronType")


@dataclass(frozen=True)
class Token:
    text: str
    start: int  # code-point offset in the sentence
    end: int
    upos: str
    lemma: str
    morph: dict[str, str] = field(default_factory=dict)


class Tagger(Protocol):
    def tag(self, sentences: Sequence[str]) -> Iterable[list[Token]]:
        """Tokens for each sentence, in order."""
        ...


def tokens_in_span(tokens: Sequence[Token], start: int, end: int) -> list[Token]:
    """Non-punctuation tokens overlapping ``[start, end)``."""
    return [t for t in tokens if t.start < end and t.end > start and t.upos != "PUNCT"]


class SpacyTagger:
    def __init__(self, model: str) -> None:
        import spacy  # noqa: PLC0415 - optional dependency, see module docstring

        # Only the tagger, morphologiser and lemmatiser are needed; the parser and NER are not.
        self._nlp = spacy.load(model, exclude=["parser", "ner"])
        self.model = f"{model}-{self._nlp.meta.get('version', '?')}"

    def tag(self, sentences: Sequence[str]) -> Iterable[list[Token]]:
        for doc in self._nlp.pipe(sentences, batch_size=256):
            yield [
                Token(
                    text=t.text,
                    start=t.idx,
                    end=t.idx + len(t.text),
                    upos=t.pos_,
                    lemma=t.lemma_,
                    morph={k: v for k, v in t.morph.to_dict().items() if k in AGREEMENT_FEATURES},
                )
                for t in doc
            ]
