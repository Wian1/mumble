import { describe, expect, it } from 'vitest';
import { resolveSettings } from '../config.js';
import { replayItem } from '../scheduler/replay.js';
import { makeDeck, makeItem } from '../test-utils.js';
import type { ExerciseType, ItemState, Rating, ReviewLog, Track } from '../types.js';
import {
  buildSession,
  dueWithinSession,
  interleave,
  introducedSince,
  requeue,
  resolveExercise,
  type SessionCard,
} from './builder.js';

const S = resolveSettings();
const ALL = new Set<ExerciseType>([
  'mc_meaning',
  'listen_mc',
  'cloze_bank',
  'cloze_typed',
  'dictation',
  'cloze_spoken',
  'translate_typed',
]);
const PHASE3 = new Set<ExerciseType>(['mc_meaning', 'listen_mc', 'cloze_bank', 'cloze_typed']);
const DAY = 86_400_000;
const T0 = Date.parse('2026-03-02T09:00:00Z');
const at = (days: number) => new Date(T0 + days * DAY);
const dayStart = (days: number) => new Date(Date.parse('2026-03-02T00:00:00Z') + days * DAY);

let seq = 0;
function review(
  item_id: string,
  days: number,
  rating: Rating,
  track: Track = 'receptive',
): ReviewLog {
  seq++;
  return {
    review_id: `r${String(seq).padStart(6, '0')}`,
    user_id: 'u',
    item_id,
    track,
    exercise_type: track === 'receptive' ? 'mc_meaning' : 'cloze_bank',
    rating,
    grade_source: 'auto',
    response_ms: 3000,
    answer_text: null,
    deck_version: 1,
    device_id: 'd',
    reviewed_at: at(days).toISOString(),
  };
}

function statesFrom(logs: ReviewLog[]): Map<string, ItemState> {
  const ids = [...new Set(logs.map((l) => l.item_id))];
  return new Map(ids.map((id) => [id, replayItem(id, logs, S)]));
}

const opts = (days: number, extra: Partial<Parameters<typeof buildSession>[3]> = {}) => ({
  now: at(days),
  dayStart: dayStart(days),
  available: ALL,
  ...extra,
});

describe('Section 7: new items', () => {
  it('a fresh learner gets NEW_PER_DAY new items in deck order, all on R1', () => {
    const q = buildSession(new Map(), makeDeck(30), S, opts(0));
    expect(q).toHaveLength(S.NEW_PER_DAY);
    expect(q.every((c) => c.kind === 'new' && c.exercise_type === 'mc_meaning')).toBe(true);
    expect(q.map((c) => c.item_id).sort()).toEqual(
      makeDeck(10)
        .map((i) => i.item_id)
        .sort(),
    );
  });

  it('orders new items by freq_rank when present, deck order otherwise', () => {
    const deck = [makeItem(0, { freq_rank: 50 }), makeItem(1, { freq_rank: 2 }), makeItem(2)];
    const q = buildSession(new Map(), deck, resolveSettings({ NEW_PER_DAY: 2 }), opts(0));
    expect(q.map((c) => c.item_id)).toEqual([deck[1]?.item_id, deck[0]?.item_id]);
  });

  it('counts items already introduced today against NEW_PER_DAY', () => {
    const deck = makeDeck(30);
    const logs = deck.slice(0, 4).map((i) => review(i.item_id, 0, 3));
    const q = buildSession(statesFrom(logs), deck, S, opts(0.1));
    expect(q.filter((c) => c.kind === 'new')).toHaveLength(S.NEW_PER_DAY - 4);
    expect(introducedSince(statesFrom(logs).values(), dayStart(0))).toBe(4);
  });

  it('yesterday’s new items do not count today', () => {
    const deck = makeDeck(30);
    const logs = deck.slice(0, 10).map((i) => review(i.item_id, 0, 3));
    const q = buildSession(statesFrom(logs), deck, S, opts(1));
    expect(q.filter((c) => c.kind === 'new')).toHaveLength(S.NEW_PER_DAY);
  });

  it('respects maxBand, skips retired items', () => {
    const deck = [
      makeItem(0, { band: 2 }),
      makeItem(1, { band: 1, status: 'retired' }),
      makeItem(2, { band: 1 }),
    ];
    const q = buildSession(new Map(), deck, S, opts(0, { maxBand: 1 }));
    expect(q.map((c) => c.item_id)).toEqual([deck[2]?.item_id]);
  });
});

