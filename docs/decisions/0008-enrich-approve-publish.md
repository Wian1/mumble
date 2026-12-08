# 0008: Enrich, approve and publish (Phase 4)

- Status: accepted (2026-12-08)
- Refines: PLAN.md Sections 4.1, 8.1, 11.4 to 11.6 and 12. Choices marked _(owner)_ were made by
  the project owner; the rest follow from them.

## Tools and data

| What                | Choice                                              | Licence                                          |
| ------------------- | --------------------------------------------------- | ------------------------------------------------ |
| POS of the cloze    | spaCy 3.8.18 with `fr_core_news_md` 3.8.0 _(owner)_ | MIT library; model LGPL-LR (not distributed)     |
| Lemma and frequency | Lexique 4.15 (New, Pallier et al.) _(owner)_        | CC BY-SA 4.0                                     |
| Sentence audio      | Piper 1.8.0, voice `fr_FR-siwis-medium`             | GPL-3.0 tool; voice CC BY 4.0 (SIWIS, Hi-Fi TTS) |
| MP3 encoding        | PyAV 19.0.2 (bundled FFmpeg, libmp3lame)            | BSD-3-Clause                                     |

- **spaCy over Stanza.** Stanza's published lemma accuracy is higher (about 98% against 91%), but
  it needs PyTorch, which is heavy for this machine. spaCy only tags the part of speech here: the
  lemma comes from Lexique (below), which closes most of the gap for single cloze words.
- **Lexique 4.15** is the only French list with lemma-plus-category frequencies. Its licence is
  share-alike, so the derived `freq_rank` and `band` values are CC BY-SA 4.0. The app's credits page
  and the published deck say so.
- **Voice.** `fr_FR-siwis-medium` has a fully CC BY chain (SIWIS dataset; fine-tuned from Hi-Fi
  TTS reader 92). The `-low` French voices descend from a non-commercial base voice, and
  `fr_FR-tom-medium`'s licence is unclear; both are avoided. Generated audio is not covered by
  Piper's GPL.
- spaCy, Piper, ONNX Runtime and PyAV are an optional `enrich` extra. CI and the tests do not need
  them: the tests use a fake tagger, synthesizer and encoder.

## Enrich

**Word classes.** Lexique's `cgram` tags and spaCy's Universal POS map onto shared _families_
(VER, NOM, ADJ, ADV, PRE, CON, PRO, DET, NUM, INTJ). `VER` and `AUX` are one family, so `être` the
auxiliary and `être` the verb share a frequency and a rank. `item.pos` stores the UPOS tag.

**Lemma.** Lexique's most frequent reading of the cloze form within its family. Otherwise the
tagger's lemma, silently if Lexique knows it in that family (spaCy reads `du` as the preposition
`de`), with a warning if not.

**Tagger cross-check.** Short sentences fool the tagger: `rire` as a pronoun in "Il me fait rire",
`penses` as a noun, lower-case words like `attrapé` as proper nouns. If Lexique has no reading of
the form in the tagged family but has others, its most frequent reading is used (an `info` note,
no decision needed). A capitalised word tagged PROPN is left alone: it may be a real name, and it
gets a warning.

**Frequency correction.** In Lexique 4.15 the per-category frequencies of some very common
spellings add up to far less than the spelling's own frequency: `la` has 67 of 14,962 per million
assigned, `les`, `des`, `qu'`, `ma`, `ceux` and others similar. Taken at face value the article
`la` would rank about 1,500th. Where categories fall short, each is scaled up in proportion to its
assigned share, and lemma frequencies are summed from the corrected forms. Known limitation: a
skewed split stays skewed (`les` is mostly assigned to the pronoun, so the article ranks 296th,
still band 1).

**Rank and band.** `freq_rank` is the rank of (lemma, family) over all of Lexique, 1 = most
frequent. If the lemma is not in that family, its best rank in any family is used (note). `band =
(freq_rank - 1) // band_size + 1` with `band_size = 500` (Section 8.1). No rank: no band.

**Whole words.** The cloze must be a whole word. Two signals, either flags it: the tagger's token
under the span differs from the cloze, or a French boundary rule fails (the cloze is joined by a
hyphen to anything but a clitic or particle such as `-ce`, `-moi`, `-là`, `-même`, or follows an
apostrophe that is not an elision such as `l'`, `qu'`, `jusqu'`). This caught 12 bootstrap items
like `un` in `quelqu'un`, `hui` in `aujourd'hui` and `end` in `week-end`.

**Distractors** (P1 word bank; Section 11.4 rule):

- Candidates are the cloze words of the deck's other active items. Items whose cloze is a fragment
  or an unknown word are never offered.
