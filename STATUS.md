# Project Shizuru — Development Status

Last updated 2026-12-03

## Current state

- **Stage.** Phase 0 investigation complete. An independent Frida host captured two Japanese textboxes from the tested Cold Steel III Steam build. Both matched the game display.
- **Next milestone.** Owner review of the recommended first prototype. Phase 1 awaits a separate assignment.
- **Application.** Shizuru has no production implementation. Rewrite Reader and kiseki-texthooker remain available as working fallbacks.

## Completed

- Local Codex completed the [initial documentation review](docs/reviews/initial-documentation-review.md). The project owner reviewed the findings and approved the follow-up changes.
- The documentation now distinguishes completed investigations from authorization to implement, clarifies milestone dependencies and narrows the initial component boundaries.
- The [Phase 0 investigation](docs/investigations/phase-0-frida-feasibility.md) identified the installed builds, traced the two capture paths, compared four Windows host options, and verified standalone Python/Frida capture, detachment and reattachment on the Japanese Cold Steel III executable. [Issue #1](https://github.com/KventinDorvardJP/project-shizuru/issues/1)

## Pending

- The owner must decide whether to approve the tested Cold Steel III build, Python binding and display-timed dialogue adapter for the first prototype, then assign implementation.
- Cold Steel III needs broader scene and lifecycle coverage, including target exit and restart. Rewrite+ has a saved LunaHook profile and a candidate UTF-16 scenario reader. Independent x86 capture and the reuse approach are still open.

See [ROADMAP.md](ROADMAP.md) for milestones and [ARCHITECTURE.md](ARCHITECTURE.md) for decisions and open technical questions.
