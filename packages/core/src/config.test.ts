import { describe, expect, it } from 'vitest';
import { DEFAULTS, resolveSettings } from './config.js';

describe('resolveSettings', () => {
  it('returns the PLAN.md defaults when given no overrides', () => {
    const s = resolveSettings();
    expect(s.PRODUCTIVE_UNLOCK_DAYS).toBe(3);
    expect(s.DESIRED_RETENTION).toBe(0.9);
    expect(s.SLOW_MS).toBe(8000);
    expect(s.FAST_MS).toBe(3000);
    expect(s.NEW_PER_DAY).toBe(10);
    expect(s.MAX_REVIEWS_PER_SESSION).toBe(100);
    expect(s.BAND_SIZE).toBe(500);
    expect(s.BAND_UNLOCK_SHARE).toBe(0.8);
    expect(s.MASTERED_STABILITY_DAYS).toBe(21);
  });

  it('applies overrides without mutating DEFAULTS', () => {
    const s = resolveSettings({ DESIRED_RETENTION: 0.85 });
    expect(s.DESIRED_RETENTION).toBe(0.85);
    expect(DEFAULTS.DESIRED_RETENTION).toBe(0.9);
  });

  it('rejects out-of-range retention', () => {
    expect(() => resolveSettings({ DESIRED_RETENTION: 1 })).toThrow(RangeError);
    expect(() => resolveSettings({ DESIRED_RETENTION: 0 })).toThrow(RangeError);
  });

  it('rejects out-of-range band unlock share', () => {
    expect(() => resolveSettings({ BAND_UNLOCK_SHARE: 0 })).toThrow(RangeError);
    expect(() => resolveSettings({ BAND_UNLOCK_SHARE: 1.2 })).toThrow(RangeError);
  });
});
