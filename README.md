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

Deploying: see [deploy/README.md](deploy/README.md).