describe('Section 7: due reviews', () => {
  it('due reviews come before new items, lowest retrievability first', () => {
    const deck = makeDeck(30);
    // Item 0 reviewed long ago (low retrievability), item 1 recently (higher).
    const logs = [review(deck[0]!.item_id, 0, 3), review(deck[1]!.item_id, 5, 3)];
    const q = buildSession(statesFrom(logs), deck, S, opts(9));
    expect(q.slice(0, 2).map((c) => [c.item_id, c.kind])).toEqual([
      [deck[0]!.item_id, 'review'],
      [deck[1]!.item_id, 'review'],
    ]);
    expect(q.slice(2).every((c) => c.kind === 'new')).toBe(true);
  });

  it('cards not yet due are left out', () => {
    const deck = makeDeck(3);
    const logs = deck.flatMap((i) => [review(i.item_id, 0, 3), review(i.item_id, 0.007, 3)]);
    const q = buildSession(statesFrom(logs), deck, S, opts(0.5));
    expect(q.filter((c) => c.kind !== 'new')).toEqual([]);
  });

  it('an Easy first review can unlock the productive track at once (S >= 3)', () => {
    const deck = makeDeck(1);
    const q = buildSession(statesFrom([review(deck[0]!.item_id, 0, 4)]), deck, S, opts(0.5));
    expect(q.map((c) => [c.track, c.kind])).toEqual([['productive', 'unlocked']]);
  });

  it('type mixing never pulls a new item ahead of a due review', () => {
    const deck = makeDeck(30);
    const logs = deck.slice(0, 5).map((i) => review(i.item_id, 0, 3));
    const q = buildSession(statesFrom(logs), deck, S, opts(9));
    const firstNew = q.findIndex((c) => c.kind === 'new');
    expect(firstNew).toBe(5);
  });

  it('a just-unlocked productive track appears as an `unlocked` P1 card', () => {
    const deck = makeDeck(1);
    const id = deck[0]!.item_id;
    const logs = [review(id, 0, 3), review(id, 0.007, 3), review(id, 2, 3)];
    const q = buildSession(statesFrom(logs), deck, S, opts(2.01));
    expect(q).toContainEqual({
      item_id: id,
      track: 'productive',
      exercise_type: 'cloze_bank',
      kind: 'unlocked',
    });
  });

  it('caps the session at MAX_REVIEWS_PER_SESSION; the rest carries forward', () => {
    const deck = makeDeck(40);
    const logs = deck.map((i) => review(i.item_id, 0, 3));
    const small = resolveSettings({ MAX_REVIEWS_PER_SESSION: 15 });
    const q = buildSession(statesFrom(logs), deck, small, opts(30));
    expect(q).toHaveLength(15);
    expect(q.every((c) => c.kind === 'review')).toBe(true);
  });
});

