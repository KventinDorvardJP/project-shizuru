# Project Shizuru initial documentation review

Reviewed 2026-12-03 against commit `2e8cfebe1010890074a315c0e564db6c9b661eee`. The review covers the six foundational documents in the repository root. Findings are based on the documents and the repository snapshot. Feasibility, reference-application behavior, and third-party compatibility remain unverified.

## Overall assessment

The documents establish a coherent product direction. A standalone Windows terminal prototype for Japanese dialogue capture, developed one game at a time, is a sensible starting point. The distinction between Agent as a runtime dependency and Agent as a possible reference is useful, as are the requirements to preserve original Japanese text, keep metadata optional, and preserve the existing applications as fallbacks. The architecture explicitly leaves deployment boundaries open. The roadmap accepts alternatives to native character positioning and allows translation work to advance independently of it. [VISION.md §§4–6, 9](../../VISION.md) · [ARCHITECTURE.md §§1–2, 6, 17](../../ARCHITECTURE.md) · [ROADMAP.md §§4, 6, 12](../../ROADMAP.md)

The immediate gaps concern how the owner starts Phase 0, what evidence earns approval for Phase 1, and how the two agents exchange decisions. The review found one clear status inconsistency and several boundary ambiguities. It found no product-level contradiction that calls for a redesign.

## Critical before Phase 0

### C1. Define the first investigation's scope and evidence handling

Phase 0 combines reference-code review, two-game compatibility questions, license review, and possible experiments. The roadmap gives no first task or starting test scope. As written, a source-only review and a live experiment can both look like the expected first step. The broad prohibition on committing proprietary game assets also leaves open how to handle dialogue samples, local paths, diagnostic output and dumps. This matters because a published report must be reproducible while sensitive or proprietary evidence may need to stay local. [AGENTS.md §§4, 8, 10](../../AGENTS.md) · [ROADMAP.md §3](../../ROADMAP.md)

**Correction.** Have the owner assign a bounded first task with the question to answer, authorized activity, available references and expected deliverable. For live work, record the available game edition/build and Windows environment and identify which local test installation is in scope. Record source revisions and license provenance before copying or publishing reusable code. Define what evidence may be published and what stays local. Start with source-only work if live inputs are unavailable, and record the missing evidence. Choosing a prototype game remains an investigation outcome.

### C2. Separate completing an investigation from approving implementation

Phase 0 asks for a *recommended* initial stack in its deliverables, then requires the stack to be *selected* and the prototype to be *approved* to finish the phase. Status lists selection after beginning investigations, while AGENTS reserves architectural authority to the owner and requires feasibility conclusions. The pieces are compatible if Phase 0 includes an owner decision, but ownership, sufficiency of evidence and the disposition of inconclusive findings are implicit. A carefully documented negative result could otherwise appear incomplete, or a recommendation could be mistaken for approval to build. [ROADMAP.md §§3, 13–14](../../ROADMAP.md) · [STATUS.md §10](../../STATUS.md) · [AGENTS.md §§3–4, 8, 11](../../AGENTS.md)

**Correction.** Define two outcomes. The assigned investigation closes when its report records the observed evidence, limitations and a viable, infeasible or inconclusive recommendation. Phase 1 starts only after the owner records the approved starting game, tested scope, backend choice and a separately authorized prototype task. For a positive recommendation based on live feasibility, specify the minimum evidence in the assignment, such as a recorded attachment, representative Japanese text received by the host and a clean detach on an identified build. If evidence is inconclusive, record the blocker or next bounded experiment and keep the Phase 1 gate closed.

### C3. Make the GitHub handoff work with the access each agent actually has

The separation of planning, local execution and owner approval is practical. GitHub can hold durable task scope and evidence, but `STATUS.md` expressly says issue access and the exchange are unverified. A Git push exercises repository write access under one identity. Issue visibility and comment access in each agent session depend on their own access. The workflow also needs a place where the owner can approve changes to a task that agents can later find. [AGENTS.md §§2–3, 10](../../AGENTS.md) · [STATUS.md §§9–10](../../STATUS.md) · [ROADMAP.md §14](../../ROADMAP.md)

**Correction.** Use a single owner-approved issue or an owner-provided copy as the Phase 0 handoff. Include scope, out-of-scope items, acceptance evidence, requested publishing route and the base revision where relevant. Verify issue access in the sessions that will use it. If a session lacks access, the owner can relay the task and the report permalink or commit, with amended scope and decisions recorded back in GitHub. The issue tracks the assignment and approvals. The versioned report holds the evidence. This works with an owner-mediated handoff and can become more automated later.

## Recommended improvements

### R1. Clarify what the first prototype promises

