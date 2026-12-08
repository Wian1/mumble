/**
 * Sentence audio (ADR 0008): the deck's Piper clips, with the browser's speech synthesis as the
 * fallback (ADR 0007) for items without a clip, or when a clip cannot play (offline before it
 * was cached).
 *
 * Clips are not precached with the app: the service worker caches each one the first time it
 * is fetched (CacheFirst). `prefetch` warms that cache for the cards of a session, so a session
 * started online keeps its audio if the connection drops.
 */
import { speak } from './speech';

let current: HTMLAudioElement | null = null;

export function clipUrl(audioBase: string | undefined, ref: string | null): string | null {
  return audioBase && ref ? audioBase + ref : null;
}

export function stop(): void {
  current?.pause();
  current = null;
  if (typeof speechSynthesis !== 'undefined') speechSynthesis.cancel();
}

/** Play a sentence: its clip if it has one, else (or if the clip fails) speech synthesis. */
export async function playSentence(
  url: string | null,
  text: string,
  speechLang: string,
  rate = 1,
): Promise<void> {
  stop();
  if (url) {
    const audio = new Audio(url);
    audio.playbackRate = rate;
    audio.preservesPitch = true; // 0.75x should sound slower, not lower
    current = audio;
    try {
      await audio.play();
      return;
    } catch (e) {
      // NotAllowedError means no user gesture yet: synthesis would be blocked too.
      if (e instanceof DOMException && e.name === 'NotAllowedError') return;
      console.warn('clip failed, using speech synthesis', url, e);
    }
  }
  speak(text, speechLang, rate);
}

/** Fetch clips so the service worker caches them. Failures are ignored (offline is fine). */
export function prefetch(urls: Iterable<string>): void {
  for (const url of new Set(urls)) {
    fetch(url).catch(() => undefined);
  }
}
