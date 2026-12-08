import { describe, expect, it } from 'vitest';
import { editDistance, foldDiacritics, normaliseAnswer, tokenize } from './normalise.js';

describe('normaliseAnswer', () => {
  it('lowercases, trims, collapses spaces, drops trailing punctuation', () => {
    expect(normaliseAnswer('  Où   ES-tu ?!  ')).toBe('où es-tu');
  });
  it('turns NBSP and narrow NBSP into ordinary spaces', () => {
    expect(normaliseAnswer('Oui\u00a0\u202fnon')).toBe('oui non');
  });
  it('maps curly quotes to ASCII and strips zero-width characters', () => {
    expect(normaliseAnswer('l\u2019homme \u201cdit\u201d oui')).toBe('l\'homme "dit" oui');
    expect(normaliseAnswer('bon\u200bjour\ufeff')).toBe('bonjour');
  });
  it('keeps leading and internal punctuation (only trailing is ignored)', () => {
    expect(normaliseAnswer('« Oui », dit-il.')).toBe('« oui », dit-il');
  });
  it('produces NFC', () => {
    expect(normaliseAnswer('e\u0301')).toBe('é');
  });
});

describe('foldDiacritics', () => {
  it('strips accents and expands ligatures', () => {
    expect(foldDiacritics('àâçéèêëîïôùûüÿ')).toBe('aaceeeeiiouuuy');
    expect(foldDiacritics('œuvre, æther')).toBe('oeuvre, aether');
  });
});

describe('tokenize', () => {
  it('keeps elisions and hyphenated words whole and drops punctuation', () => {
    expect(tokenize("l'homme, est-ce aujourd'hui ? oui !")).toEqual([
      "l'homme",
      'est-ce',
      "aujourd'hui",
      'oui',
    ]);
  });
});

describe('editDistance', () => {
  it.each([
    ['maison', 'maison', 0],
    ['maison', 'masion', 1], // adjacent swap
    ['maison', 'maisons', 1],
    ['maison', 'mason', 1],
    ['maison', 'raison', 1],
    ['maison', 'msiaon', 2],
    ['', 'abc', 3],
  ])('%s -> %s is %i', (a, b, d) => {
    expect(editDistance(a, b)).toBe(d);
    expect(editDistance(b, a)).toBe(d);
  });
});
