from __future__ import annotations

from pathlib import Path

import pytest
from conftest import FakeDetector

from mumble_pipeline.deck import DeckConfig, ValidateSettings
from mumble_pipeline.sources import SourceRow
from mumble_pipeline.validate import validate_rows

GOOD = {
    "item_id": "",
    "sentence": "Le chat dort ici.",
    "translation": "The cat sleeps here.",
    "cloze_target": "chat",
    "tags": "animal; present ;",
    "source": "manual",
    "license": "CC0",
}


def row(line: int = 2, extra: list[str] | None = None, **changes: str) -> SourceRow:
    return SourceRow(Path("deck.csv"), line, {**GOOD, **changes}, extra or [])


def check(deck: DeckConfig, *rows: SourceRow, detector=None):
    return validate_rows(list(rows), deck, detector)


def errors(c) -> list[tuple[str, str]]:
    return [(i.field, i.reason) for i in c.issues if i.severity == "error"]


def test_good_row_builds_a_normalised_item(deck):
    [c] = check(deck, row(sentence="Le  chat\u202fdort ici."))
    assert c.accepted and c.issues == []
    item = c.item
    assert item.sentence == "Le chat dort ici."
    assert (item.cloze_start, item.cloze_end) == (3, 7)
    assert item.tags == ["animal", "present"]
    assert item.deck_id == "fr-test"
    assert item.status == "active"


@pytest.mark.parametrize("field", ["sentence", "translation", "cloze_target", "source", "license"])
def test_required_values(deck, field):
    [c] = check(deck, row(**{field: "  "}))
    assert not c.accepted
    assert (field, f"{field} is empty") in errors(c)


def test_tags_may_be_empty(deck):
    [c] = check(deck, row(tags=""))
    assert c.accepted


def test_extra_cells_are_rejected(deck):
    [c] = check(deck, row(extra=["stray"]))
    assert errors(c) == [("(row)", "1 more cell(s) than header columns")]


class TestCloze:
    def test_cloze_in_sentence_after_normalisation(self, deck):
        [c] = check(deck, row(sentence="J\u2019aime l\u2019homme ici.", cloze_target="l'homme"))
        assert c.accepted
        assert c.item.sentence[c.item.cloze_start : c.item.cloze_end] == "l'homme"

    def test_absent(self, deck):
        [c] = check(deck, row(cloze_target="chien"))
        assert errors(c) == [("cloze_target", "'chien' does not occur in sentence as a word")]

    def test_substring_is_not_a_word_match(self, deck):
        [c] = check(deck, row(cloze_target="ch"))
        assert not c.accepted

    def test_repeated_needs_offsets(self, deck):
        [c] = check(deck, row(sentence="Le chat voit le chat.", cloze_target="chat"))
        assert errors(c) == [("cloze_target", "'chat' occurs 2 times; set cloze_start/cloze_end")]

    def test_repeated_with_offsets(self, deck):
        [c] = check(
            deck,
            row(
                sentence="Le chat voit le chat.",
                cloze_target="chat",
                cloze_start="16",
                cloze_end="20",
            ),
        )
        assert c.accepted
        assert (c.item.cloze_start, c.item.cloze_end) == (16, 20)

    @pytest.mark.parametrize(
        ("start", "end", "reason"),
        [
            ("0", "", "cloze_start and cloze_end must be given together"),
            ("", "4", "cloze_start and cloze_end must be given together"),
            ("x", "4", "cloze_start/cloze_end must be non-negative integers"),
            ("-1", "3", "cloze_start/cloze_end must be non-negative integers"),
            ("0", "2", "sentence[0:2] is 'Le', not 'chat'"),
            ("3", "99", "sentence[3:99] is"),
        ],
    )
    def test_bad_offsets(self, deck, start, end, reason):
        [c] = check(deck, row(cloze_start=start, cloze_end=end))
        assert not c.accepted
        [(field, message)] = errors(c)
        assert field == "cloze_start"
        assert message.startswith(reason)


