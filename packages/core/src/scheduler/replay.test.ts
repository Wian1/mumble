import { describe, expect, it } from 'vitest';
import { resolveSettings } from '../config.js';
import type { ExerciseType, Rating, ReviewLog, Track } from '../types.js';
import {
  applyItemReview,
  applyReview,
  emptyTrackState,
  orderLogs,
  replayItem,
  replayTrack,
  retrievability,
} from './replay.js';

const S = resolveSettings();
const DAY = 86_400_000;
const T0 = Date.parse('2026-01-01T09:00:00Z');

let seq = 0;
function log(
  dayOffset: number,
  rating: Rating,
  overrides: Partial<ReviewLog> & { track?: Track; exercise_type?: ExerciseType } = {},
): ReviewLog {
  seq += 1;
  const track = overrides.track ?? 'receptive';
  return {
    review_id: `0190000${String(seq).padStart(5, '0')}`,
    user_id: 'u1',
    item_id: 'fr_aaaaaaaaaaaa',
    track,
    exercise_type: track === 'receptive' ? 'mc_meaning' : 'cloze_bank',
    rating,
    grade_source: 'auto',
    response_ms: 4000,
    answer_text: null,
    deck_version: 1,
    device_id: 'd1',
    reviewed_at: new Date(T0 + dayOffset * DAY).toISOString(),
    ...overrides,
  };
}

/** A realistic receptive history: learn, then good reviews at growing gaps. */
function history(): ReviewLog[] {
  return [log(0, 3), log(0.007, 3), log(2, 3), log(6, 1), log(6.01, 3), log(9, 3), log(20, 4)];
}

function shuffled<T>(xs: readonly T[], seed: number): T[] {
  const out = [...xs];
  let s = seed;
  for (let i = out.length - 1; i > 0; i--) {
    s = (s * 1103515245 + 12345) % 2 ** 31;
    const j = s % (i + 1);
    [out[i], out[j]] = [out[j] as T, out[i] as T];
  }
  return out;
}

describe('replay determinism (same log -> same state)', () => {
  it('replaying the same log twice gives identical state', () => {
    const logs = history();
    expect(replayTrack('fr_aaaaaaaaaaaa', 'receptive', logs, S)).toEqual(
      replayTrack('fr_aaaaaaaaaaaa', 'receptive', logs, S),
    );
  });

  it('input order does not matter (sync delivers rows in any order)', () => {
    const logs = history();
    const expected = replayTrack('fr_aaaaaaaaaaaa', 'receptive', logs, S);
    for (const seed of [1, 2, 3, 42, 99]) {
      expect(replayTrack('fr_aaaaaaaaaaaa', 'receptive', shuffled(logs, seed), S)).toEqual(
        expected,
      );
    }
  });

  it('duplicate rows (same review_id pulled twice) are applied once', () => {
    const logs = history();
    const doubled = [...logs, ...logs.map((l) => ({ ...l }))];
    expect(replayTrack('fr_aaaaaaaaaaaa', 'receptive', doubled, S)).toEqual(
      replayTrack('fr_aaaaaaaaaaaa', 'receptive', logs, S),
    );
  });

  it('applying reviews one at a time equals a full replay (cache == rebuild)', () => {
    const logs = history();
    let incremental = emptyTrackState('fr_aaaaaaaaaaaa', 'receptive', S);
    for (const l of logs) incremental = applyReview(incremental, l, S);
    expect(incremental).toEqual(replayTrack('fr_aaaaaaaaaaaa', 'receptive', logs, S));
  });

  it('state survives a JSON round trip (IndexedDB / cache) and keeps replaying identically', () => {
    const logs = history();
    const head = replayTrack('fr_aaaaaaaaaaaa', 'receptive', logs.slice(0, 4), S);
    const restored = JSON.parse(JSON.stringify(head)) as typeof head;
    const rest = logs.slice(4).reduce((s, l) => applyReview(s, l, S), restored);
    expect(rest).toEqual(replayTrack('fr_aaaaaaaaaaaa', 'receptive', logs, S));
  });

  it('equal timestamps are ordered by review_id', () => {
    const a = log(1, 3, { review_id: 'b' });
    const b = log(1, 1, { review_id: 'a' });
    expect(orderLogs([a, b]).map((l) => l.review_id)).toEqual(['a', 'b']);
  });
});

