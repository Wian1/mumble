/**
 * Answer options for multiple-choice exercises, chosen deterministically from a seed.
 *
 * Interim rules until the enrich stage (Phase 4) adds curated `distractors` (ADR 0007):
 * - R1/R2 offer other items' translations.
 * - P1's word bank uses `item.distractors` when there are enough, otherwise other items'
 *   cloze targets that are not the answer, an inflection-like variant of it, or a duplicate.
 * Candidates come from items near this one in deck order, which is frequency order, so wrong
 * options are words of similar difficulty.
 */
import { foldDiacritics } from '../grading/normalise.js';
import type { Item } from '../types.js';

export interface Choice {
  options: string[];
  correct: number;
}

/** Deterministic PRNG (mulberry32) seeded by an FNV-1a hash of a string. */
export function seededRandom(seed: string): () => number {
  let h = 0x811c9dc5;
  for (let i = 0; i < seed.length; i++) {
    h ^= seed.charCodeAt(i);
    h = Math.imul(h, 0x01000193);
  }
  let a = h >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function shuffle<T>(xs: readonly T[], rng: () => number): T[] {
  const out = [...xs];
  for (let i = out.length - 1; i > 0; i--) {
    const j = Math.floor(rng() * (i + 1));
    [out[i], out[j]] = [out[j] as T, out[i] as T];
  }
  return out;
}

const key = (s: string) => foldDiacritics(s.normalize('NFC').toLowerCase().trim());

/** Items nearest to `item` in deck order, closest first. */
function neighbours(item: Item, items: readonly Item[], radius: number): Item[] {
  const active = items.filter((i) => i.status === 'active');
  const at = active.findIndex((i) => i.item_id === item.item_id);
  const out: Item[] = [];
  for (let d = 1; d <= radius; d++) {
    const before = active[at - d];
    const after = active[at + d];
    if (before) out.push(before);
    if (after) out.push(after);
  }
  return out;
}

function pick(
  answer: string,
  pool: readonly string[],
  count: number,
  rng: () => number,
  acceptable: (candidate: string) => boolean,
): Choice {
  const seen = new Set([key(answer)]);
  const wrong: string[] = [];
  for (const candidate of shuffle(pool, rng)) {
    if (wrong.length >= count - 1) break;
    const k = key(candidate);
    if (seen.has(k) || !acceptable(candidate)) continue;
    seen.add(k);
    wrong.push(candidate);
  }
  const options = shuffle([answer, ...wrong], rng);
  return { options, correct: options.indexOf(answer) };
}

/** R1 / R2: pick the sentence's meaning from `count` translations. */
export function translationChoice(
  item: Item,
  items: readonly Item[],
  seed: string,
  count = 4,
): Choice {
  const rng = seededRandom(seed);
  const pool = neighbours(item, items, 30).map((i) => i.translation);
  return pick(item.translation, pool, count, rng, () => true);
}

/** P1: word bank for the gap. */
export function wordBank(item: Item, items: readonly Item[], seed: string, count = 4): Choice {
  const rng = seededRandom(seed);
  const answer = item.cloze_target;
  const a = key(answer);
  // Not the answer, and not a prefix/suffix variant of it (e.g. "chat" / "chats").
  const acceptable = (c: string) => {
    const k = key(c);
    return !k.includes(a) && !a.includes(k);
  };
  const curated = item.distractors.filter(acceptable);
  const pool =
    curated.length >= count - 1
      ? curated
      : [...curated, ...neighbours(item, items, 30).map((i) => i.cloze_target)];
  return pick(answer, pool, count, rng, acceptable);
}
