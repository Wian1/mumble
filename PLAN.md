# Language Learning App: Build Plan

> Working name: **TBD**. Spaced-repetition language trainer with Duolingo-style exercises, built for a small group of friends learning the same language. Free, self-hosted, content-pipeline driven.

---

## 0. How to use this document (instructions for Claude Code)

- Work **one phase at a time** (Section 11). Do not start the next phase until the current phase's acceptance criteria pass and the human has reviewed.
- Anything marked **[OPEN]** is an unresolved decision. Stop and ask rather than guessing.
- Anything listed under **Non-goals** must not be built, even partially, even "for later".
- Before adding any dependency, resolve the **current stable version** and confirm it is compatible with the other pinned components (SvelteKit, Node, Vite, PocketBase, Python). Do not copy version numbers from blog posts without checking the package's own documented requirements. Record pinned versions in `docs/VERSIONS.md` with the reason for each pin.
- Pure logic (scheduling, grading, session building, progression) lives in `packages/core` with **unit tests written alongside the code**. UI must not contain scheduling or grading logic.
- Preserve identifier names exactly as written in this plan (e.g. `review_log`, `item_id`, `deck_version`).
- At the end of each phase, output: (1) what was built, (2) test results, (3) deviations from this plan and why, (4) open questions.

---

## 1. Context and goals

### Why this exists
Existing tools each miss something:
- **Anki**: strong scheduling, but decontextualised cards, high setup friction, and one review format regardless of how well an item is known.
- **Duolingo**: engaging, but optimised for engagement over retention, fixed curriculum, weak scheduling, little real input.

This app combines a **proper memory model (FSRS)** that decides *when* to review with an **exercise ladder** that decides *how* to review, on **content the group controls**.

### Goals
1. Daily-use tool for a small group (≈2 to 10 people) learning the **same language**, expanding to more Latin-alphabet languages later.
2. Emphasis on **speaking and typing** (production), not just recognition.
3. Honest progress measurement against CEFR (Common European Framework of Reference) levels, using validated proxies (Section 8).
4. Zero subscription cost. Self-hostable on a home server or small VPS.
5. Content comes from a **validated upload pipeline**, not LLM generation.

### Non-goals (v1)
- Non-Latin scripts (Cyrillic, CJK, Arabic, etc.)
- Leaderboards, XP, league systems, streak pressure mechanics
- LLM-generated sentences or translations
- Automatic pronunciation scoring (planned post-v1, see Section 12)
- Public sign-up or multi-tenant hosting
- Native mobile apps (PWA only)
- Monetisation of any kind

---

## 2. Learning principles (design constraints)

These are requirements, not suggestions. Each feature should trace back to one.

| # | Principle | Source | Design consequence |
|---|---|---|---|
| P1 | Balanced Four Strands: meaning-focused input, meaning-focused output, language-focused learning, fluency development | Paul Nation | App tracks time per strand and nudges toward balance. SRS is acknowledged as mainly one strand. |
| P2 | Retrieval practice + spacing are the highest-utility study techniques | Dunlosky et al. 2013 | Every exercise is a retrieval attempt. Scheduling via FSRS. |
| P3 | FSRS outperforms SM-2 | open-spaced-repetition benchmark | Use `ts-fsrs`. Do not write a custom scheduler. |
| P4 | Frequency-first vocabulary | Nation coverage research | Items ordered and banded by lemma frequency. |
| P5 | Words in context, not isolation | Krashen (comprehensible input) | Every item is anchored to a real sentence. |
| P6 | Input leads, output follows, both required | Krashen / Swain / polyglot consensus | Recognition rungs before production rungs on the exercise ladder. |
| P7 | Pronunciation early | Gabriel Wyner (*Fluent Forever*) | Sound-system module at the start of each language pack. |
| P8 | Shadowing aids listening and fluency; transcript increases effect | Shadowing literature | Shadowing activity always shows the transcript. |
| P9 | Receptive and productive vocabulary diverge | Vocabulary research | Separate memory tracks per item (Section 5). |
| P10 | CEFR is a can-do framework, not a word count | Council of Europe | Level shown as an *estimated band*, never as a certified level. |

---

## 3. Architecture

### Stack
| Layer | Choice | Notes |
|---|---|---|
| Client | SvelteKit PWA, offline-first | IndexedDB via Dexie (or equivalent) |
| Core logic | TypeScript package `packages/core` | Pure functions, fully unit tested, no DOM |
| Scheduler | `ts-fsrs` | Pin version, record default parameters used |
| Backend | PocketBase (self-hosted) | Auth, SQLite, file storage for audio |
| Content pipeline | Python CLI | spaCy or Stanza for lemma/POS, Piper for TTS |
| Hosting | Home server or small VPS behind HTTPS | **[OPEN]** which host |

