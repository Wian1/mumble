/**
 * Session builder (PLAN.md Section 7): `(track_states, items, settings, now) -> session_queue`.
 */
import type { Settings } from '../config.js';
import { retrievability } from '../scheduler/replay.js';
import { LADDERS, levelOf } from '../scheduler/rungs.js';
import type { ExerciseType, Item, ItemState, Track, TrackState } from '../types.js';

export interface SessionCard {
  item_id: string;
  track: Track;
  exercise_type: ExerciseType;
  /** `new`: first ever review of the item. `unlocked`: first productive review. */
  kind: 'review' | 'unlocked' | 'new';
}

export interface SessionOptions {
  now: Date;
  /** Start of the learner's current day (local midnight), for the NEW_PER_DAY count. */
  dayStart: Date;
  /** Exercises the client can show. Missing rungs fall back down the ladder (ADR 0007). */
  available: ReadonlySet<ExerciseType>;
  /** Highest unlocked frequency band; items with a higher band are not introduced. */
  maxBand?: number;
}

/**
 * The exercise to actually use: the rung if the client supports it, otherwise the nearest
 * available exercise at or below the rung's level. Null if nothing on the track is available.
 */
export function resolveExercise(
  track: Track,
  rung: ExerciseType,
  available: ReadonlySet<ExerciseType>,
): ExerciseType | null {
  if (available.has(rung)) return rung;
  for (let level = levelOf(track, rung); level >= 0; level--) {
    const hit = LADDERS[track][level]?.find((e) => available.has(e));
    if (hit) return hit;
  }
  return null;
}

/** New items introduced since `dayStart` (their first receptive review is today). */
export function introducedSince(states: Iterable<ItemState>, dayStart: Date): number {
  const start = dayStart.getTime();
  let n = 0;
  for (const s of states) {
    const first = s.receptive.first_review;
    if (first !== null && Date.parse(first) >= start) n++;
  }
  return n;
}

export function cardFor(
  state: TrackState,
  kind: SessionCard['kind'],
  available: ReadonlySet<ExerciseType>,
): SessionCard | null {
  const exercise = resolveExercise(state.track, state.rung, available);
  return exercise === null
    ? null
    : { item_id: state.item_id, track: state.track, exercise_type: exercise, kind };
}

export function buildSession(
  states: ReadonlyMap<string, ItemState>,
  items: readonly Item[],
  settings: Settings,
  options: SessionOptions,
): SessionCard[] {
  const { now, available } = options;
  const nowMs = now.getTime();
  const active = items.filter((i) => i.status === 'active');
  const order = new Map(active.map((item, index) => [item.item_id, index]));

  // 1. Due reviews, lowest retrievability first.
  const due: { card: SessionCard; r: number; dueMs: number }[] = [];
  // Productive tracks that just unlocked: due now, after real reviews (they have no history).
  const unlocked: SessionCard[] = [];
  for (const item of active) {
    const state = states.get(item.item_id);
    if (!state || state.receptive.state === 'new') continue;
    for (const track of [state.receptive, state.productive]) {
      if (track === null) continue;
      if (track.state === 'new') {
        const card = cardFor(track, 'unlocked', available);
        if (card) unlocked.push(card);
        continue;
      }
      const dueMs = Date.parse(track.due ?? '');
      if (dueMs > nowMs) continue;
      const card = cardFor(track, 'review', available);
      if (card) due.push({ card, r: retrievability(track, now, settings), dueMs });
    }
  }
  due.sort(
    (a, b) =>
      a.r - b.r ||
      a.dueMs - b.dueMs ||
      (order.get(a.card.item_id) ?? 0) - (order.get(b.card.item_id) ?? 0) ||
      (a.card.track < b.card.track ? -1 : 1),
  );

  // 2. New items in frequency order (freq_rank, then deck order), capped per day.
  const quota = Math.max(
    0,
    settings.NEW_PER_DAY - introducedSince(states.values(), options.dayStart),
  );
  const fresh = active
    .filter((item) => {
      const s = states.get(item.item_id);
      if (s && s.receptive.state !== 'new') return false;
      return options.maxBand === undefined || item.band === null || item.band <= options.maxBand;
    })
    .sort(
      (a, b) =>
        (a.freq_rank ?? Infinity) - (b.freq_rank ?? Infinity) ||
        (order.get(a.item_id) ?? 0) - (order.get(b.item_id) ?? 0),
    )
    .slice(0, quota)
    .map((item): SessionCard | null => {
      const exercise = resolveExercise('receptive', 'mc_meaning', available);
      return exercise === null
        ? null
        : { item_id: item.item_id, track: 'receptive', exercise_type: exercise, kind: 'new' };
    })
    .filter((c): c is SessionCard => c !== null);

  // 4. Cap the session; whatever does not fit stays due and carries forward.
  const queue = [...due.map((d) => d.card), ...unlocked, ...fresh].slice(
    0,
    settings.MAX_REVIEWS_PER_SESSION,
  );
  // 3. Interleave.
  return interleave(queue);
}

const MIX_WINDOW = 4;

/** Due/unlocked reviews are one priority tier, new items the next. */
const tier = (c: SessionCard) => (c.kind === 'new' ? 1 : 0);

/**
 * Keep priority order, but never put two cards for the same item next to each other, and
 * prefer a different exercise type from the previous card within a small look-ahead window.
 * Type mixing never pulls a new item ahead of a due review (Section 7: due reviews first);
 * avoiding a same-item repeat may, because that rule is absolute.
 */
export function interleave(cards: readonly SessionCard[]): SessionCard[] {
  const remaining = [...cards];
  const out: SessionCard[] = [];
  while (remaining.length > 0) {
    const prev = out[out.length - 1];
    let pick = 0;
    if (prev) {
      const headTier = tier(remaining[0] as SessionCard);
      const differentItem = (c: SessionCard) => c.item_id !== prev.item_id;
      let i = remaining.findIndex(
        (c, n) =>
          n < MIX_WINDOW &&
          tier(c) === headTier &&
          differentItem(c) &&
          c.exercise_type !== prev.exercise_type,
      );
      if (i < 0) i = remaining.findIndex(differentItem);
      pick = Math.max(0, i);
    }
    out.push(...remaining.splice(pick, 1));
  }
  return out;
}

/** Should a just-reviewed track come back in this session (learning steps)? */
export function dueWithinSession(state: TrackState, now: Date, settings: Settings): boolean {
  if (state.due === null) return false;
  return Date.parse(state.due) - now.getTime() <= settings.LEARN_AHEAD_MINUTES * 60_000;
}

/**
 * Put a card back into the rest of the queue, at least REQUEUE_GAP cards later and never next
 * to another card for the same item. Returns a new array.
 */
export function requeue(
  remaining: readonly SessionCard[],
  card: SessionCard,
  settings: Settings,
): SessionCard[] {
  const out = remaining.filter((c) => !(c.item_id === card.item_id && c.track === card.track));
  let at = Math.min(out.length, settings.REQUEUE_GAP);
  const clash = (i: number) =>
    out[i - 1]?.item_id === card.item_id || out[i]?.item_id === card.item_id;
  while (at < out.length && clash(at)) at++;
  out.splice(at, 0, card);
  return out;
}
