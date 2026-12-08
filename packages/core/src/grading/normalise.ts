/**
 * Typed-answer normalisation (PLAN.md Section 6.3). Applied to both the expected answer and what
 * the learner typed, so the two are always compared on equal terms.
 */

const SINGLE_QUOTES = /[\u2018\u2019\u201B\u02BC]/g;
const DOUBLE_QUOTES = /[\u201C\u201D\u201E\u201F]/g;
// An alternation, not a character class: a joiner (U+200D) inside [...] can fuse with its
// neighbours into one visual character, which ESLint rightly flags as misleading.
const ZERO_WIDTH = /\u200B|\u200C|\u200D|\u2060|\uFEFF/g;
const WHITESPACE = /\s+/gu;
const TRAILING_PUNCTUATION = /[\s\p{P}]+$/u;
const COMBINING_MARKS = /\p{M}/gu;

/**
 * A word: letters/digits, optionally joined by apostrophes or hyphens, so "l'homme",
 * "aujourd'hui" and "est-ce" are one token each and punctuation is not a token at all.
 */
const WORD = /[\p{L}\p{N}]+(?:['-][\p{L}\p{N}]+)*/gu;

/** Steps 1 and 2: NFC, ASCII quotes, lowercase, trimmed, single spaces, no trailing punctuation. */
export function normaliseAnswer(value: string): string {
  return value
    .normalize('NFC')
    .replace(SINGLE_QUOTES, "'")
    .replace(DOUBLE_QUOTES, '"')
    .replace(ZERO_WIDTH, '')
    .toLowerCase()
    .replace(WHITESPACE, ' ')
    .trim()
    .replace(TRAILING_PUNCTUATION, '');
}

/**
 * Step 4: strip diacritics. NFD splits "é" into "e" + U+0301, and the combining mark is removed.
 * The ligatures œ and æ are not decomposable, so they are expanded explicitly: typing "oeuf" for
 * "œuf" is the same kind of slip as typing "ecole" for "école".
 */
export function foldDiacritics(value: string): string {
  return value
    .normalize('NFD')
    .replace(COMBINING_MARKS, '')
    .replace(/œ/g, 'oe')
    .replace(/æ/g, 'ae')
    .normalize('NFC');
}

export function tokenize(normalised: string): string[] {
  return normalised.match(WORD) ?? [];
}

/**
 * Optimal string alignment distance: insertions, deletions, substitutions, and swapping two
 * neighbouring letters each cost 1. Swaps ("masion" for "maison") are the most common typing
 * slip, and plain Levenshtein would count them as 2.
 */
export function editDistance(a: string, b: string): number {
  const s = Array.from(a);
  const t = Array.from(b);
  const rows = s.length + 1;
  const cols = t.length + 1;
  const d: number[] = new Array<number>(rows * cols).fill(0);
  const at = (i: number, j: number): number => d[i * cols + j] ?? 0;
  for (let i = 0; i < rows; i++) d[i * cols] = i;
  for (let j = 0; j < cols; j++) d[j] = j;
  for (let i = 1; i < rows; i++) {
    for (let j = 1; j < cols; j++) {
      const cost = s[i - 1] === t[j - 1] ? 0 : 1;
      let best = Math.min(at(i - 1, j) + 1, at(i, j - 1) + 1, at(i - 1, j - 1) + cost);
      if (i > 1 && j > 1 && s[i - 1] === t[j - 2] && s[i - 2] === t[j - 1]) {
        best = Math.min(best, at(i - 2, j - 2) + 1);
      }
      d[i * cols + j] = best;
    }
  }
  return at(rows - 1, cols - 1);
}
