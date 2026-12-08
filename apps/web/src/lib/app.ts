/**
 * App bootstrap: one Learner per page load, with the bundled deck installed or updated.
 */
import { type ExerciseType, languagePack, resolveSettings } from '@mumble/core';
import { openDb } from './db';
import { type DeckFile, Learner } from './learner';
import { canSpeak, loadVoices } from './speech';

interface DeckIndexEntry {
  deck_id: string;
  content_hash: string;
  url: string;
}

let learner: Promise<Learner> | null = null;

const randomBytes = (n: number) => crypto.getRandomValues(new Uint8Array(n));

export function getLearner(): Promise<Learner> {
  learner ??= (async () => {
    const l = await Learner.open(openDb(), resolveSettings(), randomBytes);
    try {
      // Served from the service worker's precache when offline.
      const index = (await (await fetch('/decks/index.json')).json()) as DeckIndexEntry[];
      const entry = index[0];
      if (entry && entry.content_hash !== l.deck?.content_hash) {
        await l.installDeck((await (await fetch(entry.url)).json()) as DeckFile);
      }
    } catch (e) {
      // Offline before the first download, or a bad response: keep whatever is installed.
      console.warn('deck update skipped', e);
    }
    return l;
  })();
  return learner;
}

/** True if sentences can be played: the deck has clips, or the device has a voice. */
export async function canPlaySentences(deck: { language: string; audio_base?: string }) {
  if (deck.audio_base) return true;
  await loadVoices();
  return canSpeak(languagePack(deck.language).speechLang);
}

/** Exercises this device can show now: R1, R2 (needs audio), P1, P2. */
export async function availableExercises(deck: {
  language: string;
  audio_base?: string;
}): Promise<Set<ExerciseType>> {
  const available = new Set<ExerciseType>(['mc_meaning', 'cloze_bank', 'cloze_typed']);
  if (await canPlaySentences(deck)) available.add('listen_mc');
  return available;
}
