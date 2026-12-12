# Kagari–Kotori workflow and authority split

- **Status:** Approved by the project owner in [issue #39](https://github.com/KventinDorvardJP/project-shizuru/issues/39).
- **Date:** 2026-12-12. Amended by the [owner-authorized delegation and integration follow-up](https://github.com/KventinDorvardJP/project-shizuru/issues/39#issuecomment-7654976955) and [model registry amendment](https://github.com/KventinDorvardJP/project-shizuru/issues/39#issuecomment-7655706767).
- **Scope:** Workflow and agent instructions. This decision authorizes no production implementation.

## Decision

Kventin Dorvard remains the final authority for product direction, priorities, project-level architecture, development policy and acceptance. Kotori, in the ChatGPT Project, supports owner-facing planning and coordination: convert agreed work into actionable GitHub issues, explain technical reports, assist with brainstorming or requested second opinions, and record authorized acceptance. Kagari, in local Codex, leads technical execution of assigned issues: inspect the local checkout and evidence, select and scope agents, verify results independently, review changes, coordinate focused in-scope corrections and recommend technical readiness.

The owner and Kotori agree the objective; the issue and authorized amendments define the assignment; Kagari owns technical decisions and execution within that scope; the owner decides acceptance; Kotori records that decision and verifies closure. Routine, reversible corrections within the active authorization do not require a new issue or Kotori approval. Material scope, product direction, architecture, policy or priority changes require owner approval.

Kotarou handles implementation-oriented research; Sol handles routine production work; Lucia handles complex production development; Astra handles difficult technical research. Terra, Luna and independent reviewers perform focused verification, documentation and review. Roles are responsibilities with designated models listed in [AGENTS.md](../../AGENTS.md#model-registry). Kagari proactively chooses the next in-scope technical action. New engineering issues normally name Kagari as lead; explicitly owner-authorized direct assignments remain valid. Investigation, implementation, verification and corrections may share one issue when its scope authorizes them; research alone does not authorize production integration.

Kagari uses native subagents for appropriate scoped tasks and corrections where authorized and supported. Select the designated model in the [AGENTS.md registry](../../AGENTS.md#model-registry), choose supported task-appropriate reasoning, verify settings at the earliest checkpoint using local session metadata when available, and record requested versus confirmed settings with provenance on GitHub. Mark unknowns honestly and obtain owner approval before substituting. If direct delegation is unavailable or unsafe, use a concise owner-mediated handover. Independent reviewers are launched manually by the owner only, on Kagari or Kotori's request. Both routes require explicit roles, matching guides, issue links and non-overlapping assignments.

Kagari owns final integration. Coordinate interfaces, dependencies and commit order, preserve unrelated work, resolve in-scope integration defects and validate the combined revision. Before directing corrections, independently check consequential claims against primary evidence, relevant cross-component paths and focused tests as risk warrants. Consolidate findings and avoid redundant reviews.

## Consequences and boundaries

- Record substantive assignments, reviews, corrections, integration decisions and completion reports on GitHub by default. Authorized agents post their own attributed reports when able. Otherwise Kagari relays them with attribution. Verify posts and keep private evidence local. Kotori checks published status and must not claim access to uncommitted local state.
- Planning, investigation, implementation and review are distinct authorization scopes, not necessarily separate issues. One issue can authorize multiple stages; research alone does not authorize production integration, and later out-of-scope work needs owner authorization.
- Kagari reports the reviewed revision, actual validation, evidence provenance, limitations and recommendation. The owner retains acceptance authority; experimental success does not imply production qualification.
- The workflow applies to repository/session instructions only. Existing project development priorities and technical acceptance boundaries remain unchanged by this role change.

## Authoritative instructions

- Shared rules, role-selection convention and complete role directory: [AGENTS.md](../../AGENTS.md).
- Role-specific responsibilities: [Kotori](../agents/kotori-project-instructions.md), [Kagari](../agents/kagari.md), [Kotarou](../agents/kotarou.md), [Sol](../agents/sol.md), [Lucia](../agents/lucia.md), [Astra](../agents/astra.md), [Terra](../agents/terra.md), [Luna](../agents/luna.md), [independent reviewers](../agents/reviewers.md).
