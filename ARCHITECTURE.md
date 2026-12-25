# Project Shizuru — Architecture

## 1. Purpose and status

This document describes the architectural direction of Project Shizuru and records established, proposed and unresolved technical decisions.

Shizuru’s Python/Frida host supports two game-specific console adapters. The overlay currently serves Cold Steel III.

The architecture described here represents intended responsibilities and component boundaries. It does not necessarily prescribe individual processes, packages, programming languages or communication protocols.

Refer to `VISION.md` for product requirements and `ROADMAP.md` for development priorities.

### Decision status

Architectural decisions are classified as follows:

- **Established:** An agreed requirement or architectural decision.
- **Proposed:** A candidate approach requiring evaluation or approval.
- **Undecided:** A technical question requiring further investigation.

Proposed approaches must not be treated as established implementation requirements.

## 2. Architectural foundations

Status: Established

Shizuru will own its game-specific capture infrastructure and run independently of Agent.

The architecture should separate reusable application functionality from game-specific behavior.

The principal architectural responsibilities are:

- Process detection and lifecycle management.
- Capture instrumentation and hook management.
- Game-specific and engine-specific adapters.
- Dialogue event processing.
- Screen-position mapping.
- Overlay and Yomitan integration.
- Translation retrieval.
- Reading statistics and persistent storage.
- Game library and application configuration.
- User interface.

These responsibilities define logical component boundaries. They do not require separate processes, packages or services.

The initial implementation should remain minimal. Architectural extensibility should not require implementing abstractions for hypothetical requirements before they become relevant.

## 3. Technology selection

### 3.1. Frida

Status: Established

Frida is the initial preferred instrumentation technology. Other capture mechanisms, including LunaHook and Textractor, may be evaluated for future games subject to feasibility and licensing.

Shizuru will develop its own host application, hook management, game adapters and dialogue-processing infrastructure around Frida.

Agent and its publicly available game scripts may serve as technical references, subject to applicable licenses.

Shizuru is not intended to implement a replacement for Frida itself.

### 3.2. Native backend

Status: Undecided

Rust is a preferred candidate for the native backend.

Evaluate the backend first against the prototype's needs for Frida integration, Windows process management and receipt of dialogue from the instrumentation. Assign any additional responsibilities as the corresponding features are designed.

