from __future__ import annotations

import csv
from pathlib import Path

import pytest

from mumble_pipeline.tatoeba import TatoebaError, read_pairs, write_source_csv


def pairs_file(tmp_path: Path, body: str) -> Path:
    p = tmp_path / "pairs.tsv"
    p.write_text(body, encoding="utf-8")
    return p


def test_converts_pairs_to_source_rows(tmp_path: Path):
    src = pairs_file(
        tmp_path,
        "1279\tJe ne supporte pas ce type.\t72044\tI can't abide that fellow.\n"
        '1280\t"Oui", dit-il.\t72045\t"Yes," he said.\n',
    )
    out = tmp_path / "out.csv"
    assert write_source_csv(read_pairs(src), out) == 2
    with out.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert rows[0] == {
        "item_id": "",
        "sentence": "Je ne supporte pas ce type.",
        "translation": "I can't abide that fellow.",
        "cloze_target": "",
        "tags": "",
        "source": "tatoeba:1279:72044",
        "license": "CC-BY-2.0-FR",
    }
    assert rows[1]["sentence"] == '"Oui", dit-il.'


def test_keeps_first_translation_only(tmp_path: Path):
    src = pairs_file(tmp_path, "1\tA b c.\t10\tX.\n1\tA b c.\t11\tY.\n2\tD e f.\t12\tZ.\n")
    assert [p.source for p in read_pairs(src)] == ["tatoeba:1:10", "tatoeba:2:12"]


def test_limit(tmp_path: Path):
    src = pairs_file(tmp_path, "1\tA.\t10\tX.\n2\tB.\t11\tY.\n3\tC.\t12\tZ.\n")
    assert write_source_csv(read_pairs(src), tmp_path / "out.csv", limit=2) == 2


def test_refuses_to_overwrite(tmp_path: Path):
    src = pairs_file(tmp_path, "1\tA.\t10\tX.\n")
    out = tmp_path / "out.csv"
    out.write_text("precious", encoding="utf-8")
    with pytest.raises(TatoebaError, match="refusing to overwrite"):
        write_source_csv(read_pairs(src), out)
    assert out.read_text(encoding="utf-8") == "precious"


@pytest.mark.parametrize("line", ["1\tA.\t10\n", "x\tA.\t10\tX.\n"])
def test_malformed_lines(tmp_path: Path, line: str):
    with pytest.raises(TatoebaError):
        list(read_pairs(pairs_file(tmp_path, line)))
