import { describe, expect, it } from 'vitest';
import { resolveSettings } from './config.js';
import { uuidv7 } from './ids.js';
import { languagePack } from './lang/packs.js';
import { activeMinutes, srsSessionActivity } from './session/activity.js';

const S = resolveSettings();

describe('uuidv7', () => {
  const rand = new Uint8Array([0xff, 0xee, 0xdd, 1, 2, 3, 4, 5, 6, 7]);

  it('has the RFC 9562 layout: version 7, variant 10', () => {
    const id = uuidv7(Date.parse('2026-01-01T00:00:00Z'), rand);
    expect(id).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
  });

  it('encodes the timestamp in the first 48 bits', () => {
    const ms = 0x0123456789ab;
    expect(uuidv7(ms, rand).replace(/-/g, '').slice(0, 12)).toBe('0123456789ab');
  });

  it('sorts by time as a string', () => {
    const ids = [3, 1, 2].map((s) => uuidv7(1_700_000_000_000 + s, rand));
    expect([...ids].sort()).toEqual([ids[1], ids[2], ids[0]]);
  });

  it('rejects bad input', () => {
    expect(() => uuidv7(-1, rand)).toThrow(RangeError);
    expect(() => uuidv7(1.5, rand)).toThrow(RangeError);
    expect(() => uuidv7(0, new Uint8Array(4))).toThrow(RangeError);
  });
});

describe('session activity (Section 7 step 6)', () => {
  it('sums response times, capping each card', () => {
    expect(activeMinutes([30_000, 30_000], S)).toBe(1);
    expect(activeMinutes([600_000], S)).toBe(1); // capped at 60s
    expect(activeMinutes([-5, 6_000], S)).toBe(0.1);
  });

  it('writes one language_focused srs_session row', () => {
    const row = srsSessionActivity(
      'a1',
      'u1',
      [60_000, 60_000],
      new Date('2026-01-01T10:00:00Z'),
      S,
    );
    expect(row).toEqual({
      activity_id: 'a1',
      user_id: 'u1',
      strand: 'language_focused',
      kind: 'srs_session',
      minutes: 2,
      source: 'in_app',
      logged_at: '2026-01-01T10:00:00.000Z',
    });
  });

  it('writes nothing for an empty session', () => {
    expect(srsSessionActivity('a1', 'u1', [], new Date(), S)).toBeNull();
  });
});

describe('language packs', () => {
  it('French has the ADR 0001 accent bar', () => {
    const fr = languagePack('fr');
    expect(fr.accentBar).toEqual(expect.arrayContaining(['é', 'è', 'ç', 'œ', 'ù', '«', '»']));
    expect(fr.accentBar).toHaveLength(18);
    expect(languagePack('fr-CA').code).toBe('fr');
  });

  it('unknown languages fail loudly', () => {
    expect(() => languagePack('xx')).toThrow(RangeError);
  });
});
