/**
 * Two-track FSRS scheduling by replaying `review_log` (PLAN.md Sections 4.2 and 5).
 *
 * `replayTrack(logs)` and repeated `applyReview(state, log)` give identical results: the cached
 * state is a fold over the log, so it can always be thrown away and rebuilt (e.g. after sync).
 */
import {
  type Card,
  createEmptyCard,
  fsrs,
  type FSRS,
  generatorParameters,
  type Grade,
  State,
} from 'ts-fsrs';
import type { Settings } from '../config.js';
import type { CardState, ItemState, ReviewLog, Track, TrackState } from '../types.js';
import { selectRung } from './rungs.js';

const STATE_NAMES: Record<State, CardState> = {
  [State.New]: 'new',
  [State.Learning]: 'learning',
  [State.Review]: 'review',
  [State.Relearning]: 'relearning',
};
const STATE_VALUES: Record<CardState, State> = {
  new: State.New,
  learning: State.Learning,
  review: State.Review,
  relearning: State.Relearning,
};

const schedulers = new Map<number, FSRS>();

/**
 * ts-fsrs with its defaults (FSRS-6 weights, learning steps 1m/10m, relearning 10m, fuzz off)
 * except desired retention. Fuzz must stay off: replay has to be exactly reproducible.
 */
export function scheduler(settings: Settings): FSRS {
  const retention = settings.DESIRED_RETENTION;
  let f = schedulers.get(retention);
  if (!f) {
    f = fsrs(generatorParameters({ request_retention: retention, enable_fuzz: false }));
    schedulers.set(retention, f);
  }
  return f;
}

export function emptyTrackState(item_id: string, track: Track, settings: Settings): TrackState {
  return {
    item_id,
    track,
    state: 'new',
    due: null,
    stability: 0,
    difficulty: 0,
    elapsed_days: 0,
    scheduled_days: 0,
    learning_steps: 0,
    reps: 0,
    lapses: 0,
    first_review: null,
    last_review: null,
    last_exercise_type: null,
    last_rating: null,
    rung: selectRung(track, 0, null, null, settings),
  };
}

function parseTime(iso: string, what: string): number {
  const ms = Date.parse(iso);
  if (Number.isNaN(ms)) throw new RangeError(`invalid ${what}: ${iso}`);
  return ms;
}

function toCard(s: TrackState, at: Date): Card {
  if (s.state === 'new' || s.due === null) return createEmptyCard(at);
  return {
    due: new Date(s.due),
    stability: s.stability,
    difficulty: s.difficulty,
    elapsed_days: s.elapsed_days,
    scheduled_days: s.scheduled_days,
    learning_steps: s.learning_steps,
    reps: s.reps,
    lapses: s.lapses,
    state: STATE_VALUES[s.state],
    ...(s.last_review === null ? {} : { last_review: new Date(s.last_review) }),
  };
}

/** Apply one review to a track's state. Reviews must arrive in `reviewed_at` order. */
export function applyReview(state: TrackState, log: ReviewLog, settings: Settings): TrackState {
  if (log.item_id !== state.item_id || log.track !== state.track) {
    throw new RangeError(
      `review ${log.review_id} is for ${log.item_id}/${log.track}, not ${state.item_id}/${state.track}`,
    );
  }
  const atMs = parseTime(log.reviewed_at, 'reviewed_at');
  if (state.last_review !== null && atMs < Date.parse(state.last_review)) {
    throw new RangeError(
      `review ${log.review_id} is older than the last applied review; replay instead`,
    );
  }
  const at = new Date(atMs);
  const card = scheduler(settings).next(toCard(state, at), at, log.rating as Grade).card;
  const next: TrackState = {
    ...state,
    state: STATE_NAMES[card.state],
    due: card.due.toISOString(),
    stability: card.stability,
    difficulty: card.difficulty,
    elapsed_days: card.elapsed_days,
    scheduled_days: card.scheduled_days,
    learning_steps: card.learning_steps,
    reps: card.reps,
    lapses: card.lapses,
    first_review: state.first_review ?? at.toISOString(),
    last_review: at.toISOString(),
    last_exercise_type: log.exercise_type,
    last_rating: log.rating,
  };
  next.rung = selectRung(state.track, next.stability, log.exercise_type, log.rating, settings);
  return next;
}

/**
 * Canonical replay order: `reviewed_at`, then `review_id` (UUIDv7, so also time-ordered).
 * Duplicate `review_id`s (the same row pulled twice during sync) are applied once.
 */
export function orderLogs(logs: readonly ReviewLog[]): ReviewLog[] {
  const unique = new Map<string, ReviewLog>();
  for (const log of logs) if (!unique.has(log.review_id)) unique.set(log.review_id, log);
  const keyed = [...unique.values()].map((log) => ({
    log,
    t: parseTime(log.reviewed_at, 'reviewed_at'),
  }));
  keyed.sort(
    (a, b) =>
      a.t - b.t ||
      (a.log.review_id < b.log.review_id ? -1 : a.log.review_id > b.log.review_id ? 1 : 0),
  );
  return keyed.map((k) => k.log);
}

/** `(review_log for item+track) -> track_state` (Section 5, rule 5). Input order does not matter. */
export function replayTrack(
  item_id: string,
  track: Track,
  logs: readonly ReviewLog[],
  settings: Settings,
): TrackState {
  let state = emptyTrackState(item_id, track, settings);
  for (const log of orderLogs(logs)) state = applyReview(state, log, settings);
  return state;
}

/**
 * Both tracks of an item. The productive track exists once receptive stability reaches
 * PRODUCTIVE_UNLOCK_DAYS, and stays once it has any reviews (a later receptive lapse does not
 * hide productive progress).
 */
export function replayItem(
  item_id: string,
  logs: readonly ReviewLog[],
  settings: Settings,
): ItemState {
  const mine = logs.filter((l) => l.item_id === item_id);
  const receptive = replayTrack(
    item_id,
    'receptive',
    mine.filter((l) => l.track === 'receptive'),
    settings,
  );
  const productiveLogs = mine.filter((l) => l.track === 'productive');
  const unlocked =
    productiveLogs.length > 0 || receptive.stability >= settings.PRODUCTIVE_UNLOCK_DAYS;
  return {
    item_id,
    receptive,
    productive: unlocked ? replayTrack(item_id, 'productive', productiveLogs, settings) : null,
  };
}

/**
 * Apply one review to an item's state, including the productive unlock, without replaying.
 * Always equal to `replayItem` over the same logs (tested), so the client can update its
 * in-memory state after each answer and still rebuild from `review_log` at any time.
 */
export function applyItemReview(
  state: ItemState | undefined,
  log: ReviewLog,
  settings: Settings,
): ItemState {
  const item: ItemState = state ?? {
    item_id: log.item_id,
    receptive: emptyTrackState(log.item_id, 'receptive', settings),
    productive: null,
  };
  const track = item[log.track] ?? emptyTrackState(log.item_id, log.track, settings);
  const next: ItemState = { ...item, [log.track]: applyReview(track, log, settings) };
  if (next.productive === null && next.receptive.stability >= settings.PRODUCTIVE_UNLOCK_DAYS) {
    next.productive = emptyTrackState(log.item_id, 'productive', settings);
  }
  return next;
}

/** Probability of recall now (0 to 1). New tracks have nothing to recall: 0. */
export function retrievability(state: TrackState, now: Date, settings: Settings): number {
  if (state.state === 'new' || state.due === null) return 0;
  return scheduler(settings).get_retrievability(toCard(state, now), now, false);
}
