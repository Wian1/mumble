from pathlib import Path

import pytest
from conftest import LEXICON_ROWS

from mumble_pipeline.lexicon import Lexicon, band_of, load_lexique, lookup_key


@pytest.fixture
def lexicon() -> Lexicon:
    return Lexicon(LEXICON_ROWS)


def test_lookup_key_lowercases_and_expands_ligatures_but_keeps_accents():
    assert lookup_key("Œil") == "oeil"
    assert lookup_key("Cæsar") == "caesar"
    assert lookup_key("À") == "à"


def test_auxiliary_and_full_verb_share_one_rank(lexicon):
    # "est" is AUX 3000 + VER 19000 in the table: one reading, one family.
    assert lexicon.lemma("est", "VER") == "être"
    assert [(r.family, round(r.form_freq)) for r in lexicon.readings("est")] == [("VER", 22000)]
    # être (24000 with "était") ranks between de (26000) and à (12000), as one entry.
    assert lexicon.rank("de", "PRE") == 1
    assert lexicon.rank("être", "VER") == 2


def test_category_gap_is_redistributed(lexicon):
    """Lexique 4.15 assigns only 66 of the spelling "la"'s 15,000 per million to a category.
    Without the correction the article would rank below "pomme"."""
    la_article = lexicon.rank("la", "DET")
    assert la_article is not None
    assert la_article < lexicon.rank("maison", "NOM")
    # Shares are kept: the article had 40 of the 66 assigned, so it outranks the pronoun.
    assert la_article < lexicon.rank("la", "PRO")


def test_no_redistribution_when_categories_account_for_the_spelling(lexicon):
    # "a": 6000 + 6000 of 12000. Nothing missing, nothing scaled.
    assert [round(r.form_freq) for r in lexicon.readings("a")] == [12000]


def test_lemma_is_per_family(lexicon):
    assert lexicon.lemma("la", "DET") == "la"
    assert lexicon.lemma("la", "PRO") == "la"
    assert lexicon.lemma("la", "VER") is None
    assert lexicon.lemma("chats", "NOM") == "chat"


def test_readings_are_most_frequent_first(lexicon):
    assert [r.family for r in lexicon.readings("rire")] == ["VER", "NOM"]
    assert lexicon.readings("inconnu") == []


def test_best_rank_and_is_form_of(lexicon):
    assert lexicon.best_rank("rire") == min(
        lexicon.rank("rire", "VER"), lexicon.rank("rire", "NOM")
    )
    assert lexicon.best_rank("inconnu") is None
    assert lexicon.is_form_of("était", "être")
    assert lexicon.is_form_of("chats", "chat")
    assert not lexicon.is_form_of("chien", "chat")


def test_ranks_are_dense_and_deterministic():
    a, b = Lexicon(LEXICON_ROWS), Lexicon(reversed(LEXICON_ROWS))
    ranks = sorted(a._rank.values())
    assert ranks == list(range(1, len(ranks) + 1))
    assert a._rank == b._rank


def test_unknown_categories_are_ignored():
    lex = Lexicon([("zut", "zut", "XYZ", 5.0, 5.0)])
    assert len(lex) == 0


@pytest.mark.parametrize(("rank", "band"), [(1, 1), (500, 1), (501, 2), (1000, 2), (None, None)])
def test_band_of(rank, band):
    assert band_of(rank, 500) == band


def test_load_lexique_reads_the_lexique_4_columns(tmp_path: Path):
    header = "1_Mot\t2_Phono\t4_Lemme\t5_Cgram\t10_FreqMot\t11_FreqOrtho\t12_FreqLemme\n"
    rows = "chat\tSa\tchat\tNOM\t60.5\t60.5\t80\nchats\tSa\tchat\tNOM\t19.5\t19.5\t80\n"
    path = tmp_path / "lex.txt"
    path.write_text(header + rows, encoding="utf-8")
    lex = load_lexique(path)
    assert lex.lemma("chats", "NOM") == "chat"
    assert lex.rank("chat", "NOM") == 1


def test_load_lexique_rejects_other_tables(tmp_path: Path):
    path = tmp_path / "x.txt"
    path.write_text("word\tfreq\nchat\t1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="not a Lexique 4 table"):
        load_lexique(path)
