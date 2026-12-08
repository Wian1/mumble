/**
 * Exercise ladder (PLAN.md Section 6.1): which exercise the next review of a track uses.
 */
import type { Settings } from '../config.js';
import type { ExerciseType, Rating, Track } from '../types.js';

/**
 * Each level lists the exercises used there; two entries alternate. P4 (`cloze_spoken`)
 * alternates with P3 below S=21 and with P5 above it.
 */
export const LADDERS: Record<Track, readonly (readonly ExerciseType[])[]> = {
  receptive: [['mc_meaning'], ['listen_mc']],
  productive: [
    ['cloze_bank'],
    ['cloze_typed'],
    ['dictation', 'cloze_spoken'],
    ['translate_typed', 'cloze_spoken'],
  ],
};

/** The lowest level an exercise appears on. A failed P4 therefore drops to P2. */
export function levelOf(track: Track, exercise: ExerciseType): number {
  const level = LADDERS[track].findIndex((options) => options.includes(exercise));
  if (level < 0) throw new RangeError(`${exercise} is not a ${track} exercise`);
  return level;
}

export function levelForStability(track: Track, stability: number, settings: Settings): number {
  if (track === 'receptive') return stability < settings.RECEPTIVE_R2_STABILITY ? 0 : 1;
  if (stability < settings.PRODUCTIVE_P2_STABILITY) return 0;
  if (stability < settings.PRODUCTIVE_P3_STABILITY) return 1;
  if (stability < settings.PRODUCTIVE_P5_STABILITY) return 2;
  return 3;
}

/**
 * Next exercise for a track.
 * - Level from current stability.
 * - After a failed review (rating 1), at most one level below the failed exercise's level.
 * - Within a two-exercise level, use the one that was not used last time.
 */
export function selectRung(
  track: Track,
  stability: number,
  lastExercise: ExerciseType | null,
  lastRating: Rating | null,
  settings: Settings,
): ExerciseType {
  let level = levelForStability(track, stability, settings);
  if (lastRating === 1 && lastExercise !== null) {
    level = Math.min(level, Math.max(0, levelOf(track, lastExercise) - 1));
  }
  const options = LADDERS[track][level] ?? [];
  const first = options[0];
  if (first === undefined) throw new Error(`empty ladder level ${level} for ${track}`);
  const second = options[1];
  return second !== undefined && lastExercise === first ? second : first;
}
