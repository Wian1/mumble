# 0007: Offline client (Phase 3)

- Status: accepted (2026-12-08)
- Refines: PLAN.md Sections 6.1, 7, 9 and 12 for Phase 3. No [OPEN] item is resolved here.

Phase 3 runs before the enrich stage (Phase 4), so items have no audio, no curated distractors and
no frequency bands yet. The rules below let the client work with the deck as it is now. Each one
is marked with what replaces it later.

## Exercises the client cannot show yet

- `buildSession` takes the set of exercises the client can show. If an item's rung is not in
  that set, the card falls back down the ladder to the highest exercise that is. Stability and
  the review log are not changed: when the missing exercise ships, the item moves up again by
  itself.
- Phase 3 shows R1 `mc_meaning`, P1 `cloze_bank` and P2 `cloze_typed`. R2 `listen_mc` is shown
  only if the browser has a voice for the language.
- **Interim audio:** until Piper clips exist (Phase 4), R2 and the "Listen" buttons use the
  browser's `speechSynthesis` with the language pack's `speechLang` (`fr-FR`). The voice
  depends on the device and is not under our control. Recorded audio replaces it.

## Interim multiple-choice options (until Phase 4 distractors)

- R1 and R2 options: the item's translation plus three translations from items near it in deck
  order (up to 30 positions away), so the wrong options are about as hard as the sentence.
- P1 word bank: `item.distractors` if it has at least 3 usable ones, otherwise the cloze
  targets of nearby items. Any option that equals the answer after folding case and diacritics,
  or contains it, or is contained in it, is rejected.
- Choices are shuffled with a seeded PRNG keyed by item, track and position in the session.
  Options stay fixed while a card is on screen. A requeued card comes back reshuffled, so the
  answer's position cannot be memorised.
- This does not meet the Section 11 distractor rule (same POS, same band). Phase 4 replaces it.

## Session builder

- Order: (1) due reviews, lowest retrievability first; (2) productive tracks unlocked but not
  reviewed yet; (3) new items. **Deviation:** Section 7 lists only due reviews and new items. A
  newly unlocked productive track has no due date, so without (2) it would never be scheduled.
  It counts against the session cap, not against `NEW_PER_DAY`.
- New items: by `freq_rank`, then deck order. The current deck has no `freq_rank`, so deck order
  (already frequency-first, ADR 0005) decides. `maxBand` is supported but not set until bands
  exist.
- `NEW_PER_DAY` counts items whose first review is on or after the start of today. "Today"
  starts at **local midnight** on the device.
- Interleaving never puts two cards for the same item next to each other. Exercise types are
  mixed only within the same priority, so a new card never jumps ahead of a due review.
- **Learn-ahead and requeue:** a card in a learning step (1m or 10m) that falls due within
  `LEARN_AHEAD_MINUTES` (20) comes back in the same session, at least `REQUEUE_GAP` (3) cards
  later, or at the end if fewer cards remain. Without this a learner who fails a new card would
  not see it again until tomorrow, because the 10-minute step expires while the app is closed.
- The optional shadowing block (Section 7 step 5) is deferred to Phase 6, where shadowing is
  built.

## Activity time

- On session end one `activity_log` row is written: `strand = language_focused`,
  `kind = srs_session`, `source = in_app`. Its minutes are the sum of response times, each card
  capped at `ACTIVE_CARD_CAP_MS` (60 s), so a phone left open on a card does not count as
  study time.
- Response times are stored uncapped in `review_log`, so grading and later analysis see the real
  value.

## Storage

- IndexedDB via Dexie, tables `items`, `review_log`, `activity_log`, `meta`. `review_log` is the
  source of truth.
- **Track state is not cached.** It is rebuilt by replay when the app opens and then updated in
  memory with `applyItemReview`. This removes the risk of a cache that disagrees with the
  log. Section 12's rebuild-after-sync is then free.
  Cache it later only if startup time proves it necessary.
- A review is written to `review_log` before the in-memory state changes. If the app closes
  mid-card, nothing is lost or double-counted.
- Deck order is saved in `meta`, because IndexedDB returns items in primary-key (UUID) order.
- A device id (UUIDv7) is created on first run and kept in `meta`. The user id is the
  placeholder `local` until accounts exist (Phase 5).

## Content delivery

- The build turns `content/<lang>/build/items.jsonl` into `static/decks/<deck_id>.json` plus
  `decks/index.json` with a content hash. The service worker precaches both, so the deck is
  available offline after the first visit.
- The client installs a deck only when the hash changes. Installing adds or updates items and
  never deletes items or logs.
- `deck_version` on reviews is `0` until the publish step (Phase 4) assigns real versions.

## Development aids

- `?dev` turns on a dev clock on the home page (+1 day, Today). It shifts the app's notion of
  now so a week of daily sessions can be tried in minutes. It is stored in `localStorage` and
  affects only that browser.
- The web app imports `@mumble/core` from source via a SvelteKit alias, so a fresh checkout does
  not need to build core first.
