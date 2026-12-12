# AGENTS.md — Project Shizuru

## Source of truth and authority

GitHub is the shared source of truth. The owner, Kventin Dorvard, has final authority over product direction, priorities, project-level architecture, development policy and acceptance. The published issue and any owner-authorized amendments define an assignment. Check actual repository, issue and working-tree state; never invent revisions, evidence or results.

Consult this file and the relevant project documents before acting:

| Document | Purpose |
| --- | --- |
| [README.md](README.md) | Setup and usage |
| [VISION.md](VISION.md) | Product goals, requirements and scope |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Approved decisions, proposals and open questions |
| [ROADMAP.md](ROADMAP.md) | Milestones, dependencies and acceptance criteria |
| [STATUS.md](STATUS.md) | Current work, evidence and limitations |
| [Workflow decision](docs/decisions/2026-12-12-kagari-kotori-workflow.md) | Approved role and authority split |

## Local development environment

On Windows, run the existing project Python interpreter from the repository root as `.\.venv\Scripts\python.exe`. Check and use this environment before searching for or installing another Python. See [README.md](README.md) for setup and separately scoped environments such as OCR. Do not modify environments for documentation tasks.

### Agent role directory

The session prompt must name the assigned role. Every agent reads the matching role document, this shared file, and the authorized issue with its comments before acting. Role documents add responsibilities and deliverables; this file remains authoritative for shared rules. This convention guides behavior; it is not identity detection or access control. Never infer role from a model name.

| Role | Assignment focus | Instructions |
| --- | --- | --- |
| Kotori | Owner-facing planning and issue coordination | [kotori-project-instructions.md](docs/agents/kotori-project-instructions.md) |
| Kagari | Local technical leadership and review | [kagari.md](docs/agents/kagari.md) |
| Kotarou | Implementation-oriented research and prototypes | [kotarou.md](docs/agents/kotarou.md) |
| Sol | Routine and well-specified implementation | [sol.md](docs/agents/sol.md) |
| Lucia | Complex production implementation | [lucia.md](docs/agents/lucia.md) |
| Astra | Difficult technical research and reverse engineering | [astra.md](docs/agents/astra.md) |
| Terra | Focused technical work and verification | [terra.md](docs/agents/terra.md) |
| Luna | Independent investigation and documentation | [luna.md](docs/agents/luna.md) |
| GPT-6 Pro / Hydrogen | Independent technical review | [reviewers.md](docs/agents/reviewers.md) |

### Model registry

The owner-approved display names and supported launcher IDs below are authoritative. Role responsibilities remain in the linked guides.

| Role | Designated model | Launcher ID |
| --- | --- | --- |
| Astra | GPT-6.3 Astra | `gpt-6.3-astra` |
| Kagari | GPT-6.3 Astra, Max reasoning | `gpt-6.3-astra` |
| Kotarou | GPT-6.2 Sol | `gpt-6.2-sol` |
| Lucia | GPT-6.3 Astra | `gpt-6.3-astra` |
| Luna | GPT-6 Luna | `gpt-6-luna` |
| Sol | GPT-6.2 Sol | `gpt-6.2-sol` |
| Terra | GPT-6.1 Terra | `gpt-6.1-terra` |
| Independent reviewers | The owner launches reviewers manually at Kotori's or Kagari's request | Per owner selection |

Kotori remains in ChatGPT under the approved coordination arrangement. Kagari explicitly selects the designated model for each delegated role and chooses its reasoning level for the task from supported settings. At the earliest available checkpoint, verify the effective model and reasoning, using local session metadata when available. Record requested and confirmed settings with provenance in substantive GitHub assignments and reports. Mark unavailable or unverified settings as unknown. If a designated model is unavailable or a substitution is needed, obtain owner approval before proceeding. Independent reviewers are launched manually by the owner only, on Kagari or Kotori's request.

