# Project Shizuru — Development Roadmap

## 1. Purpose

This document establishes the preliminary development sequence, milestone objectives and acceptance criteria for Project Shizuru.

Refer to:

- `VISION.md` for product objectives and requirements.
- `ARCHITECTURE.md` for architectural direction and technical decisions.
- `AGENTS.md` for development instructions.
- `STATUS.md` for current progress, active tasks and known limitations.

The roadmap is intended to guide development rather than impose an irreversible implementation schedule.

Development phases may be revised, divided, combined or reordered according to technical findings and project priorities.

The existence of a milestone in this document does not constitute authorization to begin implementing it. Individual tasks will be assigned separately.

## 2. Current development priorities

**Rewrite+ is the second capture target.** The owner accepted [independent Japanese console capture in #48](https://github.com/KventinDorvardJP/project-shizuru/issues/48#issuecomment-7697923298) and [native positioning and diagnostic borders in #49](https://github.com/KventinDorvardJP/project-shizuru/issues/49#issuecomment-7699262407). The owner also [accepted #50 at `1bbcfa0`](https://github.com/KventinDorvardJP/project-shizuru/issues/50#issuecomment-7700651756) for opt-in Yomitan on those native cells and the Rewrite+ launcher presets. Following [the #51 study and preview](https://github.com/KventinDorvardJP/project-shizuru/issues/51#issuecomment-7702713798), the owner [accepted #52](https://github.com/KventinDorvardJP/project-shizuru/issues/52#issuecomment-7703885795) for [integrated English](docs/specifications/rewrite-official-english.md) and an independent `-nosubs` switch for both games. Maintain CS3 in response to issues observed during play.

The owner [accepted #53](https://github.com/KventinDorvardJP/project-shizuru/issues/53#issuecomment-7705007984) and authorized [#54](https://github.com/KventinDorvardJP/project-shizuru/issues/54) in two steps. First verify private metadata lookup against both #52 policies, with operational fallback and persistent reviewed corrections. Then qualify only the additional direct-voice, single-literal hypotheses for marked evaluation. Strict eligibility stays fixed. Wider alignment and English renderer pagination remain open.

**Cold Steel III — Extended Text Capture.** The owner [accepted #43 at `2e7d147`](https://github.com/KventinDorvardJP/project-shizuru/issues/43#issuecomment-7689933673) for fixed top-center official English on Active Voice, without character mapping, dictionary lookup or Auto placement. The [scope amendment](https://github.com/KventinDorvardJP/project-shizuru/issues/43#issuecomment-7689557101) discontinued scene captions and title cards. Their [offline research](docs/investigations/cs3-extended-text/README.md#scene-captions-and-title-cards) remains available.

[Issue #44](https://github.com/KventinDorvardJP/project-shizuru/issues/44) covers two monster-description surfaces. The [Stage 2 amendment](https://github.com/KventinDorvardJP/project-shizuru/issues/44#issuecomment-7691204601) makes [in-battle reading](docs/investigations/cs3-battle-panel/README.md) the primary target, with interactive Japanese lookup and fixed top-center official English. The [Battle Notebook](docs/investigations/cs3-battle-notebook/README.md) remains dictionary-only. The owner [accepted both stages of #44 at `5180425`](https://github.com/KventinDorvardJP/project-shizuru/issues/44#issuecomment-7692049661).

The owner [accepted both stages of #45 at `afb4252`](https://github.com/KventinDorvardJP/project-shizuru/issues/45#issuecomment-7693361679) for Japanese dictionary lookup on [readable book pages and character profiles](docs/investigations/cs3-reading/README.md). Both surfaces are dictionary-only. Other notebook fields, further ordinary native recovery, TITDB and optional machine translation remain outside this assignment.

The owner [accepted the PowerShell 7 launcher in #46 at `df5b942`](https://github.com/KventinDorvardJP/project-shizuru/issues/46#issuecomment-7694654311) for the two CS3 presets. [Usage and adoption](README.md#everyday-powershell-launcher) · [Scope and limits](STATUS.md#current-state)

The prior Native Mapping Coverage milestone is concluded for now. The owner accepted the retained-specimen assessment (#27), exact-start `#4K` with live native targeting (#28), the prefix correspondence research (#29) and the four additional measured K forms (#30) at `c1666e4`. The nine-page #30 live check identified none of the added forms. Their physical targeting, keyboard/mouse lookup and retirement remain unqualified. [Owner’s milestone decision](https://github.com/KventinDorvardJP/project-shizuru/issues/26#issuecomment-7585701935) · [#28 acceptance](https://github.com/KventinDorvardJP/project-shizuru/issues/28#issuecomment-7588140710) · [#29 acceptance](https://github.com/KventinDorvardJP/project-shizuru/issues/29#issuecomment-7589016560) · [#30 acceptance](https://github.com/KventinDorvardJP/project-shizuru/issues/30#issuecomment-7590014537)

The owner accepted #31 at `f0f7efd` and the 25 separator-entry pairings in #32 at `125c49c`. A natural-play check confirmed native publication and retirement on ten of those pairings, with physical mouse and keyboard targeting checked on one voiced form. The owner accepted #33 at `33f3474`. All six exact-start P forms published and retired native cells in live play. The follow-up verified first- and later-character native mouse and keyboard targeting with real Yomitan results on unvoiced `#1P` p69. [#31 acceptance](https://github.com/KventinDorvardJP/project-shizuru/issues/31#issuecomment-7590857440) · [#32 acceptance](https://github.com/KventinDorvardJP/project-shizuru/issues/32#issuecomment-7591754201) · [#33 acceptance](https://github.com/KventinDorvardJP/project-shizuru/issues/33#issuecomment-7611905622)

The owner accepted #34 at `bbd94e4` and #35 at `48a3ef1`. The measured sampler and lookup projection handle 47 evidenced short prefix forms. Offline production-hook and host qualification passed on one retained invocation per form. In natural play three added forms published and retired native cells. Later-character mouse and keyboard targeting succeeded on two. The owner accepted first-body physical targeting as a remaining qualification limit. [#34 acceptance](https://github.com/KventinDorvardJP/project-shizuru/issues/34#issuecomment-7612507398) · [#35 qualification](docs/investigations/cs3-prefix-composition-qualification.md) · [#35 acceptance](https://github.com/KventinDorvardJP/project-shizuru/issues/35#issuecomment-7626943433)

The owner accepted #36 at `5cb1f9e` and authorized the #37 live diagnostic. The first run contained only character Talk. The targeted continuation established the typed embedded `MsgWindow`, two complete 24-cell passes and same-owner close on one exact-start system page. The strict comparator's `joint=false` remains part of the accepted result: the first display lacked a saved owner and each wrapper had an extra caller-rejected visit. The owner accepted #37 as focused research at `3d2d61a`; it does not qualify production mapping. [#36 acceptance](https://github.com/KventinDorvardJP/project-shizuru/issues/36#issuecomment-7627765980) · [#37 acceptance](https://github.com/KventinDorvardJP/project-shizuru/issues/37#issuecomment-7652426949) · [#37 evidence and boundary](docs/investigations/cs3-system-window/README.md)

The owner cancelled #38 as not planned and [accepted both stages of #40](https://github.com/KventinDorvardJP/project-shizuru/issues/40#issuecomment-7666701478) at `9a6641eec8723f0f1e388a56feca85d3836ac982`. Qualification covers exact-start system messages with leading binary color `0b` and final `02` on the fingerprinted Japanese build. Eleven Chapter 2 pages published 417 bound native cells at 1920 × 1080 borderless. First and later mouse and keyboard targeting and normal dismissal passed in live play. The follow-up verified installed official English and 397 native cells on ten green pages across two runs, including four on the corrected runtime. The strict #37 verdict stands. Reset, manual green-subtitle placement and resize remain modeled. Other formats, the ordinary separator miss and wider coverage were outside that acceptance. [#38 cancellation](https://github.com/KventinDorvardJP/project-shizuru/issues/38#issuecomment-7652876534) · [Native qualification](docs/investigations/cs3-system-color-qualification.md) · [Official English qualification](docs/investigations/cs3-system-english/README.md)

The owner [accepted #41 at `ee5514c`](https://github.com/KventinDorvardJP/project-shizuru/issues/41#issuecomment-7667334697). Twelve exact popup spellings reuse the measured sampler. Three formerly missed opening pages and the delayed ordinary continuation published native cells and English in live Chapter 2 play. Source admission reached 477 of 492 retained occurrences in the failure-biased archive. The remaining cases include unsupported transitions and incomplete reveals. Further native work should depend on demonstrated reading and lookup needs. [Evidence and limits](docs/investigations/cs3-native-recovery/README.md)

Under [#42](https://github.com/KventinDorvardJP/project-shizuru/issues/42), all four targeted Chapter 2 system forms demonstrated bound OCR, first and later dictionary lookup and corresponding official English across the initial and corrected runs. Auto can need Shift to establish clearance. Native geometry for these forms remains unqualified. The subtitle projection handles verified presentation commands separately from the local reader. The owner [accepted the tested scope at `dd889235`](https://github.com/KventinDorvardJP/project-shizuru/issues/42#issuecomment-7684774726). [Scope and qualification](docs/investigations/cs3-system-reading/README.md)

The tested borderless Yomitan workflow and indexed local official English support normal play. TITDB fallback, separately optional machine translation, a practical interface, statistics and replacement of kiseki-texthooker remain separate follow-up work. External browser lookup in kiseki-texthooker works for the owner. Its current in-game lookup is unusable for the owner.

Rewrite Reader already meets the owner's current needs and remains available while Shizuru adds game support.

Existing applications should remain functional throughout development:

- Rewrite Reader
- kiseki-texthooker

Shizuru does not need to replace both applications simultaneously.

Individual features and supported games may become ready for everyday use at different stages of development.

## 3. Phase 0 — Technical preparation

### Objective

Establish sufficient technical understanding to begin developing the independent text-hooking subsystem.

### Investigation tasks

- Inspect the relevant implementations in Rewrite Reader and kiseki-texthooker.
- Investigate how Agent performs text extraction for the initial target games.
- Identify applicable Agent game scripts and their dependencies.
- Evaluate available Frida host integration approaches.
- Evaluate the suitability of Rust and its Frida bindings.
- Identify relevant Windows and game-process compatibility requirements.
- Determine licensing considerations for reused or adapted code.
- Assess the available backend options and recommend one if the evidence supports it.
- Evaluate which game would be a practical starting point for the first prototype.

Small experimental programs and diagnostic scripts may be used to establish feasibility.

A comprehensive frontend, storage or overlay investigation is not required before beginning the first text-hooking prototype.

### Deliverables

- Technical investigation findings, including dependencies, constraints, known blockers and limitations.
- A recommendation for the starting game, backend and prototype approach when supported by the findings. If no viable approach is established, record why and identify any further investigation needed.
- Updated architectural documentation where decisions have been approved.

### Investigation completion

An assigned investigation is complete when its report addresses the assigned questions and records the relevant source or test evidence, limitations and a conclusion. A finding of infeasibility or insufficient evidence can close the investigation. Record unresolved questions and any follow-up needed.

### Phase 1 approval

Phase 1 begins after the project owner records approval of the starting game, the scope for which feasibility evidence was gathered, and the backend and Frida integration approach, then authorizes a prototype task. If the evidence is insufficient to approve a viable approach, keep implementation pending while the owner decides whether to commission further investigation or revise the scope.

## 4. Phase 1 — Independent text extraction

### Objective

Build a minimal standalone text-hooking host that extracts Japanese dialogue without requiring Agent to run separately.

### Phase 1A — First supported game

The owner approved the fingerprinted Japanese Steam build of Cold Steel III and an x64 Python 3.12 and Frida 17.30.1 console prototype in [issue #2](https://github.com/KventinDorvardJP/project-shizuru/issues/2).

Implement the minimum functionality necessary to:

- Identify the running game process.
- Attach Frida to the process.
- Load an appropriate game-specific hook.
- Receive extracted Japanese dialogue through a minimal hook-to-host message.
- Display extracted dialogue in the terminal.
- Detach from the game process.

### Phase 1B — Second supported game

Use the existing Python/Frida host to capture Japanese dialogue and narration on the fingerprinted Rewrite+ PC build. Verify page boundaries, text fidelity and the applicable Phase 1C lifecycle cases for this build.

Identify opportunities for sharing host functionality and game-adapter infrastructure.

Avoid duplicating the entire host application for the second game.

### Phase 1C — Lifecycle reliability

Establish and test appropriate behavior for:

- Game startup.
- Game termination.
- Manual attachment and detachment.
- Game restart.
- Session interruption.
- Reattachment.
- Instrumentation initialization failure.

The precise lifecycle policies should be based on observed game behavior and practical usage requirements.

### Deliverables

- Minimal standalone Frida host.
- Working instrumentation for each game evaluated at its own milestone.
- Terminal-based dialogue output.
- Setup and execution instructions.
- Test results and documented limitations.

### Acceptance criteria

Evaluate these criteria independently for each game:

- Shizuru can independently extract complete Japanese dialogue from the supported build.
- Extracted Japanese text is sufficiently accurate for subsequent dictionary lookup and translation matching.
- The host can distinguish supported game processes.
- Appropriate game-specific hooks can be loaded.
- Attachment, detachment and reconnection work reliably under tested conditions.
- Agent is not required as a separate running application.
- The prototype can be executed using documented instructions.

### Outside the scope of this phase

- Graphical application interface.
- In-game dictionary overlays.
- TITDB integration.
- Reading statistics.
- Persistent dialogue history.
- Native glyph-coordinate extraction.
- Advanced script metadata extraction.

These features are not prerequisites for completing the initial text-hooking prototype.

## 5. Phase 2 — Shared application infrastructure

### Objective

Establish reusable infrastructure upon which subsequent Shizuru functionality can be built.

### Development tasks

- Refine the shared application core.
- Refine game-specific adapter boundaries as each game is added.
- Refine game identification and introduce shared game configuration.
- Define a practical unified dialogue event representation.
- Refine the instrumentation-to-host message as actual consumers and games need it.
- Preserve original extracted Japanese text.
- Establish appropriate event-processing and routing mechanisms.
- Improve lifecycle management and diagnostics where necessary.
- Identify shared functionality when adding the second game.

Determine dialogue identity and duplicate-handling requirements through observations of actual game behavior.

Do not impose a universal event-processing algorithm without sufficient evidence.

### Deliverables

- Shared application infrastructure.
- Game adapter implementation for each supported game.
- Documented dialogue event representation.
- Basic game configuration mechanism.
- Updated architectural documentation.

### Acceptance criteria

This phase is complete when:

- The supported game uses the shared application infrastructure.
- Game-specific behavior is appropriately separated from reusable functionality.
- Extracted dialogue is available through a consistent application-level representation.
- Optional metadata can be introduced without breaking basic text extraction.
- Downstream functionality can consume dialogue events without interpreting raw game-process structures.
- Adding another game does not inherently require duplicating the complete application.
- Relevant Phase 1 functionality continues to work.

The event model and adapter interfaces may continue to evolve during subsequent development.

## 6. Phase 3 — Game metadata and rendering investigation

### Objective

Determine whether additional information can be extracted directly from the initial target games to improve dictionary lookup and translation matching.

This phase primarily consists of technical investigations.

Production changes require an authorized implementation task.

### Phase 3A — Native dialogue positioning

Investigate Rewrite+ and Cold Steel III for potential sources of:

- Dialogue box geometry.
- Text-layout information.
- Glyph or character positions.
- Font metrics.
- Character advances.
- Line wrapping information.
- Relevant rendering coordinates.

Determine whether extracted Japanese text can be reliably associated with its visible representation.

Investigate practical requirements involving:

- Multiline dialogue.
- Dynamically positioned dialogue boxes.
- Resolution changes.
- Window movement and resizing.
- Relevant coordinate transformations.
- Changes in dialogue visibility or presentation.

Compare native positioning with existing alternative approaches:

- Calibrated overlays in Rewrite Reader.
- OCR-based positioning in kiseki-texthooker.

### Phase 3B — Native script metadata

Investigate whether Cold Steel III exposes useful dialogue context, including:

- Active script filename or identifier.
- Script function or equivalent execution context.
- Speaker information.
- Other metadata relevant to translation matching.

Verify whether native script identifiers can be associated with TITDB's script identifiers.

Investigate the practical value of additional script metadata without making it mandatory for basic text extraction.

### Investigation deliverables and acceptance

- **Phase 3A.** Report the positioning methods evaluated for each game, the evidence and limitations, and a recommended mapping approach where viable. The report may establish that native positioning is impractical and recommend an alternative. If no viable mapping is established for a game, record what remains open for Phase 4.
- **Phase 3B.** Report whether usable Cold Steel III script metadata is available, how it relates to TITDB identifiers where verified, and what it contributes to matching. Phase 5 can proceed with contextual matching when metadata is absent or inconclusive.

Each investigation is evaluated independently against its assigned questions and evidence. Include supporting diagnostics or experimental prototypes where appropriate. A viable positioning approach for a given game informs that game's Phase 4 work, and usable script metadata informs Phase 5 when available.

## 7. Phase 4 — Direct in-game Yomitan integration

### Objective

Provide reliable dictionary lookup directly over Japanese dialogue displayed inside supported games.

For each game, integration depends on a usable dialogue stream and a viable way to map it to visible text. Deliver the lookup interaction surface and any positioning configuration it needs. The main application interface and persistent settings are covered in Phase 6.

### Development tasks

- Evaluate existing Yomitan integration in Rewrite Reader and kiseki-texthooker.
- Select an appropriate runtime and frontend approach.
- Reuse or adapt existing window-tracking and overlay infrastructure.
- Implement the selected screen-position mapping approach for each game.
- Associate extracted Japanese text with visible character positions.
- Integrate Yomitan lookup with the in-game interaction surface.
- Establish appropriate overlay activation and visibility behavior.
- Validate multiline dialogue support.
- Test relevant game-window configurations.

### Phase 4B — Cold Steel III

Implement reliable direct in-game dictionary lookup for dynamically positioned dialogue.

Address the multiline positioning limitations of the existing experimental kiseki-texthooker implementation.

Use native positioning where feasible or an appropriate alternative where necessary.

Keep Python/Frida capture and validate Electron with the existing Win32 layered presenter and Yomitan bridge. Check dependency and license compatibility. Prefer qualified native geometry and fall back to local OCR positions for authoritative native text. Convert code-point indices to UTF-16 offsets at the JavaScript/DOM boundary. [Focused OCR trial and remaining qualification](docs/investigations/cs3-ocr-fallback-validation.md)

Issue #14 extends the desktop overlay to the native 1920 × 1080 borderless mode with a clean gameplay presentation and larger private evidence retention. [Gameplay setup](README.md#1080p-fullscreen-gameplay) · [Assignment](https://github.com/KventinDorvardJP/project-shizuru/issues/14)

Keep hold-Shift lookup and Left/Right character navigation in reading order as the default. Release Shift or lose game focus to stop lookup input and dismiss it. Up/Down scroll a visible dictionary popup without moving selection or depending on the locked mouse cursor. Verify held-key scrolling where practical, behavior with the popup hidden, and unintended gameplay input. Keep modifier configuration a candidate. The approved mouse opt-in adds Shift-held targeting on the qualified Japanese CS3 build in 1920 × 1080 borderless, with game mouse input still passing through. [Issue #5 keyboard requirements](https://github.com/KventinDorvardJP/project-shizuru/issues/5#issuecomment-7380626526) · [Issue #26 mouse lookup](https://github.com/KventinDorvardJP/project-shizuru/issues/26)

Before using the active-page diagnostic for lookup, verify a reliable signal for textbox dismissal and changes to visibility.

### Phase 4A — Rewrite+ (issue #50)

Use the [qualified native layout](docs/investigations/rewrite-positioning.md) and shared Shizuru Yomitan profile for [Shift-hover lookup and popup wheel scrolling](README.md#rewrite-yomitan-lookup). Leave arrow keys to the game's cursor controls per the [owner's #50 direction](https://github.com/KventinDorvardJP/project-shizuru/issues/50#issuecomment-7699728361). Assess ordinary completed dialogue and narration at the existing 720p settings. Everyday replacement of Rewrite Reader remains a separate decision.

### Deliverables

- Working Yomitan integration.
- In-game dictionary interaction for the game being integrated.
- Game-specific positioning configuration where required.
- Documentation of supported configurations and known limitations.
- Functional testing results.

### Acceptance criteria

Evaluate these criteria independently for each game:

- The user can invoke Yomitan directly over Japanese dialogue in the supported game.
- Dictionary lookup does not require switching to a separate text-reading application.
- Character selection reliably corresponds to the intended Japanese text under supported conditions.
- Multiline dialogue is accessible.
- The overlay remains appropriately aligned during tested gameplay.
- Existing working dictionary functionality is preserved or improved.
- Dictionary integration does not compromise independent text extraction.

Exact positioning techniques may differ between games.

Correctness and usability take priority over latency optimization.

## 8. Phase 5 — Official localization and optional machine translation

The owner-approved architecture and its qualification limits are recorded in [decision 2026-12-09](docs/decisions/2026-12-09-cs3-official-localization.md).

### Objective

Establish reusable official localization retrieval, beginning with a local-first Cold Steel III provider and TITDB fallback. Correct correspondence retrieves the official source/page for the current Japanese resource, instruction and displayed span. Reproduce official omissions, rewrites and mistranslations faithfully; semantic similarity is not a correspondence acceptance criterion. Optional independently generated machine translation of captured Japanese is a separate output that may be displayed at the same time.

This phase follows reliable in-game Yomitan lookup in the Cold Steel III priority sequence. The research in #16/#17 informed the qualified #19 identity and #20 reader. Issue #21 integrates the local reader and provides basic opt-in subtitles. Qualify with natural gameplay. Full translation presentation and persistent configuration remain Phase 6 work. [Subtitle setup](README.md#official-english-subtitles)

### Phase 5A — Shared translation infrastructure

Implement the minimum shared functionality necessary to:

- Associate a translation provider with a supported game.
- Submit extracted dialogue and available context to the provider.
- Receive and display translation results.
- Operate normally when no provider is configured.
- Handle unavailable translation results and provider failures.

The architecture should accommodate additional providers without requiring their immediate implementation.

### Phase 5B — Local Cold Steel III provider

Integrate a build-qualified metadata-only correspondence index referencing original installed Japanese and English resources. Resolve English read-only and only for the current displayed page. Keep the English VM unexecuted and do not store a persistent extracted dialogue corpus.

Use independent lookup by resource identity, Japanese instruction PC and page span. Prefer conservative structural matches; allow guarded equal-count ordinal inference as a separately identified method only without conflicting anchors or concrete contrary evidence. Preserve provenance and abstain on genuine ambiguity. Occurrence state is for freshness/lifecycle safety, not sequential alignment. Experimental bracketed gaps are not on by default. Never reveal later undisplayed pages.

Plan the implementation around natural gameplay qualification and these known constraints: loaded-resource provenance, licensing-compatible reader dependencies, unsupported controls, possible page-boundary drift, and actual reliability. Research candidate counts are not guarantees. Do not encode a coverage quota.

### Phase 5C — TITDB fallback

Use reliable native script identity to constrain TITDB search when local lookup cannot provide a result. Apply script-constrained contextual matching where identity is reliable; preserve useful existing behavior. Native instruction PCs are not TITDB row numbers.

### Phase 5D — Optional independent machine translation

Plan an optional machine-translation provider for captured Japanese as a separate assignment. Keep it independently selectable from official localization and allow simultaneous display. It must never silently replace, correct or veto official text. Provider APIs, models, storage and UI details remain open until assigned.

### Deliverables

- Shared official-localization infrastructure and independently handled output failures.
- Build-qualified metadata-only local CS3 index preparation and read-only page resolution.
- TITDB fallback constrained by reliable native identity, with contextual search as needed.
- Optional independent machine-translation provider and simultaneous output presentation, if assigned.
- Relevant configuration and diagnostic capabilities.
- Documentation and test results.

### Acceptance criteria

This phase is complete when:

- Shizuru retrieves corresponding official English translations for supported Cold Steel III dialogue.
- Official localization omissions, rewrites and mistranslations are reproduced when the source/page correspondence is correct; semantic dissimilarity alone does not reject the result.
- Correspondence method and provenance are retained, and genuine ambiguity/conflicting evidence abstains.
- Reliable loaded resource identity, Japanese instruction PC and current page span drive local lookup; TITDB contextual search is constrained by reliable script identity where available.
- No later undisplayed page is exposed.
- Machine translation, if implemented, is separately selectable and can coexist with official output; neither output is required for capture or dictionary use.
- Translation failures do not interrupt independent application functionality.
- Rewrite+ remains fully usable without a translation provider.
- The architecture accommodates future translation providers without requiring redesign of unrelated subsystems.
- Useful contextual matching from kiseki-texthooker is preserved or adapted where applicable.

### Outside the scope of this phase

- A persistent bilingual Rewrite+ text corpus. The private metadata index has separate authorization under #54.
- Redistribution or mutation of game resources, or publication of a persistent extracted dialogue corpus.
- Universal localization database formats.
- Translation providers for every supported game.
- Mandatory machine translation integration.

These may be considered separately according to future requirements.

## 9. Phase 6 — Reading statistics, persistent storage and application interface

### Objective

Develop the additional functionality required for Shizuru to become a practical unified application for everyday use.

### Phase 6A — Reading statistics

Evaluate useful concepts and implementations from Rewrite Reader and tomoyo.

Develop appropriate mechanisms for collecting:

- Japanese character counts.
- Dialogue and sentence counts.
- Reading time.
- Reading speed.
- Reading sessions.
- Per-game statistics.
- Historical statistics.

Consider additional functionality such as idle detection, dictionary lookup statistics and reading goals according to practical requirements.

Statistics should reflect reliably observable activity.

Repeated extraction of identical text must not automatically be assumed to represent either a new reading event or a duplicate event without appropriate evidence.

### Phase 6B — Persistent storage and dialogue history

Select suitable persistent storage according to actual application requirements.

Implement storage for relevant information, including:

- Game profiles.
- Application settings.
- Overlay configuration.
- Reading statistics.
- Reading sessions.
- Dialogue history.
- Translation-provider configuration.

Establish appropriate retention and retrieval behavior.

### Phase 6C — Game library and graphical interface

Develop a unified application interface providing access to:

- Supported games.
- Game selection and detection.
- Capture status.
- Dialogue history.
- Translation results.
- Reading statistics.
- Game-specific settings.
- General application settings.

The exact interface design should be evaluated according to practical gameplay workflows.

### Deliverables

- Reading-statistics subsystem.
- Persistent storage.
- Dialogue history.
- Game library.
- Graphical application interface.
- Configuration facilities.
- Documentation and test results.

### Acceptance criteria

This phase is complete when:

- Reading activity is collected automatically under supported conditions.
- Statistics are associated with individual games.
- Relevant information persists across application restarts.
- Previously captured dialogue can be accessed.
- Supported games can be selected or detected through the application.
- Game-specific settings can be maintained.
- Core language-assistance features remain accessible during normal gameplay.
- Statistics collection does not require unnecessary manual interaction.

Additional statistics and interface refinements may remain future enhancements.

## 10. Phase 7 — Stabilization, optimization and replacement

### Objective

Establish sufficient reliability and usability for Shizuru to replace the everyday functionality of Rewrite Reader and kiseki-texthooker.

### Development tasks

- Conduct extended real gameplay testing.
- Identify and resolve functional regressions.
- Investigate crashes and lifecycle failures.
- Validate dictionary lookup across representative dialogue scenarios.
- Validate translation matching across representative dialogue scenarios.
- Validate reading statistics against observable activity.
- Establish meaningful performance baselines.
- Identify actual performance bottlenecks.
- Optimize demonstrated bottlenecks where justified.
- Improve setup and usage documentation.
- Resolve practical usability problems.

Testing should evaluate the combined application rather than exclusively individual subsystems.

### Deliverables

- Stabilized application.
- Documented gameplay testing results.
- Performance measurements where relevant.
- Known limitations and compatibility information.
- Setup and usage instructions.
- Assessment of readiness to replace existing applications.

### Acceptance criteria

This phase is complete when:

- Shizuru is sufficiently reliable for everyday gameplay in the game being evaluated.
- Established core requirements are satisfied.
- Significant regressions relative to the existing applications have been resolved or explicitly accepted.
- Known limitations are documented.
- The project owner considers Shizuru ready for everyday use.

Replacement readiness may be evaluated separately for Rewrite+ and Cold Steel III.

Existing applications should not be removed merely because an equivalent Shizuru feature has been implemented.

## 11. Future development

After establishing the core application, potential development tasks include:

### Additional game support

- Subsequent Kiseki titles.
- Additional visual novels.
- Other Japanese games suitable for the application's language-immersion objectives.
- Reusable engine-specific adapters where practical.

### Additional translation providers

- Local localization databases.
- Official Japanese and English dialogue alignment.
- Additional suitable remote localization sources.
- Game-specific matching improvements.

The [Rewrite+ metadata index](docs/specifications/rewrite-official-english.md#lookup-and-fallback) is optional for subtitle use. Capture and dictionary lookup remain independent.

### Additional language-learning functionality

- Expanded reading statistics.
- Optional reading goals.
- Improved historical analysis.
- Additional dictionary-related statistics where compatible with Yomitan.

### Application improvements

- Improved game compatibility.
- Additional overlay capabilities.
- Usability refinements.
- Packaging and distribution improvements.
- Further performance optimization based on demonstrated needs.

Future development priorities should be determined by actual usage and the project owner's requirements.

## 12. Phase dependencies and flexibility

Phase numbers describe priorities. Schedule authorized tasks according to the evidence and interfaces they need.

- Phase 1 starts after the owner records the Phase 0 decisions and authorizes a prototype task. Phase 2 can refine the capture infrastructure and dialogue representation as Cold Steel III needs them. Validate shared behavior across games when Rewrite+ is added.
- Phase 3A positioning and Phase 3B script metadata are separate investigations. Each can proceed when its test inputs are available. Phase 4 dictionary integration needs captured dialogue and a viable mapping approach for the game being integrated.
- For any future Cold Steel III system-window production work, retain the accepted #37 binding and guarded-draw evidence and limitations, and obtain a separate owner-authorized issue. #38 is cancelled and authorizes no implementation. TITDB fallback and optional independent machine translation each require their own scope. Early native subtitle placement remains deferred.
- Phases 4 and 5 can use minimal interaction and configuration surfaces. Phase 6 builds the full game library, interface and persistence. Reading statistics depend on capture events that support the intended measurements.
- Phase 7 evaluates integrated features and lifecycle under real gameplay. Assess Cold Steel III replacement readiness independently of the start of Rewrite+ work.

Test and document throughout development. Revise the sequence when technical findings change the dependencies.

## 13. Milestone review

Define observable acceptance scenarios and expected results when assigning development tasks, using the relevant game builds and supported conditions. Use the milestone criteria to assess the combined results.

At the completion of each development phase:

- Evaluate the acceptance criteria.
- Identify completed and incomplete objectives.
- Document relevant technical findings.
- Identify unresolved blockers and limitations.
- Update `STATUS.md`.
- Update `ARCHITECTURE.md` where approved decisions have changed.
- Review whether subsequent roadmap phases require revision.

A phase should not be marked complete solely because its planned code has been written.

Completion should be supported by appropriate testing, investigation results or other evidence.

## 14. Task authorization

This roadmap establishes development direction but does not independently authorize implementation.

Individual investigation, planning, implementation and review tasks should be assigned through the established development workflow.

Agents must follow the scope and authorization rules defined in `AGENTS.md`.

An investigation that identifies a viable implementation approach does not automatically authorize implementing that approach.

An implementation task does not automatically authorize beginning the next roadmap phase.
