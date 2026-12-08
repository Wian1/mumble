import { describe, expect, it } from 'vitest';
import { resolveSettings } from '../config.js';
import { gradeChoice, gradeSelf, gradeTyped, isChoiceExercise, isTypedExercise } from './grade.js';

const S = resolveSettings();
const SLOW = 9000; // > SLOW_MS
const NORMAL = 5000; // between FAST_MS and SLOW_MS
const FAST = 2000; // < FAST_MS

describe('Section 6.2: multiple choice / word bank', () => {
  it('wrong is Again', () => {
    expect(gradeChoice(false, FAST, S)).toBe(1);
  });
  it('correct but slow (> SLOW_MS) is Hard', () => {
    expect(gradeChoice(true, SLOW, S)).toBe(2);
  });
  it('correct at exactly SLOW_MS is still Good', () => {
    expect(gradeChoice(true, S.SLOW_MS, S)).toBe(3);
  });
  it('correct is Good, and Easy is never awarded however fast', () => {
    expect(gradeChoice(true, NORMAL, S)).toBe(3);
    expect(gradeChoice(true, 1, S)).toBe(3);
  });
  it('respects a configured SLOW_MS', () => {
    expect(gradeChoice(true, 5000, resolveSettings({ SLOW_MS: 4000 }))).toBe(2);
  });
});

describe('Section 6.2: typed answers', () => {
  it('wrong word is Again', () => {
    const g = gradeTyped('cloze_typed', 'chat', 'chien', NORMAL, S);
    expect([g.rating, g.outcome]).toEqual([1, 'wrong']);
  });
  it('correct letters with diacritic errors only is Hard, with the diff per token', () => {
    const g = gradeTyped('cloze_typed', 'été', 'ete', NORMAL, S);
    expect([g.rating, g.outcome]).toEqual([2, 'diacritic']);
    expect(g.tokens).toEqual([{ expected: 'été', given: 'ete', outcome: 'diacritic' }]);
  });
  it('exact match is Good', () => {
    const g = gradeTyped('cloze_typed', 'chat', 'chat', NORMAL, S);
    expect([g.rating, g.outcome]).toEqual([3, 'exact']);
  });
  it('exact and fast (< FAST_MS) is Easy', () => {
    expect(gradeTyped('cloze_typed', 'chat', 'chat', FAST, S).rating).toBe(4);
    expect(gradeTyped('cloze_typed', 'chat', 'chat', S.FAST_MS, S).rating).toBe(3);
  });
  it('a fast answer with a diacritic error is still only Hard', () => {
    expect(gradeTyped('cloze_typed', 'été', 'ete', FAST, S).rating).toBe(2);
  });
  it('empty answers are Again', () => {
    expect(gradeTyped('cloze_typed', 'chat', '', FAST, S).rating).toBe(1);
    expect(gradeTyped('cloze_typed', 'chat', ' ?! ', FAST, S).rating).toBe(1);
  });
});

describe('Section 6.2: spoken self-grade', () => {
  it.each([1, 2, 3, 4])('accepts %i', (r) => {
    expect(gradeSelf(r)).toBe(r);
  });
  it.each([0, 5, 2.5, NaN])('rejects %s', (r) => {
    expect(() => gradeSelf(r)).toThrow(RangeError);
  });
});

describe('Section 6.3: normalisation before comparing', () => {
  const exact = (expected: string, given: string) =>
    gradeTyped('dictation', expected, given, NORMAL, S).outcome;

  it('step 1: NFC, so a decomposed é equals a composed one', () => {
    expect(exact('café', 'cafe\u0301')).toBe('exact');
  });
  it('step 2: case-insensitive', () => {
    expect(exact('Je suis là.', 'JE SUIS LÀ')).toBe('exact');
  });
  it('step 2: trims and collapses internal whitespace', () => {
    expect(exact('Je suis là.', '  je   suis\tlà ')).toBe('exact');
  });
  it('step 2: ignores trailing punctuation, including French spacing before it', () => {
    expect(exact('Où es-tu ?', 'où es-tu')).toBe('exact');
    expect(exact('Où es-tu\u202f?', 'Où es-tu ?!')).toBe('exact');
  });
  it('treats typographic and ASCII apostrophes as the same', () => {
    expect(exact('L\u2019homme dort.', "l'homme dort")).toBe('exact');
  });
  it('ignores internal punctuation when comparing word by word', () => {
    expect(exact('Oui, merci.', 'oui merci')).toBe('exact');
  });
});