- Rejected: a different family; the answer's lemma, by the tagger or by Lexique (`était` for
  `est`); a word that contains or is contained in the answer after folding case and diacritics
  (`a`/`à`, `le`/`les`; the client applies the same test); an elision mismatch (`l'` vs `la`).
- Ordered by band distance (within ±1 band first, then widening to the nearest bands, so small
  classes like numbers and conjunctions still get enough), then by how many agreement features
  match (person, number, tense, mood, verb form, gender, pronoun type), then by rank distance, then
  alphabetically. Deterministic.
- 4 stored per item (`distractor_count`); the word bank shows 3. Capitalised like the answer.
- "Answer-equivalent" is judged with the translation in view, as the word bank shows it: "Ce
  n'est pas pour **nous**" fits grammatically, but not "That's not for you".

**Audio.**

- One MP3 clip per active sentence, 48 kbps mono at Piper's 22,050 Hz.
- Piper samples noise, so clips are not reproducible byte for byte. Each clip is named
  `sha256(voice | length_scale | sentence)[:16].mp3` and generated only if missing. An edited
  sentence gets a new clip; an unchanged one keeps its clip and its learners' cached copy.
- Clips are committed in `content/<lang>/audio/` (about 14 MB for 1,500 items), so any checkout
  can build and deploy the app.
- Word clips (`audio_word_ref`) are not generated: TTS of isolated words is poor, and the plan
  makes them optional.
- **Audio is a separate step from enrich.** On Windows, with the Lexique index (about 400,000
  Python objects) still alive, Piper's ONNX Runtime threads stopped running in parallel: 2.7 s
  per clip instead of 0.16 s. The cause is not understood, but the effect is reproducible, and
  freeing the lexicon first fixes it. `enrich.generate_audio` needs only the enriched file.

## Approve _(owner: file now, web screen in Phase 5)_

- `pipeline approve` writes `content/<lang>/review.csv` with one row per item that has a
  _warning_ from validate or enrich. Each row has a `decision` of `accept`, `edit` or `reject`,
  editable `lemma`, `pos` and `distractors`, and a `note`.
- A decision survives re-runs while the item's warnings are unchanged; if they change, it is
  cleared.
- Text fixes (sentence, cloze) belong in the source CSV.
- `info` findings need no decision.
- The owner-only web screen (Section 11.5) needs accounts and moves to Phase 5.

## Publish _(owner: PocketBase and static)_

**Gates.** Publish refuses while any flagged item is undecided, the review file is stale, enrich
reported an error, or an active item lacks its clip or has fewer than 3 distractors (Section 4.1).
"Accept" does not override the distractor minimum: edit the distractors or reject the item.

**Output.**

- `content/<lang>/publish/deck.json` (committed): `deck_version`, `published_at`,
  `content_hash`, credits, `item_versions` and every item. It is what the app ships until content
  sync (Phase 5), and it is the publish history.
- With `--pocketbase URL`, the same data goes to the collections `deck` and `item`, with the clip
  as a file field. Credentials come from `MUMBLE_PB_EMAIL` and `MUMBLE_PB_PASSWORD`.

**Versions.**

- `deck_version` increments only when published content changes, so re-running publish changes
  nothing. Section 4.1 says "increments on every publish"; an unchanged re-publish is treated as
  no publish.
- `item_versions[item_id]` is the version in which an item last changed. This is an addition:
  Section 12's "items for any `deck_version` newer than local" needs it per item. In PocketBase it
  is the item's `deck_version` field.

**Retiring, never deleting.** An item published before and now missing or rejected is published
again as `retired`. Items are upserted by `item_id`. Unchanged items (same item version) are not
re-sent.

**PocketBase details.**

- Collections are created by `server/pocketbase/pb_migrations/1796720000_content_collections.js`.
- All API rules are superuser-only until Phase 5 defines learner read access.
- Number fields have no null, so an unknown `freq_rank`/`band` is stored as 0.
- The publish client can only write `deck` and `item`; it has no code path to `review_log`.

## Client

- The app ships `publish/deck.json`, with `deck_version`, credits and `audio_base`, and records
  the installed `deck_version` on every review. Until Phase 4 this was always 0 (ADR 0007).
- **Clips are cached, not precached.** Precaching would add about 14 MB to the first visit. The
  service worker caches each clip at runtime (CacheFirst, range requests served from the cache).
  A session prefetches its own cards' clips when it starts, so it keeps its audio if the
  connection drops.
- If a clip cannot play, speech synthesis reads the sentence instead (ADR 0007).
- R2 (`listen_mc`) is available when the deck has clips or the device has a French voice.
- A credits page lists every source and licence, as all of them require attribution.
