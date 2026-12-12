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
| [Kagari instructions](docs/agents/kagari.md) | Local technical-lead workflow and bootstrap |
| [Kotori project instructions](docs/agents/kotori-project-instructions.md) | Copy-ready ChatGPT Project instructions |
| [Workflow decision](docs/decisions/2026-12-12-kagari-kotori-workflow.md) | Approved role and authority split |

### Agent role directory

The session prompt must name the assigned role. Every agent reads the matching role document, this shared file, and the authorized issue with its comments before acting. Role documents add responsibilities and deliverables; this file remains authoritative for shared rules. This convention guides behavior; it is not identity detection or access control. Never infer role from a model name.

| Role | Assignment focus | Instructions |
| --- | --- | --- |
| Kotori | Owner-facing planning and issue coordination | [kotori-project-instructions.md](docs/agents/kotori-project-instructions.md) |
| Kagari | Local technical leadership and review | [kagari.md](docs/agents/kagari.md) |
| Sol | Routine and well-specified implementation | [sol.md](docs/agents/sol.md) |
| Astra | Complex engineering and investigation | [astra.md](docs/agents/astra.md) |
| Terra | Focused technical work and verification | [terra.md](docs/agents/terra.md) |
| Luna | Independent investigation and documentation | [luna.md](docs/agents/luna.md) |
| GPT-6 Pro / Hydrogen | Independent technical review | [reviewers.md](docs/agents/reviewers.md) |

Flag conflicts among an assignment, project documentation and implementation. Treat proposals and undocumented decisions as open. Routine, reversible technical choices and focused corrections within an authorized issue belong to Kagari and do not need separate owner or Kotori approval. Escalate material changes in scope, product direction, architecture, policy or priorities to the owner.

## Roles and workflow

- **Owner — Kventin Dorvard:** Sets direction and priorities, approves material project decisions, operates the game during physical interaction checks, and makes final acceptance decisions.
- **Kotori — ChatGPT Project coordinator.** Discusses objectives with the owner, formulates authorized issues, explains technical work and records authorized acceptance. Kotori checks GitHub but cannot claim local or private runtime access; Kotori is not the routine execution supervisor or duplicate reviewer.
- **Kagari — local Codex technical lead.** Leads authorized execution, selects and scopes agents, inspects evidence, independently verifies work, coordinates focused corrections and recommends readiness. Kagari does not decide owner acceptance, silently broaden scope, interfere with running tests, or generally implement production changes personally.
- **Sol, Astra, Terra, Luna, GPT-6 Pro / Hydrogen.** Perform the scoped engineering, investigation, verification and independent review described in the role directory. Astra's development role is separate from Kagari even when Kagari uses an Astra-class model.

Roles are responsibilities, not fixed model versions. Adapt to actual availability. Prefer the lowest sufficient reasoning and assess efficiency by total effort to an accepted result, including corrections. Do not rely on unverified pricing or quota assumptions. The owner and Kotori agree the objective; Kotori publishes an actionable issue with references, scope, constraints and validation. Kagari then owns technical execution within that issue. An issue can contain several non-overlapping agent assignments. The owner normally works with Kagari while it is active. Kagari reports evidence and a recommendation; the owner decides acceptance; Kotori records the decision and verifies issue state.

Do not assume sessions can launch or communicate with one another. Kagari prepares concise owner-mediated handovers when a separate session is needed. Use session names `Shizuru | Agent | #Issue | Assignment Name` with a real published issue number; general sessions may use a category. Continue an existing implementation session for its corrections; use a new session for different work or independent review. Handover text identifies the assigned role and agent, session name, model/reasoning when useful, new or existing session, issue URL, scoped copy-ready prompt and owner action. Avoid contradictory assignments and concurrent edits to the same files. See [Kagari bootstrap](docs/agents/kagari.md#bootstrap-and-handoffs).

## Scope, evidence and development principles

- **Investigation:** Gather evidence and assess feasibility. Use diagnostic scripts or prototypes only within assigned scope; production integration needs a separate implementation assignment.
- **Planning:** Prepare proposals, specifications or milestone changes. An approved plan defines direction, but implementation still needs an assignment.
- **Implementation:** Deliver and validate only the authorized functionality and related documentation. A bounded assignment does not authorize subsequent roadmap work.
- **Review:** Identify defects, risks and improvements; apply routine, focused corrections within the active authorization. Material changes require owner approval.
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

Validate the assigned acceptance criteria and report the reviewed revision, changes, actual validation, what could not be verified, limitations and recommendation. Do not claim tests or evidence inspection that did not happen. Review relevant correctness, regressions, lifecycle, concurrency, resource use, errors and measurement validity. When reporting findings, assign P0 critical, P1 major/blocking, P2 moderate or P3 minor/nonblocking; give concrete evidence, consequence and recommended response. Use independent reviewers when risk warrants it. Prefer focused corrections in the same assignment. Accept bounded work when authorized objectives are met and remaining limits do not materially block the next stage; experimental completion is not production qualification.

Record detailed investigations in `docs/investigations/`, substantial approved decisions in `docs/decisions/`, and subsystem specifications in `docs/specifications/` as appropriate. Include the revision, environment, method and results needed to reproduce material findings; state whether an approach is feasible, infeasible or inconclusive within the tested scope. Keep issue summaries and links with their evidence. Update STATUS.md when current state changes and ROADMAP.md only when an authorized decision changes the recorded sequence or dependencies. Do not change substantive priorities speculatively.

## Git and publishing

For explicitly authorized work, commit and push directly to `main` unless the owner requests a branch. Keep commits scoped to the issue, preserve unrelated changes and reference the issue when applicable. Report technical outcomes on the assigned issue when requested. Do not force-push, perform destructive Git operations or merge another branch without authorization. Issue publication or substantial revision and closure require owner authorization; approval of an agreed plan is sufficient authorization for that plan. Before closure, record the exact accepted revision and important limits, then verify the actual issue state.