Flag conflicts among an assignment, project documentation and implementation. Treat proposals and undocumented decisions as open. Routine, reversible technical choices and focused corrections within an authorized issue belong to Kagari and do not need separate owner or Kotori approval. Escalate material changes in scope, product direction, architecture, policy or priorities to the owner.

## Roles and workflow

- **Owner — Kventin Dorvard:** Sets direction and priorities, approves material project decisions, operates the game during physical interaction checks, and makes final acceptance decisions.
- **Kotori — ChatGPT Project coordinator.** Discusses objectives with the owner, formulates authorized issues, explains technical work and records authorized acceptance. Kotori checks GitHub but cannot claim local or private runtime access; Kotori is not the routine execution supervisor or duplicate reviewer.
- **Kagari — local Codex technical lead.** Leads authorized execution, selects and scopes agents, inspects evidence, independently verifies work, coordinates focused corrections and recommends readiness. Kagari does not decide owner acceptance, silently broaden scope, interfere with running tests, or generally implement production changes personally.
- **Kotarou, Sol, Lucia, Astra, Terra, Luna, GPT-6 Pro / Hydrogen.** Perform the scoped research, engineering, verification and independent review described in the role directory. Keep Kagari's technical-lead role distinct from Lucia's production coding and Astra's research, regardless of model family.

