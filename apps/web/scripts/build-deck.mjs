// Copies published decks into static/ for the client (ADR 0007, ADR 0008).
//
// Source, per language: content/<lang>/publish/deck.json (written by `pipeline publish`). A
// language with no published deck yet falls back to its staged items
// (content/<lang>/build/items.jsonl) as deck_version 0, without audio.
//
// Until the client syncs content from PocketBase (Phase 5), the deck ships with the app: the
// service worker precaches the JSON, and caches audio clips at runtime as they are fetched.
// Output (gitignored):
//   static/decks/index.json            [{ deck_id, name, language, deck_version, content_hash, url, items }]
//   static/decks/<deck_id>.json         the deck, plus audio_base when it has audio
//   static/audio/<deck_id>/<audio_ref>  the clips active items reference
import { createHash } from 'node:crypto';
import {
  copyFileSync,
  existsSync,
  mkdirSync,
  readdirSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const contentDir = resolve(here, '../../../content');
const decksOut = resolve(here, '../static/decks');
const audioOut = resolve(here, '../static/audio');

/** Minimal reader for the top-level `key = "value"` lines of deck.toml. */
function readDeckToml(path) {
  const out = {};
  for (const line of readFileSync(path, 'utf8').split('\n')) {
    if (line.trim().startsWith('[')) break; // stop at the first table
    const m = /^\s*([A-Za-z_]+)\s*=\s*"([^"]*)"/.exec(line);
    if (m) out[m[1]] = m[2];
  }
  return out;
}

function loadDeck(lang) {
  const published = join(contentDir, lang, 'publish', 'deck.json');
  if (existsSync(published)) {
    const deck = JSON.parse(readFileSync(published, 'utf8'));
    delete deck.item_versions; // for sync (Phase 5); the client does not need it yet
    return deck;
  }
  const staged = join(contentDir, lang, 'build', 'items.jsonl');
  const toml = join(contentDir, lang, 'deck.toml');
  if (!existsSync(staged) || !existsSync(toml)) return null;
  const raw = readFileSync(staged);
  const meta = readDeckToml(toml);
  return {
    deck_id: meta.deck_id,
    name: meta.name,
    language: meta.language,
    deck_version: 0,
    content_hash: createHash('sha256').update(raw).digest('hex').slice(0, 16),
    credits: [],
    items: raw
      .toString('utf8')
      .split('\n')
      .filter((line) => line.trim())
      .map((line) => ({ ...JSON.parse(line), audio_ref: null })),
  };
}

rmSync(decksOut, { recursive: true, force: true });
rmSync(audioOut, { recursive: true, force: true });
mkdirSync(decksOut, { recursive: true });
const index = [];
for (const lang of readdirSync(contentDir).sort()) {
  const deck = loadDeck(lang);
  if (!deck) continue;

  let clips = 0;
  for (const item of deck.items) {
    if (item.status !== 'active' || !item.audio_ref) continue;
    const from = join(contentDir, lang, 'audio', item.audio_ref);
    if (!existsSync(from)) throw new Error(`${deck.deck_id}: missing clip ${from}`);
    const to = join(audioOut, deck.deck_id, item.audio_ref);
    mkdirSync(dirname(to), { recursive: true });
    copyFileSync(from, to);
    clips += 1;
  }
  if (clips > 0) deck.audio_base = `/audio/${deck.deck_id}/`;

  const file = `${deck.deck_id}.json`;
  writeFileSync(join(decksOut, file), JSON.stringify(deck));
  index.push({
    deck_id: deck.deck_id,
    name: deck.name,
    language: deck.language,
    deck_version: deck.deck_version,
    content_hash: deck.content_hash,
    url: `/decks/${file}`,
    items: deck.items.length,
  });
  console.log(
    `deck ${deck.deck_id} v${deck.deck_version}: ${deck.items.length} items, ${clips} clips (${deck.content_hash})`,
  );
}
writeFileSync(join(decksOut, 'index.json'), JSON.stringify(index));