describe('Section 7: interleaving', () => {
  const card = (
    item: string,
    exercise_type: ExerciseType,
    track: Track = 'receptive',
  ): SessionCard => ({
    item_id: item,
    track,
    exercise_type,
    kind: 'review',
  });

  it('never puts the same item twice in a row when it can be avoided', () => {
    const q = interleave([
      card('a', 'listen_mc'),
      card('a', 'cloze_typed', 'productive'),
      card('b', 'listen_mc'),
    ]);
    expect(q.map((c) => c.item_id)).toEqual(['a', 'b', 'a']);
  });

  it('prefers a different exercise type next, within a small window', () => {
    const q = interleave([
      card('a', 'mc_meaning'),
      card('b', 'mc_meaning'),
      card('c', 'cloze_bank', 'productive'),
      card('d', 'mc_meaning'),
    ]);
    expect(q.map((c) => c.item_id)).toEqual(['a', 'c', 'b', 'd']);
  });

  it('keeps every card exactly once', () => {
    const cards = makeDeck(20).map((i, n) => card(i.item_id, n % 2 ? 'mc_meaning' : 'listen_mc'));
    expect(interleave(cards)).toHaveLength(20);
    expect(new Set(interleave(cards))).toEqual(new Set(cards));
  });

  it('built sessions have no adjacent duplicates', () => {
    const deck = makeDeck(12);
    const logs = deck.flatMap((i) => [
      review(i.item_id, 0, 3),
      review(i.item_id, 0.007, 3),
      review(i.item_id, 2, 3),
    ]);
    const q = buildSession(statesFrom(logs), deck, S, opts(60));
    expect(q.length).toBeGreaterThan(12); // receptive + unlocked productive for many items
    for (let i = 1; i < q.length; i++) expect(q[i]!.item_id).not.toBe(q[i - 1]!.item_id);
  });
});

describe('rung fallback for exercises the client cannot show yet (ADR 0007)', () => {
  it.each([
    ['productive', 'dictation', 'cloze_typed'],
    ['productive', 'cloze_spoken', 'cloze_typed'],
    ['productive', 'translate_typed', 'cloze_typed'],
    ['productive', 'cloze_typed', 'cloze_typed'],
    ['receptive', 'listen_mc', 'listen_mc'],
  ] as const)('%s %s -> %s', (track, rung, expected) => {
    expect(resolveExercise(track, rung, PHASE3)).toBe(expected);
  });

  it('R2 falls back to R1 when audio is unavailable', () => {
    expect(resolveExercise('receptive', 'listen_mc', new Set(['mc_meaning']))).toBe('mc_meaning');
  });

  it('nothing available on the track gives null', () => {
    expect(resolveExercise('productive', 'cloze_typed', new Set(['mc_meaning']))).toBeNull();
  });
});

describe('within-session requeue (learning steps)', () => {
  const c = (id: string): SessionCard => ({
    item_id: id,
    track: 'receptive',
    exercise_type: 'mc_meaning',
    kind: 'review',
  });

  it('puts the card REQUEUE_GAP cards later', () => {
    const q = requeue([c('b'), c('c'), c('d'), c('e')], c('a'), S);
    expect(q.map((x) => x.item_id)).toEqual(['b', 'c', 'd', 'a', 'e']);
  });

  it('goes to the end of a short queue', () => {
    expect(requeue([c('b')], c('a'), S).map((x) => x.item_id)).toEqual(['b', 'a']);
  });

  it('avoids landing next to the same item', () => {
    const other = { ...c('a'), track: 'productive' as const, exercise_type: 'cloze_bank' as const };
    const q = requeue([c('b'), c('c'), other, c('d'), c('e')], c('a'), S);
    const i = q.findIndex((x) => x.item_id === 'a' && x.track === 'receptive');
    expect(q[i - 1]?.item_id).not.toBe('a');
    expect(q[i + 1]?.item_id).not.toBe('a');
  });

  it('dueWithinSession uses LEARN_AHEAD_MINUTES', () => {
    const deck = makeDeck(1);
    const s = statesFrom([review(deck[0]!.item_id, 0, 3)]).get(deck[0]!.item_id)!.receptive;
    expect(dueWithinSession(s, at(0), S)).toBe(true); // 10-minute learning step
    expect(dueWithinSession(s, at(0), resolveSettings({ LEARN_AHEAD_MINUTES: 5 }))).toBe(false);
  });
});
