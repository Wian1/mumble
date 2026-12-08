"""Reading source CSV/TSV files and writing generated `item_id`s back into them (Section 4.3).

Write-back changes only the `item_id` column. Every other cell is written exactly as it was read
(not normalised), so the source stays the human-edited original.
"""

from __future__ import annotations

import csv
import io
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .schema import REQUIRED_COLUMNS

BOM = b"\xef\xbb\xbf"
SOURCE_SUFFIXES = (".csv", ".tsv")
# Extra cells beyond the header end up under this key, and validate rejects the row.
EXTRA_KEY = "__extra__"


class SourceError(Exception):
    pass


@dataclass
class SourceRow:
    file: Path
    line: int  # physical line in the file (header is line 1)
    values: dict[str, str]
    extra: list[str]

    def get(self, column: str) -> str:
        return self.values.get(column) or ""


@dataclass
class SourceFile:
    path: Path
    fieldnames: list[str]
    rows: list[SourceRow]
    newline: str
    has_bom: bool

    @property
    def is_tsv(self) -> bool:
        return self.path.suffix.lower() == ".tsv"


def _dialect_kwargs(is_tsv: bool) -> dict:
    # TSV is read literally: Tatoeba text contains bare double quotes that must not be treated as
    # CSV quoting. TSV cells cannot contain tabs or newlines by construction.
    if is_tsv:
        return {"delimiter": "\t", "quoting": csv.QUOTE_NONE, "quotechar": None}
    return {"delimiter": ","}


def find_sources(directory: Path) -> list[Path]:
    if not directory.is_dir():
        return []
    return sorted(
        p for p in directory.iterdir() if p.is_file() and p.suffix.lower() in SOURCE_SUFFIXES
    )


def read_source(path: Path) -> SourceFile:
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        raise SourceError(f"{path}: not valid UTF-8 ({e.reason} at byte {e.start})") from None
    is_tsv = path.suffix.lower() == ".tsv"
    reader = csv.DictReader(
        io.StringIO(text, newline=""), restkey=EXTRA_KEY, **_dialect_kwargs(is_tsv)
    )
    fieldnames = [name.strip() for name in (reader.fieldnames or [])]
    reader.fieldnames = fieldnames
    if not fieldnames:
        raise SourceError(f"{path}: empty file (no header row)")
    if len(set(fieldnames)) != len(fieldnames):
        raise SourceError(f"{path}: duplicate column names in header")
    missing = [c for c in REQUIRED_COLUMNS if c not in fieldnames]
    if missing:
        raise SourceError(f"{path}: missing required column(s): {', '.join(missing)}")

    rows: list[SourceRow] = []
    for record in reader:
        extra = record.pop(EXTRA_KEY, None) or []
        values = {k: (v if v is not None else "") for k, v in record.items()}
        if not extra and not any(v.strip() for v in values.values()):
            continue  # fully blank row (e.g. trailing ",,,,," from a spreadsheet)
        rows.append(SourceRow(file=path, line=reader.line_num, values=values, extra=extra))
    return SourceFile(
        path=path,
        fieldnames=fieldnames,
        rows=rows,
        newline="\r\n" if "\r\n" in text else "\n",
        has_bom=raw.startswith(BOM),
    )


def write_back_ids(source: SourceFile, new_ids: dict[int, str]) -> bool:
    """Fill `item_id` for the given lines. Returns False if there was nothing to write."""
    if not new_ids:
        return False
    fieldnames = list(source.fieldnames)
    if "item_id" not in fieldnames:
        fieldnames.insert(0, "item_id")

    buf = io.StringIO(newline="")
    writer = csv.writer(buf, lineterminator=source.newline, **_dialect_kwargs(source.is_tsv))
    writer.writerow(fieldnames)
    for row in source.rows:
        values = dict(row.values)
        if row.line in new_ids:
            values["item_id"] = new_ids[row.line]
        writer.writerow([values.get(name, "") for name in fieldnames] + row.extra)

    data = buf.getvalue().encode("utf-8")
    if source.has_bom:
        data = BOM + data
    # Atomic replace so an interrupted run never leaves a half-written source file.
    fd, tmp = tempfile.mkstemp(dir=source.path.parent, prefix=f".{source.path.name}.")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, source.path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return True
