# Cold Steel III official localization and optional machine translation

**Status:** Owner approved, 2026-12-09  
**Authority:** [#17 acceptance comment](https://github.com/KventinDorvardJP/project-shizuru/issues/17#issuecomment-7550447415)  
**Research basis:** [#16 acceptance](https://github.com/KventinDorvardJP/project-shizuru/issues/16#issuecomment-7547968255), [#17 report](../investigations/cs3-correspondence/README.md) and [execution follow-up](../investigations/cs3-correspondence/execution-followup.md)

## Decision

- Cold Steel III official localization retrieval is local-first, using a build-qualified metadata-only index that references the original installed Japanese and English resources. The reader resolves only the requested page from read-only English resources. It does not execute the English VM or persist an extracted dialogue corpus.
- Lookup is independent by qualified resource identity, Japanese instruction PC and current displayed page span. Prefer conservative structural correspondence, then guarded equal-count ordinal inference when applicable and no anchor or other concrete evidence conflicts. Preserve method and provenance; abstain on genuine ambiguity or conflicting evidence. Do not enable experimental bracketed-gap matching by default.
- Use TITDB as the official fallback. Reliable native script identity constrains its search, with contextual matching where needed. Instruction PCs are not TITDB row numbers.
- Keep occurrence state for stale-result rejection and lifecycle safety. Do not implement the stateful sequential correspondence reader.
- Optional machine translation operates on captured Japanese as a separate, independently selectable output. It may be displayed alongside official localization and must never silently replace, correct or veto it. Provider APIs, models, storage and UI details remain open until separately assigned.

## Product criterion

Correct correspondence identifies the official source and page for the current Japanese resource, instruction and displayed span. Translation fidelity is a different question: faithfully reproduce that official localization even when it omits, rewrites or mistranslates the Japanese. Semantic dissimilarity alone does not invalidate correspondence. Distinguish localization discrepancies from wrong-source matches and genuine cross-page boundary errors. Do not reveal later undisplayed pages.

Reference locators, recorded as examples of localization discrepancies rather than correspondence errors:

- `f0000`, TITDB row 33: Laura; owner-observed English gameplay with Japanese voice.
- `tk_common:39a4c/1`, TITDB row 1461: archived display with a localization omission.

These examples do not establish corpus-wide accuracy. Keep proprietary specimens and game assets out of Git.

## Evidence and limits

On the fingerprinted corpus, research reported 50,431/54,916 command candidates and 72,552/75,643 readable page candidates under guarded equal-count policy; 36,337 pages used conservative correspondence. Retained evidence reported 6/6 live-receipt pages and 175/179 retrospective archived displays, with the archive lacking live PCs. These are candidate coverage figures, not guaranteed semantic accuracy or production readiness. The sequence reader added no retained live matches beyond independent lookup and is not approved for implementation.

Remaining qualification concerns include complete loaded-resource provenance, licensing-compatible reader dependencies, unsupported controls, actual pagination differences and live reliability. No exhaustive offline coverage or arbitrary quota is required. Qualify through natural gameplay under separately scoped implementation tasks.

## Relationship to project documents

This decision supersedes earlier TITDB-first statements. [VISION.md](../../VISION.md) records user-facing intent, [ARCHITECTURE.md](../../ARCHITECTURE.md) records the approved boundary and open implementation choices, [ROADMAP.md](../../ROADMAP.md) sequences the work, and [STATUS.md](../../STATUS.md) distinguishes accepted research from production qualification.
