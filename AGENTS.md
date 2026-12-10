# AGENTS.md — Project Shizuru

## Project references

The GitHub repository is the source of truth for project work. Consult the documents relevant to the task.

| Document | Purpose |
| --- | --- |
| [README.md](README.md) | Project introduction, setup and usage |
| [VISION.md](VISION.md) | Product goals, requirements and scope |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Approved decisions, proposals and open questions |
| [ROADMAP.md](ROADMAP.md) | Milestones, dependencies and acceptance criteria |
| [STATUS.md](STATUS.md) | Current work, progress and blockers |

Flag conflicts between the task, documentation and implementation. The project owner approves changes to product direction, project-level architecture and development policy. Make routine, reversible choices within the task and document assumptions that affect the result. Treat proposed or undocumented decisions as open.

## Workflow and task scope

Cloud ChatGPT supports planning and review. Local Codex handles repository work, investigations and testing. Record assignments, decisions and outcomes in GitHub so the work can continue across sessions. When assigned an issue, read it and the relevant comments, then follow the owner's scope, deliverables and publishing instructions.

- **Investigation.** Gather evidence and assess feasibility. Use diagnostic scripts or prototypes within the assigned scope. Production integration requires a separate implementation authorization.
- **Planning.** Prepare proposals, specifications or milestone changes. An approved plan defines direction. Implementation requires an assignment.
- **Implementation.** Deliver and validate the authorized functionality and related documentation. Subsequent roadmap work requires its own assignment.
- **Review.** Identify defects, risks and improvements. Apply corrections when the owner authorizes them.

## Development principles

- Prioritize correctness and reliability. Establish the basic workflow first and optimize measured bottlenecks.
- Prefer deterministic dialogue extraction where practical. Preserve the original Japanese text and keep speaker information, script context and positions optional for basic capture.
- Keep game-specific behavior separate from shared functionality. Follow the approved boundaries in [ARCHITECTURE.md](ARCHITECTURE.md).
- Reuse proven implementations where they fit, respect licenses, and avoid unnecessary rewrites, dependencies and recurring costs.
- Keep Rewrite Reader and kiseki-texthooker available as working fallbacks until Shizuru can replace them reliably. Modifying, removing or disrupting either reference application requires explicit authorization.
- For official localization retrieval, correctness means identifying the corresponding official source and displayed page. Reproduce that localization faithfully, including omissions, rewrites and mistranslations; semantic similarity is not a requirement, and a discrepancy alone is not a correspondence defect. Keep optional machine translation of captured Japanese separate from, and unable to replace, correct or veto, the official result.

## Evidence and reporting

For agent-requested CS3 live tests, replace `--gameplay` with `--indices` and keep character boundaries and the persistent status panel enabled. Retain the assignment's feature flags and custom index path. Enable specimen collection only when assigned. Hold Shift when testing dictionary OCR. Report mapping failures by the displayed session and page IDs, and correlate them with the private log. Character indices identify positions in the captured text. Use the terminal ready acknowledgement to confirm attachment, since the overlay session starts before the hooks are ready.

Record detailed findings in `docs/investigations/`, substantial approved decisions in `docs/decisions/`, and subsystem specifications in `docs/specifications/` as needed. Keep issue summaries and links with the corresponding task.

Distinguish observations, interpretations and open questions. Include the revisions, environment, method and results needed to reproduce material findings. State whether an investigated approach is feasible, infeasible or inconclusive within the tested scope.

Validate changes against the assignment. Report what changed, what was tested, what could not be verified and whether the acceptance criteria were met. Update project documentation when the task authorizes it and changes the recorded state or an approved decision.

## Git and publishing

- For explicitly authorized tasks, you may commit and push directly to `main` unless the owner requests a separate branch. Follow any task-specific publishing instructions. Merging another branch requires authorization.
- Keep commits scoped to the task, preserve unrelated changes and reference the issue when applicable.
- Keep credentials, secrets and proprietary game assets out of commits.
- Do not force-push or perform destructive Git operations.
