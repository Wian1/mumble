/**
 * Tunable defaults referenced throughout PLAN.md. Everything here is
 * overridable per user or per deck; these are only the starting values.
 */
export const DEFAULTS = {
  /** Section 5: productive track unlocks at this receptive stability (days). */
  PRODUCTIVE_UNLOCK_DAYS: 3,
  /** Section 5: FSRS desired retention. */
  DESIRED_RETENTION: 0.9,
  /** Section 6.2: correct-but-slow threshold for MC / word bank (ms). */
  SLOW_MS: 8000,
  /** Section 6.2: exact-and-fast threshold for typed answers (ms). */
  FAST_MS: 3000,
  /** Section 7: new items introduced per day. */
  NEW_PER_DAY: 10,
  /** Section 7: maximum reviews in one session. */
  MAX_REVIEWS_PER_SESSION: 100,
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
  return merged;
}
