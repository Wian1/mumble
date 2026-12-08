from __future__ import annotations

import bz2
import csv
from pathlib import Path

import pytest

from mumble_pipeline.bootstrap import count_forms, load_candidates, select
from mumble_pipeline.cli import main
from mumble_pipeline.tatoeba import Pair, TatoebaError


def pair(sid: int, text: str) -> Pair:
    return Pair(str(sid), text, str(sid + 1000), f"translation {sid}")


class TestCountForms:
    def test_ranks_by_frequency_then_alphabetically(self):
        ranks = count_forms(["le chat et le chien", "le chat dort", "un chien"])
        assert list(ranks) == ["le", "chat", "chien", "dort", "et", "un"]
        assert ranks["le"] == 1

    def test_only_lowercase_occurrences_count(self):
        ranks = count_forms(["Tom dort ici", "Tom mange ici", "Le chat dort"])
        assert "Tom" not in ranks and "tom" not in ranks
        assert "le" not in ranks  # only ever seen capitalised here

    def test_skips_single_letters_and_mostly_elided_forms(self):
        ranks = count_forms(["l'homme qu'il voit", "jusqu'ici qu'elle", "à la maison"])
        assert "l" not in ranks
        assert "qu" not in ranks
        assert "jusqu" not in ranks
        assert "à" not in ranks  # single letter
        assert "homme" in ranks

    def test_normalises_curly_apostrophes_before_counting(self):
        assert "qu" not in count_forms(["qu\u2019il dort", "qu\u2019elle dort"])


class TestSelect:
    def test_most_frequent_forms_first_each_with_its_own_sentence(self):
        candidates = [pair(1, "le chat dort bien"), pair(2, "le chien dort bien")]
        ranks = {"le": 1, "dort": 2, "bien": 3, "chat": 4, "chien": 5}
        chosen = select(candidates, ranks, n=10)
        assert [(s.cloze_target, s.pair.target_id) for s in chosen] == [("le", "1"), ("dort", "2")]
        # "bien", "chat", "chien" found no unused sentence: each sentence is used once.

    def test_respects_n(self):
        candidates = [pair(i, f"le mot{chr(97 + i)} est ici") for i in range(5)]
        ranks = count_forms(c.target_text for c in candidates)
        assert len(select(candidates, ranks, n=2)) == 2

    def test_cloze_must_occur_exactly_once(self):
        candidates = [pair(1, "le chat voit le chien"), pair(2, "le chat dort")]
        chosen = select(candidates, {"le": 1, "chat": 2}, n=1)
        assert chosen[0].pair.target_id == "2"

    def test_prefers_the_most_comprehensible_context(self):
        candidates = [pair(1, "le ornithorynque dort"), pair(2, "le chat dort")]
        ranks = {"le": 1, "dort": 2, "chat": 3, "ornithorynque": 4}
        assert select(candidates, ranks, n=1)[0].pair.target_id == "2"

    def test_mid_sentence_names_count_as_hardest_context(self):
        candidates = [pair(1, "le Ziri dort"), pair(2, "le ornithorynque dort")]
        # The rarest ranked word (rank 4) still beats a name (rank len(ranks) + 1 = 5).
        ranks = {"le": 1, "dort": 2, "chat": 3, "ornithorynque": 4}
        assert select(candidates, ranks, n=1)[0].pair.target_id == "2"

    def test_sentence_initial_capital_counts_as_the_lowercase_form(self):
        candidates = [pair(1, "Le chat dort"), pair(2, "le ornithorynque dort")]
        ranks = {"le": 1, "dort": 2, "chat": 3, "ornithorynque": 4}
        # "dort" is picked from sentence 1 because "Le" is just "le", not a name.
        chosen = select(candidates, ranks, n=2)
        assert ("dort", "1") in [(s.cloze_target, s.pair.target_id) for s in chosen]

    def test_ties_prefer_fewer_words_then_lower_id(self):
        candidates = [pair(3, "le chat dort ici"), pair(2, "le chat dort"), pair(1, "le chat dort")]
        ranks = {"le": 1, "chat": 2, "dort": 3, "ici": 1}
        assert select(candidates, ranks, n=1)[0].pair.target_id == "1"