describe('Section 6.3 step 4: diacritic-only errors (French)', () => {
  const outcome = (expected: string, given: string) =>
    gradeTyped('cloze_typed', expected, given, NORMAL, S).outcome;

  it.each([
    ['école', 'ecole'], // missing acute
    ['très', 'tres'], // missing grave
    ['être', 'etre'], // missing circumflex
    ['garçon', 'garcon'], // missing cedilla
    ['naïf', 'naif'], // missing diaeresis
    ['été', 'èté'], // wrong accent, not just missing
    ['ou', 'où'], // accent added where none belongs
  ])('%s typed as %s is a diacritic error', (expected, given) => {
    expect(outcome(expected, given)).toBe('diacritic');
  });

  it('ligatures: oe for œ and ae for æ are diacritic errors, not wrong words', () => {
    expect(outcome('œuf', 'oeuf')).toBe('diacritic');
    expect(outcome('sœur', 'soeur')).toBe('diacritic');
    expect(outcome('curriculum vitæ', 'curriculum vitae')).toBe('diacritic');
  });

  it('a different word that happens to differ only by accents is still flagged Hard', () => {
    // "a" (has) vs "à" (to): the plan grades by letters, not meaning. Documented in ADR 0006.
    expect(outcome('à', 'a')).toBe('diacritic');
  });

  it('a letter error alongside a diacritic error is wrong', () => {
    expect(outcome('école', 'ecale')).toBe('wrong');
  });
});

describe('Section 6.3 step 5: typo tolerance for long words (ADR 0006)', () => {
  const grade = (exercise: 'dictation' | 'translate_typed' | 'cloze_typed', e: string, g: string) =>
    gradeTyped(exercise, e, g, NORMAL, S);

  it('one substitution in a word of 6+ letters is Hard in dictation', () => {
    const g = grade('dictation', 'Je suis fatigué.', 'je suis fatigeé');
    expect([g.rating, g.outcome]).toEqual([2, 'typo']);
  });
  it('one swap of neighbouring letters counts as one edit', () => {
    expect(grade('translate_typed', 'Ma maison est grande.', 'ma masion est grande').outcome).toBe(
      'typo',
    );
  });
  it('one missing or extra letter counts as one edit', () => {
    expect(grade('dictation', 'Il travaille.', 'il travaile').outcome).toBe('typo');
    expect(grade('dictation', 'Il travaille.', 'il travaillle').outcome).toBe('typo');
  });
  it('words shorter than TYPO_MIN_WORD_LENGTH get no tolerance', () => {
    expect(grade('dictation', 'Le chat dort.', 'le chet dort').outcome).toBe('wrong');
    expect(grade('dictation', 'Une maison.', 'une maisn').outcome).toBe('typo'); // 6 letters
    expect(grade('dictation', 'Un livre.', 'un livr').outcome).toBe('wrong'); // 5 letters
  });
  it('two edits in one word is wrong', () => {
    expect(grade('dictation', 'Je suis fatigué.', 'je suis fatugie').outcome).toBe('wrong');
  });
  it('a typo plus a diacritic slip in the same word is still one tolerated typo', () => {
    expect(grade('dictation', 'Je suis fatigué.', 'je suis fatigue').outcome).toBe('diacritic');
    // "fatigeu": accent missing and u/e swapped, one edit after folding: typo.
    expect(grade('dictation', 'Je suis fatigué.', 'je suis fatigeu').outcome).toBe('typo');
    // "fatige": a missing letter is a typo, not a diacritic slip.
    expect(grade('dictation', 'Je suis fatigué.', 'je suis fatige').outcome).toBe('typo');
  });
  it('typos are tolerated in several long words, each graded on its own', () => {
    expect(grade('dictation', 'Maintenant travaille.', 'maintenent travaile').outcome).toBe('typo');
  });
  it('cloze_typed gets no typo tolerance (single-word recall must be exact)', () => {
    expect(grade('cloze_typed', 'maison', 'masion').outcome).toBe('wrong');
  });
  it('a missing or extra word is wrong', () => {
    const g = grade('dictation', 'Je suis très fatigué.', 'je suis fatigué');
    expect(g.outcome).toBe('wrong');
    expect(grade('dictation', 'Je suis fatigué.', 'je suis très fatigué').outcome).toBe('wrong');
  });
  it('worst token decides: an exact sentence with one wrong word is Again', () => {
    expect(grade('dictation', 'Je mange une pomme.', 'je mange une poire').rating).toBe(1);
  });
  it('tolerance is configurable', () => {
    const strict = resolveSettings({ TYPO_MAX_EDITS: 0 });
    expect(gradeTyped('dictation', 'fatigué', 'fatigeé', NORMAL, strict).outcome).toBe('wrong');
    const loose = resolveSettings({ TYPO_MIN_WORD_LENGTH: 4 });
    expect(gradeTyped('dictation', 'chat', 'chta', NORMAL, loose).outcome).toBe('typo');
  });
});

describe('exercise kind guards', () => {
  it('classifies every exercise', () => {
    expect(isChoiceExercise('mc_meaning')).toBe(true);
    expect(isChoiceExercise('listen_mc')).toBe(true);
    expect(isChoiceExercise('cloze_bank')).toBe(true);
    expect(isTypedExercise('cloze_typed')).toBe(true);
    expect(isTypedExercise('dictation')).toBe(true);
    expect(isTypedExercise('translate_typed')).toBe(true);
    expect(isTypedExercise('cloze_spoken')).toBe(false);
    expect(isChoiceExercise('cloze_spoken')).toBe(false);
  });
});
