/**
 * The single learner on this device: content, review log, and derived state.
 *
 * Every review is written to IndexedDB before in-memory state changes, so a reload at any moment
 * loses nothing: on startup state is rebuilt from `review_log` alone (replay).
 */
import {
  applyItemReview,
  buildSession,
  type ExerciseType,
  type Item,
  type ItemState,
  type Rating,
  replayItem,
  type ReviewLog,
  type SessionCard,
  type Settings,
  srsSessionActivity,
  uuidv7,
} from '@mumble/core';
import type { MumbleDB } from './db';

export interface Credit {
  what: string;
  source: string;
  license: string;
  url: string;
}

/** A published deck as the app ships it (apps/web/scripts/build-deck.mjs, ADR 0008). */
export interface DeckFile {
  deck_id: string;
  name: string;
  language: string;
  /** Increments on every publish that changes content; 0 for an unpublished (staged) deck. */
  deck_version: number;
  content_hash: string;
  credits: Credit[];
  /** URL prefix of the deck's audio clips; absent when the deck has none. */
  audio_base?: string;
  items: Item[];
}

export interface Answer {
  rating: Rating;
  responseMs: number;
  answerText: string | null;
  gradeSource: 'auto' | 'self';
}

export type RandomBytes = (n: number) => Uint8Array;

export const LOCAL_USER = 'local';

export class Learner {
  items: Item[] = [];
  itemById = new Map<string, Item>();
  states = new Map<string, ItemState>();
  deck: Omit<DeckFile, 'items'> | null = null;
  deviceId = '';

  private constructor(
    private readonly db: MumbleDB,
    readonly settings: Settings,
    private readonly random: RandomBytes,
  ) {}

  static async open(db: MumbleDB, settings: Settings, random: RandomBytes): Promise<Learner> {
    const learner = new Learner(db, settings, random);
    await learner.load();
    return learner;
  }

  private async load(): Promise<void> {
    const device = await this.db.meta.get('device_id');
    if (device) {
      this.deviceId = device.value;
    } else {
      this.deviceId = uuidv7(Date.now(), this.random(10));
      await this.db.meta.put({ key: 'device_id', value: this.deviceId });
    }
    const deck = await this.db.meta.get('deck');
    this.deck = deck ? (JSON.parse(deck.value) as Omit<DeckFile, 'items'>) : null;
    const order = await this.db.meta.get('item_order');
    this.setItems(
      await this.db.items.toArray(),
      order ? (JSON.parse(order.value) as string[]) : [],
    );
    this.rebuild(await this.db.review_log.toArray());
  }

  /**
   * IndexedDB returns items by primary key (a hash), so the deck's own order, which is its
   * frequency order until `freq_rank` exists (Phase 4), is stored separately and restored here.
   * Items missing from the order (e.g. retired before it was recorded) go last.
   */
  private setItems(items: Item[], order: readonly string[]): void {
    const position = new Map(order.map((id, n) => [id, n]));
    this.items = [...items].sort(
      (a, b) =>
        (position.get(a.item_id) ?? Infinity) - (position.get(b.item_id) ?? Infinity) ||
        (a.item_id < b.item_id ? -1 : 1),
    );
    this.itemById = new Map(this.items.map((i) => [i.item_id, i]));
  }

  /** Replay every item that has reviews (Section 4.2: state is always rebuildable). */
  private rebuild(logs: ReviewLog[]): void {
    const byItem = new Map<string, ReviewLog[]>();
    for (const log of logs) {
      const list = byItem.get(log.item_id);
      if (list) list.push(log);
      else byItem.set(log.item_id, [log]);
    }
    this.states = new Map(
      [...byItem].map(([id, itemLogs]) => [id, replayItem(id, itemLogs, this.settings)]),
    );
  }

  /**
   * Install or update the deck. Items are upserted by `item_id` and nothing is deleted, so
   * progress is never touched (Section 11.6); retired items simply stop being scheduled.
   * Returns true if anything changed.
   */
  async installDeck(file: DeckFile): Promise<boolean> {
    if (this.deck?.content_hash === file.content_hash) return false;
    const { items, ...summary } = file;
    const order = items.map((i) => i.item_id);
    await this.db.transaction('rw', this.db.items, this.db.meta, async () => {
      await this.db.items.bulkPut(items);
      await this.db.meta.put({ key: 'deck', value: JSON.stringify(summary) });
      await this.db.meta.put({ key: 'item_order', value: JSON.stringify(order) });
    });
    this.deck = summary;
    this.setItems(await this.db.items.toArray(), order);
    return true;
  }

  session(now: Date, dayStart: Date, available: ReadonlySet<ExerciseType>): SessionCard[] {
    return buildSession(this.states, this.items, this.settings, { now, dayStart, available });
  }

  /** Persist one review, then apply it. Returns the item's new state. */
  async record(card: SessionCard, answer: Answer, now: Date): Promise<ItemState> {
    const log: ReviewLog = {
      review_id: uuidv7(now.getTime(), this.random(10)),
      user_id: LOCAL_USER,
      item_id: card.item_id,
      track: card.track,
      exercise_type: card.exercise_type,
      rating: answer.rating,
      grade_source: answer.gradeSource,
      response_ms: Math.max(0, Math.round(answer.responseMs)),
      answer_text: answer.answerText,
      deck_version: this.deck?.deck_version ?? 0,
      device_id: this.deviceId,
      reviewed_at: now.toISOString(),
    };
    await this.db.review_log.add(log);
    let next: ItemState;
    try {
      next = applyItemReview(this.states.get(card.item_id), log, this.settings);
    } catch {
      // Out-of-order clock (e.g. the simulated date was moved back): replay is always correct.
      const logs = await this.db.review_log.where('item_id').equals(card.item_id).toArray();
      next = replayItem(card.item_id, logs, this.settings);
    }
    this.states.set(card.item_id, next);
    return next;
  }

  /** Section 7 step 6: one `language_focused` row per finished session. */
  async endSession(responseMs: readonly number[], now: Date): Promise<void> {
    const row = srsSessionActivity(
      uuidv7(now.getTime(), this.random(10)),
      LOCAL_USER,
      responseMs,
      now,
      this.settings,
    );
    if (row) await this.db.activity_log.add(row);
  }

  async reviewCount(): Promise<number> {
    return this.db.review_log.count();
  }
}