### Repo layout
```
/
├── PLAN.md
├── docs/
│   ├── VERSIONS.md
│   └── decisions/            # one short ADR per [OPEN] item resolved
├── apps/
│   └── web/                  # SvelteKit PWA
├── packages/
│   └── core/                 # scheduler wrapper, grading, session builder, progression
├── pipeline/                 # Python content pipeline CLI
│   ├── ingest/
│   ├── validate/
│   ├── enrich/
│   └── publish/
├── server/
│   └── pocketbase/           # migrations, hooks
└── content/
    └── <lang>/               # source CSVs, frequency lists, published deck builds
```

---

## 4. Data model

### 4.1 Content (shared, read-only to learners)

**`deck`**
| Field | Type | Notes |
|---|---|---|
| `deck_id` | string | |
| `language` | string | BCP-47, e.g. `es`, `fr`, `pt-BR` |
| `name` | string | |
| `deck_version` | int | Increments on every publish |
| `published_at` | datetime | |

**`item`** (one knowledge unit, anchored to a sentence)
| Field | Type | Notes |
|---|---|---|
| `item_id` | string | **Stable forever.** See 4.3. |
| `deck_id` | string | |
| `sentence` | string | Target language, NFC-normalised |
| `translation` | string | Learner's base language |
| `cloze_target` | string | Must appear in `sentence` |
| `cloze_start`, `cloze_end` | int | Character offsets of `cloze_target` in `sentence` |
| `lemma` | string | Filled by enrich stage |
| `pos` | string | Part of speech, filled by enrich stage |
| `freq_rank` | int | Lemma frequency rank |
| `band` | int | Frequency band (Section 8) |
| `tags` | string[] | Grammar patterns, topics |
| `distractors` | string[] | 3+ wrong options for multiple choice |
| `audio_ref` | string | Sentence audio file |
| `audio_word_ref` | string | Isolated `cloze_target` audio (optional) |
| `source` | string | e.g. `tatoeba:12345`, `manual` |
| `license` | string | e.g. `CC-BY-2.0-FR` |
| `status` | enum | `active`, `retired` |

### 4.2 Learner data (private per user)

**`review_log`**: append-only, **the source of truth** for all learner progress.
| Field | Type | Notes |
|---|---|---|
| `review_id` | string | UUIDv7 (time-ordered), generated on device |
| `user_id` | string | |
| `item_id` | string | |
| `track` | enum | `receptive`, `productive` |
| `exercise_type` | enum | See Section 6 |
| `rating` | int | FSRS rating 1 to 4 (Again, Hard, Good, Easy) |
| `grade_source` | enum | `auto`, `self` |
| `response_ms` | int | |
| `answer_text` | string? | What the learner typed (for error analysis) |
| `deck_version` | int | Deck version at review time |
| `device_id` | string | |
| `reviewed_at` | datetime | Device clock, UTC |

**`activity_log`**: time per strand, including activities done outside the app.
| Field | Type | Notes |
|---|---|---|
| `activity_id` | string | UUIDv7 |
| `user_id` | string | |
| `strand` | enum | `input`, `output`, `language_focused`, `fluency` |
| `kind` | string | e.g. `srs_session`, `shadowing`, `podcast`, `reading`, `conversation` |
| `minutes` | number | |
| `source` | enum | `in_app`, `manual` |
| `logged_at` | datetime | |

**`placement_result`**: periodic vocabulary-size test results (Section 8).

**Derived (cached, never synced):** `track_state` per (`user_id`, `item_id`, `track`), holding FSRS stability, difficulty, due date, rung. Always rebuildable by replaying `review_log` in `reviewed_at` order.

### 4.3 `item_id` stability rule
Progress is keyed on `item_id`, so a typo fix must not reset anyone's progress.
- On **first** ingest of a row with no `item_id`, generate one (hash of `language` + normalised `sentence` + `cloze_target`, truncated, prefixed with language).
- The pipeline **writes the generated `item_id` back into the source CSV**.
- On later ingests, the `item_id` column is authoritative. Editing `sentence` or `translation` keeps the id.
- The hash is used only for duplicate detection, never to re-identify an existing row.
- Removing a row from the source sets `status = retired`. Never hard-delete items.

---

## 5. Scheduling: two tracks per item

Each item has **two independent FSRS memory tracks**:
- `receptive`: can the learner recognise and understand it?
- `productive`: can the learner produce it (type it, say it)?

