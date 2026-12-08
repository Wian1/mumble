# Mumble

Spaced-repetition language trainer for a small group. See [PLAN.md](PLAN.md) for the full design,
[docs/VERSIONS.md](docs/VERSIONS.md) for pinned versions and [docs/decisions/](docs/decisions/) for
resolved open questions.

## Layout

| Path                | What                                                      |
| ------------------- | --------------------------------------------------------- |
| `apps/web`          | SvelteKit PWA (static, offline-first)                     |
| `packages/core`     | Pure TypeScript logic: scheduling, grading, sessions      |
| `pipeline`          | Python content pipeline CLI (`pipeline <cmd> --lang fr`)  |
| `server/pocketbase` | PocketBase migrations, hooks, and a pinned-binary fetcher |
| `content/<lang>`    | Source CSVs, frequency lists, published deck builds       |
| `deploy`            | VPS deploy script, systemd unit, setup notes              |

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

Deploying: see [deploy/README.md](deploy/README.md).
