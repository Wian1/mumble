import { describe, expect, it } from 'vitest';
import { makeDeck, makeItem } from '../test-utils.js';
import { seededRandom, translationChoice, wordBank } from './options.js';

describe('seededRandom', () => {
  it('is deterministic per seed and stays in [0, 1)', () => {
    const a = seededRandom('x');
    const b = seededRandom('x');
    const xs = Array.from({ length: 100 }, () => a());
    expect(xs).toEqual(Array.from({ length: 100 }, () => b()));
    expect(xs.every((x) => x >= 0 && x < 1)).toBe(true);
    expect(seededRandom('y')()).not.toBe(seededRandom('x')());
  });
});

describe('translationChoice (R1/R2)', () => {
  const deck = makeDeck(50);
  const item = deck[20]!;

  it('has 4 distinct options including the right one at `correct`', () => {
    const c = translationChoice(item, deck, 'seed');
    expect(c.options).toHaveLength(4);
    expect(new Set(c.options).size).toBe(4);
    expect(c.options[c.correct]).toBe(item.translation);
  });

  it('is stable for the same seed and varies across seeds', () => {
    expect(translationChoice(item, deck, 's1')).toEqual(translationChoice(item, deck, 's1'));
    const positions = new Set(
      Array.from({ length: 20 }, (_, n) => translationChoice(item, deck, `s${n}`).correct),
    );
    expect(positions.size).toBeGreaterThan(1);
  });

  it('never offers a duplicate of the answer (case/accents ignored)', () => {
    const twin = makeItem(21, { translation: item.translation.toUpperCase() });
    const d = [...deck.slice(0, 21), twin, ...deck.slice(22)];
    for (let n = 0; n < 20; n++) {
      const c = translationChoice(item, d, `s${n}`);
      expect(
        c.options.filter((o) => o.toLowerCase() === item.translation.toLowerCase()),
      ).toHaveLength(1);
    }
  });

  it('draws wrong options from items near this one in frequency order', () => {
    const big = makeDeck(500);
    const c = translationChoice(big[250]!, big, 'seed');
    const index = (t: string) => big.findIndex((i) => i.translation === t);
    expect(c.options.every((o) => Math.abs(index(o) - 250) <= 30)).toBe(true);
  });

  it('returns fewer options on a tiny deck rather than failing', () => {
    const tiny = makeDeck(2);
    expect(translationChoice(tiny[0]!, tiny, 's').options).toHaveLength(2);
  });
});

describe('wordBank (P1)', () => {
  it('excludes the answer and inflection-like variants of it', () => {
    const deck = [
      makeItem(0, { cloze_target: 'chats' }),
      makeItem(1, { cloze_target: 'chat' }),
      makeItem(2, { cloze_target: 'Chat' }),
      makeItem(3, { cloze_target: 'chien' }),
      makeItem(4, { cloze_target: 'maison' }),
      makeItem(5, { cloze_target: 'été' }),
      makeItem(6, { cloze_target: 'ete' }),
    ];
    for (let n = 0; n < 20; n++) {
      const c = wordBank(deck[1]!, deck, `s${n}`);
      expect(c.options[c.correct]).toBe('chat');
      expect(c.options).not.toContain('chats');
      expect(c.options).not.toContain('Chat');
      // été and ete are the same word without accents: at most one of them.
      expect(c.options.filter((o) => o === 'été' || o === 'ete').length).toBeLessThanOrEqual(1);
    }
  });

  it('uses curated distractors when the item has enough', () => {
    const deck = makeDeck(20);
    const item = { ...deck[5]!, distractors: ['alpha', 'beta', 'gamma'] };
    const c = wordBank(item, deck, 's');
    expect(c.options.filter((o) => o !== item.cloze_target).sort()).toEqual([
      'alpha',
      'beta',
      'gamma',
    ]);
  });
});
