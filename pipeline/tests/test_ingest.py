"""Phase 1 acceptance criteria (PLAN.md Section 13) plus the staging rules in ingest.py."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from conftest import FakeDetector, write_source

from mumble_pipeline import ingest


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def staged(content: Path) -> dict[str, dict]:
    lines = (content / "fr" / "build" / "items.jsonl").read_text(encoding="utf-8").splitlines()
    return {d["item_id"]: d for d in map(json.loads, lines)}


def report(content: Path) -> list[dict[str, str]]:
    return read_csv(content / "fr" / "build" / "validation_report.csv")


# Every deliberately broken row in the fixture, keyed by its `test:<case>` tag, with the
# (field, reason prefix) the report must give. Rows tagged but absent here must be accepted.
EXPECTED_REJECTIONS = {
    "missing_license": ("license", "license is empty"),
    "missing_translation": ("translation", "translation is empty"),
    "missing_source": ("source", "source is empty"),
    "cloze_absent": ("cloze_target", "'xyzzy' does not occur"),
    "cloze_repeated": ("cloze_target", "'peux' occurs 2 times"),
    "offsets_mismatch": ("cloze_start", "sentence[0:2] is 'Je'"),
    "offsets_half": ("cloze_start", "cloze_start and cloze_end must be given together"),
    "too_short": ("sentence", "2 words; allowed 3 to 25"),
    "too_long": ("sentence", "26 words; allowed 3 to 25"),
    "duplicate_content": ("sentence", "duplicate content of sample.csv:12"),
    "duplicate_id_a": ("item_id", "duplicate item_id"),
    "duplicate_id_b": ("item_id", "duplicate item_id"),
    "bad_id_prefix": ("item_id", "item_id must look like fr_<id>"),
    "emoji": ("sentence", "contains characters outside the BMP"),
}
EXPECTED_ACCEPTED_CASES = {"cloze_repeated_with_offsets", "swapped_columns", "smart_quote"}


class TestSample200:
    def test_imports_with_correct_validation_report(self, sample: Path, content: Path):
        source_rows = read_csv(sample)
        line_of = {r["tags"]: n for n, r in enumerate(source_rows, start=2) if r["tags"]}

        result = ingest.run("fr", content)  # real language detector

        assert (result.rows, result.accepted, result.rejected) == (200, 186, 14)
        errors = [r for r in report(content) if r["severity"] == "error"]
        assert len(errors) == len(EXPECTED_REJECTIONS)
        by_line = {int(r["line"]): r for r in errors}
        for case, (field, reason) in EXPECTED_REJECTIONS.items():
            row = by_line[line_of[f"test:{case}"]]
            assert row["field"] == field, case
            assert row["reason"].startswith(reason), (case, row["reason"])
        for case in EXPECTED_ACCEPTED_CASES:
            assert line_of[f"test:{case}"] not in by_line, case

    def test_swapped_columns_is_a_warning_not_a_rejection(self, sample: Path, content: Path):
        ingest.run("fr", content)
        line = next(
            n
            for n, r in enumerate(read_csv(sample), start=2)
            if r["tags"] == "test:swapped_columns"
        )
        issues = [r for r in report(content) if int(r["line"]) == line]
        assert {(r["severity"], r["field"]) for r in issues} == {
            ("warning", "sentence"),
            ("warning", "translation"),
        }
        # Language detection must not flag any of the 183 genuine Tatoeba rows.
        assert all(int(r["line"]) == line for r in report(content) if r["severity"] == "warning")

    def test_item_ids_are_written_back_to_the_source(self, sample: Path, content: Path):
        ingest.run("fr", content, use_detector=False)
        rows = read_csv(sample)
        items = staged(content)

        accepted = [r for r in rows if r["item_id"] in items]
        assert len(accepted) == 186 == len(items)
        assert all(r["item_id"].startswith("fr_") for r in accepted)
        # Rejected rows without an id do not get one.
        assert sum(1 for r in rows if not r["item_id"]) == 200 - 186 - 3  # 3 had explicit ids

    def test_write_back_changes_nothing_but_item_id(self, sample: Path, content: Path):
        before = read_csv(sample)
        ingest.run("fr", content, use_detector=False)
        after = read_csv(sample)
        assert len(before) == len(after)
        for b, a in zip(before, after, strict=True):
            assert {k: v for k, v in b.items() if k != "item_id"} == {
                k: v for k, v in a.items() if k != "item_id"
            }
        # The typographic apostrophe stays in the source; only the staged copy is normalised.
        assert any("\u2019" in r["sentence"] for r in after)

    def test_reimport_after_editing_a_sentence_preserves_item_id(self, sample: Path, content: Path):
        ingest.run("fr", content, use_detector=False)
        rows = read_csv(sample)
        target = next(r for r in rows if r["sentence"] == "Je ne supporte pas ce type.")
        item_id = target["item_id"]
        target["sentence"] = "Je ne supporte vraiment pas ce type."
        target["translation"] = "I really can't abide that fellow."
        with sample.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)

        result = ingest.run("fr", content, use_detector=False)

        assert result.new_ids == 0
        assert result.retired == 0
        item = staged(content)[item_id]
        assert item["sentence"] == "Je ne supporte vraiment pas ce type."
        assert item["status"] == "active"
        assert len(staged(content)) == 186

    def test_second_run_is_a_no_op(self, sample: Path, content: Path):
        ingest.run("fr", content, use_detector=False)
        source_after_first = sample.read_bytes()
        items_after_first = (content / "fr" / "build" / "items.jsonl").read_bytes()

        result = ingest.run("fr", content, use_detector=False)

        assert result.new_ids == 0
        assert sample.read_bytes() == source_after_first
        assert (content / "fr" / "build" / "items.jsonl").read_bytes() == items_after_first

    def test_normalisation_reaches_the_staged_item(self, sample: Path, content: Path):
        ingest.run("fr", content, use_detector=False)
        smart = next(i for i in staged(content).values() if i["cloze_target"] == "j'ignore")
        assert "\u2019" not in smart["sentence"]
        assert smart["sentence"][smart["cloze_start"] : smart["cloze_end"]] == "j'ignore"


class TestStaging:
    def test_removed_row_is_retired_not_deleted(self, content: Path):
        path = write_source(
            content,
            ",Le chat dort ici.,The cat sleeps here.,chat,,manual,CC0\n"
            ",Le chien mange vite.,The dog eats fast.,chien,,manual,CC0\n",
        )
        ingest.run("fr", content, use_detector=False)
        rows = read_csv(path)
        gone = rows[1]["item_id"]
        path.write_text(
            "item_id,sentence,translation,cloze_target,tags,source,license\n"
            f"{rows[0]['item_id']},Le chat dort ici.,The cat sleeps here.,chat,,manual,CC0\n",
            encoding="utf-8",
        )

        result = ingest.run("fr", content, use_detector=False)

        assert result.retired == 1
        assert staged(content)[gone]["status"] == "retired"
        assert staged(content)[gone]["sentence"] == "Le chien mange vite."

    def test_retired_item_stays_retired_on_later_runs(self, content: Path):
        path = write_source(content, ",Le chat dort ici.,The cat sleeps here.,chat,,manual,CC0\n")
        ingest.run("fr", content, use_detector=False)
        item_id = read_csv(path)[0]["item_id"]
        write_source(content, ",Le chien mange vite.,The dog eats fast.,chien,,manual,CC0\n")
        ingest.run("fr", content, use_detector=False)
        ingest.run("fr", content, use_detector=False)
        assert staged(content)[item_id]["status"] == "retired"

    def test_bad_edit_keeps_previous_version_instead_of_retiring(self, content: Path):
        path = write_source(content, ",Le chat dort ici.,The cat sleeps here.,chat,,manual,CC0\n")
        ingest.run("fr", content, use_detector=False)
        item_id = read_csv(path)[0]["item_id"]
        # Edit breaks the row: the cloze word no longer occurs.
        path.write_text(
            "item_id,sentence,translation,cloze_target,tags,source,license\n"
            f"{item_id},Le chien dort ici.,The dog sleeps here.,chat,,manual,CC0\n",
            encoding="utf-8",
        )

        result = ingest.run("fr", content, use_detector=False)

        assert (result.rejected, result.kept_previous, result.retired) == (1, 1, 0)
        item = staged(content)[item_id]
        assert (item["status"], item["sentence"]) == ("active", "Le chat dort ici.")
        reasons = {r["reason"] for r in report(content)}
        assert "rejected; previous staged version kept" in reasons

    def test_new_row_matching_an_edited_rows_old_content_gets_a_fresh_id(self, content: Path):
        path = write_source(content, ",Le chat dort ici.,The cat sleeps here.,chat,,manual,CC0\n")
        ingest.run("fr", content, use_detector=False)
        old_id = read_csv(path)[0]["item_id"]
        # Row A is edited away from "Le chat dort ici."; a new row B re-adds that exact content.
        path.write_text(
            "item_id,sentence,translation,cloze_target,tags,source,license\n"
            f"{old_id},Le chat dort là.,The cat sleeps there.,chat,,manual,CC0\n"
            ",Le chat dort ici.,The cat sleeps here.,chat,,manual,CC0\n",
            encoding="utf-8",
        )

        ingest.run("fr", content, use_detector=False)

        rows = read_csv(path)
        assert rows[0]["item_id"] == old_id
        assert rows[1]["item_id"] == f"{old_id}-2"
        assert staged(content)[old_id]["sentence"] == "Le chat dort là."

    def test_duplicate_content_across_files_is_detected(self, content: Path):
        write_source(content, ",Le chat dort ici.,The cat sleeps here.,chat,,manual,CC0\n", "a.csv")
        write_source(content, ",Le chat dort ici.,The cat sleeps.,chat,,manual,CC0\n", "b.csv")
        result = ingest.run("fr", content, use_detector=False)
        assert (result.accepted, result.rejected) == (1, 1)
        assert report(content)[0]["reason"] == "duplicate content of a.csv:2"

    def test_validate_mode_writes_only_the_report(self, content: Path):
        path = write_source(content, ",Le chat dort ici.,The cat sleeps here.,chat,,manual,CC0\n")
        before = path.read_bytes()
        result = ingest.run("fr", content, write=False, detector=FakeDetector())
        assert result.accepted == 1
        assert path.read_bytes() == before
        assert not (content / "fr" / "build" / "items.jsonl").exists()
        assert (content / "fr" / "build" / "validation_report.csv").exists()
