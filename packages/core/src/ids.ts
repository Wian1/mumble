/**
 * UUIDv7 (RFC 9562): 48-bit Unix milliseconds, then random bits. Ids sort by creation time,
 * which makes `review_id` a natural tie-breaker for equal `reviewed_at` (Section 4.2).
 *
 * Pure: the caller supplies the clock and 10 random bytes (the web client uses
 * `crypto.getRandomValues`), so this is testable without globals.
 */
export function uuidv7(ms: number, random: Uint8Array): string {
  if (!Number.isInteger(ms) || ms < 0 || ms >= 2 ** 48) {
    throw new RangeError('ms must be a 48-bit non-negative integer');
  }
  if (random.length < 10) throw new RangeError('need at least 10 random bytes');
  const b = new Uint8Array(16);
  let t = ms;
  for (let i = 5; i >= 0; i--) {
    b[i] = t % 256;
    t = Math.floor(t / 256);
  }
  const r = (i: number) => random[i] ?? 0;
  b[6] = 0x70 | (r(0) & 0x0f); // version 7
  b[7] = r(1);
  b[8] = 0x80 | (r(2) & 0x3f); // variant 10
  for (let i = 9; i < 16; i++) b[i] = r(i - 6);
  const hex = Array.from(b, (x) => x.toString(16).padStart(2, '0')).join('');
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}