describe('FSRS wrapper', () => {
  it('an empty log is a new track with no due date', () => {
    const s = replayTrack('fr_aaaaaaaaaaaa', 'receptive', [], S);
    expect(s).toMatchObject({ state: 'new', due: null, reps: 0, stability: 0, rung: 'mc_meaning' });
    expect(retrievability(s, new Date(T0), S)).toBe(0);
  });

  it('uses ts-fsrs defaults: a first Good goes to the 10-minute learning step', () => {
    const s = replayTrack('fr_aaaaaaaaaaaa', 'receptive', [log(0, 3)], S);
    expect(s.state).toBe('learning');
    expect(Date.parse(s.due ?? '') - T0).toBe(10 * 60_000);
  });

  it('Again counts a lapse once the card is in review', () => {
    const s = replayTrack('fr_aaaaaaaaaaaa', 'receptive', history().slice(0, 4), S);
    expect(s.lapses).toBe(1);
    expect(s.state).toBe('relearning');
  });

  it('higher desired retention gives shorter intervals', () => {
    const logs = history();
    const loose = replayTrack(
      'fr_aaaaaaaaaaaa',
      'receptive',
      logs,
      resolveSettings({ DESIRED_RETENTION: 0.8 }),
    );
    const strict = replayTrack(
      'fr_aaaaaaaaaaaa',
      'receptive',
      logs,
      resolveSettings({ DESIRED_RETENTION: 0.95 }),
    );
    expect(strict.scheduled_days).toBeLessThan(loose.scheduled_days);
  });

  it('retrievability is about the desired retention on the due date and falls after it', () => {
    const s = replayTrack('fr_aaaaaaaaaaaa', 'receptive', history(), S);
    const due = new Date(s.due ?? '');
    const atDue = retrievability(s, due, S);
    expect(atDue).toBeGreaterThan(0.85);
    expect(atDue).toBeLessThan(0.95);
    expect(retrievability(s, new Date(due.getTime() + 30 * DAY), S)).toBeLessThan(atDue);
  });

  it('rejects a review for another item or track', () => {
    const s = emptyTrackState('fr_aaaaaaaaaaaa', 'receptive', S);
    expect(() => applyReview(s, log(0, 3, { item_id: 'fr_bbbbbbbbbbbb' }), S)).toThrow(RangeError);
    expect(() => applyReview(s, log(0, 3, { track: 'productive' }), S)).toThrow(RangeError);
  });

  it('rejects an out-of-order incremental review (caller must replay instead)', () => {
    const s = replayTrack('fr_aaaaaaaaaaaa', 'receptive', [log(5, 3)], S);
    expect(() => applyReview(s, log(1, 3), S)).toThrow(/replay instead/);
  });

  it('rejects an invalid timestamp', () => {
    expect(() =>
      replayTrack('fr_aaaaaaaaaaaa', 'receptive', [log(0, 3, { reviewed_at: 'yesterday' })], S),
    ).toThrow(RangeError);
  });
});