class TestLength:
    def test_bounds_are_inclusive(self, deck):
        [three] = check(deck, row(sentence="Le chat dort.", cloze_target="chat"))
        twenty_five = " ".join(["chat"] + ["mot"] * 24) + "."
        [long_ok] = check(deck, row(sentence=twenty_five, cloze_target="chat"))
        assert three.accepted and long_ok.accepted

    def test_outside_bounds(self, deck):
        [short] = check(deck, row(sentence="Le chat.", cloze_target="chat"))
        [long] = check(deck, row(sentence="chat " + "mot " * 25, cloze_target="chat"))
        assert errors(short) == [("sentence", "2 words; allowed 3 to 25")]
        assert errors(long) == [("sentence", "26 words; allowed 3 to 25")]

    def test_bounds_are_configurable(self):
        deck = DeckConfig(
            deck_id="d",
            name="n",
            language="fr",
            base_language="en",
            validate=ValidateSettings(min_words=2, max_words=3),
        )
        [c] = check(deck, row(sentence="Le chat.", cloze_target="chat"))
        assert c.accepted


def test_astral_characters_are_rejected(deck):
    [c] = check(deck, row(sentence="Le chat dort ici \U0001f63a."))
    assert ("sentence", "contains characters outside the BMP (e.g. emoji)") in errors(c)


class TestItemId:
    def test_wrong_language_prefix(self, deck):
        [c] = check(deck, row(item_id="es_0123456789ab"))
        assert errors(c) == [("item_id", "item_id must look like fr_<id>; got 'es_0123456789ab'")]

    def test_duplicate_id_rejects_every_occurrence(self, deck):
        a = row(2, item_id="fr_aaaaaaaaaaaa")
        b = row(3, item_id="fr_aaaaaaaaaaaa", sentence="Le chien dort ici.", cloze_target="chien")
        results = check(deck, a, b)
        assert all(not c.accepted for c in results)
        for c in results:
            assert errors(c) == [("item_id", "duplicate item_id (rows: deck.csv:2, deck.csv:3)")]


class TestDuplicateContent:
    def test_first_wins(self, deck):
        first, second = check(deck, row(2), row(3, translation="Another translation."))
        assert first.accepted
        assert errors(second) == [("sentence", "duplicate content of deck.csv:2")]

    def test_case_and_quote_style_do_not_hide_a_duplicate(self, deck):
        first, second = check(
            deck,
            row(2, sentence="L'homme dort ici.", cloze_target="homme"),
            row(3, sentence="l\u2019homme  dort ici.", cloze_target="homme"),
        )
        assert first.accepted and not second.accepted

    def test_same_sentence_different_cloze_is_not_a_duplicate(self, deck):
        a, b = check(deck, row(2), row(3, cloze_target="dort"))
        assert a.accepted and b.accepted

    def test_rejected_row_does_not_shadow_a_later_good_one(self, deck):
        bad, good = check(deck, row(2, license=""), row(3))
        assert not bad.accepted and good.accepted


class TestLanguageDetection:
    def test_swapped_columns_warn_but_are_accepted(self, deck):
        [c] = check(
            deck,
            row(
                sentence="The cat sleeps here.", translation="Le chat dort ici.", cloze_target="cat"
            ),
            detector=FakeDetector(),
        )
        assert c.accepted
        assert [(i.severity, i.field) for i in c.issues] == [
            ("warning", "sentence"),
            ("warning", "translation"),
        ]

    def test_matching_languages_do_not_warn(self, deck):
        [c] = check(deck, row(), detector=FakeDetector())
        assert c.issues == []

    def test_region_subtag_is_ignored(self):
        deck = DeckConfig(deck_id="d", name="n", language="fr-CA", base_language="en-GB")
        [c] = check(deck, row(item_id=""), detector=FakeDetector())
        assert c.issues == []