Rationale: a correct multiple-choice answer is weak evidence of production ability. Mixing them in one FSRS card would make the scheduler overestimate what the learner can say.

Rules:
1. A new item starts with only the `receptive` track active.
2. The `productive` track activates once `receptive` stability ≥ `PRODUCTIVE_UNLOCK_DAYS` (default **3**, configurable).
3. Each track is scheduled independently by `ts-fsrs` using the default parameters initially. **[OPEN]** per-user parameter optimisation once a user has enough reviews (post-v1).
4. Desired retention default **0.90**, configurable per user.
5. All scheduling functions are pure: `(review_log for item+track, now) -> track_state`.

---

## 6. Exercise ladder and grading

### 6.1 Rungs
Exercise type is chosen from the track and its current stability. Thresholds are configurable constants in `packages/core`.

**Receptive track**
| Rung | `exercise_type` | Prompt | Response |
|---|---|---|---|
| R1 | `mc_meaning` | Target sentence with `cloze_target` highlighted, plus audio | Pick meaning from 4 options |
| R2 | `listen_mc` | Sentence audio only | Pick correct translation from 4 options |

**Productive track**
| Rung | `exercise_type` | Prompt | Response |
|---|---|---|---|
| P1 | `cloze_bank` | Sentence with gap + translation | Choose from word bank |
| P2 | `cloze_typed` | Sentence with gap + translation | Type the missing word |
| P3 | `dictation` | Sentence audio | Type the full sentence |
| P4 | `cloze_spoken` | Sentence with gap + translation | Say the answer aloud, then compare with native audio and self-grade |
| P5 | `translate_typed` | Translation only | Type the full target sentence |

Default rung selection by stability (S, in days):
- Receptive: S < 2 → R1, else R2
- Productive: S < 2 → P1, S < 7 → P2, S < 21 → P3 or P4 (alternate), S ≥ 21 → P5 or P4 (alternate)

On a failed review (rating 1), drop one rung for the next review of that track.

### 6.2 Grading → FSRS rating
| Exercise kind | Outcome | Rating |
|---|---|---|
| Multiple choice / word bank | Wrong | 1 Again |
| | Correct, slow (> `SLOW_MS`, default 8000) | 2 Hard |
| | Correct | 3 Good |
| | (Easy is never awarded for multiple choice) | |
| Typed (`cloze_typed`, `dictation`, `translate_typed`) | Wrong word(s) | 1 Again |
| | Correct letters, diacritic errors only | 2 Hard, with diacritic diff shown |
| | Exact match | 3 Good |
| | Exact match and fast (< `FAST_MS`, default 3000) | 4 Easy |
| Spoken (`cloze_spoken`) | Self-graded after hearing native audio | Learner picks 1 to 4 |

### 6.3 Typed answer normalisation
Implemented and unit tested in `packages/core/grading`:
1. Unicode NFC normalise both strings.
2. Case-insensitive, trim whitespace, collapse internal spaces, ignore trailing punctuation.
3. **Exact** = equal after step 2.
4. **Diacritic-only error** = equal after additionally NFD-decomposing and stripping combining marks.
5. For `dictation` and `translate_typed`, compare token by token; allow **[OPEN]** a small typo tolerance (e.g. one edit on words ≥ 6 letters) scored as Hard.
6. UI provides an **accent bar** with the language pack's special characters (e.g. á é í ó ú ñ ü ç), since phone keyboards are unreliable.

---

## 7. Session builder

Pure function in `packages/core`: `(track_states, items, settings, now) -> session_queue`.

1. **Due reviews first**, ordered by lowest current retrievability.
2. **New items** next, in `freq_rank` order within the current unlocked band, capped by `NEW_PER_DAY` (default 10).
3. **Interleave**: no two consecutive cards for the same item; mix exercise types.
4. **Session length** capped by `MAX_REVIEWS_PER_SESSION` (default 100); overflow carries forward.
5. Optional **shadowing block** (default 5 minutes) appended at the end (Section 9).
6. On session end, write one `activity_log` row with `strand = language_focused` (SRS) and a separate one for any shadowing (`strand = fluency`).

---

## 8. Progression and proficiency measurement

### 8.1 Frequency bands
- Items grouped into bands of **500 lemmas** by `freq_rank` (band 1 = ranks 1 to 500).
- The next band unlocks when **≥ 80%** of the current band's items have `productive` stability ≥ **21 days**. Both thresholds configurable.
- Grammar-pattern tags are assigned to bands so grammar arrives in step with vocabulary.

