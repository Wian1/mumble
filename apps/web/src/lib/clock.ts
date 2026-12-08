/**
 * The app's clock. A developer-only day offset lets a week of daily sessions be exercised in
 * minutes (Phase 3 acceptance: "a week of simulated dates"). Enable the dev panel with `?dev`.
 */
const OFFSET_KEY = 'mumble.clockOffsetDays';
const DEV_KEY = 'mumble.dev';
const DAY = 86_400_000;

function storage(): Storage | null {
  return typeof localStorage === 'undefined' ? null : localStorage;
}

export function offsetDays(): number {
  return Number(storage()?.getItem(OFFSET_KEY) ?? 0) || 0;
}

export function setOffsetDays(days: number): void {
  storage()?.setItem(OFFSET_KEY, String(days));
}

export function now(): Date {
  return new Date(Date.now() + offsetDays() * DAY);
}

/** Local midnight of the given moment: the learner's day starts when their calendar day does. */
export function dayStartOf(date: Date): Date {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate());
}

export function devMode(): boolean {
  const s = storage();
  if (!s) return false;
  if (typeof location !== 'undefined' && new URLSearchParams(location.search).has('dev')) {
    s.setItem(DEV_KEY, '1');
  }
  return s.getItem(DEV_KEY) === '1';
}
