# Pinned versions

All npm dependencies are pinned exactly (`save-exact=true` in `.npmrc`), Python dev tools are pinned
in `pipeline/pyproject.toml`, and PocketBase is pinned in `server/pocketbase/fetch.sh`. Versions were
resolved from the registries on 2026-10-31 and checked against each package's own declared
`engines` and `peerDependencies`.

Rule used: take the current stable release unless a peer constraint or engine requirement elsewhere
in the stack rules it out. Where the newest major was excluded, the reason is listed.

## Runtimes

| Component | Pin                                    | Reason                                                                                                  |
| --------- | -------------------------------------- | ------------------------------------------------------------------------------------------------------- |
| Node.js   | 22 LTS (`.nvmrc`), engines `>=22.12.0` | Vite 8 and Vitest 5 need `>=22.12`. Node 24 is **not** required because ts-fsrs is held at 5.x (below). |
| Python    | 3.13 (CI), `>=3.12,<3.14`              | Upper bound held until spaCy/Stanza wheels are confirmed for 3.14 in Phase 4.                           |

## Client (`apps/web`)

| Package                        | Pin    | Reason                                                                                                                                                                      |
| ------------------------------ | ------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `@sveltejs/kit`                | 2.70.3 | **Not 3.x.** `@vite-pwa/sveltekit` 1.1.0 (latest) declares peer `@sveltejs/kit ^1.3.1 \|\| ^2.0.1`. Kit 3.0.0 is one month old. Revisit when the PWA plugin supports Kit 3. |
| `svelte`                       | 5.57.3 | Latest. Satisfies Kit 2 peer `^5`.                                                                                                                                          |
| `vite`                         | 8.3.5  | Latest. Kit 2.70 accepts `^8.0.0`.                                                                                                                                          |
| `@sveltejs/vite-plugin-svelte` | 7.3.1  | Latest. Required for Vite 8, accepted by Kit 2.70.                                                                                                                          |
| `@sveltejs/adapter-static`     | 3.0.10 | Latest 3.x. 4.x requires Kit 3.                                                                                                                                             |
| `@vite-pwa/sveltekit`          | 1.1.0  | Latest. Pulls `vite-plugin-pwa ^1.2.0`.                                                                                                                                     |
| `vite-plugin-pwa`              | 1.3.0  | Pinned explicitly: 1.3.0 is the first 1.x that accepts Vite 8 as a peer (1.2.0 stops at Vite 7). 2.0.0 is outside the range `@vite-pwa/sveltekit` accepts.                  |
| `svelte-check`                 | 4.7.7  | Latest. Peer `typescript ^5 \|\| ^6`.                                                                                                                                       |
| `dexie`                        | 4.4.7  | Latest. IndexedDB wrapper for local storage (ADR 0007). Installed 2026-12-08.                                                                                               |
| `vitest`                       | 5.0.5  | Same pin as core. Runs the storage tests in Node.                                                                                                                           |
| `fake-indexeddb`               | 6.2.8  | Dev only: IndexedDB for those tests. **Not 6.2.9**, which was four days old on 2026-12-08.                                                                                  |

## Core (`packages/core`)

| Package      | Pin   | Reason                                                                                                                                                                                                |
| ------------ | ----- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `typescript` | 6.0.3 | **Not 7.x.** svelte-check (`^5 \|\| ^6`), typescript-eslint (`<6.1.0`) and Kit 3 (`^6`) all exclude 7. Used repo-wide so editors agree.                                                               |
| `vitest`     | 5.0.5 | Latest. Engines `^22.12 \|\| ^24`. Peer `vite ^6 \|\| ^7 \|\| ^8`.                                                                                                                                    |
| `ts-fsrs`    | 5.4.2 | **Not 6.0.0.** 6.0.0 declares `engines.node >=24` and was published 2026-10-28. 5.4.2 supports Node `>=20`. Installed 2026-12-08 as a runtime dependency of core. Default parameters used: see below. |

### FSRS parameters in use (ts-fsrs 5.4.2 defaults)

Everything is the library default except `request_retention`, which comes from the user's
`DESIRED_RETENTION` setting (default 0.9). Recorded so a library upgrade that changes defaults is
noticed: it would change every learner's schedule.

