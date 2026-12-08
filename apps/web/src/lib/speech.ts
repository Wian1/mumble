/**
 * Speech synthesis through the browser (ADR 0007). Since Phase 4 the deck's Piper clips are the
 * main audio (see audio.ts); this is the fallback for items without a clip, or a clip that
 * cannot play. Where the deck has no clips and the device no voice, `listen_mc` (R2) is not
 * offered and the ladder falls back to R1.
 */
let voices: SpeechSynthesisVoice[] = [];

function synth(): SpeechSynthesis | null {
  return typeof speechSynthesis === 'undefined' ? null : speechSynthesis;
}

/** Voices load asynchronously in some browsers; resolve once they are known (or after 1s). */
export function loadVoices(): Promise<void> {
  const s = synth();
  if (!s) return Promise.resolve();
  voices = s.getVoices();
  if (voices.length > 0) return Promise.resolve();
  return new Promise((resolve) => {
    const done = () => {
      voices = s.getVoices();
      resolve();
    };
    s.addEventListener('voiceschanged', done, { once: true });
    setTimeout(done, 1000);
  });
}

function voiceFor(lang: string): SpeechSynthesisVoice | undefined {
  const base = lang.split('-')[0]?.toLowerCase() ?? '';
  return (
    voices.find((v) => v.lang.toLowerCase() === lang.toLowerCase() && v.localService) ??
    voices.find((v) => v.lang.toLowerCase().startsWith(base) && v.localService) ??
    voices.find((v) => v.lang.toLowerCase().startsWith(base))
  );
}

export function canSpeak(lang: string): boolean {
  return synth() !== null && voiceFor(lang) !== undefined;
}

export function speak(text: string, lang: string, rate = 1): void {
  const s = synth();
  if (!s) return;
  s.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = lang;
  u.rate = rate;
  const voice = voiceFor(lang);
  if (voice) u.voice = voice;
  s.speak(u);
}