describe('Section 5: productive unlock', () => {
  it('a new item has only the receptive track', () => {
    expect(replayItem('fr_aaaaaaaaaaaa', [], S).productive).toBeNull();
  });

  it('stays locked while receptive stability is below PRODUCTIVE_UNLOCK_DAYS', () => {
    const item = replayItem('fr_aaaaaaaaaaaa', [log(0, 3)], S);
    expect(item.receptive.stability).toBeLessThan(S.PRODUCTIVE_UNLOCK_DAYS);
    expect(item.productive).toBeNull();
  });

  it('unlocks once receptive stability reaches PRODUCTIVE_UNLOCK_DAYS, as a fresh track', () => {
    const logs = [log(0, 3), log(0.007, 3), log(2, 3)];
    const item = replayItem('fr_aaaaaaaaaaaa', logs, S);
    expect(item.receptive.stability).toBeGreaterThanOrEqual(S.PRODUCTIVE_UNLOCK_DAYS);
    expect(item.productive).toMatchObject({
      track: 'productive',
      state: 'new',
      rung: 'cloze_bank',
    });
  });

  it('the unlock threshold is configurable', () => {
    const logs = [log(0, 3), log(0.007, 3), log(2, 3)];
    const strict = resolveSettings({ PRODUCTIVE_UNLOCK_DAYS: 1000 });
    expect(replayItem('fr_aaaaaaaaaaaa', logs, strict).productive).toBeNull();
  });

  it('once productive has reviews it stays unlocked after a receptive lapse', () => {
    const logs = [
      log(0, 3),
      log(0.007, 3),
      log(2, 3),
      log(2.01, 3, { track: 'productive' }),
      log(3, 1), // receptive lapse: stability collapses below the unlock threshold
    ];
    const item = replayItem('fr_aaaaaaaaaaaa', logs, S);
    expect(item.receptive.stability).toBeLessThan(S.PRODUCTIVE_UNLOCK_DAYS);
    expect(item.productive?.reps).toBe(1);
  });

  it('tracks are independent: productive reviews do not change receptive state', () => {
    const receptiveOnly = [log(0, 3), log(0.007, 3), log(2, 3)];
    const withProductive = [...receptiveOnly, log(2.01, 1, { track: 'productive' })];
    expect(replayItem('fr_aaaaaaaaaaaa', withProductive, S).receptive).toEqual(
      replayItem('fr_aaaaaaaaaaaa', receptiveOnly, S).receptive,
    );
  });

  it('ignores logs for other items', () => {
    const logs = [log(0, 3), log(0, 1, { item_id: 'fr_bbbbbbbbbbbb' })];
    expect(replayItem('fr_aaaaaaaaaaaa', logs, S).receptive.reps).toBe(1);
  });
});

describe('rung in replayed state', () => {
  it('a failed review drops the next rung', () => {
    const climbing = [
      log(0, 3, { exercise_type: 'mc_meaning' }),
      log(0.007, 3, { exercise_type: 'mc_meaning' }),
      log(2, 3, { exercise_type: 'mc_meaning' }),
    ];
    expect(replayTrack('fr_aaaaaaaaaaaa', 'receptive', climbing, S).rung).toBe('listen_mc');
    const failed = [...climbing, log(8, 1, { exercise_type: 'listen_mc' })];
    expect(replayTrack('fr_aaaaaaaaaaaa', 'receptive', failed, S).rung).toBe('mc_meaning');
  });

  it('records the last exercise and rating', () => {
    const s = replayTrack(
      'fr_aaaaaaaaaaaa',
      'receptive',
      [log(0, 2, { exercise_type: 'listen_mc' })],
      S,
    );
    expect([s.last_exercise_type, s.last_rating]).toEqual(['listen_mc', 2]);
  });
});

describe('applyItemReview', () => {
  it('folding reviews one by one equals replayItem, including the productive unlock', () => {
    const logs = [
      log(0, 3),
      log(0.007, 3),
      log(2, 3),
      log(2.01, 3, { track: 'productive' }),
      log(3, 1),
      log(3.01, 1, { track: 'productive' }),
      log(4, 4),
    ];
    let state: ReturnType<typeof replayItem> | undefined;
    for (const l of logs) {
      state = applyItemReview(state, l, S);
      expect(state).toEqual(replayItem('fr_aaaaaaaaaaaa', logs.slice(0, logs.indexOf(l) + 1), S));
    }
  });
});
