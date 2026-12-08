/** Shared fixtures for tests. Excluded from the build (tsconfig.build.json). */
import type { Item } from './types.js';

export function makeItem(n: number, overrides: Partial<Item> = {}): Item {
  const word = `mot${String.fromCharCode(97 + (n % 26))}${Math.floor(n / 26)}`;
  const sentence = `Le ${word} est ici.`;
  return {
    item_id: `fr_${n.toString(16).padStart(12, '0')}`,
    deck_id: 'fr-test',
    sentence,
    translation: `The ${word} is here (${n}).`,
    cloze_target: word,
    cloze_start: 3,
    cloze_end: 3 + word.length,
    lemma: null,
    pos: null,
    freq_rank: null,
    band: null,
    tags: [],
    distractors: [],
    audio_ref: null,
    audio_word_ref: null,
    source: 'manual',
    license: 'CC0',
    status: 'active',
    ...overrides,
  };
}

export function makeDeck(size: number): Item[] {
  return Array.from({ length: size }, (_, n) => makeItem(n));
}
