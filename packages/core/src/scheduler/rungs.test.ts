import { describe, expect, it } from 'vitest';
import { resolveSettings } from '../config.js';
import { levelOf, selectRung } from './rungs.js';

const S = resolveSettings();

describe('Section 6.1: default rung by stability', () => {
  it.each([
    [0, 'mc_meaning'],
    [1.99, 'mc_meaning'],
    [2, 'listen_mc'],
    [100, 'listen_mc'],
  ] as const)('receptive S=%s -> %s', (stability, rung) => {
    expect(selectRung('receptive', stability, null, null, S)).toBe(rung);
  });

  it.each([
    [0, 'cloze_bank'],
    [1.99, 'cloze_bank'],
    [2, 'cloze_typed'],
    [6.99, 'cloze_typed'],
    [7, 'dictation'],
    [20.99, 'dictation'],
    [21, 'translate_typed'],
  ] as const)('productive S=%s -> %s (first visit to the level)', (stability, rung) => {
    expect(selectRung('productive', stability, null, null, S)).toBe(rung);
  });

  it('thresholds are configurable', () => {
    const s = resolveSettings({ RECEPTIVE_R2_STABILITY: 5, PRODUCTIVE_P3_STABILITY: 10 });
    expect(selectRung('receptive', 4, null, null, s)).toBe('mc_meaning');
    expect(selectRung('productive', 8, null, null, s)).toBe('cloze_typed');
  });
});

describe('Section 6.1: P3/P4 and P5/P4 alternate', () => {
  it('S < 21 alternates dictation and cloze_spoken', () => {
    expect(selectRung('productive', 10, 'dictation', 3, S)).toBe('cloze_spoken');
    expect(selectRung('productive', 10, 'cloze_spoken', 3, S)).toBe('dictation');
  });
  it('S >= 21 alternates translate_typed and cloze_spoken', () => {
    expect(selectRung('productive', 30, 'translate_typed', 3, S)).toBe('cloze_spoken');
    expect(selectRung('productive', 30, 'cloze_spoken', 3, S)).toBe('translate_typed');
  });
  it('arriving at a level from below starts with the non-spoken exercise', () => {
    expect(selectRung('productive', 10, 'cloze_typed', 3, S)).toBe('dictation');
    expect(selectRung('productive', 30, 'dictation', 3, S)).toBe('translate_typed');
  });
});

describe('Section 6.1: a failed review drops one rung', () => {
  it.each([
    ['receptive', 'listen_mc', 'mc_meaning'],
    ['receptive', 'mc_meaning', 'mc_meaning'], // already at the bottom
    ['productive', 'cloze_bank', 'cloze_bank'],
    ['productive', 'cloze_typed', 'cloze_bank'],
    ['productive', 'dictation', 'cloze_typed'],
    ['productive', 'cloze_spoken', 'cloze_typed'], // P4's lowest level is P3's
    ['productive', 'translate_typed', 'dictation'],
  ] as const)('%s: failing %s -> %s even if stability is still high', (track, failed, next) => {
    expect(selectRung(track, 100, failed, 1, S)).toBe(next);
  });

  it('never goes above what stability allows', () => {
    // Failed P5 would allow P3, but stability has collapsed to the P1 range.
    expect(selectRung('productive', 0.5, 'translate_typed', 1, S)).toBe('cloze_bank');
  });

  it('only rating 1 drops; Hard does not', () => {
    expect(selectRung('productive', 100, 'translate_typed', 2, S)).toBe('cloze_spoken');
  });
});

describe('levelOf', () => {
  it('rejects an exercise from the other track', () => {
    expect(() => levelOf('receptive', 'dictation')).toThrow(RangeError);
  });
});
