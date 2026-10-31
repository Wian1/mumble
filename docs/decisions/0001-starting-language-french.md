# 0001: Starting language is French, base language English

- Status: accepted (2026-10-31)
- Resolves: PLAN.md Section 13 Phase 0 [OPEN] "starting language"; Section 17 item 1

## Decision

The first deck teaches **French (`fr`)** to learners whose base language is **English (`en`)**.

## Consequences

- Accent bar (Section 6.3): `à â æ ç é è ê ë î ï ô œ ù û ü ÿ` plus uppercase forms and `« »`.
- Diacritic-only errors (Section 6.2) will be common in French, so the Hard-with-diff path will see
  heavy use and needs good test coverage in Phase 2.
- Elision and apostrophes (`l'homme`, `j'ai`) and typographic spacing before `? ! : ;` need
  handling in normalisation (Phase 1) and token comparison (Phase 2). Smart quotes (`’`) and
  narrow no-break spaces (U+202F) are both common in French sources.
- Enrich (Phase 4) will compare spaCy `fr_core_news_*` against Stanza `fr`; Tatoeba has a large
  fra–eng sentence pair set (CC BY 2.0 FR).
- CEFR thresholds (Section 8.3) stay at the English-derived defaults until tuned (still [OPEN]).
