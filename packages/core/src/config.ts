/**
 * Tunable defaults referenced throughout PLAN.md. Everything here is
 * overridable per user or per deck; these are only the starting values.
 */
export const DEFAULTS = {
  /** Section 5: productive track unlocks at this receptive stability (days). */
  PRODUCTIVE_UNLOCK_DAYS: 3,
  /** Section 5: FSRS desired retention. */
  DESIRED_RETENTION: 0.9,
  /** Section 6.1: receptive stability (days) from which R2 replaces R1. */
  RECEPTIVE_R2_STABILITY: 2,
  /** Section 6.1: productive stability (days) from which P2 replaces P1. */
  PRODUCTIVE_P2_STABILITY: 2,
  /** Section 6.1: productive stability (days) from which P3/P4 replace P2. */
  PRODUCTIVE_P3_STABILITY: 7,
  /** Section 6.1: productive stability (days) from which P5/P4 replace P3/P4. */
  PRODUCTIVE_P5_STABILITY: 21,
  /** Section 6.2: correct-but-slow threshold for MC / word bank (ms). */
  SLOW_MS: 8000,
  /** Section 6.2: exact-and-fast threshold for typed answers (ms). */
  FAST_MS: 3000,
  /** Section 6.3 / ADR 0006: words shorter than this get no typo tolerance. */
  TYPO_MIN_WORD_LENGTH: 6,
  /** Section 6.3 / ADR 0006: edits (incl. one swap of neighbours) tolerated per long word. */
  TYPO_MAX_EDITS: 1,
  /** Section 7: new items introduced per day. */
  NEW_PER_DAY: 10,
  /** Section 7: maximum reviews in one session. */
  MAX_REVIEWS_PER_SESSION: 100,
  /** ADR 0007: a card due again within this many minutes comes back in the same session. */
  LEARN_AHEAD_MINUTES: 20,
  /** ADR 0007: a requeued card returns at least this many cards later. */
  REQUEUE_GAP: 3,
  /** ADR 0007: per-card time counted towards session minutes is capped (idle protection). */
  ACTIVE_CARD_CAP_MS: 60000,
  /** Section 7: optional shadowing block length (minutes). */
  SHADOWING_MINUTES: 5,
  /** Section 8.1: lemmas per frequency band. */
  BAND_SIZE: 500,
  /** Section 8.1: share of a band that must be mastered to unlock the next. */
  BAND_UNLOCK_SHARE: 0.8,
  /** Sections 8.1 / 8.2: stability (days) counted as mastered. */
  MASTERED_STABILITY_DAYS: 21,
} as const;

export type Settings = { -readonly [K in keyof typeof DEFAULTS]: number };

export function resolveSettings(overrides: Partial<Settings> = {}): Settings {
  const merged: Settings = { ...DEFAULTS, ...overrides };
  if (merged.DESIRED_RETENTION <= 0 || merged.DESIRED_RETENTION >= 1) {
    throw new RangeError('DESIRED_RETENTION must be between 0 and 1 (exclusive)');
  }
  if (merged.BAND_UNLOCK_SHARE <= 0 || merged.BAND_UNLOCK_SHARE > 1) {
    throw new RangeError('BAND_UNLOCK_SHARE must be in (0, 1]');
  }
  if (!(
    merged.PRODUCTIVE_P2_STABILITY <= merged.PRODUCTIVE_P3_STABILITY &&
    merged.PRODUCTIVE_P3_STABILITY <= merged.PRODUCTIVE_P5_STABILITY
  )) {
    throw new RangeError('productive rung thresholds must be in ascending order');
  }
  if (merged.TYPO_MAX_EDITS < 0 || !Number.isInteger(merged.TYPO_MAX_EDITS)) {
    throw new RangeError('TYPO_MAX_EDITS must be a non-negative integer');
  }
  return merged;
}
