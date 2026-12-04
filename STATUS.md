# Project Shizuru — Development Status

Last updated 2026-12-04

## Current state

- **Stage.** The owner accepted Phase 1A for the tested Japanese CS3 build and dialogue cases on `b14ee56`, including the corrected control samples. [Issue #2 acceptance](https://github.com/KventinDorvardJP/project-shizuru/issues/2#issuecomment-7373376895)
- **Application.** The prototype targets Japanese Steam Cold Steel III (app 991270, build 16668702, x64 executable v1.0.7) with x64 CPython 3.12 and Frida 17.30.1. See [setup and usage](README.md#building-and-running). Rewrite Reader and kiseki-texthooker remain working fallbacks.
- **Native positioning.** Jessica’s three-line CS3 textbox passed the 1920 × 1080 screen check (33/33 characters) and the 1280 × 720 windowed desktop check (9/9 sampled characters). The windowed run needed a 2/3 scale on both axes plus the physical client origin. The native x origin moved, while font size, advances and line spacing matched the first run. The owner accepted and closed [issue #3](https://github.com/KventinDorvardJP/project-shizuru/issues/3). [Measurements and scope](docs/investigations/cs3-native-character-positioning.md)
- **Next milestone.** Prioritize usable in-game Yomitan lookup in Cold Steel III, then TITDB, a practical interface and statistics, and replacement of kiseki-texthooker. Rewrite+ and multi-game validation are deferred until Cold Steel III is useful for everyday play.

## Completed

- Local Codex completed the [initial documentation review](docs/reviews/initial-documentation-review.md). The project owner reviewed the findings and approved the follow-up changes.
- The documentation now distinguishes completed investigations from authorization to implement, clarifies milestone dependencies and narrows the initial component boundaries.
- The [Phase 0 investigation](docs/investigations/phase-0-frida-feasibility.md) identified the installed builds, traced the two capture paths, compared four Windows host options, and verified standalone Python/Frida capture, detachment and reattachment on the Japanese Cold Steel III executable. [Issue #1](https://github.com/KventinDorvardJP/project-shizuru/issues/1)

## Phase 1A validation

Checked on Windows x64 with CPython 3.12.10, Frida 17.30.1 and Node.js 24.22.2.

| Issue #2 check | Observation |
| --- | --- |
| 1. Discovery and safe failure | The owner confirmed waiting with the game absent and attachment to the supported game. The installed executable matched the approved SHA-256 and each required signature appeared once in executable sections on disk. Fixtures cover ambiguous selection, wrong fingerprints and missing or ambiguous signatures. |
| 2. Screen text fidelity | Ordinary and multiline structure passed live on `0807a78`. The corrected adapter captured the reported green narration as one complete two-line textbox. The reported inline tag forms are covered by a decoder fixture. |
| 3. Timing and repetition | The owner confirmed sequential page capture, no duplicates while paused and capture of a genuinely repeated conversation on `0807a78`. Fixtures cover the same display interval behavior. |
| 4. Lifecycle | On `0807a78`, the owner confirmed that Ctrl+C left the game usable, a fresh capture session received dialogue, and the host recovered after game exit and restart. Host fixtures cover interrupt cleanup and a fresh event queue. |
| 5. Decoder and host tests | Seven Node and five Python tests passed. The new hook fixture covers green multiline text, page timing, repeated display callbacks and genuine reuse through the ordinary preparation path. A prior QuickJS smoke test verified bounded UTF-8, supplementary characters, newlines and malformed UTF-8 rejection using GumJS memory. |

The decoder now removes the reported inline forms using narrower patterns than Agent's `cleanText` to preserve visible hashtags, brackets and underscores. It preserves authored newlines and punctuation. It skips a buffer with an unknown binary control, invalid UTF-8 or no terminator within 4,096 bytes.

### Green narration investigation

- During the owner's replay, a read of the active game buffer found the complete narration in UTF-8 with the already supported green byte `0x0b`, authored newline `0x01`, page boundary `0x02` and terminator. The decoder can represent that buffer.
- On the approved Japanese build, the pinned Agent script's first system-message signature matched once in executable memory at RVA `0x3d96e1`. That site and ordinary preparation at `0x3e0408` both call `0x345ff0` and take the text pointer in `r8`. Shizuru now uses both sites to prepare pages and still emits them through the existing display hook.
- Windows logged a game crash during a diagnostic session, with exception `0xc0000409`. The cause is unconfirmed. After relaunch, the corrected console attached with its three production hooks and captured the green toy narration once while paused. Both lines and the authored newline matched the owner's report.

## Native positioning checkpoint

- The first [issue #4](https://github.com/KventinDorvardJP/project-shizuru/issues/4) checkpoint removes the observed lowercase `#k` and adds offline character cells and a physical coordinate transform for a known full-client 16:9 viewport.
- The second checkpoint adds an opt-in one-shot sampler. On the hash-qualified build, it returned 33 cells from Jessica’s fully revealed textbox, with native line origins (569, 75), (569, 121), and (569, 167), advance 32.375, and height 42. Indices 11 and 23 were authored newlines and received no cells. The sample reached its 128-visit limit, exited, and the game was still responding. This run used native geometry without a new screen capture. [Run instructions](README.md#one-shot-native-positioning-diagnostic)
- Nine Node tests and twelve Python tests passed, covering the existing capture regressions, ordered-run sampling, rejection of incomplete or conflicting geometry, code-point alignment, and sampler cleanup.
- The diagnostic uses the operator-supplied page and one exact, ordered sequence of eligible body draws. General page identity, automatic wrapping, variable advances, progressive reveal, letterboxing, and changed DPI remain open.
- The final checkpoint adds physical-desktop to native conversion and a half-open hit test for a unique decoded character cell. Six focused offline tests passed using the 1080p and 720p geometry, including a negative desktop origin, line gaps, and overlapping cells. The owner accepted and closed #4 for the three scoped checkpoints through `66b4b3a`. [Issue #4 acceptance](https://github.com/KventinDorvardJP/project-shizuru/issues/4#issuecomment-7380559399)

## Automatic native positioning (issue #5)

- **Starting revision.** `66b4b3a0e5a4416454587cabb22561314e33d6db`. The optional `--native-positioning` diagnostic samples within the managed capture session. It links draws to the captured source pointer and emits native code-point cells separately from dialogue stdout. [Run instructions](README.md#automatic-native-positioning-diagnostic)
- **Live results.** Jessica’s first authored multiline page returned 33 cells under page 1 and again under page 3 on genuine repetition. Advancing cleared the old cells and emitted the second page’s text, with geometry unavailable for its formatting. Each accepted sample used 384 draw visits. [Live observations](docs/investigations/cs3-native-character-positioning.md#automatic-association-issue-5)
- **Validation.** Thirteen Node and eighteen Python tests passed, covering parser and page identity, stale results, incomplete and conflicting runs, code-point alignment, repeated dialogue, sampler bounds, session cleanup and restart recovery. Live, Ctrl+C invalidated the final page, and text-only capture reattached to the same responsive game process. Restart recovery was exercised in fixtures.
- **Visibility follow-up.** Cloud review accepted `2b726b3` for its diagnostic scope. On Jessica’s final textbox, the bound object entered native closing state 204 ms before cleanup. Reopening reused that object with a fresh preparation. Its draw bit also stayed set across page advance and focus loss. The observed close supports retiring stale cells. Positive lookup eligibility, temporary hide/show and a confirmed minimize remained unverified. [Visibility evidence and proposed contract](docs/investigations/cs3-native-character-positioning.md#native-textbox-visibility-issue-5-follow-up)
- **Dismissal accepted.** The opt-in diagnostic validates the close and reset instructions and retires the matching bound occurrence. On `cea2fc3`, the owner observed 33 bound cells on page 10, invalidation on advance, continued capture with unavailable geometry on the `#M_A` page, and 13 bound cells on page 48. Page 48 then invalidated with `reason: native-close` without replacement dialogue. The owner accepted and closed #5 for its diagnostic scope. Positive visibility, temporary hide/show, restoration, and wider rendering coverage remain open. [Owner validation](https://github.com/KventinDorvardJP/project-shizuru/issues/5#issuecomment-7394550206)

## Live diagnostic overlay (issue #6)

- **Starting revision.** `cea2fc39364992b66ac99a6575a43a95967c0879`. The opt-in Electron overlay presents cyan outlines from Shizuru’s existing native cells. It uses private local pipes and the adapted Win32 layered presenter with one managed Python/Frida session. Dialogue continues in the terminal. The text-only and native positioning commands remain available independently. [Setup and live check](README.md#live-diagnostic-character-boundaries)
- **Supported conditions.** The qualified Japanese Steam executable, an operator-confirmed full-client framed window at exactly 1280 × 720 or 1920 × 1080, a visible foreground client fully inside one monitor, and a current sampled page with `dismissal_bound: true`. The renderer maps the 1920 × 1080 reference to physical overlay pixels at 1×. The presenter adds the physical client origin, so same-monitor movement alone can reuse the bitmap. Acquisition, focus or minimize transitions, client-size and window-DPI changes, and monitor changes suppress existing cells until a fresh captured page. An unsuitable compositor bitmap also suppresses presentation. The game’s internal viewport and positive native visibility remain unverified.
- **Validation.** The native presenter built with .NET SDK 10.0.402. Twenty Python and 22 Node tests passed on Windows x64 with CPython 3.12.10 and Node.js 24.22.2. Fixtures cover the physical-coordinate and DPI contract, unsupported viewports, stale identity and invalidation, focus and layout epochs, and native presenter exit on control-pipe EOF. A hidden Electron 44.10.1 fixture produced a 1× 1920 × 1080 bitmap, verified transparency in the 720p crop, and cleared the boundary in the next scene.
- **Live session.** The owner confirmed that the cyan outlines and code-point indices aligned on Jessica’s fully revealed multiline page at 720p and cleared on her `#M_A` page. The terminal captured both pages and a fresh repeat. Win32 measured the visible presenter at physical client origin (9, 38), with 1280 × 720 bounds, layered, click-through and no-activate styles, and the game in the foreground. An earlier launch observed game exit and attached to the new PID. The first launch also exposed a Windows work-area clamp on Electron’s initial surface size. The revised offscreen surface requests its size again after creation and checks each frame against the physical client.
- **Dismissal, focus and coverage.** The owner confirmed that closing an outlined single-page textbox showed `native-close` without opening another dialogue. Alt+Tab cleared the outlines and restoring focus did not revive them on the active textbox. Game input worked throughout the check. Some subsequent pages in the same dialogue showed no outlines, while new single-page dialogues did show them. The status or binding outcome for those skipped pages was not recorded.
- **Shutdown.** Ctrl+C stopped the owned Electron, presenter and Python processes. The game remained responsive, and no Frida helper process was found.
- **Next task.** Check movement, confirmed minimize/restore, a differently positioned textbox and the 1080p windowed configuration in game where practical. The coordinate and process fixtures cover the underlying contracts. Use the status panel to identify why later pages were suppressed. Positive native visibility remains an open issue before interactive lookup. [Issue #6](https://github.com/KventinDorvardJP/project-shizuru/issues/6)

See [ROADMAP.md](ROADMAP.md) for milestones and [ARCHITECTURE.md](ARCHITECTURE.md) for decisions and open technical questions.
