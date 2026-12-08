# Test fixtures

## `fr_sample_200.csv`

The 200-row sample for the Phase 1 acceptance test (PLAN.md Section 13).

- **Sentences and translations** are real French–English pairs from [Tatoeba](https://tatoeba.org),
  licensed **CC BY 2.0 FR**. The `source` column holds `tatoeba:<french_id>:<english_id>`; each
  sentence and its contributors can be seen at `https://tatoeba.org/en/sentences/show/<id>`.
  Downloaded 2026-12-08 from `downloads.tatoeba.org/exports/per_language/` (`fra_sentences`,
  `eng_sentences`, `fra-eng_links`).
- **Selection:** French sentences with 4 to 12 words and no digits, sorted by id, deduplicated,
  183 rows taken at an even stride. Converted with `pipeline import-tatoeba`.
- **Cloze targets were chosen mechanically** (the longest word of 3+ letters that occurs exactly
  once). They are test data, not curated teaching choices. Do not copy them into a real deck.
- **17 rows tagged `test:<case>`** exercise the validation rules. 14 must be rejected and 3 must be
  accepted (`cloze_repeated_with_offsets`, `swapped_columns` (accepted with language warnings),
  `smart_quote`). `tests/test_ingest.py` lists the expected reason for each. Some were derived from
  real rows by a deliberate edit: blanked cells, wrong offsets, an appended emoji, swapped columns,
  curly apostrophes.

No sentence or translation in this file was written by hand or generated (PLAN.md Non-goals).
