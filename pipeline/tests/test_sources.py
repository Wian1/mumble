from __future__ import annotations

from pathlib import Path

import pytest

from mumble_pipeline.sources import BOM, SourceError, find_sources, read_source, write_back_ids

HEADER = "sentence,translation,cloze_target,tags,source,license"


def test_reads_rows_with_physical_line_numbers(tmp_path: Path):
    p = tmp_path / "a.csv"
    p.write_text(
        f"{HEADER}\nLe chat dort.,The cat sleeps.,chat,,manual,CC0\n\n,,,,,\n"
        "Le chien dort.,The dog sleeps.,chien,,manual,CC0\n",
        encoding="utf-8",
    )
    src = read_source(p)
    assert [r.line for r in src.rows] == [2, 5]  # blank and all-empty rows are skipped
    assert src.rows[0].get("cloze_target") == "chat"
    assert src.rows[0].get("item_id") == ""  # absent column reads as empty


def test_missing_required_column(tmp_path: Path):
    p = tmp_path / "a.csv"
    p.write_text("sentence,translation\nA,B\n", encoding="utf-8")
    with pytest.raises(SourceError, match="cloze_target, tags, source, license"):
        read_source(p)


def test_duplicate_header(tmp_path: Path):
    p = tmp_path / "a.csv"
    p.write_text(f"{HEADER},source\n", encoding="utf-8")
    with pytest.raises(SourceError, match="duplicate column"):
        read_source(p)


def test_not_utf8(tmp_path: Path):
    p = tmp_path / "a.csv"
    p.write_bytes(f"{HEADER}\n".encode() + "Le café,x,café,,m,CC0\n".encode("latin-1"))
    with pytest.raises(SourceError, match="not valid UTF-8"):
        read_source(p)


def test_extra_cells_are_captured(tmp_path: Path):
    p = tmp_path / "a.csv"
    p.write_text(f"{HEADER}\nA b c,B,A,,m,CC0,stray\n", encoding="utf-8")
    assert read_source(p).rows[0].extra == ["stray"]


def test_write_back_adds_item_id_column_first_and_keeps_cells_verbatim(tmp_path: Path):
    p = tmp_path / "a.csv"
    p.write_text(
        f'{HEADER},notes\n"Le chat, dit-il.",The cat.,chat,a;b,manual,CC0,keep me\n'
        "L\u2019homme  dort.,x,homme,,manual,CC0,\n",
        encoding="utf-8",
    )
    src = read_source(p)
    assert write_back_ids(src, {2: "fr_aaa", 3: "fr_bbb"})
    assert p.read_text(encoding="utf-8") == (
        f"item_id,{HEADER},notes\n"
        'fr_aaa,"Le chat, dit-il.",The cat.,chat,a;b,manual,CC0,keep me\n'
        "fr_bbb,L\u2019homme  dort.,x,homme,,manual,CC0,\n"
    )


def test_write_back_preserves_bom_and_crlf(tmp_path: Path):
    p = tmp_path / "a.csv"
    p.write_bytes(BOM + f"item_id,{HEADER}\r\n,Le chat dort.,x,chat,,m,CC0\r\n".encode())
    write_back_ids(read_source(p), {2: "fr_aaa"})
    assert (
        p.read_bytes()
        == BOM + f"item_id,{HEADER}\r\nfr_aaa,Le chat dort.,x,chat,,m,CC0\r\n".encode()
    )


def test_write_back_with_nothing_to_write_leaves_file_untouched(tmp_path: Path):
    p = tmp_path / "a.csv"
    p.write_text(f"{HEADER}\nLe chat dort.,x,chat,,m,CC0\n", encoding="utf-8")
    before = p.stat().st_mtime_ns
    assert not write_back_ids(read_source(p), {})
    assert p.stat().st_mtime_ns == before


def test_tsv_treats_double_quotes_literally(tmp_path: Path):
    p = tmp_path / "a.tsv"
    header = HEADER.replace(",", "\t")
    p.write_text(f'{header}\n"Oui", dit-il.\t"Yes," he said.\tdit\t\tm\tCC0\n', encoding="utf-8")
    src = read_source(p)
    assert src.rows[0].get("sentence") == '"Oui", dit-il.'
    write_back_ids(src, {2: "fr_aaa"})
    assert p.read_text(encoding="utf-8").splitlines()[1] == (
        'fr_aaa\t"Oui", dit-il.\t"Yes," he said.\tdit\t\tm\tCC0'
    )


def test_find_sources_is_sorted_and_filtered(tmp_path: Path):
    for name in ("b.csv", "a.tsv", "notes.txt", ".a.csv.tmp"):
        (tmp_path / name).write_text("", encoding="utf-8")
    assert [p.name for p in find_sources(tmp_path)] == ["a.tsv", "b.csv"]
    assert find_sources(tmp_path / "missing") == []
