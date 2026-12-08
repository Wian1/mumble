# 0006: Scheduling core rules and typo tolerance

- Status: accepted (2026-12-08)
- Resolves: PLAN.md Section 17 item 3 (typo tolerance). Refines Sections 5, 6.1 to 6.3.

## Typo tolerance (was [OPEN])

The plan's suggested rule, adopted as a configurable default:

- Applies to `dictation` and `translate_typed` only. `cloze_typed` (one word) must be exact or
  diacritic-only.
- Compared word by word. A word whose expected form has at least `TYPO_MIN_WORD_LENGTH` (6)
  letters may differ by up to `TYPO_MAX_EDITS` (1) edit, scored **Hard**.
- An edit is an insertion, deletion, substitution, or swap of two neighbouring letters (optimal
  string alignment distance). Swaps are the most common typing slip; plain Levenshtein would
  count them as two.
- Distance is measured after folding diacritics, so `fatigeu` for `fatigué` (accent missing and
  u/e swapped) is one typo, not two errors.
- A missing or extra word is always wrong.

## Grading details

- Normalisation (6.3 steps 1 and 2) also maps typographic apostrophes and quotes to ASCII and
  removes zero-width characters, matching the pipeline (ADR 0004).
- Diacritic folding expands the ligatures `œ` and `æ` to `oe` and `ae`: typing `oeuf` for `œuf` is
  a Hard, like `ecole` for `école`. Unicode decomposition alone does not cover ligatures.
- A typed answer's outcome is its worst word (exact < diacritic < typo < wrong).
- Diacritic-only is judged on letters, not meaning: `a` for `à` is Hard although they are
  different words. This follows the plan's rule; revisit if it proves too lenient.
- Easy is awarded only for an exact typed answer faster than `FAST_MS`; never for multiple choice.

## Rungs

- Ladder levels: receptive `[R1] [R2]`; productive `[P1] [P2] [P3|P4] [P5|P4]`.
- A two-exercise level alternates with whichever was not used last; arriving from below starts
  with the non-spoken exercise (P3 or P5).
- After a rating of 1, the next level is at most one below the failed exercise's level. P4 counts
  as the P3 level, so a failed P4 drops to P2. Stability can still push it lower.

## Replay

- Track state is a fold over `review_log` sorted by `reviewed_at`, then `review_id`; duplicate
  `review_id`s are applied once. Replaying and applying reviews one by one give identical
  state, and state survives a JSON round trip, so the cache can always be rebuilt.
- `applyReview` refuses a review older than the last applied one; the caller replays instead
  (needed after sync pulls older rows from another device).
- **Deviation:** Section 5 writes the replay as `(review_log, now) -> track_state`. State here
  does not depend on `now`: due date and stability come from the log alone. Retrievability, the
  only `now`-dependent value, is a separate function `retrievability(state, now)`. This makes
  determinism stronger (no hidden clock input).
- The productive track exists once receptive stability reaches `PRODUCTIVE_UNLOCK_DAYS`, and stays
  once it has any reviews, even if a receptive lapse later drops stability below the threshold.
- FSRS fuzz is off (also the ts-fsrs default) because replay must be reproducible.