| Parameter           | Value                                                                                                                                                                   |
| ------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| algorithm           | FSRS-6 (21 weights)                                                                                                                                                     |
| `w`                 | `[0.212, 1.2931, 2.3065, 8.2956, 6.4133, 0.8334, 3.0194, 0.001, 1.8722, 0.1666, 0.796, 1.4835, 0.0614, 0.2629, 1.6483, 0.6014, 1.8729, 0.5425, 0.0912, 0.0658, 0.1542]` |
| `request_retention` | 0.9 (from settings)                                                                                                                                                     |
| `maximum_interval`  | 36500 days                                                                                                                                                              |
| `enable_fuzz`       | false (also set explicitly: replay must be exactly reproducible)                                                                                                        |
| `enable_short_term` | true                                                                                                                                                                    |
| `learning_steps`    | `1m`, `10m`                                                                                                                                                             |
| `relearning_steps`  | `10m`                                                                                                                                                                   |

## Tooling (repo root)

| Package                  | Pin     | Reason                                                   |
| ------------------------ | ------- | -------------------------------------------------------- |
| `eslint`                 | 10.13.0 | 10.14.0 was one day old; 10.13.0 is the previous stable. |
| `@eslint/js`             | 10.0.1  | Matches ESLint 10.                                       |
| `typescript-eslint`      | 8.72.1  | Latest. Peers `eslint ^10`, `typescript <6.1.0`.         |
| `eslint-plugin-svelte`   | 3.23.1  | Latest. Peer `eslint ^10`, `svelte ^5`.                  |
| `globals`                | 17.13.0 | Latest.                                                  |
| `prettier`               | 3.9.10  | Latest.                                                  |
| `prettier-plugin-svelte` | 4.1.1   | Latest. Peer `prettier ^3`, `svelte ^5`.                 |

## Pipeline (`pipeline/`)

| Package           | Pin                         | Reason                                                                                                                           |
| ----------------- | --------------------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| `py3langid`       | 0.4.0                       | Latest (2026-09-02). Language detection for validate warnings (ADR 0004). BSD-3-Clause; supports Python `>=3.10`.                |
| `numpy`           | not pinned (resolved 2.5.5) | Transitive via `py3langid` (`numpy>=2.0.0`). 2.5.5 supports Python `>=3.12`. Pin it if a numpy release ever breaks the detector. |
| `pytest`          | 9.2.0                       | Latest.                                                                                                                          |
| `ruff`            | 0.17.3                      | Latest.                                                                                                                          |
| `spacy`           | 3.8.18                      | Enrich extra (ADR 0008). **Not 3.8.20**: yanked on PyPI ("incomplete due to size limit"), with no Windows wheel.                 |
| `fr_core_news_md` | 3.8.0                       | spaCy French pipeline, installed from its GitHub release wheel. Model licence LGPL-LR (used, not distributed).                   |
| `piper-tts`       | 1.8.0                       | Enrich extra. **Not 1.9.0**: five days old on 2026-12-08, and it renames the import to `piper_tts`. GPL-3.0 (tool only).         |
| `onnxruntime`     | 1.32.0                      | Enrich extra. Piper's inference runtime; latest.                                                                                 |
| `av`              | 19.0.2                      | Enrich extra. PyAV with bundled FFmpeg (libmp3lame) for MP3 encoding, so no system ffmpeg is needed. BSD-3-Clause.               |

### Enrich data (not packages; fetched into `pipeline/cache/`, gitignored)

| Data        | Version / file                             | SHA-256 (first 16) | Licence      |
| ----------- | ------------------------------------------ | ------------------ | ------------ |
| Lexique     | 4.15, `Lexique415.zip` from lexique.org    | `4919964adc4e45ef` | CC BY-SA 4.0 |
| Piper voice | `fr_FR-siwis-medium.onnx` (+ `.onnx.json`) | `b1d946fd68d03471` | CC BY 4.0    |

## Backend

| Component  | Pin    | Reason                                                                                          |
| ---------- | ------ | ----------------------------------------------------------------------------------------------- |
| PocketBase | 0.40.6 | Latest stable (2026-10-23). `fetch.sh` verifies the SHA-256 from the release's `checksums.txt`. |

## Known issues

- **npm 11.4.2 on Windows skipped `@rolldown/binding-win32-x64-msvc`** (Vite 8's native bundler)
  even though it is in the lockfile. Symptom: `vitest`/`vite build` fail with "Cannot find native
  binding". Workaround used locally: `npm pack @rolldown/binding-win32-x64-msvc@<version>` and
  extract it into `node_modules/@rolldown/binding-win32-x64-msvc`. Linux is not affected: the
  first CI run (2026-12-08) installed the binding and built cleanly.
- `npm audit` reports moderate/low advisories in **dev-only** transitive dependencies (cookie, glob,
  minimatch, deepmerge via build tooling). `npm audit --omit=dev` is clean. Revisit on upgrades.
