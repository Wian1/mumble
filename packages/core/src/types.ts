/**
 * Learner-data types from PLAN.md Section 4.2. Field names match the plan exactly because the
 * same rows are stored in IndexedDB and synced to PocketBase.
 */

export type Track = 'receptive' | 'productive';

/** Section 6.1. Receptive: R1, R2. Productive: P1 to P5. */
export type ExerciseType =
  | 'mc_meaning' // R1
  | 'listen_mc' // R2
  | 'cloze_bank' // P1
  | 'cloze_typed' // P2
  | 'dictation' // P3
  | 'cloze_spoken' // P4
  | 'translate_typed'; // P5

/** FSRS rating: 1 Again, 2 Hard, 3 Good, 4 Easy. */
export type Rating = 1 | 2 | 3 | 4;

export type GradeSource = 'auto' | 'self';

/** One row of `review_log`: append-only, the source of truth for learner progress. */
export interface ReviewLog {
  /** UUIDv7, generated on device. Also the tie-breaker for equal `reviewed_at`. */
  review_id: string;
  user_id: string;
  item_id: string;
  track: Track;
  exercise_type: ExerciseType;
  rating: Rating;
  grade_source: GradeSource;
  response_ms: number;
  answer_text: string | null;
  deck_version: number;
  device_id: string;
  /** ISO 8601, UTC, device clock. */
  reviewed_at: string;
}

export type CardState = 'new' | 'learning' | 'review' | 'relearning';

/**
 * Derived, cached, never synced (Section 4.2). Always rebuildable by replaying `review_log`.
 * Holds every FSRS card field so a single new review can be applied without a full replay.
 */
export interface TrackState {
  item_id: string;
  track: Track;
  state: CardState;
  /** ISO 8601 UTC; null until the first review. */
  due: string | null;
  stability: number;
  difficulty: number;
  elapsed_days: number;
  scheduled_days: number;
  learning_steps: number;
  reps: number;
  lapses: number;
  last_review: string | null;
  last_exercise_type: ExerciseType | null;
  last_rating: Rating | null;
  /** The exercise to use for the next review of this track (Section 6.1). */
  rung: ExerciseType;
}

/** Both tracks of one item. `productive` is null until it unlocks (Section 5, rule 2). */
export interface ItemState {
  item_id: string;
  receptive: TrackState;
  productive: TrackState | null;
}
