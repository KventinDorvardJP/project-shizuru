# Project Shizuru — Development Status

Last updated 2026-12-03

## Current state

- **Stage.** Phase 1A console prototype implemented from `ee0e94097339d533b326679779c7b0d07e71dc92`. Live acceptance is pending. [Issue #2](https://github.com/KventinDorvardJP/project-shizuru/issues/2)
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
| 1. Discovery and safe failure | The console waited with the game absent and stopped on an interrupt. The installed executable matched the approved SHA-256 and both signatures appeared once in executable sections on disk. Fixtures passed for ambiguous selection, rejection before attaching to a wrong fingerprint, and missing or ambiguous signatures. A disposable Python process confirmed that the adapter rejects an unrelated image as an initialization failure. Game attachment and runtime signature counts are pending. |
| 2. Screen text fidelity | Pending comparison against the game with this implementation. |
| 3. Timing and repetition | Fixtures passed for one event per displayed byte interval and a newly prepared identical line. Live page timing, paused boxes and genuine repetition are pending. |
| 4. Lifecycle | Fixtures passed for target exit handling, interrupt cleanup and a fresh event queue per session. The Frida smoke test unloaded, detached and attached again to a disposable child process. In-game manual detach, reattach, exit and restart are pending. |
| 5. Decoder and host tests | Five Node and five Python tests passed. A QuickJS smoke test also verified bounded UTF-8, supplementary characters, newlines and malformed UTF-8 rejection using GumJS memory. |

The prototype preserves authored newlines and punctuation and handles the known binary controls. It skips a buffer with an unknown control, invalid UTF-8 or no terminator within 4,096 bytes. Coverage of other scenes and inline formatting beyond the implemented ruby and newline handling is pending.

## Pending

- At the owner's request, publish with live checks pending. With Agent closed, use Jessica's repeatable conversation at the field exercise camp on in-game 4/23 from the Phase 0 report. Compare authored line breaks and punctuation, pause at each of the two textboxes, repeat the conversation, and try detaching, reattaching and restarting the game.

See [ROADMAP.md](ROADMAP.md) for milestones and [ARCHITECTURE.md](ARCHITECTURE.md) for decisions and open technical questions.
