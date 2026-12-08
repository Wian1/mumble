from __future__ import annotations

from pathlib import Path

import pytest
from conftest import write_source

from mumble_pipeline.cli import COMMANDS, PENDING, REPO_CONTENT_DIR, build_parser, main

REQUIRED_EXTRA = {
    "import-tatoeba": ["--pairs", "p.tsv"],
    "bootstrap-tatoeba": ["--tatoeba-dir", "exports"],
}


def test_every_command_requires_lang():
    parser = build_parser()
    for command in COMMANDS:
        extra = REQUIRED_EXTRA.get(command, [])
        with pytest.raises(SystemExit):
            parser.parse_args([command, *extra])
        assert parser.parse_args([command, "--lang", "fr", *extra]).lang == "fr"


def test_default_content_dir_is_the_repo_content_dir():
    assert REPO_CONTENT_DIR == Path(__file__).resolve().parents[2] / "content"
    assert (REPO_CONTENT_DIR / "fr" / "deck.toml").is_file()


@pytest.mark.parametrize("command", list(PENDING))
def test_pending_stages_exit_2(command, capsys):
    assert main([command, "--lang", "fr"]) == 2
    assert "not implemented" in capsys.readouterr().err


def test_ingest_and_validate(content: Path, capsys):
    write_source(content, ",Le chat dort ici.,The cat sleeps here.,chat,,manual,CC0\n")
    write_source(content, ",Le chat.,The cat.,chat,,manual,CC0\n", "short.csv")
    args = ["--lang", "fr", "--content-dir", str(content), "--no-detect"]

    assert main(["validate", *args]) == 1  # rejections fail a dry run
    assert "1 accepted, 1 rejected" in capsys.readouterr().out
    assert main(["ingest", *args]) == 0  # rejections are normal during ingest
    assert "1 new item_id(s)" in capsys.readouterr().out


def test_missing_deck_config_is_a_clean_error(tmp_path: Path, capsys):
    assert main(["ingest", "--lang", "fr", "--content-dir", str(tmp_path)]) == 2
    assert "deck config not found" in capsys.readouterr().err


def test_no_sources_is_a_clean_error(content: Path, capsys):
    assert main(["ingest", "--lang", "fr", "--content-dir", str(content)]) == 2
    assert "no .csv/.tsv source files" in capsys.readouterr().err


def test_lang_must_match_deck(content: Path, capsys):
    (content / "es").mkdir()
    (content / "fr" / "deck.toml").rename(content / "es" / "deck.toml")
    assert main(["ingest", "--lang", "es", "--content-dir", str(content)]) == 2
    assert "language is 'fr' but --lang is 'es'" in capsys.readouterr().err
