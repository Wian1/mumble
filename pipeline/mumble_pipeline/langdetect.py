"""Language detection for the validate stage (Section 11.3, ADR 0003/0004).

A mismatch is only ever a warning for the approve step. Detection is unreliable on very short
sentences, so it must never reject a row on its own.
"""

from __future__ import annotations

from functools import cache
from typing import Protocol


class Detector(Protocol):
    def detect(self, text: str) -> tuple[str, float]:
        """Return (ISO 639-1 code, confidence in [0, 1])."""
        ...


def primary_subtag(bcp47: str) -> str:
    """`pt-BR` -> `pt`. The detector only knows base languages."""
    return bcp47.split("-", 1)[0].lower()


class LangidDetector:
    def __init__(self, candidates: tuple[str, ...]):
        self._identifier = _load_identifier(tuple(sorted(set(candidates))))

    def detect(self, text: str) -> tuple[str, float]:
        lang, confidence = self._identifier.classify(text)
        return str(lang), float(confidence)


@cache
def _load_identifier(candidates: tuple[str, ...]):
    # Imported lazily: loading the model takes about a second, and `validate`-free commands
    # (or tests that inject a fake detector) should not pay for it.
    from py3langid.langid import MODEL_FILE, LanguageIdentifier

    identifier = LanguageIdentifier.from_model_file(MODEL_FILE, norm_probs=True)
    identifier.set_languages(list(candidates))
    return identifier