### 8.2 Vocabulary counts
Computed from `track_state`:
- **Receptive vocabulary** = lemmas with `receptive` stability ≥ 21 days
- **Productive vocabulary** = lemmas with `productive` stability ≥ 21 days

Display both. The productive number is the headline "speaking vocabulary".

### 8.3 Estimated CEFR band
- Map receptive vocabulary to an estimated band using a **per-language config table** (initial English-derived defaults, approximately: A1 < 1,500, A2 1,500 to 2,500, B1 2,500 to 3,250, B2 3,250 to 3,750, C1 3,750 to 4,500, C2 > 4,500 per Milton). **[OPEN]** tune per language.
- UI label must read **"Estimated band (vocabulary-based)"**. Never "Your level is B1".

### 8.4 Placement test
- Yes/no lexical test: real words sampled across frequency bands, mixed with pseudowords; score adjusted for pseudoword false alarms.
- Use an existing validated LexTALE-family test for the language **where its licence permits**; otherwise generate one from the frequency list plus pseudowords produced by letter substitution, then validate manually. **[OPEN]** per language.
- Run at onboarding (to set the starting band, marking earlier-band items as known-receptive) and offer every 90 days as an independent check on the app's estimate.

### 8.5 Can-do checkpoints
When a learner's estimated band changes, show the CEFR self-assessment descriptors for the next level as a checklist the learner completes. Store results. These are the only measure of real-world ability the app does not observe directly.

---

## 9. Speaking and pronunciation (v1)

1. **Sound-system module** per language pack: the language's sounds with minimal pairs, native audio, record-and-compare. Shown before band 1 starts.
2. **Shadowing**: play a sentence, learner repeats along with it. Transcript always visible. Adjustable playback speed (0.75x / 1.0x). Sentences drawn from items already in the learner's receptive set.
3. **Record and compare**: learner records themselves; UI plays their recording back-to-back with the native audio. No automatic scoring in v1.
4. Audio recording uses the browser MediaRecorder API; recordings stay on device unless the learner chooses to share one with the group (Section 10).

---

## 10. Group features (learning-supporting only)

- Shared decks, owned and maintained by the group.
- Group view: each member's due count today, strand balance this week, productive vocabulary. **No rankings.**
- **Flag card** button on every exercise: reason (`wrong translation`, `unnatural sentence`, `audio problem`, `other`) + comment. Flags go to the deck owner's review queue.
- **[OPEN]** optional: share a recording with the group for feedback.

---

## 11. Content pipeline

Python CLI: `pipeline <command> --lang <code>`.

```
ingest → normalise → validate → enrich → approve → publish
```

### 11.1 Ingest
- **CSV/TSV** with columns: `item_id` (optional), `sentence`, `translation`, `cloze_target`, `tags`, `source`, `license`.
- **Tatoeba** sentence pair exports (CC BY 2.0 FR).
- **Anki `.apkg`** import (Phase 9): map fields via an interactive field-mapping step.

### 11.2 Normalise
NFC normalisation, whitespace cleanup, smart-quote handling.

### 11.3 Validate (deterministic; rejects with a reason, never silently fixes)
- `cloze_target` occurs in `sentence` (exactly once, or row must specify offsets)
- No duplicate `item_id`; duplicate-content detection via hash
- Sentence length within bounds (configurable)
- Language detection: `sentence` is in the target language, `translation` in the base language (catches swapped columns)
- Required fields present; `license` present
- Output: `validation_report.csv` listing every rejected row and reason

### 11.4 Enrich
- Lemma and POS via spaCy or Stanza (whichever has the better model for the language; record the choice in `docs/decisions/`)
- `freq_rank` and `band` from the language's frequency list (verify the list's licence)
- **Distractors**, deterministic: same POS, similar frequency band, same deck, not a substring/inflection of the answer
- **Audio**: Piper TTS at import time, stored as files; one sentence clip and optionally one word clip. Verify each Piper voice's licence.

### 11.5 Approve
Simple web screen (deck owner only): rows that triggered warnings (not hard errors) shown for accept/edit/reject.

### 11.6 Publish
- Increment `deck_version`, upload items and audio to PocketBase.
- Upsert by `item_id`. Retire removed items. **Never touch `review_log`.**

---

## 12. Sync

- Client writes `review_log` and `activity_log` rows locally first (IndexedDB), with UUIDv7 ids.
- Background sync pushes unsent rows to PocketBase and pulls rows from the user's other devices since the last sync cursor.
- Merge = **set union by id**. No conflict resolution needed because logs are append-only.
- After pulling, rebuild affected `track_state` by replaying that item's log.
- Content sync: pull deck metadata, then items and audio for any `deck_version` newer than local. Audio cached for offline use.
- Must work fully offline after first content download.

