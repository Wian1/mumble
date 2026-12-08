/// <reference path="../pb_data/types.d.ts" />
// Content collections written by `pipeline publish` (PLAN.md Sections 4.1 and 11.6, ADR 0008).
//
// Field names match the plan exactly. Two additions, both for content sync (Section 12):
// - item.deck_version: the deck version in which the item last changed, so a client can pull
//   "items newer than the version I have".
// - item.audio: the clip itself (audio_ref keeps its stable name).
//
// All API rules are null (superusers only) until accounts and learner read rules arrive in
// Phase 5. Learner collections (review_log, activity_log, ...) are not created here.
migrate(
  (app) => {
    const deck = new Collection({
      type: 'base',
      name: 'deck',
      listRule: null,
      viewRule: null,
      createRule: null,
      updateRule: null,
      deleteRule: null,
      fields: [
        { type: 'text', name: 'deck_id', required: true, max: 64, pattern: '^[a-z0-9-]+$' },
        { type: 'text', name: 'name', required: true, max: 200 },
        { type: 'text', name: 'language', required: true, max: 35 },
        { type: 'text', name: 'base_language', required: true, max: 35 },
        { type: 'number', name: 'deck_version', required: true, min: 1, onlyInt: true },
        { type: 'date', name: 'published_at', required: true },
        { type: 'text', name: 'content_hash', max: 64 },
        { type: 'json', name: 'credits', maxSize: 20000 },
        { type: 'autodate', name: 'created', onCreate: true, onUpdate: false },
        { type: 'autodate', name: 'updated', onCreate: true, onUpdate: true },
      ],
      indexes: ['CREATE UNIQUE INDEX idx_deck_deck_id ON deck (deck_id)'],
    });
    app.save(deck);

    const item = new Collection({
      type: 'base',
      name: 'item',
      listRule: null,
      viewRule: null,
      createRule: null,
      updateRule: null,
      deleteRule: null,
      fields: [
        { type: 'text', name: 'item_id', required: true, max: 64 },
        { type: 'text', name: 'deck_id', required: true, max: 64 },
        { type: 'text', name: 'sentence', required: true, max: 1000 },
        { type: 'text', name: 'translation', required: true, max: 1000 },
        { type: 'text', name: 'cloze_target', required: true, max: 200 },
        { type: 'number', name: 'cloze_start', min: 0, onlyInt: true },
        { type: 'number', name: 'cloze_end', min: 0, onlyInt: true },
        { type: 'text', name: 'lemma', max: 200 },
        { type: 'text', name: 'pos', max: 16 },
        // 0 means unknown: PocketBase number fields have no null.
        { type: 'number', name: 'freq_rank', min: 0, onlyInt: true },
        { type: 'number', name: 'band', min: 0, onlyInt: true },
        { type: 'json', name: 'tags', maxSize: 5000 },
        { type: 'json', name: 'distractors', maxSize: 5000 },
        { type: 'text', name: 'audio_ref', max: 64 },
        { type: 'text', name: 'audio_word_ref', max: 64 },
        {
          type: 'file',
          name: 'audio',
          maxSelect: 1,
          maxSize: 2 * 1024 * 1024,
          mimeTypes: ['audio/mpeg'],
        },
        { type: 'text', name: 'source', required: true, max: 200 },
        { type: 'text', name: 'license', required: true, max: 64 },
        {
          type: 'select',
          name: 'status',
          required: true,
          maxSelect: 1,
          values: ['active', 'retired'],
        },
        { type: 'number', name: 'deck_version', required: true, min: 1, onlyInt: true },
        { type: 'autodate', name: 'created', onCreate: true, onUpdate: false },
        { type: 'autodate', name: 'updated', onCreate: true, onUpdate: true },
      ],
      indexes: [
        'CREATE UNIQUE INDEX idx_item_item_id ON item (item_id)',
        'CREATE INDEX idx_item_deck_version ON item (deck_id, deck_version)',
      ],
    });
    app.save(item);
  },
  (app) => {
    for (const name of ['item', 'deck']) {
      app.delete(app.findCollectionByNameOrId(name));
    }
  },
);
