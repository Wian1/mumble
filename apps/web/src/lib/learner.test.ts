/**
 * Phase 3 acceptance, client half: daily sessions for a week of simulated dates on IndexedDB
 * (fake-indexeddb), with the database closed and reopened between days, as a reload would.
 */
import {
  cardFor,
  dueWithinSession,
  type ExerciseType,
  gradeChoice,
  type Item,
  replayItem,
  requeue,
  resolveSettings,
  translationChoice,
} from '@mumble/core';
import { afterEach, describe, expect, it } from 'vitest';
import { openDb } from './db';
import { type DeckFile, Learner } from './learner';

const S = resolveSettings();
const AVAILABLE = new Set<ExerciseType>(['mc_meaning', 'listen_mc', 'cloze_bank', 'cloze_typed']);
const DAY = 86_400_000;
let counter = 0;
const random = (n: number) => Uint8Array.from({ length: n }, () => (counter++ * 37) % 256);

function item(n: number): Item {
  const word = `mot${n}`;
  return {
    item_id: `fr_${(0xfff - n).toString(16).padStart(12, '0')}`, // ids sort opposite to deck order
    deck_id: 'fr-test',
    sentence: `Le ${word} est ici.`,
    translation: `The ${word} is here.`,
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
  };
}

function deck(size: number, hash = 'h1', version = 1): DeckFile {
  return {
    deck_id: 'fr-test',
    name: 'Test',
    language: 'fr',
    deck_version: version,
    content_hash: hash,
    credits: [],
    items: Array.from({ length: size }, (_, n) => item(n)),
  };
}

let dbName = '';
const opened: ReturnType<typeof openDb>[] = [];
function freshName() {
  dbName = `test-${Math.random()}`;
  return dbName;
}
async function open(): Promise<Learner> {
  const db = openDb(dbName);
  opened.push(db);
  return Learner.open(db, S, random);
}
afterEach(() => {
  for (const db of opened.splice(0)) db.close();
});

describe('deck install', () => {
  it('stores items and survives a reopen, keeping deck order', async () => {
    freshName();
    const a = await open();
    expect(await a.installDeck(deck(20))).toBe(true);
    opened.pop()?.close();
    const b = await open();
    expect(b.items.map((i) => i.cloze_target)).toEqual(deck(20).items.map((i) => i.cloze_target));
    expect(b.deck?.content_hash).toBe('h1');
  });

  it('is a no-op when the content hash is unchanged', async () => {
    freshName();
    const a = await open();
    await a.installDeck(deck(5));
    expect(await a.installDeck(deck(5))).toBe(false);
  });

  it('an update never deletes items or touches the review log', async () => {
    freshName();
    const a = await open();
    await a.installDeck(deck(5));
    const now = new Date('2026-03-02T09:00:00Z');
    const [first] = a.session(now, new Date('2026-03-02T00:00:00Z'), AVAILABLE);
    await a.record(
      first!,
      { rating: 3, responseMs: 3000, answerText: null, gradeSource: 'auto' },
      now,
    );
    const edited = deck(4, 'h2', 2); // item 4 removed upstream, item 0 edited
    edited.items[0] = { ...edited.items[0]!, sentence: 'Le mot0 est là.' };
    await a.installDeck(edited);
    expect(a.items).toHaveLength(5);
    expect(a.itemById.get(item(0).item_id)?.sentence).toBe('Le mot0 est là.');
    expect(await a.reviewCount()).toBe(1);

    // Each review records the deck version it was made against.
    const later = new Date('2026-03-02T09:05:00Z');
    const [next] = a.session(later, new Date('2026-03-02T00:00:00Z'), AVAILABLE);
    await a.record(
      next!,
      { rating: 3, responseMs: 3000, answerText: null, gradeSource: 'auto' },
      later,
    );
    const logs = await opened.at(-1)!.review_log.orderBy('reviewed_at').toArray();
    expect(logs.map((l) => l.deck_version)).toEqual([1, 2]);
  });

  it('keeps one device id across reopens', async () => {
    freshName();
    const id = (await open()).deviceId;
    expect(id).toMatch(/^[0-9a-f-]{36}$/);
    expect((await open()).deviceId).toBe(id);
  });
});

describe('a week of daily sessions with a reload every day', () => {
  it('runs offline end to end and state always equals a replay of the stored log', async () => {
    freshName();
    const install = await open();
    await install.installDeck(deck(120));
    const midnight = Date.parse('2026-03-02T00:00:00Z');
    let reviewedDays = 0;

    for (let day = 0; day < 7; day++) {
      opened.pop()?.close();
      const learner = await open(); // reload: everything comes from IndexedDB
      const before = new Map(learner.states);
      // State after reload is exactly the replay of the persisted log.
      for (const [id, state] of before) {
        const logs = await openDb(dbName).review_log.where('item_id').equals(id).toArray();
        expect(state).toEqual(replayItem(id, logs, S));
      }

      let clock = midnight + day * DAY + 9 * 3_600_000;
      let queue = learner.session(new Date(clock), new Date(midnight + day * DAY), AVAILABLE);
      const times: number[] = [];
      let shown = 0;
      let newToday = 0;
      while (queue.length > 0 && shown < 400) {
        const card = queue.shift()!;
        shown++;
        if (card.kind === 'new') newToday++;
        const it = learner.itemById.get(card.item_id)!;
        const choice = translationChoice(it, learner.items, card.item_id);
        const correct = shown % 5 !== 0; // 80% correct
        const rating = gradeChoice(correct, 4000, S);
        clock += 20_000;
        const state = await learner.record(
          card,
          { rating, responseMs: 4000, answerText: choice.options[0] ?? null, gradeSource: 'auto' },
          new Date(clock),
        );
        times.push(4000);
        const track = state[card.track]!;
        if (dueWithinSession(track, new Date(clock), S)) {
          const again = cardFor(track, 'review', AVAILABLE);
          if (again) queue = requeue(queue, again, S);
        }
      }
      await learner.endSession(times, new Date(clock));
      expect(newToday).toBe(S.NEW_PER_DAY);
      if (shown > newToday) reviewedDays++;
    }

    opened.pop()?.close();
    const final = await open();
    const db = openDb(dbName);
    opened.push(db);
    expect(await db.activity_log.count()).toBe(7);
    expect(await db.review_log.count()).toBeGreaterThan(7 * S.NEW_PER_DAY);
    expect(final.states.size).toBe(7 * S.NEW_PER_DAY);
    expect(reviewedDays).toBeGreaterThanOrEqual(5);
    expect([...final.states.values()].some((s) => s.productive !== null)).toBe(true);
  });
});
