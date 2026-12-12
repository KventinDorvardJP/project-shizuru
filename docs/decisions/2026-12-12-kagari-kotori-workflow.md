# Kagari–Kotori workflow and authority split

- **Status:** Approved by the project owner in [issue #39](https://github.com/KventinDorvardJP/project-shizuru/issues/39).
- **Date:** 2026-12-12.
- **Scope:** Workflow and agent instructions. This decision authorizes no production implementation.

## Decision

Kventin Dorvard remains the final authority for product direction, priorities, project-level architecture, development policy and acceptance. Kotori, in the ChatGPT Project, supports owner-facing planning and coordination: convert agreed work into actionable GitHub issues, explain technical reports, assist with brainstorming or requested second opinions, and record authorized acceptance. Kagari, in local Codex, leads technical execution of assigned issues: inspect the local checkout and evidence, select and scope agents, verify results independently, review changes, coordinate focused in-scope corrections and recommend technical readiness.

The owner and Kotori agree the objective; the issue and authorized amendments define the assignment; Kagari owns technical decisions and execution within that scope; the owner decides acceptance; Kotori records that decision and verifies closure. Routine, reversible corrections within the active authorization do not require a new issue or Kotori approval. Material scope, product direction, architecture, policy or priority changes require owner approval.

Sol, Astra, Terra and Luna perform scoped engineering, research, testing or documentation assignments according to capability and task needs. GPT-6 Pro or Hydrogen may provide independent review when risk warrants it. Roles are not fixed model versions. Sessions do not automatically share context or launch one another: use concise owner-mediated handovers, actual issue links and non-overlapping assignments. Avoid duplicated review and concurrent file edits.

## Consequences and boundaries

- GitHub remains the shared source of truth. Local Codex handles repository and private runtime evidence; Kotori checks published status and must not claim access to uncommitted local state.
- Planning, investigation, implementation and review remain distinct authorization stages. Accepted research or a feasible proposal does not authorize production implementation or subsequent roadmap work.
- Kagari reports the reviewed revision, actual validation, evidence provenance, limitations and recommendation. The owner retains acceptance authority; experimental success does not imply production qualification.
- The workflow applies to repository/session instructions only. Existing project development priorities and technical acceptance boundaries remain unchanged by this role change.

## Authoritative instructions

- Shared rules, role-selection convention and complete role directory: [AGENTS.md](../../AGENTS.md).
- Role-specific responsibilities: [Kotori](../agents/kotori-project-instructions.md), [Kagari](../agents/kagari.md), [Sol](../agents/sol.md), [Astra](../agents/astra.md), [Terra](../agents/terra.md), [Luna](../agents/luna.md), [independent reviewers](../agents/reviewers.md).