The Phase 1 console uses x64 CPython 3.12 and official Frida 17.30.1. The same host supports the fingerprinted Japanese Steam Cold Steel III x64 build 16668702 ([#2](https://github.com/KventinDorvardJP/project-shizuru/issues/2)) and Japanese Rewrite+ x86 build 1.1.101.0 ([#48](https://github.com/KventinDorvardJP/project-shizuru/issues/48)). See [STATUS.md](STATUS.md) for qualification limits.

The suitability of Rust and the available Frida bindings must be evaluated before committing to the backend implementation.

Alternative technologies may be considered when they offer meaningful advantages in reliability, compatibility, maintainability or development effort.

### 3.3. Instrumentation scripts

Status: Proposed

JavaScript or TypeScript may be used for Frida instrumentation scripts.

Game instrumentation does not need to use the same programming language as the host application.

The current CS3 host assembles JavaScript from files beside [the adapter](shizuru/engines/phyre/sen3/sen3.py). The [positioning bundle](shizuru/engines/phyre/sen3/sen3_active.py) selects optional observers according to the existing feature flags. Loading and build requirements for other games remain open.

### 3.4. Frontend

Status: Established for the tested Cold Steel III workflow

The Python/Frida host supplies the CS3 overlay with captured text and positioning events. Electron renders offscreen and integrates Yomitan. The Win32 presenter displays the result over the game. Long-term backend selection remains open. [Initial direction](https://github.com/KventinDorvardJP/project-shizuru/issues/5) · [Implementation provenance](licenses/overlay-provenance.md) · [Qualification limits](STATUS.md#current-state)

### 3.5. Target platform

Status: Established

Windows PC gaming is the initial target environment.

Cross-platform compatibility is not an initial requirement.

Support for different Windows architectures, game executable architectures and distribution versions should be determined according to actual compatibility requirements.

## 4. Text-hooking subsystem

### 4.1. Responsibilities

Status: Established

The text-hooking subsystem is responsible for:

- Identifying supported running game processes.
- Establishing capture sessions.
- Loading appropriate instrumentation scripts.
- Receiving extracted dialogue and associated metadata.
- Managing attachment, detachment and reconnection.
- Handling game termination and instrumentation failures.

Core text extraction must operate independently of the graphical interface, dictionary system, translation providers and reading statistics.

The initial prototype should be capable of printing extracted dialogue directly to the terminal.

### 4.2. Host and instrumentation boundary

Status: Proposed

Game instrumentation reads information from the target process and sends it to the Shizuru host. The host owns the attachment and session lifecycle. The game-specific adapter supplies the process identification rules, hook selection and any decoding the host needs to interpret the captured data.

Use a minimal message for the first game. Phase 1A sends a game identifier and original Japanese dialogue body on display. Refine shared interfaces as consumers and additional games need them. Event routing, storage, translation and user interaction run outside the target process as those features are added.

The precise message format, communication mechanism and execution model remain undecided.

### 4.3. Process lifecycle

Status: Proposed

The host should account for:

- Games launched before Shizuru.
- Games launched after Shizuru.
- Game termination and restart.
- Manual attachment and detachment.
- Unexpected session interruption.
- Instrumentation initialization failures.

The initial implementation should establish reliable lifecycle behavior before advanced features depend on it.

The exact automatic detection and reconnection policies will be determined during implementation.

## 5. Game and engine adapters

Status: Established

Game-specific behavior must remain separate from reusable application infrastructure.

Each supported game should have an individual identifier and configuration.

CS3 uses `sen3` (console and overlay default). Rewrite+ uses `rewrite` (explicit selection).

Additional Kiseki titles should receive individual identifiers rather than share a single generic Kiseki profile.

An adapter may define or provide:

- Game-process identification.
- Compatible executable versions.
- Instrumentation scripts.
- Dialogue extraction behavior.
- Speaker and script metadata extraction.
- Game-specific decoding needed to recover the original Japanese text.
- Game-specific layout or position inputs for screen-position mapping.
- Other game-specific behavior.

Games that use compatible engines or internal systems should be able to share relevant implementations.

Engine-level abstractions should be introduced when actual supported games demonstrate opportunities for reuse.

### Current source layout

| Location | Responsibility |
| --- | --- |
| [`shizuru/engines/phyre/sen3/`](shizuru/engines/phyre/sen3/) | CS3 executable identity, Python adapter and readers, Frida scripts, prefix data, positioning, OCR, specimens and replay. The two C++ sources live in [`native/`](shizuru/engines/phyre/sen3/native/). |
| [`shizuru/engines/siglus/rewrite/`](shizuru/engines/siglus/rewrite/) | Rewrite+ executable identity, read-only [scenario capture](docs/investigations/rewrite-capture.md), [native positioning](docs/investigations/rewrite-positioning.md), [local English](docs/specifications/rewrite-official-english.md) and [BGM identification and release evidence](docs/specifications/rewrite-music.md). |
| [`shizuru/`](shizuru/) | Capture lifecycle, page translations, console and overlay entry points. Small forwarders expose [documented Python commands](README.md#building-and-running), including [CS3 collection and archive management](docs/specifications/cs3-native-specimens.md#assessment-workflow). |
| [`overlay/`](overlay/) and [`tools/`](tools/) | Electron, Yomitan, Win32 presentation and existing build and launch commands. |

The [console](shizuru/__main__.py) selects one adapter with `--game`. Both supply a game ID, executable name, SHA-256 and script. The [host](shizuru/capture.py) rejects ambiguous processes, checks the file before attaching, rechecks the PID and path, and creates a fresh script and message queue for each session. After hook readiness it prints the selected game’s `dialogue` text to stdout. Diagnostics go to stderr. A normal exit returns to detection. Ctrl+C detaches. Unexpected session loss or initialization failure ends the command with a diagnostic.

The [overlay backend](shizuru/overlay_backend.py) shares the private stdio transport, terminal forwarding and parent shutdown signal. CS3 assembles additional scripts and can qualify optional script identity. Its adapter and providers use CS3 event types and the [prefix table](shizuru/engines/phyre/sen3/sen3_prefix_compositions.json). The capture host handles CS3 specimen acknowledgements. [Package organization (#47)](https://github.com/KventinDorvardJP/project-shizuru/issues/47)

The [PowerShell launcher](README.md#everyday-powershell-launcher) selects `-sen3` or `-rewrite` and passes the corresponding options to the same overlay. Both presets select Yomitan and local English. `-nosubs` omits subtitle options and prerequisites independently of `-debug`. Only `-sen3` enables OCR, [CS3 mouse lookup](docs/specifications/cs3-positioning-contract.md#opt-in-mouse-lookup) and specimen collection.

The [optional music observer](shizuru/music.py) uses the verified attachment and an adapter's `observe_music(context, cancel)` iterator. The host owns generation, cancellation, ordering, expiry and terminal announcements. Both games reuse [process and open-file checks](shizuru/music_windows.py) and [local file verification](shizuru/music_files.py). The observer runs independently of the dialogue, translation, OCR and specimen queues. It stays inactive without an explicit opt-in and a provider.

[Sen3](docs/specifications/cs3-music.md) qualifies file progression and groups related edits by track. [Rewrite+](docs/specifications/rewrite-music.md) starts after the capture script acknowledges the mapped build. The host supplies a script factory bound to that attachment. A separate read-only script samples the two BGM slots. The adapter checks native progress, registered loops, private menu labels and file conflicts. It keeps each BGM source distinct even when two titles agree. Each game owns release associations and eligibility.

The same observer can publish session-scoped changes and renewals over the overlay transport. [Card presentation](overlay/music.cjs) uses track keys, optional variants, labels, deadlines and verified local images. It has no knowledge of game files or album positions. [Rewrite+](overlay/rewrite.cjs) uses the host's physical client rectangles directly for clearance. Sen3 projects its native cells separately. An isolated offscreen surface supplies the compact bitmap to a [click-through presenter layer](overlay/native/MusicCard.cs) with its own expiry and viewport checks. Only [cover setup](tools/preload-ost-art.ps1) requests images from the network, using separate [Rewrite+](tools/preload-rewrite-art.ps1) and [Sen3](tools/preload-sen3-art.ps1) entry points.

Both Rewrite+ views use the same per-attachment [native validation](shizuru/engines/siglus/rewrite/diagnostics.py). The presenter measures the foreground client in the game window's DPI context and in physical pixels. The host checks that the native viewport fills the logical client on that same window, then [projects cell edges to physical client pixels](docs/investigations/rewrite-dpi.md) once. The [standalone diagnostic](README.md#rewrite-character-borders) sends a Python border bitmap directly to the Win32 presenter. The [lookup mode](README.md#rewrite-yomitan-lookup) sends the same cells to Electron for the selection, dictionary popup and optional diagnostics. The presenter applies the physical screen origin and suppresses obsolete viewport epochs.

## 6. Dialogue event model

### 6.1. Unified representation

Status: Established

Shizuru should expose a shared representation of extracted dialogue to the rest of the application.

Downstream components should not need to interpret raw Frida messages or game-specific memory structures.

The shared event representation should preserve the original Japanese dialogue and support optional metadata.

### 6.2. Candidate event fields

Status: Proposed

Potential fields include:

| Field | Purpose |
|---|---|
| Game identifier | Identifies the originating game |
| Japanese text | Extracted dialogue |
| Speaker | Speaker information, when available |
| Timestamp | Time associated with capture |
| Script identifier | Originating dialogue script |
| Script function | Function or equivalent script context |
| Instruction offset | Position within script execution |
| Dialogue geometry | Position and dimensions of the dialogue box |
| Character positions | Character or glyph placement information |
| Capture method | Indicates how the text was obtained |
| Session identifier | Associates dialogue with a capture session |
| Event identifier | Identifies an individual event where appropriate |

These fields are candidates for evaluation as features need them. Start with the originating game and original Japanese text for shared capture.

Not every capture method or game adapter will provide every field.

Optional metadata must not become a mandatory dependency for basic dialogue extraction.

Geometry captured with a line describes that capture's presentation. The positioning subsystem owns the geometry and visibility used for current lookup, which may change without a new capture. Determine how to correlate those updates to active dialogue from observed game behavior.

### 6.3. Text preservation and normalization

Status: Established

The original extracted Japanese text should be preserved.

Dictionary lookup, translation matching and reading statistics may require different forms of text processing.

Consumers derive the forms they need from the original dialogue and keep the captured text intact.

The exact normalization rules should be determined according to the requirements of each subsystem.

### 6.4. Dialogue identity and lifecycle

Status: Undecided

Games may emit dialogue through different mechanisms and at different points during dialogue presentation.

The architecture should account for the distinction between:

- Dialogue extraction.
- Dialogue presentation and replacement.
- Repeated extraction of the same dialogue.
- Genuine repetition of identical dialogue.
- Changes to dialogue position or visibility.

Identical text does not necessarily represent the same dialogue occurrence.

The appropriate event identity, aggregation and duplicate-handling mechanisms must be determined through investigation of actual game behavior.

No universal deduplication algorithm is established at this stage.

Cold Steel III numbers decoded page occurrences within each attachment. The display hook emits each prepared page once on the first eligible source cursor. On the verified ChrTalk path, the game can inspect several future pages while laying out the current popup. The adapter keeps the current occurrence during proven inspection and waits for the popup to enter a held page through an update or guarded draw. This [timing decision](docs/specifications/cs3-positioning-contract.md#ordinary-continuation-timing) is independent of native geometry admission and script identity. A later preparation can emit the same text again with a new ID. The contract ties revisions to the attachment, occurrence and viewport. Close, reset, new preparation, replacement and session termination retire the applicable geometry. Screen visibility remains unverified.

## 7. Screen-position mapping and overlay

### 7.1. Responsibilities

Status: Established

The positioning and overlay subsystem is responsible for associating extracted Japanese dialogue with its visible representation inside the game.

Its primary purpose is to enable accurate direct in-game dictionary lookup through Yomitan.

It should accommodate multiline dialogue and dynamically positioned dialogue boxes where applicable.

### 7.2. Native positioning

Status: Proposed

Obtaining text-position information directly from the game is the preferred investigation direction.

Potential sources include:

- Text-layout functions.
- Glyph-generation functions.
- Dialogue-rendering functions.
- Font metrics and character advances.
- Dialogue box geometry.
- Coordinate transformations.

On the verified Rewrite+ build, native mapping binds a fresh scenario submission to its destination and ordered layout records. It waits for completed reveal and native glyph collection in the current dialogue wait state. It converts the engine's transformed glyph origins and layout sizes to client cells. Session, occurrence, native visibility and viewport checks govern publication independently of console output. [Evidence and limits (#49)](docs/investigations/rewrite-positioning.md)

Cold Steel III has a verified native layout for Jessica’s ordinary authored multiline textbox. The automatic diagnostic ties a bounded sample to the effective source cursor of the captured page within one parser invocation, then checks the ordered body runs and fixed metrics. Character cells use decoded Unicode code-point indices. Visibility, other layout cases and interactive readiness remain open. See [the positioning evidence](docs/investigations/cs3-native-character-positioning.md).

For the qualified Japanese CS3 build, the normal measured sampler reuses the same body checks for sole exact-start `#4K`, bare `#K`, `#1K`, `#2K` and a qualified leading voice instruction followed by bare `#K`. The additions verify the initial parser cursor transitions before the first wrapper. A complete mode-3 invocation must pair every authored row with its measured draw under the current typed textbox and prepared bytes. Publication and retirement use the existing occurrence and viewport contracts. [CS3 positioning contract](docs/specifications/cs3-positioning-contract.md) · [Issue #30](https://github.com/KventinDorvardJP/project-shizuru/issues/30)

The normal sampler also uses those body checks for the approved voice-sensitive separator-entry expression, motion and balloon combinations. The display cursor follows the same-preparation separator and the later parser and textbox enter at it. Each consumed prefix step and measured body row belongs to the same invocation. Captured indices and the existing occurrence and viewport contracts apply. [Separator-entry scope and qualification](docs/investigations/cs3-separator-entry-qualification.md) · [Issue #32](https://github.com/KventinDorvardJP/project-shizuru/issues/32)

The normal sampler handles the evidenced exact-start P prefixes through the same measured body checks. It publishes the proven invisible prefix with the qualified result. Capture and native cell indices retain the three command scalars. Dictionary lookup uses the projected text and maps its indices to the same captured scalars. OCR remains independently eligible when native qualification fails. [Lookup projection contract](docs/specifications/cs3-positioning-contract.md#lookup-projection) · [Issue #33](https://github.com/KventinDorvardJP/project-shizuru/issues/33)

The measured sampler accepts the 47 short prefix compositions from #35 and [12 exact-start additions from #41](docs/investigations/cs3-native-recovery/README.md) by exact entry, voice and ordered-token spelling. Source-byte body start and captured-scalar body start are independent. A single current invocation must prove every prefix step with enabled commands and empty body scratch before the shared wrapper and draw checks. The host validates the captured prefix and publishes its lookup projection with the measured cells. [Positioning contract](docs/specifications/cs3-positioning-contract.md) · [Issue #35](https://github.com/KventinDorvardJP/project-shizuru/issues/35)

Exact-start system messages with a single leading binary color byte `0b` reuse the measured body renderer and capture indices. The CS3 adapter binds the embedded `MsgWindow` to its preparation manager and uses its own close and reset sites. The ordinary popup retains its original type and lifetime rules. Geometry can fail independently of OCR binding and script identity. [System-message contract](docs/specifications/cs3-positioning-contract.md#system-messages-with-leading-color) · [Issue #40](https://github.com/KventinDorvardJP/project-shizuru/issues/40)

For [quest-start and voiced notices](docs/specifications/cs3-positioning-contract.md#measured-system-notices), the same adapter verifies the full current parser invocation for reading and checks the measured runs within a single invocation for native targeting. The local reader uses [independent JP and EN script spans](docs/specifications/cs3-local-official-english.md#quest-start-and-voiced-notices). Quest lists keep their separate table and display path.

### 7.3. Alternative positioning methods

Status: Established

Alternative positioning methods may be used when native positioning is unavailable or unsuitable.

Existing approaches include:

- Calibrated external overlays, as implemented by Rewrite Reader.
- OCR-based screen-position mapping, as investigated by kiseki-texthooker.

The application should not require all supported games to use the same positioning method.

The preferred method for each game should be determined by reliability and practical implementation requirements.

CS3 uses opt-in local Japanese Windows OCR with Windows Graphics Capture when qualified native geometry is unavailable. The CS3 adapter binds the prepared dialogue occurrence to its textbox. Pixels supply candidate positions for its native lookup projection. Qualified native cells take priority. [Issue #13](https://github.com/KventinDorvardJP/project-shizuru/issues/13) · [Positioning contract](docs/specifications/cs3-positioning-contract.md)

CS3's 1080p fullscreen workflow uses the game's native borderless mode with the existing desktop layered presenter. The physical client determines both Electron's offscreen viewport and the prepared bitmap, so the renderer, OCR crop, selection and popup use the same bounds. [Issue #14](https://github.com/KventinDorvardJP/project-shizuru/issues/14) · [Gameplay setup](README.md#1080p-fullscreen-gameplay)

### 7.4. Coordinate representation

Status: Undecided

The architecture must eventually establish how positioning information is represented and transformed between:

- Game-internal coordinates.
- Rendering or viewport coordinates.
- Game-window coordinates.
- Desktop screen coordinates.
- Overlay coordinates.

The appropriate coordinate representation and synchronization mechanisms depend on the findings of game-specific investigations.

Position information may need to be updated independently of dialogue text when window geometry or dialogue presentation changes.

## 8. Yomitan integration

Status: Established

Yomitan will remain the dictionary lookup interface.

Shizuru should reuse or adapt the working Yomitan integration from Rewrite Reader and kiseki-texthooker where practical.

The application is responsible for providing the appropriate Japanese text, interaction surface and character selection context to the dictionary integration.

The positioning subsystem and dictionary integration should remain logically distinct.

Cold Steel III lookup prefers qualified native cells and can use OCR-localized cells for the same native text. Keep decoded Unicode code-point indices inside Shizuru and convert to UTF-16 offsets at the JavaScript/DOM boundary. The Yomitan bridge uses text, a UTF-16 offset and a box, an invisible DOM range and GSM’s lookup point.

Lookup uses a derived projection for confirmed invisible commands. The projection maps back to captured scalar indices. A new positioning revision clears the prior selection, input gate and popup request even when the occurrence and text are identical. [CS3 lookup and positioning contract](docs/specifications/cs3-positioning-contract.md#lookup-projection)

Hold Shift by default to activate lookup. Release Shift or lose game focus to stop lookup input and dismiss lookup. In CS3, Left and Right move the selected character in reading order. With a dictionary popup visible, Up and Down scroll it without changing the selected character or relying on cursor placement. Support key repeat for scrolling where practical. With no visible popup, Up and Down do not scroll. Verify that controls avoid unintended gameplay input where feasible. Keep modifier configuration a candidate.

For [Rewrite+](https://github.com/KventinDorvardJP/project-shizuru/issues/50), the original captured body is the lookup text. Each index identifies the same code point through visual wraps and indentation. Electron uses the shared selection and GSM range path. A fresh attachment, occurrence or viewport has its own identity. The accepted map has one revision per occurrence. Unchanged samples renew its 300 ms lifetime, including time in transit. Changed cells, loss of eligibility, a native clear, expiration or a viewport change retire the map permanently for that occurrence. Releasing Shift clears the selection and popup while a valid map can remain available.

Rewrite+ uses the ordinary game cursor. The presenter samples the physical pointer in client coordinates and routes wheel input only over a current visible popup during Shift lookup. The layered window stays nonactivating and click-through. The game itself moves the pointer on arrow presses. [At the owner's request](https://github.com/KventinDorvardJP/project-shizuru/issues/50#issuecomment-7699728361), Shizuru leaves arrow handling to Rewrite+ so that one keypress cannot also trigger an independent lookup step.

The owner approved opt-in mouse lookup on the qualified Japanese CS3 build in 1920 × 1080 borderless. The CS3 adapter owns recenter handling, the presenter owns the revocable permit and physical cursor marker, and the existing lookup path selects the current native or OCR cell. While Shift is held and a current dictionary popup is visible, the presenter routes vertical wheel input anywhere in the CS3 client to that article. CS3 keeps mouse motion and clicks, and gets wheel input back on dismissal or release. [Owner decision](https://github.com/KventinDorvardJP/project-shizuru/issues/25#issuecomment-7584060074) · [Wheel amendment](https://github.com/KventinDorvardJP/project-shizuru/issues/59#issuecomment-7772311864) · [Lookup contract](docs/specifications/cs3-positioning-contract.md#opt-in-mouse-lookup)

The existing kiseki-texthooker keyboard pointer keeps the Windows cursor locked, polls arrow edges with `GetAsyncKeyState`, steps by text offset and draws a selection ring. In the owner-supplied review, key events could reach the game, short taps could be missed, modifier state depended on cursor polling, and cursor lock could interfere with wheel scrolling. These cases need live integration checks. [Issue #5 keyboard requirements](https://github.com/KventinDorvardJP/project-shizuru/issues/5#issuecomment-7380626526)

Shizuru should not replace Yomitan with a custom dictionary system merely to simplify integration or collect vocabulary statistics.

## 9. Translation subsystem

The approved CS3 direction is recorded in [decision 2026-12-09](docs/decisions/2026-12-09-cs3-official-localization.md). The status here distinguishes approved direction from implementation choices still open.

### 9.1. Shared translation infrastructure

Status: Established

English translation retrieval is a general application capability rather than a Kiseki-specific feature.

The architecture should support translation providers associated with individual game configurations.

Potential provider types include:

- Remote localization databases.
- Local localization databases.
- Other compatible sources of official English dialogue.

Translation functionality should remain inactive when no suitable provider or localization data is available for the selected game.

Missing translation support or provider failures must not prevent normal text extraction, dictionary lookup or reading-statistics collection.

The translation subsystem should remain separate from game instrumentation.

Official localization correspondence and translation fidelity are separate. A provider returns the official source/page corresponding to the current Japanese resource, instruction and displayed span, even when that localization omits, rewrites or mistranslates the Japanese. Semantic dissimilarity alone is not grounds to reject or alter a match. Optional machine translation of captured Japanese is a distinct output with independent selection and failure handling; it may be displayed with the official output and cannot replace, correct or veto it. Neither translation output is required for capture or dictionary use.

### 9.2. Provider responsibilities

Status: Proposed

A translation provider may be responsible for:

- Accessing a particular localization source.
- Searching for corresponding localized dialogue.
- Interpreting provider-specific identifiers.
- Resolving ambiguous results using available context.
- Returning translation results to the shared application.

Reusable matching functionality may be shared between providers where actual requirements justify it.

Issue #21 implements a background page-request worker for one configured output. It binds results to the active attachment and occurrence and leaves source verification and matching with the provider. The first output is `official-en`. Future providers can supply a fallback within that output or serve a separately selected output. [Overlay contract](docs/specifications/cs3-local-official-english.md#live-overlay)

A universal localization database format is not an initial requirement.

### 9.3. Cold Steel III local official provider

Status: Owner-approved direction. Local index and reader accepted in #20. Live integration implemented in #21.

Use a build-qualified, metadata-only correspondence index over original installed Japanese and English resources. English resources are read-only: do not execute the English VM or persist an extracted dialogue corpus. Resolve only the requested English page.

Lookup is independent by qualified resource identity, Japanese instruction PC and current page span. Prefer conservative structural correspondence first, then guarded equal-count ordinal inference when page counts agree and no contradictory anchor or other concrete contrary evidence exists. Preserve each method and its provenance. Abstain when identity is genuinely ambiguous or evidence conflicts. Do not use semantic similarity as a fidelity check or expose undisplayed future pages.

Occurrence state is still required to reject stale results and enforce lifecycle safety. It is not a sequential correspondence reader. Do not enable the experimental bracketed-gap policy by default.

The candidate counts describe the qualified corpus. The production path uses #19's full loaded-resource checks and #20's license-compatible index preparation. Unsupported controls, variable pagination and broader live reliability limit coverage. [Owner approval](https://github.com/KventinDorvardJP/project-shizuru/issues/17#issuecomment-7550447415) · [Production reader evidence](docs/investigations/cs3-correspondence/production.md) · [Live overlay contract](docs/specifications/cs3-local-official-english.md#live-overlay)

### 9.4. TITDB fallback

Status: Owner-approved direction; implementation pending

Use TITDB when local CS3 correspondence is unavailable or insufficient. When reliable, native script identity narrows the search; use script-constrained contextual search as needed. Do not treat native instruction offsets as TITDB row numbers. Keep existing useful contextual matching behavior where appropriate and keep TITDB provider-specific.

For Cold Steel III, research observed this relationship:

- Native script filename: `a2005.dat`
- TITDB script identifier: `a2005`

Use this identity only when available and reliable; it narrows TITDB search and does not make a native PC a TITDB row number.

The proposed matching approach is:

1. Extract Japanese dialogue and available script metadata.
2. Search within the corresponding TITDB script when the identifier is available and reliable.
3. Resolve remaining ambiguity using contextual matching.
4. Fall back to the existing broader search approach when script metadata is unavailable or insufficient.

Preserve useful existing contextual matching functionality where applicable. Native script instruction offsets must not be assumed to correspond directly to TITDB dialogue row numbers.

### 9.5. Other local localization providers

Status: Established

The architecture should accommodate locally stored localization databases.

The [Rewrite+ provider](docs/specifications/rewrite-official-english.md) uses the existing capture attachment and `PageTranslations` worker. Only the English path observes the Siglus VM instruction, checks loaded scene storage and verifies the fully revealed literal against read-only package snapshots. The worker retains at most one scene pair. The overlay presents plain text on the independent top-center layer. The host can revoke a page while its bitmap is still in transit to the Win32 presenter.

Following the [accepted SQLite study](https://github.com/KventinDorvardJP/project-shizuru/issues/53#issuecomment-7705007984), [#54](https://github.com/KventinDorvardJP/project-shizuru/issues/54) authorizes an offline, adapter-specific metadata index. A local generator precomputes qualified instruction and span pairs for both policies. At runtime the provider reads a compatible index first and retrieves original literals from the verified archives. Operational index failure selects the #52 reader. Conflicting source evidence, ambiguity and reviewed suppressions remain terminal. Private reviewed corrections bind to the installed pair and exact locators, independently of regenerated data. Neither provider runs for dictionary-only sessions.

The [#51 investigation](docs/investigations/rewrite-english/README.md) found differing script and wait boundaries. Strict lookup requires a supported single-literal script boundary. The personal Rewrite+ presets explicitly select marked evaluation cases. The [original #52 scope](https://github.com/KventinDorvardJP/project-shizuru/issues/52) and [owner amendment](https://github.com/KventinDorvardJP/project-shizuru/issues/52#issuecomment-7703295239) cover voice and narration with specific unresolved prior calls. [#54 qualification](docs/investigations/rewrite-index/README.md) adds a separate indexed method for direct voices with matching programs between strict results. Each case retrieves one original literal. English renderer pagination remains unverified.

Status: Undecided

The following remain open for other localization sources:

- Localization database format.
- Resource extraction methodology.
- Dialogue alignment methodology.
- Local storage and retrieval mechanism.
- Game-version compatibility requirements.

The optional Rewrite+ index leaves storage choices for other providers open.

## 10. Reading statistics and dialogue history

Status: Established

Reading statistics and dialogue history should consume information provided by the shared application core.

Game adapters should not independently implement separate statistics systems.

The statistics subsystem should support passive collection without requiring manual interaction with each dialogue line.

Statistics should be derived from reliably observable events.

The application must not assume that every captured dialogue event represents a distinct completed reading action.

Status: Undecided

The following require further design:

- Character-counting rules.
- Dialogue and sentence-counting rules.
- Reading-time measurement.
- Session boundaries.
- Idle detection.
- Handling repeated dialogue.
- Handling incomplete capture.
- Dictionary lookup statistics.
- History retention policies.

Existing implementations in Rewrite Reader and tomoyo should be evaluated when designing this subsystem.

## 11. Persistent storage

Status: Undecided

Shizuru will eventually require persistent storage for information such as:

- Game profiles.
- Application settings.
- Overlay configuration.
- Dialogue history.
- Reading statistics.
- Reading sessions.
- Optional translation-provider configuration.

The storage technology and schema for these application-wide records remain open. The Rewrite+ correspondence index has a separate lifecycle.

SQLite and other suitable storage mechanisms may be evaluated according to actual requirements.

A database server or additional external infrastructure should not be introduced without a demonstrated need.

The first text-hooking prototype does not require persistent storage.

## 12. Game library and application configuration

Status: Established

Shizuru should maintain individual game profiles.

A game profile may reference:

- Game identity and display information.
- Game-process detection configuration.
- Applicable game or engine adapter.
- Capture settings.
- Positioning and overlay settings.
- Available translation providers.
- Other game-specific options.

The exact representation of game profiles remains undecided.

Game profiles should not require duplication of shared application functionality.

A graphical game-selection interface is a long-term objective, not an initial prototype requirement.

## 13. Application interface

Status: Established

The mature application should provide access to:

- Game selection.
- Application and capture status.
- Dialogue history.
- Translation results.
- Reading statistics.
- Game-specific settings.
- General application settings.

The external in-game dictionary overlay is distinct from the main application interface.

The application core should not depend on a particular graphical interface for basic text extraction.

Status: Undecided

Frontend framework, process boundaries, interface layout and communication mechanisms will be determined after investigating existing implementations and technical requirements.

## 14. Reuse of existing implementations

Status: Established

Rewrite Reader and kiseki-texthooker serve as reference implementations.

Components that should be evaluated for reuse include:

| Existing component | Reference |
|---|---|
| Window tracking | Both applications |
| Electron runtime infrastructure | Both applications |
| Yomitan integration | Both applications |
| Calibrated overlay | Rewrite Reader |
| Reading statistics | Rewrite Reader |
| Contextual translation matching | kiseki-texthooker |
| OCR-based positioning | kiseki-texthooker |

The feasibility and extent of reuse must be established by inspecting the actual source code.

Existing functionality may be reused directly, adapted or ported according to the selected architecture.

Do not assume that an existing component requires rewriting merely because Shizuru introduces a new native backend.

## 15. Failure handling and diagnostics

Status: Proposed

Failures should be contained within the affected subsystem wherever practical.

Examples include:

- An unavailable translation provider should not interrupt text extraction.
- Missing position metadata should not prevent dialogue-history collection.
- An instrumentation failure should be distinguishable from a game not being detected.
- An unavailable dictionary interface should not disable independent application functionality.

Diagnostic information should help identify the affected component and reproduce relevant failures.

The precise logging format, diagnostic interface and error-recovery policies remain undecided.

## 16. Outstanding architectural decisions

The following decisions remain open:

| Decision | Current direction |
|---|---|
| Native backend language | Rust is a preferred candidate |
| Frida host integration | Python binding approved for Phase 1A |
| Instrumentation for additional games | CS3 uses package-local JavaScript |
| Game adapter interface | Derive from initial game support |
| Dialogue event schema | Preliminary candidate fields |
| Dialogue identity and lifecycle | Investigate actual game behavior |
| Native character-position extraction | Preferred where feasible |
| Coordinate representation | Requires rendering investigation |
| Native script identity across games | [CS3 execution identity](docs/specifications/cs3-script-identity.md) is game-specific |
| Frontend support across games | Electron, the Win32 presenter and Yomitan are qualified for specific CS3 cases |
| Yomitan integration for additional games | Reuse the existing bridge where suitable |
| Translation provider interface | Derive from actual provider requirements |
| Persistent storage | Undecided |
| Component communication | Undecided |
| Future process and package boundaries | [Current CS3 layout](#current-source-layout) established |

These decisions should be resolved according to development priorities rather than necessarily before implementation begins.

## 17. Initial architectural milestone

Status: Established

The initial prototype targeted standalone Cold Steel III capture. The owner [accepted Phase 1A](STATUS.md#phase-1a-validation) for the tested build and dialogue cases. See the [roadmap](ROADMAP.md#2-current-development-priorities) for current priorities.

The original prototype had the following goals.

- Game-process detection.
- Frida attachment.
- Game-specific hook loading.
- Complete Japanese dialogue extraction.
- Terminal output.
- Reliable detachment and reconnection.
- Independence from Agent.

Advanced metadata, graphical interfaces, overlays, translation providers and persistent storage are not prerequisites for this milestone.

The prototype should provide practical evidence for subsequent architectural decisions.

Detailed development milestones and acceptance criteria are maintained in `ROADMAP.md`.

## 18. Architectural maintenance

This document should evolve alongside the implementation.

Established decisions should reflect actual approved requirements and verified technical constraints.

Substantial architectural decisions may be documented separately in `docs/decisions/`.

Technical investigations and their supporting evidence should be documented in `docs/investigations/`.

Detailed subsystem specifications may be maintained in `docs/specifications/`.

Do not retain obsolete architectural assumptions as current requirements after they have been superseded.

Changes to architectural direction should be explicitly documented.
