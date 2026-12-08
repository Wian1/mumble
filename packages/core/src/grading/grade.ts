/**
 * Grading -> FSRS rating (PLAN.md Section 6.2). Pure functions; the UI only calls these.
 */
import type { Settings } from '../config.js';
import type { ExerciseType, Rating } from '../types.js';
import { editDistance, foldDiacritics, normaliseAnswer, tokenize } from './normalise.js';

/** Ordered from best to worst; a typed answer's outcome is its worst token's outcome. */
export type Outcome = 'exact' | 'diacritic' | 'typo' | 'wrong';
const SEVERITY: Record<Outcome, number> = { exact: 0, diacritic: 1, typo: 2, wrong: 3 };

export type ChoiceExercise = Extract<ExerciseType, 'mc_meaning' | 'listen_mc' | 'cloze_bank'>;
export type TypedExercise = Extract<ExerciseType, 'cloze_typed' | 'dictation' | 'translate_typed'>;
export type SpokenExercise = Extract<ExerciseType, 'cloze_spoken'>;

/** Exercises where Section 6.3 step 5 allows a small typo in long words. */
const TYPO_TOLERANT: ReadonlySet<TypedExercise> = new Set(['dictation', 'translate_typed']);

export interface TokenResult {
  /** Expected token (normalised); null if the learner typed an extra word. */
  expected: string | null;
  /** Typed token (normalised); null if the learner left a word out. */
  given: string | null;
  outcome: Outcome;
}

export interface TypedGrade {
  rating: Rating;
  outcome: Outcome;
  /** Per-word result, for showing the diacritic diff (Section 6.2) and for error analysis. */
  tokens: TokenResult[];
}

const CHOICE: ReadonlySet<ExerciseType> = new Set(['mc_meaning', 'listen_mc', 'cloze_bank']);
const TYPED: ReadonlySet<ExerciseType> = new Set(['cloze_typed', 'dictation', 'translate_typed']);

export function isChoiceExercise(e: ExerciseType): e is ChoiceExercise {
  return CHOICE.has(e);
}

export function isTypedExercise(e: ExerciseType): e is TypedExercise {
  return TYPED.has(e);
}

/** Multiple choice and word bank. Easy is never awarded: picking from options is weak evidence. */
export function gradeChoice(correct: boolean, responseMs: number, settings: Settings): Rating {
  if (!correct) return 1;
  return responseMs > settings.SLOW_MS ? 2 : 3;
}

/** `cloze_spoken`: the learner rates themselves after hearing the native audio. */
export function gradeSelf(rating: number): Rating {
  if (rating === 1 || rating === 2 || rating === 3 || rating === 4) return rating;
  throw new RangeError(`self-grade must be 1 to 4, got ${rating}`);
}

/**
 * Typed answers. Exact -> Good (Easy if faster than FAST_MS); diacritic-only or tolerated typo
 * -> Hard; anything else -> Again.
 */
export function gradeTyped(
  exercise: TypedExercise,
  expected: string,
  given: string,
  responseMs: number,
  settings: Settings,
): TypedGrade {
  const want = tokenize(normaliseAnswer(expected));
  const got = tokenize(normaliseAnswer(given));
  const allowTypo = TYPO_TOLERANT.has(exercise);

  const tokens: TokenResult[] = [];
  for (let i = 0; i < Math.max(want.length, got.length); i++) {
    const e = want[i] ?? null;
    const g = got[i] ?? null;
    tokens.push({ expected: e, given: g, outcome: compareToken(e, g, allowTypo, settings) });
  }

  const outcome =
    want.length === 0 || got.length === 0
      ? 'wrong'
      : tokens.reduce<Outcome>(
          (worst, t) => (SEVERITY[t.outcome] > SEVERITY[worst] ? t.outcome : worst),
          'exact',
        );
  return { rating: ratingFor(outcome, responseMs, settings), outcome, tokens };
}

function compareToken(
  expected: string | null,
  given: string | null,
  allowTypo: boolean,
  settings: Settings,
): Outcome {
  if (expected === null || given === null) return 'wrong';
  if (expected === given) return 'exact';
  const e = foldDiacritics(expected);
  const g = foldDiacritics(given);
  if (e === g) return 'diacritic';
  if (
    allowTypo &&
    Array.from(expected).length >= settings.TYPO_MIN_WORD_LENGTH &&
    editDistance(e, g) <= settings.TYPO_MAX_EDITS
  ) {
    return 'typo';
  }
  return 'wrong';
}

function ratingFor(outcome: Outcome, responseMs: number, settings: Settings): Rating {
  switch (outcome) {
    case 'wrong':
      return 1;
    case 'diacritic':
    case 'typo':
      return 2;
    case 'exact':
      return responseMs < settings.FAST_MS ? 4 : 3;
  }
}
