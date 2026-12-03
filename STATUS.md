# Project Shizuru — Development Status

Last updated 2026-12-03

## Current state

- **Stage.** Phase 1A console prototype implemented from `ee0e94097339d533b326679779c7b0d07e71dc92`. The owner validated basic capture and lifecycle on `0807a78`. Text fidelity and coverage remain under review. [Owner validation](https://github.com/KventinDorvardJP/project-shizuru/issues/2#issuecomment-7372477804)
- **Application.** The prototype targets Japanese Steam Cold Steel III (app 991270, build 16668702, x64 executable v1.0.7) with x64 CPython 3.12 and Frida 17.30.1. See [setup and usage](README.md#building-and-running). Rewrite Reader and kiseki-texthooker remain working fallbacks.
- **Next milestone.** After standalone capture is reliable, prioritize usable in-game Yomitan lookup in Cold Steel III, then TITDB, a practical interface and statistics, and replacement of kiseki-texthooker. Rewrite+ and multi-game validation are deferred until Cold Steel III is useful for everyday play.

## Completed

- Local Codex completed the [initial documentation review](docs/reviews/initial-documentation-review.md). The project owner reviewed the findings and approved the follow-up changes.
- The documentation now distinguishes completed investigations from authorization to implement, clarifies milestone dependencies and narrows the initial component boundaries.
- The [Phase 0 investigation](docs/investigations/phase-0-frida-feasibility.md) identified the installed builds, traced the two capture paths, compared four Windows host options, and verified standalone Python/Frida capture, detachment and reattachment on the Japanese Cold Steel III executable. [Issue #1](https://github.com/KventinDorvardJP/project-shizuru/issues/1)

## Phase 1A validation

Checked on Windows x64 with CPython 3.12.10, Frida 17.30.1 and Node.js 24.22.2.

| Issue #2 check | Observation |
| --- | --- |
| 1. Discovery and safe failure | The owner confirmed waiting with the game absent and attachment to the supported game. The installed executable matched the approved SHA-256 and each required signature appeared once in executable sections on disk. Fixtures cover ambiguous selection, wrong fingerprints and missing or ambiguous signatures. |
| 2. Screen text fidelity | Ordinary and multiline structure passed live on `0807a78`. Two defects remained. Engine tags leaked into output and the green toy narration was absent. |
| 3. Timing and repetition | The owner confirmed sequential page capture, no duplicates while paused and capture of a genuinely repeated conversation on `0807a78`. Fixtures cover the same display interval behavior. |
| 4. Lifecycle | On `0807a78`, the owner confirmed that Ctrl+C left the game usable, a fresh capture session received dialogue, and the host recovered after game exit and restart. Host fixtures cover interrupt cleanup and a fresh event queue. |
| 5. Decoder and host tests | Six Node and five Python tests passed after the tag correction. A prior QuickJS smoke test verified bounded UTF-8, supplementary characters, newlines and malformed UTF-8 rejection using GumJS memory. |

The decoder now removes the reported inline forms using narrower patterns than Agent's `cleanText` to preserve visible hashtags, brackets and underscores. It preserves authored newlines and punctuation. It skips a buffer with an unknown binary control, invalid UTF-8 or no terminator within 4,096 bytes.

## Pending

- Confirm the dialogue with tags on the corrected build and diagnose the missing green toy narration in a live reproduction.
- The existing decoder already handles green control byte `0x0b`. The pinned Agent script has separate system-message paths, and both of their signatures matched once in executable memory on the approved build. The probe has yet to associate either path, the ordinary dialogue path, or a decoder failure with this textbox.

See [ROADMAP.md](ROADMAP.md) for milestones and [ARCHITECTURE.md](ARCHITECTURE.md) for decisions and open technical questions.
