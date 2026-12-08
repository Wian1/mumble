from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from mumble_pipeline.deck import DeckConfig

FIXTURES = Path(__file__).parent / "fixtures"

DECK_TOML = """\
deck_id = "fr-test"
name = "French test deck"
language = "fr"
base_language = "en"

[validate]
min_words = 3
max_words = 25
"""

HEADER = "item_id,sentence,translation,cloze_target,tags,source,license\n"


class FakeDetector:
    """Calls anything with an English-looking marker word English, everything else French."""

    def detect(self, text: str) -> tuple[str, float]:
        english = {"the", "is", "a", "I", "you", "cat", "eats"}
        return ("en", 0.99) if english & set(text.replace(".", "").split()) else ("fr", 0.99)


@pytest.fixture
def deck() -> DeckConfig:
    return DeckConfig(deck_id="fr-test", name="t", language="fr", base_language="en")


@pytest.fixture
def content(tmp_path: Path) -> Path:
    """Empty content root with content/fr/deck.toml and an empty sources/ dir."""
    (tmp_path / "fr" / "sources").mkdir(parents=True)
    (tmp_path / "fr" / "deck.toml").write_text(DECK_TOML, encoding="utf-8")
    return tmp_path


@pytest.fixture
def sample(content: Path) -> Path:
    """Content root with the 200-row French sample as its only source. Returns the CSV path."""
    dest = content / "fr" / "sources" / "sample.csv"
    shutil.copy(FIXTURES / "fr_sample_200.csv", dest)
    return dest


def write_source(content: Path, body: str, name: str = "deck.csv") -> Path:
    path = content / "fr" / "sources" / name
    path.write_text(HEADER + body, encoding="utf-8")
    return path


# --- Enrich-stage fakes (Phase 4) ------------------------------------------------------------

# A miniature Lexique: (form, lemma, cgram, form_freq, spelling_freq). "la" reproduces Lexique
# 4.15's gap (its categories add up to far less than the spelling's total).
LEXICON_ROWS = [
    ("est", "être", "AUX", 3000.0, 3000.0),
    ("est", "être", "VER", 19000.0, 19000.0),
    ("était", "être", "VER", 2000.0, 2000.0),
    ("a", "avoir", "AUX", 6000.0, 12000.0),
    ("a", "avoir", "VER", 6000.0, 12000.0),
    ("va", "aller", "VER", 2500.0, 2500.0),
    ("peut", "pouvoir", "VER", 1500.0, 1500.0),
    ("veut", "vouloir", "VER", 900.0, 900.0),
    ("rire", "rire", "VER", 50.0, 80.0),
    ("rire", "rire", "NOM", 30.0, 80.0),
    ("à", "à", "PRE", 12000.0, 12000.0),
    ("de", "de", "PRE", 26000.0, 26000.0),
    ("pour", "pour", "PRE", 7700.0, 7700.0),
    ("dans", "dans", "PRE", 4000.0, 4000.0),
    ("la", "la", "ART:def", 40.0, 15000.0),
    ("la", "la", "PRO:per", 26.0, 15000.0),
    ("le", "le", "ART:def", 13000.0, 16500.0),
    ("le", "le", "PRO:per", 3300.0, 16500.0),
    ("les", "les", "ART:def", 40.0, 9500.0),
    ("une", "une", "ART:ind", 8200.0, 8400.0),
    ("cette", "cette", "ADJ:dem", 1970.0, 1970.0),
    ("ma", "ma", "ADJ:pos", 0.5, 2200.0),
    ("chat", "chat", "NOM", 60.0, 60.0),
    ("chats", "chat", "NOM", 20.0, 20.0),
    ("chien", "chien", "NOM", 90.0, 90.0),
    ("maison", "maison", "NOM", 500.0, 500.0),
    ("pomme", "pomme", "NOM", 10.0, 10.0),
    ("voiture", "voiture", "NOM", 200.0, 200.0),
    ("parapluie", "parapluie", "NOM", 1.0, 1.0),
    ("l'", "l'", "ART:def", 7600.0, 11000.0),
    ("j'", "j'", "PRO:per", 9000.0, 9000.0),
]


class FakeTagger:
    """Splits on word characters (keeping elided "l'"), tags from a fixed table.

    ``tags`` maps a lower-cased word to (UPOS, lemma[, morph]); unknown words are NOUN.
    """

    import re as _re

    _TOKEN = _re.compile(r"\w+'|\w+|[^\w\s]")

    def __init__(self, tags: dict[str, tuple] | None = None) -> None:
        self.tags = tags or {}
        self.calls = 0

    def tag(self, sentences):
        from mumble_pipeline.tagger import Token

        self.calls += 1
        for s in sentences:
            out = []
            for m in self._TOKEN.finditer(s):
                text = m.group(0)
                if not text[0].isalnum() and text != "'":
                    out.append(Token(text, m.start(), m.end(), "PUNCT", text))
                    continue
                upos, lemma, *morph = self.tags.get(text.casefold(), ("NOUN", text.casefold()))
                out.append(Token(text, m.start(), m.end(), upos, lemma, morph[0] if morph else {}))
            yield out


def fake_synth(text: str) -> tuple[bytes, int]:
    return (b"\x01\x00" * max(1, len(text)), 22050)


def fake_encode(pcm: bytes, rate: int) -> bytes:
    return b"MP3" + len(pcm).to_bytes(4, "big")


class FakePocketBase:
    """In-memory stand-in for PocketBase's REST API; records every request."""

    def __init__(self) -> None:
        import itertools

        self.records: dict[str, dict[str, dict]] = {"deck": {}, "item": {}}
        self.requests: list[tuple[str, str]] = []
        self._ids = (f"rec{n}" for n in itertools.count(1))

    def __call__(self, method, url, headers, body):
        import json
        import re
        import urllib.parse

        parsed = urllib.parse.urlparse(url)
        self.requests.append((method, parsed.path))
        if parsed.path.endswith("/auth-with-password"):
            return 200, json.dumps({"token": "t0k"}).encode()
        assert headers.get("Authorization") == "t0k"
        m = re.fullmatch(r"/api/collections/(\w+)/records(?:/(\w+))?", parsed.path)
        assert m, parsed.path
        collection, record_id = m.groups()
        store = self.records.setdefault(collection, {})
        if method == "GET":
            q = urllib.parse.parse_qs(parsed.query)
            want = re.fullmatch(r'deck_id="(.+)"', q["filter"][0]).group(1)
            items = [r for r in store.values() if r.get("deck_id") == want]
            page, per = int(q["page"][0]), int(q["perPage"][0])
            return 200, json.dumps({"items": items[(page - 1) * per : page * per]}).encode()
        fields = self._parse(headers, body)
        if method == "POST":
            record_id = next(self._ids)
            store[record_id] = {"id": record_id, **fields}
        else:
            store[record_id].update(fields)
        return 200, json.dumps(store[record_id]).encode()

    @staticmethod
    def _parse(headers, body):
        import json

        if headers["Content-Type"] == "application/json":
            return json.loads(body)
        boundary = headers["Content-Type"].split("boundary=")[1].encode()
        fields = {}
        for part in body.split(b"--" + boundary)[1:-1]:
            head, _, value = part.strip(b"\r\n").partition(b"\r\n\r\n")
            name = head.split(b'name="')[1].split(b'"')[0].decode()
            if b"filename=" in head:
                fields[name] = head.split(b'filename="')[1].split(b'"')[0].decode()
            else:
                text = value.decode()
                try:
                    fields[name] = json.loads(text) if text else None
                except json.JSONDecodeError:
                    fields[name] = text
        return fields
