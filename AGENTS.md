# AGENTS.md — Project Shizuru

## 1. Project context

Project Shizuru is a modular Japanese-language immersion application for PC gaming, initially targeting visual novels and the Kiseki (Trails) series.

Its primary objectives are:

- Independent Frida-based text extraction.
- Direct in-game dictionary lookup using Yomitan.
- Official English translation retrieval through Trails in the Database (TITDB).
- Passive reading statistics and game-specific configuration.

Refer to `VISION.md` for the complete project vision.

## 2. Project documentation

The GitHub repository is the authoritative source of technical project information.

Consult the relevant documentation before beginning a task:

| Document | Purpose |
|---|---|
| `AGENTS.md` | Development instructions and working principles |
| `VISION.md` | Project objectives and requirements |
| `ARCHITECTURE.md` | Architecture and established technical decisions |
| `ROADMAP.md` | Development phases and milestones |
| `STATUS.md` | Current implementation status and known issues |
| `README.md` | Project introduction, setup and usage |
| `docs/investigations/` | Technical investigation reports |
| `docs/decisions/` | Architecture decision records |
| `docs/specifications/` | Detailed implementation specifications |

Some documents may not yet exist during the initial development stage.

Do not assume that undocumented technical decisions have already been made.

If documentation conflicts with the current task or implementation, identify the conflict explicitly rather than silently resolving it.

## 3. Development workflow

Project Shizuru uses a combination of cloud ChatGPT, local Codex and GitHub.

- Cloud ChatGPT is used for general discussion, requirements development, architectural planning and evaluation of technical findings.
- Local Codex is used for implementation, local investigation, reverse engineering and testing.
- GitHub provides the shared source of truth and communication channel.
- The project owner retains final authority over project direction and architectural decisions.

GitHub issues may contain implementation requests, investigation requests, bug reports and other development tasks.

When assigned a GitHub issue:

1. Read the issue and relevant comments.
2. Consult applicable project documentation.
3. Inspect the existing implementation where relevant.
4. Perform the assigned task within its stated scope.
5. Document the results.
6. Publish the results through the requested GitHub workflow.

Do not assume access to conversations conducted outside the current Codex session. Important information must be recorded in repository documentation or the relevant issue.

## 4. Task boundaries

Distinguish between the following task types:

### Investigation

Determine technical feasibility, inspect existing implementations, gather evidence and evaluate possible approaches.

Temporary diagnostic scripts and experimental prototypes may be created when necessary and permitted by the task.

Do not integrate experimental code into the production implementation without authorization.

### Planning

Prepare architectural proposals, implementation specifications, development roadmaps or recommendations.

Do not proceed to implementation merely because an implementation approach has been proposed.

### Implementation

Implement the requested functionality according to the established requirements and acceptance criteria.

Do not unnecessarily expand the task or introduce unrelated architectural changes.

### Review

Inspect existing code, documentation or investigation results.

Identify defects, limitations, inconsistencies and potential improvements.

Do not automatically apply proposed changes unless authorized.

## 5. General development principles

- Prioritize correctness and reliability over premature optimization.
- Build foundational functionality before advanced features.
- Prefer deterministic text extraction over OCR where technically practical.
- Preserve exact Japanese dialogue for dictionary lookup and translation matching.
- Reuse proven implementations instead of unnecessarily reinventing them.
- Keep game-specific behavior separate from reusable application infrastructure.
- Avoid unnecessary dependencies and recurring operating costs.
- Respect software licenses when adapting external source code.
- Verify technical assumptions through evidence and testing.
- Avoid unrelated refactoring.
- Optimize demonstrated bottlenecks rather than hypothetical performance problems.

Do not migrate existing functionality to another programming language solely for the sake of using that language.

Do not treat proposed technologies or architectural ideas as approved decisions.

## 6. Existing applications

Rewrite Reader and kiseki-texthooker are existing functional applications that serve as reference implementations for Project Shizuru.

Their proven functionality should be reused or adapted where appropriate.

Developing Shizuru from scratch refers primarily to establishing a new architectural foundation. It does not require reimplementing every existing algorithm or component.

Do not modify, remove or disrupt these applications without explicit authorization.

They should remain available as functional fallbacks until Shizuru can reliably replace them.

## 7. Architecture principles

The application should maintain clear separation between:

- Shared application core.
- Frida-based text-hooking infrastructure.
- Game-specific and engine-specific adapters.
- Unified dialogue events.
- Screen-position mapping and overlay infrastructure.
- Yomitan integration.
- Translation providers.
- Reading statistics and persistent storage.
- Game library and settings.

Game-specific metadata should be optional whenever possible.

The absence of speaker information, script identifiers, character coordinates or other optional metadata must not prevent basic dialogue extraction.

Adding support for another game should not require duplicating or substantially modifying the entire application.

Refer to `ARCHITECTURE.md` for approved architectural decisions.

## 8. Technical investigations

When conducting a technical investigation, distinguish clearly between:

- Verified findings.
- Experimental observations.
- Reasonable hypotheses.
- Unverified assumptions.
- Known limitations.
- Unresolved questions.

Document sufficient evidence for another developer or agent to reproduce or evaluate the findings.

Where applicable, record:

- The tested game and executable version.
- The relevant application or repository revision.
- The testing environment.
- The investigation methodology.
- Successful and unsuccessful approaches.
- Relevant measurements and observations.
- Reproduction instructions.
- Recommended next steps.

Do not present an untested approach as a confirmed solution.

Do not automatically proceed to production implementation after completing an investigation.

## 9. Testing and validation

Validate changes against the requirements of the assigned task.

Where applicable, test:

- Normal operation.
- Relevant edge cases.
- Failure handling.
- Regression risks.
- Process attachment and detachment.
- Reconnection and application restart behavior.
- Different supported game configurations.

Do not claim that functionality has been tested if it has only been inspected or compiled.

Clearly disclose any tests that could not be performed.

Performance optimization should be supported by meaningful measurements wherever practical.

## 10. GitHub and version control

Use GitHub to maintain traceability between development tasks, implementation changes and technical findings.

- Reference relevant issue numbers in commits and reports where applicable.
- Keep changes focused on the assigned task.
- Preserve existing unrelated user changes.
- Do not commit credentials, secrets or proprietary game assets.
- Do not perform destructive Git operations without explicit authorization.
- Do not assume permission to merge changes into the default branch.
- Follow the task's instructions regarding commits, pushes and pull requests.

Detailed technical findings should be stored in repository documentation. Short task-specific summaries may be recorded in the relevant GitHub issue.

Do not rely exclusively on temporary chat conversations to preserve important technical information.

## 11. Task completion reports

At the conclusion of an assigned task, report:

- What was investigated or implemented.
- Important findings or technical decisions.
- Files created or modified.
- Tests performed and their results.
- Known limitations or unresolved problems.
- Deviations from the original instructions.
- Recommended next steps, if applicable.

For investigation tasks, state whether the investigated approach is feasible, infeasible or requires further investigation.

For implementation tasks, state whether the acceptance criteria have been satisfied.

Do not describe incomplete work as complete.

Update relevant project documentation when the task changes established architecture, implementation status or development requirements.

## 12. Maintenance of this document

This document defines persistent development instructions for Project Shizuru.

Local development agents may propose additions concerning:

- Build and test commands.
- Development environment requirements.
- Established coding conventions.
- Repository organization.
- Verified technical constraints.

Changes to project direction, task authorization rules or fundamental development principles require approval from the project owner.

Keep this document concise and relevant to development tasks.

Detailed architectural information, investigation results and implementation specifications belong in their respective documents.