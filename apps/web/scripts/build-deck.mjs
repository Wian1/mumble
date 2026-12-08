// Copies staged decks (content/<lang>/build/items.jsonl) into static/decks/ for the client.
//
// Until publish to PocketBase lands (Phase 4/5), the deck ships with the app as a static file
// that the service worker precaches, so it is available offline after the first visit.
// Output (gitignored):
//   static/decks/index.json           [{ deck_id, name, language, content_hash, url, items }]
//   static/decks/<deck_id>.json        { deck_id, name, language, content_hash, items: Item[] }
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const contentDir = resolve(here, '../../../content');
const outDir = resolve(here, '../static/decks');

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

rmSync(outDir, { recursive: true, force: true });
mkdirSync(outDir, { recursive: true });
const index = [];
for (const lang of readdirSync(contentDir).sort()) {
  const itemsPath = join(contentDir, lang, 'build', 'items.jsonl');
  const tomlPath = join(contentDir, lang, 'deck.toml');
  if (!existsSync(itemsPath) || !existsSync(tomlPath)) continue;
  const raw = readFileSync(itemsPath);
  const items = raw
    .toString('utf8')
    .split('\n')
    .filter((line) => line.trim())
    .map((line) => JSON.parse(line));
  const meta = readDeckToml(tomlPath);
  const deck = {
    deck_id: meta.deck_id,
    name: meta.name,
    language: meta.language,
    content_hash: createHash('sha256').update(raw).digest('hex').slice(0, 16),
    items,
  };
  const file = `${deck.deck_id}.json`;
  writeFileSync(join(outDir, file), JSON.stringify(deck));
  index.push({
    deck_id: deck.deck_id,
    name: deck.name,
    language: deck.language,
    content_hash: deck.content_hash,
    url: `/decks/${file}`,
    items: items.length,
  });
  console.log(`deck ${deck.deck_id}: ${items.length} items (${deck.content_hash})`);
}
writeFileSync(join(outDir, 'index.json'), JSON.stringify(index));
