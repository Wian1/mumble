# 0004: Phase 1 pipeline rules (normalise, validate, ids, staging)

- Status: accepted (2026-12-08)
- Refines: PLAN.md Sections 4.3, 11.1 to 11.3. Builds on ADR 0003.

## Language detector: py3langid

`py3langid` 0.4.0 (BSD-3-Clause, about 5 MB, deterministic), restricted per deck to a candidate
set (`detect_candidates` in `deck.toml`, default `fr en es it pt de nl`). Rejected:
`lingua-language-detector` (more accurate on short text, but 170 MB per wheel), `langdetect`
(non-deterministic unless seeded). Detection only produces warnings (ADR 0003), so a cheap
detector is enough. On the 183 real Tatoeba rows in the sample it raised no false warnings.

## Sentence length

3 to 25 words, inclusive, configurable per deck (`[validate] min_words / max_words`). A word is a
run of letters/digits joined by `'` or `-`: `l'homme`, `aujourd'hui`, `est-ce` count once;
punctuation counts as nothing. Out of bounds is an error.

## Normalisation (applied to the staged copy only; the source file is never rewritten)

- Unicode NFC.
- Typographic apostrophes and double quotes become ASCII (`’` to `'`, `“ ”` to `"`). Guillemets
  `« »` are kept: they are real French punctuation.
- Zero-width characters removed. Every whitespace run, including NBSP and the narrow NBSP (U+202F)
  French typography puts before `? ! : ;`, becomes one ASCII space. Typographic spacing can be
  restored at render time; storing it would make cloze offsets and typed-answer comparison harder.

## Cloze matching

- `cloze_target` must match a **whole word**, case-sensitively, after normalisation. A word
  boundary is only required on a side of the target that is a letter, so `l'` matches in
  `l'homme` and `homme` matches after `l'`.
- Zero matches: error. More than one: error unless `cloze_start`/`cloze_end` are given (optional
  source columns). Offsets refer to the **normalised** sentence and are checked to slice out
  exactly `cloze_target`.
- Offsets are code-point indices. Sentences with characters outside the BMP (emoji) are rejected,
  because the web client indexes strings in UTF-16 units, and the two only agree inside the BMP.

## `item_id`

- Format `<lang>_<first 12 hex chars of sha256>`; ids in a source must start with `<lang>_`.
- Hash input: language + case-folded normalised `sentence` + `cloze_target`.
- If the generated id is already taken (by any source row or any id ever staged, retired ones
  included), a `-2`, `-3`... suffix is added. This happens in practice: edit row A away from
  sentence X (A keeps its id), then add a new row with sentence X.
- Duplicate explicit ids: **every** occurrence is rejected, since we cannot tell which is right.
- Duplicate content: the first accepted row wins; later ones are rejected.
- Ids are written back only for accepted rows. Write-back changes nothing else, preserves BOM and
  line endings, and replaces the file atomically.

## Staging (`content/<lang>/build/items.jsonl`)

- Accepted row: `active` item.
- Rejected row whose id was staged before: the **previous staged version is kept** (with a
  warning in the report). Otherwise a typo during an edit would retire the item.
- Staged id no longer in any source row: `retired`, kept in the file forever (Section 4.3).
- Enrich fields (`lemma`, `pos`, `freq_rank`, `band`, `distractors`, audio) are `null`/empty
  until Phase 4.

## CLI shape (deviation from Section 11's one-command-per-stage list)

- `ingest` runs ingest, normalise and validate together, then writes back ids and stages.
  Normalise has no command of its own: its output is never useful by itself.
- `validate` is a dry run of the same checks: report only, exit 1 on any rejection.
- `import-tatoeba` converts a Tatoeba sentence-pairs TSV into a source CSV with an empty
  `cloze_target`, which a person fills in. Choosing the cloze word is a content decision.
- Source files live in `content/<lang>/sources/*.csv|*.tsv`; deck settings in
  `content/<lang>/deck.toml`. Tags in a source cell are `;`-separated.