“Complete Japanese dialogue” can mean every line in a particular dialogue channel, every dialogue surface, or fidelity to text after handling in-game control codes. “Sufficiently accurate” and “reliably under tested conditions” also lack a pass/fail definition. Independence is clear at the product level, but “as a separate running application” could permit shipping an Agent runtime in another form. [VISION.md §§4, 10](../../VISION.md) · [ARCHITECTURE.md §§3.1, 6.3, 17](../../ARCHITECTURE.md) · [ROADMAP.md §4](../../ROADMAP.md)

**Correction.** Before approving Phase 1, name the build and dialogue surfaces covered for each target, define representative expected Japanese text and define repeatable startup, detach, restart and initialization-failure checks. State when automatic attachment is allowed and what happens when the process or build cannot be identified confidently. Distinguish source control codes and displayed text from normalization for matching. Specify whether the independence requirement excludes bundled Agent runtime code and how it treats licensed, adapted hook scripts. Leave overall compatibility and exact coverage thresholds open until the initial evidence is available.

### R2. Use observed game behavior to shape the shared boundaries

The ten responsibilities in the architecture are defensible as a map. Several lists still invite an oversized implementation. The native backend spans host, UI coordination and application communication, and one adapter may identify builds, extract data, normalize text and map screen coordinates. If the shared event becomes an immutable history record, its candidate geometry can go stale when position and visibility change without a new capture. An optional field alone would leave downstream consumers guessing about freshness and provenance. [ARCHITECTURE.md §§2–7, 10, 12](../../ARCHITECTURE.md) · [ROADMAP.md §§4–5](../../ROADMAP.md)

**Correction.** Let Phase 1 establish a small hook-to-host message and reuse the host when the second game lands. Use Phase 2 to refine the consumer-facing contract from both games. Give process/session lifecycle, game-specific decoding, and window or presentation state clear ownership. Preserve captured Japanese text and let consumers derive their own forms. Revisit how updates correlate to active dialogue when evidence supports it. Engine hierarchies, process splits, plugin systems and a universal event envelope can wait for a demonstrated need.

### R3. Distinguish milestone numbers from actual dependencies

Phase 1 already needs hook-to-host communication and a way to choose each hook, while Phase 2 says to establish communication and adapter boundaries. Phase 3 combines rendering and script metadata even though each serves a separate feature. Phase 4 chooses a runtime and interaction surface and Phase 5 promises to display results, while Phase 6 owns the main interface and storage. Section 12 permits overlap but leaves some implied dependencies in place. [ARCHITECTURE.md §§4, 8–9, 13](../../ARCHITECTURE.md) · [ROADMAP.md §§4–9, 12](../../ROADMAP.md)

**Correction.** Describe Phase 2 as stabilizing the interfaces already proven in Phase 1. Give positioning and script metadata separate outputs and handoffs. Let dictionary work depend on a viable mapping path for the target game and translation on a usable dialogue stream and provider, with native metadata as an enhancement. Define the minimal lookup, result and settings surfaces needed in Phases 4 and 5. Retain the broader game library and persistent interface for Phase 6. Track success independently by game, while keeping the two-game milestone where it serves the product goal.

### R4. Define observable acceptance scenarios as each feature is scheduled

Later acceptance criteria such as “reliably corresponds,” “appropriate contextual information,” and “sufficiently reliable for everyday gameplay” need agreed scenarios. The vision correctly distinguishes observable captures from actual reading, yet Phase 6 could still count redraws, idle time or repeated capture as read activity. Translation requirements cover failure in general but say little about ambiguous results or a late response arriving after dialogue has changed. [VISION.md §§3, 5–7, 12](../../VISION.md) · [ARCHITECTURE.md §§6.4, 7, 9–11, 15](../../ARCHITECTURE.md) · [ROADMAP.md §§7–10](../../ROADMAP.md)

**Correction.** When assigning these phases, agree on supported display modes and focus behavior, multiline lookup and alignment cases, ambiguous or unavailable translations and how to display them, and replayable examples for counts and session boundaries. Cover delayed results and loss of a provider without blocking capture. Before enabling remote translation, confirm the provider's permitted access and define what dialogue and context leave the device and when. Define what history and statistics store, retain and allow the user to clear before persistent collection ships. For replacement, compare the scenarios the owner actually uses against each reference application, recording accepted regressions and unsupported cases per game. Set numeric thresholds after collecting a baseline where they would improve the decision.

### R5. Make AGENTS.md a shorter operational guide

Task types, scope controls, fallback protection, evidence expectations and owner authority are practical. Sections 1, 5 and 7 restate product and architecture material. Sections 3, 10 and 11 repeat parts of the handoff and reporting workflow, while §§4 and 8 repeat the investigation-to-implementation boundary. The six evidence labels can invite overlapping classifications. The unconditional-sounding documentation update and the reporting form can also be read as applying to every task even when it has a narrow file scope. [AGENTS.md §§1–12](../../AGENTS.md) · [VISION.md §10](../../VISION.md) · [ARCHITECTURE.md §§2, 18](../../ARCHITECTURE.md)

