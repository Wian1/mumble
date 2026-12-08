# Mumble

Spaced-repetition language trainer for a small group. See [PLAN.md](PLAN.md) for the full design,
[docs/VERSIONS.md](docs/VERSIONS.md) for pinned versions and [docs/decisions/](docs/decisions/) for
resolved open questions.

## Layout

| Path                | What                                                       |
| ------------------- | ---------------------------------------------------------- |
| `apps/web`          | SvelteKit PWA (static, offline-first)                      |
| `packages/core`     | Pure TypeScript logic: scheduling, grading, sessions       |
| `pipeline`          | Python content pipeline CLI (`pipeline <cmd> --lang fr`)   |
| `server/pocketbase` | PocketBase migrations, hooks, and a pinned-binary fetcher  |
| `content/<lang>`    | Source CSVs, staged/enriched builds, audio, published deck |
| `deploy`            | VPS deploy script, systemd unit, setup notes               |

## Develop

Requires Node 22+ and Python 3.12 or 3.13.

```bash
npm install
npm test            # packages/core unit tests
npm run dev -w @mumble/web
npm run lint && npm run check
npm run build

cd pipeline
python -m venv .venv && .venv/Scripts/pip install -e ".[dev]"   # bin/ on macOS/Linux
.venv/Scripts/pytest
```

## Content pipeline

Sources live in `content/<lang>/sources/*.csv|*.tsv` with the columns `item_id` (optional),
`sentence`, `translation`, `cloze_target`, `tags` (`;`-separated), `source`, `license`, and
optionally `cloze_start`/`cloze_end`. Deck settings are in `content/<lang>/deck.toml`. Rules:
[ADR 0004](docs/decisions/0004-phase-1-pipeline-rules.md).

```bash
pipeline validate --lang fr        # dry run: writes content/fr/build/validation_report.csv
pipeline ingest --lang fr          # also writes item_ids back to sources, stages items.jsonl
pipeline import-tatoeba --lang fr --pairs fra-eng.tsv   # then fill in cloze_target by hand
```

### Enrich, approve, publish

Rules: [ADR 0008](docs/decisions/0008-enrich-approve-publish.md). One-time setup (about 300 MB):

```bash
cd pipeline
.venv/Scripts/pip install -e ".[dev,enrich]"
.venv/Scripts/pip install https://github.com/explosion/spacy-models/releases/download/fr_core_news_md-3.8.0/fr_core_news_md-3.8.0-py3-none-any.whl
mkdir -p cache/voices        # gitignored; checksums in docs/VERSIONS.md
curl -L -o cache/Lexique415.zip https://www.lexique.org/databases/Lexique/Lexique415.zip
unzip -j cache/Lexique415.zip "Lexique 415/Lexique4.15.txt" -d cache
for f in fr_FR-siwis-medium.onnx fr_FR-siwis-medium.onnx.json MODEL_CARD; do
  curl -L -o cache/voices/$f https://huggingface.co/rhasspy/piper-voices/resolve/main/fr/fr_FR/siwis/medium/$f
done
```

Then, after `ingest`:

```bash
pipeline enrich --lang fr       # lemma, POS, band, distractors; then any missing audio clips
pipeline approve --lang fr      # writes content/fr/review.csv: decide every flagged row
pipeline publish --lang fr      # writes content/fr/publish/deck.json (what the app ships)
pipeline spot-check --lang fr   # 50-item distractor sample for a human check

# also upload to PocketBase (collections from server/pocketbase/pb_migrations):
MUMBLE_PB_EMAIL=... MUMBLE_PB_PASSWORD=... pipeline publish --lang fr --pocketbase http://127.0.0.1:8090
```

Deploying: see [deploy/README.md](deploy/README.md).
