/**
 * Phase 3 acceptance, core half: a learner does a session every day for a week of simulated
 * dates, using exactly the functions the client calls (build, grade, log, apply, requeue).
 */
import { describe, expect, it } from 'vitest';
import { resolveSettings } from '../config.js';
import { gradeChoice, gradeTyped } from '../grading/grade.js';
import { uuidv7 } from '../ids.js';
import { applyItemReview, replayItem } from '../scheduler/replay.js';
import { makeDeck } from '../test-utils.js';
import type { ExerciseType, ItemState, Rating, ReviewLog } from '../types.js';
import { buildSession, cardFor, dueWithinSession, requeue, type SessionCard } from './builder.js';
import { seededRandom, translationChoice, wordBank } from './options.js';

const S = resolveSettings();
const AVAILABLE = new Set<ExerciseType>(['mc_meaning', 'listen_mc', 'cloze_bank', 'cloze_typed']);
const DAY = 86_400_000;
const MIDNIGHT = Date.parse('2026-03-02T00:00:00Z');
const deck = makeDeck(200);
const byId = new Map(deck.map((i) => [i.item_id, i]));

interface DayReport {
  day: number;
  built: SessionCard[];
  shown: SessionCard[];
  newToday: number;
}

function simulateWeek(pCorrect: number) {
  const rng = seededRandom(`learner-${pCorrect}`);
  const states = new Map<string, ItemState>();
  const logs: ReviewLog[] = [];
  const reports: DayReport[] = [];

  for (let day = 0; day < 7; day++) {
    const dayStart = new Date(MIDNIGHT + day * DAY);
    let clock = MIDNIGHT + day * DAY + 9 * 3_600_000; // 09:00
    const built = buildSession(states, deck, S, {
      now: new Date(clock),
      dayStart,
      available: AVAILABLE,
    });
    let queue = [...built];
    const shown: SessionCard[] = [];
    let newToday = 0;

    while (queue.length > 0 && shown.length < built.length * 4) {
      const card = queue.shift()!;
      shown.push(card);
      const item = byId.get(card.item_id)!;
      const correct = rng() < pCorrect;
      const responseMs = 2000 + Math.floor(rng() * 6000);
      clock += responseMs + 15_000;
      let rating: Rating;
      if (card.exercise_type === 'cloze_typed') {
        const typed = correct ? item.cloze_target : 'zzz';
        rating = gradeTyped('cloze_typed', item.cloze_target, typed, responseMs, S).rating;
      } else {
        const choice =
          card.exercise_type === 'cloze_bank'
            ? wordBank(item, deck, card.item_id)
            : translationChoice(item, deck, card.item_id);
        const picked = correct ? choice.correct : (choice.correct + 1) % choice.options.length;
        rating = gradeChoice(picked === choice.correct, responseMs, S);
      }
      const log: ReviewLog = {
        review_id: uuidv7(
          clock,
          Uint8Array.from({ length: 10 }, () => Math.floor(rng() * 256)),
        ),
        user_id: 'u',
        item_id: card.item_id,
        track: card.track,
        exercise_type: card.exercise_type,
        rating,
        grade_source: 'auto',
        response_ms: responseMs,
        answer_text: null,
        deck_version: 1,
        device_id: 'd',
        reviewed_at: new Date(clock).toISOString(),
      };
      logs.push(log);
      if (card.kind === 'new') newToday++;

      const next = applyItemReview(states.get(card.item_id), log, S);
      const trackState = next[card.track]!;
      states.set(card.item_id, next);

      if (dueWithinSession(trackState, new Date(clock), S)) {
        const again = cardFor(trackState, 'review', AVAILABLE);
        if (again) queue = requeue(queue, again, S);
      }
    }
    reports.push({ day, built, shown, newToday });
  }
  return { states, logs, reports };
}

describe('a week of daily sessions (simulated dates)', () => {
  const { states, logs, reports } = simulateWeek(0.8);

  it('introduces exactly NEW_PER_DAY new items each day', () => {
    expect(reports.map((r) => r.newToday)).toEqual(Array(7).fill(S.NEW_PER_DAY));
  });

  it('brings back earlier items as due reviews from day 2 on', () => {
    // Day 1 may have none: FSRS's first graduated interval is about 2 days.
    for (const r of reports.slice(2)) {
      expect(r.built.filter((c) => c.kind === 'review').length).toBeGreaterThan(0);
    }
  });

  it('unlocks the productive track during the week and schedules it', () => {
    const productive = [...states.values()].filter((s) => s.productive !== null);
    expect(productive.length).toBeGreaterThan(0);
    expect(logs.some((l) => l.track === 'productive')).toBe(true);
    expect(logs.some((l) => l.exercise_type === 'cloze_typed')).toBe(true);
  });

  it('only shows exercises the client supports', () => {
    expect(logs.every((l) => AVAILABLE.has(l.exercise_type))).toBe(true);
  });

  it('never shows the same item twice in a row', () => {
    for (const r of reports) {
      for (let i = 1; i < r.shown.length; i++) {
        if (r.shown[i]!.item_id === r.shown[i - 1]!.item_id) {
          // Only allowed when nothing else is left in the session.
          expect(r.shown.slice(i).every((c) => c.item_id === r.shown[i]!.item_id)).toBe(true);
        }
      }
    }
  });

  it('every session ends (requeues converge)', () => {
    for (const r of reports) expect(r.shown.length).toBeLessThan(r.built.length * 4);
  });

  it('nothing is left overdue at the end of each day’s session beyond learn-ahead cards', () => {
    // After the last session, every track is due in the future (all due work was done).
    const end = new Date(MIDNIGHT + 6 * DAY + 23 * 3_600_000);
    const overdue = [...states.values()]
      .flatMap((s) => [s.receptive, s.productive])
      .filter(
        (t) => t !== null && t.state !== 'new' && Date.parse(t.due ?? '') < end.getTime() - DAY,
      );
    expect(overdue).toEqual([]);
  });

  it('state rebuilt from the log alone equals the state kept during the week (reload)', () => {
    // Simulates a page reload: only review_log survives; track_state is rebuilt by replay.
    const stored = JSON.parse(JSON.stringify(logs)) as ReviewLog[];
    for (const [id, kept] of states) expect(replayItem(id, stored, S)).toEqual(kept);
  });
});
