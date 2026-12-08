/**
 * Session-end activity logging (PLAN.md Section 7, step 6).
 */
import type { Settings } from '../config.js';
import type { ActivityLog } from '../types.js';

/**
 * Active minutes in a session: the sum of per-card response times, each capped at
 * ACTIVE_CARD_CAP_MS so a card left open while the learner walked away does not count as an
 * hour of study. Rounded to 0.1 minute.
 */
export function activeMinutes(responseMs: readonly number[], settings: Settings): number {
  const ms = responseMs.reduce(
    (sum, t) => sum + Math.min(Math.max(0, t), settings.ACTIVE_CARD_CAP_MS),
    0,
  );
  return Math.round(ms / 6000) / 10;
}

/** The single `language_focused` row written when an SRS session ends. Null for an empty one. */
export function srsSessionActivity(
  activity_id: string,
  user_id: string,
  responseMs: readonly number[],
  endedAt: Date,
  settings: Settings,
): ActivityLog | null {
  if (responseMs.length === 0) return null;
  return {
    activity_id,
    user_id,
    strand: 'language_focused',
    kind: 'srs_session',
    minutes: activeMinutes(responseMs, settings),
    source: 'in_app',
    logged_at: endedAt.toISOString(),
  };
}
