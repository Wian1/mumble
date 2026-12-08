/**
 * IndexedDB schema (Dexie). `review_log` and `activity_log` are the learner's source of truth
 * (PLAN.md Section 4.2); `track_state` is not stored, it is rebuilt by replay on startup.
 */
import type { ActivityLog, Item, ReviewLog } from '@mumble/core';
import { Dexie, type EntityTable } from 'dexie';

export interface Meta {
  key: string;
  value: string;
}

export type MumbleDB = Dexie & {
  items: EntityTable<Item, 'item_id'>;
  review_log: EntityTable<ReviewLog, 'review_id'>;
  activity_log: EntityTable<ActivityLog, 'activity_id'>;
  meta: EntityTable<Meta, 'key'>;
};

export function openDb(name = 'mumble'): MumbleDB {
  const db = new Dexie(name) as MumbleDB;
  db.version(1).stores({
    items: 'item_id, deck_id',
    review_log: 'review_id, item_id, reviewed_at',
    activity_log: 'activity_id, logged_at',
    meta: 'key',
  });
  return db;
}
