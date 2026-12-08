# 0003: Phase 0 gate, language-detection severity, Tatoeba attribution

- Status: accepted (2026-12-08)
- Resolves: Phase 0 "deploys" acceptance criterion; Phase 1 inputs to Section 11.3 and 11.1

## Decisions

### Phase 0 gate

- The "deploys as an installable PWA" criterion is satisfied by the local single-binary run in
  `deploy/README.md` ("Run the same setup locally"). A real VPS deploy waits until a provider is
  chosen (ADR 0002); it is not a blocker for Phase 1.
- Phase 0 reviewed and accepted by the project owner.

### Language detection is a warning, not a rejection

Section 11.3 lists language detection under validate. Detectors are unreliable on short sentences
(`Oui.`, `D'accord !`), so a mismatch (sentence not detected as the target language, or translation
not detected as the base language) is recorded as a **warning** and routed to the approve step
(Section 11.5). It never rejects a row on its own. The detector library is chosen and pinned in
Phase 1 and recorded in `docs/VERSIONS.md`.

### Tatoeba attribution format

Tatoeba pairs are two sentences, each with its own id and author, both CC BY 2.0 FR.

- `source` = `tatoeba:<target_sentence_id>:<translation_sentence_id>`, e.g. `tatoeba:12345:67890`.
  Both ids are kept so each sentence page (`https://tatoeba.org/en/sentences/show/<id>`) can be
  linked for attribution and so a re-import can find the exact pair again.
- `license` = `CC-BY-2.0-FR`.
- Manually written rows use `source = manual` and must still state a `license`.