---

## 13. Phases and acceptance criteria

### Phase 0: Decisions and scaffold
- Resolve: starting language **[OPEN]**, base language (assume English), hosting target.
- Monorepo scaffold, pinned and verified versions in `docs/VERSIONS.md`, lint/test tooling, CI running tests.
- **Done when:** empty app builds and deploys as an installable PWA; `packages/core` test suite runs in CI.

### Phase 1: Item schema and CSV pipeline (ingest, normalise, validate)
- **Done when:** a 200-row sample CSV imports; invalid rows produce a correct `validation_report.csv`; `item_id`s are written back to the source; re-import after editing a sentence preserves `item_id`.

### Phase 2: Scheduling core
- `ts-fsrs` wrapper, two-track model, replay-from-log, rung selection, grading, typed-answer normalisation.
- **Done when:** unit tests cover replay determinism (same log → same state), productive unlock, rung drop on failure, all grading rules in 6.2/6.3 including diacritic cases.

### Phase 3: Offline client, single user
- Session builder, R1, R2, P1, P2 exercise UIs, accent bar, IndexedDB storage, local `review_log`.
- **Done when:** one user can complete daily sessions fully offline for a week of simulated dates; state survives reload.

### Phase 4: Enrich stage
- Lemma/POS, frequency bands, distractors, Piper audio.
- **Done when:** a deck of ≥ 1,000 items publishes with audio and distractors; spot-check of 50 distractors shows no answer-equivalent options.

### Phase 5: Auth and sync
- PocketBase auth (invite-only), log sync, content sync.
- **Done when:** the same user on two devices, both offline, reviews different items, reconnects, and both devices converge to identical `track_state`.

### Phase 6: Speaking v1
- P3, P4, P5 exercises, sound-system module, shadowing, record and compare.
- **Done when:** all productive rungs reachable in normal use; shadowing logs `fluency` minutes.

### Phase 7: Progression and measurement
- Bands and unlock rule, vocabulary counts, estimated CEFR band, placement test, can-do checkpoints, strand dashboard, manual activity logging.
- **Done when:** placement test sets a starting band; dashboard shows receptive vs productive vocabulary and weekly strand balance.

### Phase 8: Group features
- Shared decks, group view, flag-card flow with approval queue.
- **Done when:** a flag raised by one member appears in the deck owner's queue and a fix republishes without resetting anyone's progress.

### Phase 9: Anki `.apkg` import
- **Done when:** a community `.apkg` deck imports through field mapping and the full validate/enrich/approve flow.

---

## 14. Post-v1 backlog (do not build in v1)
- Automatic pronunciation scoring: phoneme-level "goodness of pronunciation" via a wav2vec2 phoneme model. **Do not** use plain Whisper transcription for scoring; its language model corrects mispronunciations towards real words and hides the errors.
- Optional LLM validation stage between Enrich and Approve: flags suspect translations and unnatural sentences, never rewrites them.
- Per-user FSRS parameter optimisation.
- Translation-free image cards (Wyner style).
- Additional languages via language packs.
- Graded reader / listening input module (meaning-focused input strand).

---

## 15. Success metrics
- **Retention at target interval**: actual vs desired retention per track (FSRS calibration check).
- **Productive items mastered per week** (productive stability ≥ 21 days).
- **Strand balance**: share of weekly minutes per strand.
- **Placement test delta** every 90 days.
- Explicitly **not** metrics: streak length, daily active minutes on their own, XP.

---

## 16. Risks
| Risk | Mitigation |
|---|---|
| Bad content drilled into memory | Human-sourced sentences, validation, flag button, approve step |
| Scope creep into a full Duolingo clone | Non-goals list, phase gates |
| Group drop-off | Group view of due counts and strand balance; keep sessions short |
| App mistaken for a complete course | Strand dashboard makes non-SRS time visible; manual logging of outside input |
| Sync bugs corrupting progress | Append-only log as source of truth; state always rebuildable |
| Content licensing | `license` required per item; verify Tatoeba, frequency list, Piper voice licences |
| Maintenance burden on one person | Self-hosted single binary backend, minimal infrastructure |

---

## 17. Open decisions summary
1. Starting language
2. Hosting target (home server vs VPS)
3. Typo tolerance rule for long typed answers
4. Per-language CEFR band thresholds
5. Placement test source per language (licensed LexTALE-family vs generated)
6. Recording sharing in group features