**Correction.** Keep operational rules and links in AGENTS, and place detailed investigation and completion checklists in optional templates. Report observed facts, interpretation and unknowns in whatever format makes them clear. Reserve architectural approval for project-level decisions and allow reversible, in-scope choices with assumptions recorded where relevant. Clarify that a task's authorized files and publishing instructions govern any proposed documentation update. Preserve the prohibition on disturbing the fallback applications and the requirement to disclose unperformed validation.

### R6. Give each document one primary job and fix the stale status

`STATUS.md` marks `README.md` pending even though it exists and serves as the front door. Its “next planned actions” and architecture questions duplicate the roadmap and architecture. The architecture's “Established” heading for adapters contains proposed identifiers, which Status correctly labels as proposed. The vocabulary in `ARCHITECTURE.md` itself is workable, but scope-specific labels would make it harder to confuse a decision with evidence of compatibility. [README.md, Project status and Documentation](../../README.md) · [STATUS.md §§2, 5, 7–10, 13](../../STATUS.md) · [ARCHITECTURE.md §§1, 5, 16–18](../../ARCHITECTURE.md) · [ROADMAP.md §§12–13](../../ROADMAP.md)

**Correction.** Update the stale README entry in an authorized status maintenance change and link this review when recording the outcome. Keep README as a short introduction and pointer to current status, VISION as the home for product outcomes, ARCHITECTURE for decision status and responsibilities, ROADMAP for sequencing and gates, STATUS for current work and blockers, and AGENTS for execution rules. Use `docs/decisions/` for the rationale of substantial approvals and link from the architecture. Keep short orientation summaries wherever useful and link to the source for changeable detail.

## Optional improvements

- Add a small glossary once terms recur in issues. Useful candidates include Agent versus Frida instrumentation scripts, capture versus visible dialogue occurrence, and positioning versus overlay. Place precise semantics with the relevant subsystem as they become known. [VISION.md §§4–5](../../VISION.md) · [ARCHITECTURE.md §§4, 6–8](../../ARCHITECTURE.md)
- Add a compact per-game capability and reference comparison before replacement testing. Borrow the existing status overview and capture only material differences in tested builds, dialogue surfaces, lookup and translation availability. [STATUS.md §§4–6](../../STATUS.md) · [ROADMAP.md §10](../../ROADMAP.md)

## Questions to defer to technical investigation

| When | Question and evidence expected |
| --- | --- |
| Phase 0 | Which game/build provides the most practical starting point? Which Frida host approaches and bindings are usable on the target environment? What dependencies and license conditions apply to each potentially reusable component? Record the evidence behind a recommendation. [ROADMAP.md §3](../../ROADMAP.md) · [ARCHITECTURE.md §§3, 14](../../ARCHITECTURE.md) |
| Phases 1–2 | Which dialogue occurrences, partial captures, redraws and restarts are observable in each game, and what contract is sufficient? Compare actual sequences before choosing identity or duplicate handling. [ROADMAP.md §§4–5](../../ROADMAP.md) · [ARCHITECTURE.md §6](../../ARCHITECTURE.md) |
| Phases 3–4 | What positioning source and Yomitan interaction surface work for each game and supported display mode? Validate text-to-display alignment and overlay behavior before committing to a frontend or coordinate model. [ROADMAP.md §§6–7](../../ROADMAP.md) · [ARCHITECTURE.md §§7–8](../../ARCHITECTURE.md) |
| Phases 3 and 5 | Do native script identifiers correspond to TITDB identifiers across representative scenes, and do they improve results over existing contextual matching? Evaluate fallback behavior when context is missing. [ROADMAP.md §§6, 8](../../ROADMAP.md) · [ARCHITECTURE.md §9](../../ARCHITECTURE.md) |
| Phase 6 | Which metrics can be supported by observed gameplay and what storage is sufficient for the chosen retention and access requirements? Avoid settling the database or treating captured text as completed reading at the outset. [VISION.md §7](../../VISION.md) · [ARCHITECTURE.md §§10–11](../../ARCHITECTURE.md) · [ROADMAP.md §9](../../ROADMAP.md) |

## Phase 0 readiness

**Ready to begin Phase 0 once the owner records the first task's bounds, evidence and approval expectations, and a working handoff route.** One short owner-approved assignment can address the three critical findings. The status correction and documentation cleanup can proceed separately. The stack, detailed component interfaces and game-specific feasibility remain open for investigation. Phase 1 readiness depends on the resulting evidence and the owner's recorded decision.
