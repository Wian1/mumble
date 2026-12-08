import unicodedata

import pytest

from mumble_pipeline.text import (
    content_key,
    find_cloze,
    has_astral,
    is_whole_word,
    normalise_text,
    word_count,
)


class TestNormaliseText:
    def test_composes_to_nfc(self):
        decomposed = unicodedata.normalize("NFD", "café")
        assert len(decomposed) == 5
        assert normalise_text(decomposed) == "café"
        assert len(normalise_text(decomposed)) == 4

    @pytest.mark.parametrize("apostrophe", ["\u2019", "\u2018", "\u02bc", "\u201b"])
    def test_typographic_apostrophes_become_ascii(self, apostrophe):
        assert normalise_text(f"l{apostrophe}homme") == "l'homme"

    def test_curly_double_quotes_become_ascii_but_guillemets_stay(self):
        assert normalise_text("\u201cOui\u201d") == '"Oui"'
        assert normalise_text("« Oui »") == "« Oui »"

    @pytest.mark.parametrize("space", ["\u00a0", "\u202f", "\u2009", "\t", "  ", " \n "])
    def test_french_typographic_spaces_collapse_to_one_space(self, space):
        assert normalise_text(f"Où es-tu{space}?") == "Où es-tu ?"

    def test_trims_and_strips_zero_width_characters(self):
        assert normalise_text("\ufeff  Bon\u200bjour  ") == "Bonjour"

    def test_is_idempotent(self):
        once = normalise_text(" l\u2019éte\u0301\u202f! ")
        assert normalise_text(once) == once


class TestWordCount:
    @pytest.mark.parametrize(
        ("text", "n"),
        [
            ("Je ne supporte pas ce type.", 6),
            ("Où es-tu ?", 2),  # "es-tu" is one word, "?" is none
            ("L'homme est là.", 3),  # "L'homme" is one word
            ("Aujourd'hui, il pleut.", 3),
            ("D'accord, allez-y.", 2),
            ("", 0),
        ],
    )
    def test_counts(self, text, n):
        assert word_count(text) == n


class TestFindCloze:
    def test_whole_word_only(self):
        # "le" is inside "lendemain" but only the standalone "le" counts.
        assert find_cloze("Le lendemain, le chat dort.", "le") == [14]

    def test_case_sensitive(self):
        assert find_cloze("Le chat dort.", "le") == []
        assert find_cloze("Le chat dort.", "Le") == [0]

    def test_counts_every_occurrence(self):
        assert find_cloze("tu peux, tu sais", "tu") == [0, 9]

    def test_word_after_an_elision(self):
        assert find_cloze("J'aime l'homme.", "homme") == [9]

    def test_elided_form_matches_without_a_trailing_boundary(self):
        assert find_cloze("J'aime l'homme.", "l'") == [7]

    def test_hyphenated_part(self):
        assert find_cloze("Est-ce vrai ?", "Est") == [0]

    def test_accented_letters_are_word_characters(self):
        # "été" must not match inside "étés".
        assert find_cloze("Les étés sont chauds.", "été") == []

    def test_empty_target(self):
        assert find_cloze("Le chat.", "") == []


def test_content_key_ignores_case_and_quote_style():
    assert content_key("L\u2019homme  dort.") == content_key("l'homme dort.")


def test_has_astral():
    assert has_astral("Salut \U0001f600")
    assert not has_astral("Ça va ? « Très bien » — œuf, ÿ")


@pytest.mark.parametrize(
    ("sentence", "target", "whole"),
    [
        ("cette nuit-là", "nuit", True),
        ("ceux-là", "ceux", True),
        ("nous-mêmes", "mêmes", True),
        ("Est-ce", "Est", True),
        ("Est-ce", "ce", True),
        ("a-t-il", "il", True),
        ("donne-moi", "donne", True),
        ("l'homme", "homme", True),
        ("l'homme", "l'", True),
        ("n'est", "est", True),
        ("jusqu'ici", "ici", True),
        ("là-dessus", "dessus", False),
        ("week-end", "end", False),
        ("week-end", "week", False),
        ("aujourd'hui", "hui", False),
        ("aujourd'hui", "aujourd", False),
        ("quelqu'un", "un", False),
        ("centre-ville", "centre", False),
        ("trente-et-un", "trente", False),
    ],
)
def test_is_whole_word(sentence, target, whole):
    start = sentence.index(target)
    assert is_whole_word(sentence, start, start + len(target)) is whole