def write_exports(directory: Path, compress: bool = False) -> None:
    files = {
        "user_languages.csv": "fra\t5\tnative_fr\t\nfra\t3\tlearner\t\neng\t5\tnative_en\t\n",
        "fra_sentences_detailed.tsv": (
            "1\tfra\tLe chat dort ici.\tnative_fr\t\\N\t\\N\n"
            "2\tfra\tLe chien dort ici.\tlearner\t\\N\t\\N\n"  # non-native owner
            "3\tfra\tLe  chat dort ici.\tnative_fr\t\\N\t\\N\n"  # duplicate of 1
            "4\tfra\tIl a deux chats ici.\tnative_fr\t\\N\t\\N\n"  # digit-free, but...
            "5\tfra\tJ'ai 2 chats.\tnative_fr\t\\N\t\\N\n"  # digits
            "6\tfra\tOui.\tnative_fr\t\\N\t\\N\n"  # too short
            "7\tfra\tLa maison est grande.\tnative_fr\t\\N\t\\N\n"  # base owner not native
        ),
        "eng_sentences_detailed.tsv": (
            "11\teng\tThe cat sleeps here.\tnative_en\t\\N\t\\N\n"
            "10\teng\tThe cat is sleeping here.\tnative_en\t\\N\t\\N\n"
            "12\teng\tThe dog sleeps here.\tnative_en\t\\N\t\\N\n"
            "13\teng\tThe cat sleeps here.\tnative_en\t\\N\t\\N\n"
            "14\teng\tHe has two cats here.\tnative_en\t\\N\t\\N\n"
            "15\teng\tI have 2 cats.\tnative_en\t\\N\t\\N\n"
            "16\teng\tYes.\tnative_en\t\\N\t\\N\n"
            "17\teng\tThe house is big.\tlearner\t\\N\t\\N\n"
        ),
        "fra-eng_links.tsv": "1\t11\n1\t10\n2\t12\n3\t13\n4\t14\n5\t15\n6\t16\n7\t17\n",
    }
    for name, body in files.items():
        if compress and name != "user_languages.csv":
            (directory / f"{name}.bz2").write_bytes(bz2.compress(body.encode()))
        else:
            (directory / name).write_text(body, encoding="utf-8")


@pytest.mark.parametrize("compress", [False, True])
def test_load_candidates_filters(tmp_path: Path, compress: bool):
    write_exports(tmp_path, compress)
    candidates, ranks = load_candidates(tmp_path, "fr", "en", min_words=3, max_words=12)
    assert [(c.target_id, c.translation_id) for c in candidates] == [("1", "10"), ("4", "14")]
    # Frequencies come from every French sentence, native or not.
    assert "chien" in ranks


def test_missing_export_is_a_clean_error(tmp_path: Path):
    with pytest.raises(TatoebaError, match="missing Tatoeba export"):
        load_candidates(tmp_path, "fr", "en", 3, 12)


def test_cli_writes_a_source_csv_that_ingests(content: Path, tmp_path: Path):
    exports = tmp_path / "exports"
    exports.mkdir()
    write_exports(exports)
    args = ["--lang", "fr", "--content-dir", str(content)]
    assert main(["bootstrap-tatoeba", *args, "--tatoeba-dir", str(exports)]) == 0
    out = content / "fr" / "sources" / "tatoeba.csv"
    with out.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert all(r["cloze_target"] and r["source"].startswith("tatoeba:") for r in rows)
    assert main(["validate", *args, "--no-detect"]) == 0  # every row passes validation
    assert main(["bootstrap-tatoeba", *args, "--tatoeba-dir", str(exports)]) == 2  # no overwrite