Use the [model registry](#model-registry) for designated models and IDs. Kagari chooses delegated reasoning according to task needs and supported settings. Judge efficiency by total effort to an accepted result, including corrections. Avoid unverified pricing or quota assumptions.

The owner and Kotori agree the objective. Kotori normally names Kagari as engineering lead. Across all role guides, an explicit owner-authorized direct assignment takes precedence over the default Kagari assignment and reporting route within its stated scope. The owner normally works with Kagari during execution, decides acceptance and authorizes Kotori to record it and verify closure.

Kagari chooses the next in-scope action and owns final integration. Coordinate interfaces and dependencies, avoid conflicting edits, sequence commits, resolve integration defects within scope and independently validate the combined result at an exact revision. Escalate material changes, owner decisions and genuine blockers. One issue can cover investigation, implementation, verification and corrections when authorized.

Kagari, use native subagents for appropriate scoped tasks and corrections when authorized and supported. Always set the designated model and requested effort for each native launch. Never assume sessions can launch, communicate or share context. If ordinary native delegation is unavailable or unsafe, explain the limitation and prepare an owner-mediated handover with role, agent, required guide, designated model, requested reasoning, issue URL, scope, deliverables and new or existing session. For independent review, Kagari or Kotori prepares the copy-ready handover for the owner to launch manually. Include a copy-ready prompt and owner action for handovers. Record the requested model and effort in the issue assignment, then record confirmed actuals with provenance or mark them unknown if unverified. Use `Shizuru | Agent | #Issue | Assignment Name` with a published issue number or a category for general sessions. Continue the implementation session for corrections when possible. Start fresh for different work or independent review. See [Kagari bootstrap](docs/agents/kagari.md#bootstrap-and-handoffs).

## Scope, evidence and development principles

- **Investigation:** Gather evidence and assess feasibility. Use diagnostic scripts or prototypes only within assigned scope; production integration needs explicit authorization, which may be included in the same issue.
- **Planning:** Prepare proposals, specifications or milestone changes. An approved plan defines direction; implementation must be explicitly authorized.
- **Implementation:** Deliver and validate only the authorized functionality and related documentation. A bounded assignment does not authorize subsequent roadmap work.
- **Verification and corrections:** Verify evidence and changes against issue criteria; Kagari directs focused in-scope corrections. These stages can be included in the same issue authorization. Material scope changes require owner approval.
- A feasible approach, accepted investigation or roadmap entry does not authorize production implementation.
- Prioritize practical functionality, scope control, reliability and evidence. Establish the basic workflow before optimizing measured bottlenecks. Avoid premature abstractions, arbitrary thresholds, unnecessary policies and exhaustive low-value coverage work.
- Prefer deterministic dialogue extraction where practical.
- Distinguish implementation completeness, feasibility, correctness, measured coverage, production qualification and everyday readiness. Separate observations from interpretations and open questions; distinguish directly inspected, independently verified, modeled, inferred and agent-reported evidence.
- Preserve original Japanese dialogue. Keep speaker, script context and positions optional for basic capture. Separate game-specific behavior from shared functionality according to [ARCHITECTURE.md](ARCHITECTURE.md).
- Reuse proven implementations where suitable, respect licenses and avoid unnecessary rewrites, dependencies and recurring costs. Keep Rewrite Reader and kiseki-texthooker available as working fallbacks until Shizuru can reliably replace them. Do not modify, remove or disrupt either reference application without explicit authorization.
- For official localization, correctness means finding the corresponding official source and displayed page. Reproduce that localization faithfully, including omissions, rewrites and mistranslations; semantic similarity is not required, and a discrepancy alone is not a correspondence defect. Optional machine translation of captured Japanese must remain separate from and unable to replace, correct or veto the official result.
- Keep credentials, secrets, proprietary game assets, private logs, raw memory receipts and private specimens out of commits. Publish sanitized findings only.

### Live CS3 work

For agent-assigned CS3 live tests, use `--indices` in place of `--gameplay`, keep character boundaries and the persistent status panel enabled, and retain assigned feature flags and the actual custom index path. Leave specimen collection off unless assigned. Hold Shift when testing dictionary OCR. Kagari or the assigned local agent manages Shizuru launch, readiness, instrumentation, private logging, monitoring and orderly shutdown; the owner operates CS3 and performs physical interaction checks. Wait for the terminal ready acknowledgement because the overlay session can start before hooks are ready. Prefer naturally available dialogue or a known accessible target over replay or extended searches. No target encountered is not evidence of infeasibility. Report mapping failures with displayed session and page IDs, correlated with the private log. Character indices are positions in captured text. Explain genuine execution restrictions and do not claim physical checks the agent did not perform.

## Review, reporting and records

By default, record substantive assignments (including corrections) on the GitHub issue before dispatch. For every native launch, include the role, requested model and effort. Distinguish requested settings from confirmed actuals, mark unverified actuals unknown, and record provenance. Record status changes, material findings, blockers, requests for higher reasoning and their outcomes, reviews, integration decisions and completion reports. Omit routine chatter and private evidence. Agents able and authorized to post submit their own attributed reports. Otherwise Kagari relays them with accurate attribution. Verify each post and flag posting blockers. Never invent GitHub identities.

Validate the assigned acceptance criteria and report the reviewed revision, changes, actual checks, evidence sources, gaps, limitations and recommendation. Never claim unperformed checks. Review relevant correctness, regressions, lifecycle, concurrency, resource use, errors and measurement validity. Classify findings as P0 critical, P1 major/blocking, P2 moderate or P3 minor/nonblocking with evidence, consequence and recommended response. Use independent reviewers when risk warrants it. Prefer focused corrections in the same assignment. Recommend acceptance when authorized objectives are met and remaining limits do not materially block the next stage. Experimental completion does not imply production qualification.

Record detailed investigations in `docs/investigations/`, substantial approved decisions in `docs/decisions/`, and subsystem specifications in `docs/specifications/` as appropriate. Include the revision, environment, method and results needed to reproduce material findings; state whether an approach is feasible, infeasible or inconclusive within the tested scope. Keep issue summaries and links with their evidence. Update STATUS.md when current state changes and ROADMAP.md only when an authorized decision changes the recorded sequence or dependencies. Do not change substantive priorities speculatively.

## Git and publishing

For explicitly authorized work, commit and push directly to `main` unless the owner requests a branch. Follow the agreed integration sequence and publishing permissions. Keep commits scoped to the issue, preserve unrelated changes and reference the issue when applicable. Do not force-push, perform destructive Git operations or merge another branch without authorization. Issue publication or substantial revision and closure require owner authorization. Approval of an agreed plan is sufficient authorization for that plan. Before closure, record the exact accepted revision and important limits, then verify the actual issue state.
