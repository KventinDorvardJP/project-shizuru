# Project Shizuru — Development Status

Last updated: 2026-12-03

## 1. Current project state

**Development stage:** Initial planning and repository preparation

**Current roadmap phase:** Phase 0 — Technical preparation (not yet started)

**Active development task:** None

Project Shizuru is currently establishing its foundational documentation and development workflow.

No Shizuru application code has been implemented yet.

The initial development objective is to establish an independent Frida-based text-hooking subsystem supporting Rewrite+ and Trails of Cold Steel III.

## 2. Foundational documentation

| Document | Status |
|---|---|
| `AGENTS.md` | Initial version prepared |
| `VISION.md` | Initial version prepared |
| `ARCHITECTURE.md` | Initial version prepared |
| `ROADMAP.md` | Initial version prepared |
| `STATUS.md` | Initial version prepared |
| `README.md` | Pending |

The foundational documentation has been prepared through discussions between the project owner and cloud ChatGPT.

Technical review by local Codex has not yet been performed.

## 3. Roadmap progress

| Phase | Status |
|---|---|
| Phase 0 — Technical preparation | Not started |
| Phase 1 — Independent text extraction | Not started |
| Phase 2 — Shared application infrastructure | Not started |
| Phase 3 — Game metadata and rendering investigation | Not started |
| Phase 4 — Direct in-game Yomitan integration | Not started |
| Phase 5 — English translation subsystem | Not started |
| Phase 6 — Reading statistics, storage and interface | Not started |
| Phase 7 — Stabilization, optimization and replacement | Not started |

Refer to `ROADMAP.md` for phase objectives and acceptance criteria.

## 4. Current application capabilities

| Capability | Shizuru status |
|---|---|
| Game-process detection | Not implemented |
| Frida attachment | Not implemented |
| Independent text extraction | Not implemented |
| Game adapters | Not implemented |
| Dialogue event processing | Not implemented |
| Screen-position mapping | Not implemented |
| In-game Yomitan lookup | Not implemented |
| Translation subsystem | Not implemented |
| TITDB provider | Not implemented |
| Reading statistics | Not implemented |
| Dialogue history | Not implemented |
| Persistent storage | Not implemented |
| Game library | Not implemented |
| Graphical interface | Not implemented |

## 5. Supported games

| Game | Identifier (proposed) | Status |
|---|---|---|
| Rewrite+ | `rewrite` | Initial target; not implemented |
| Trails of Cold Steel III | `sen3` | Initial target; not implemented |

## 6. Existing reference applications

### Rewrite Reader

Existing functional application providing:

- Japanese dialogue extraction.
- Calibrated in-game dictionary overlay.
- Yomitan integration.
- Reading statistics.
- Native window tracking.

### kiseki-texthooker

Existing functional application providing:

- Japanese dialogue capture through Agent or OCR.
- TITDB translation retrieval.
- Contextual dialogue matching.
- Yomitan integration.
- Experimental OCR-based in-game character positioning.

Both applications remain available as reference implementations and functional alternatives.

Their source code and reusable components have not yet been evaluated specifically for the new Shizuru architecture.

## 7. Established technical direction

- Frida-based instrumentation.
- Independent operation without Agent as an external runtime dependency.
- Modular game-specific adapters.
- Shared dialogue event representation.
- Direct in-game Yomitan integration.
- Extensible English translation subsystem.
- TITDB as the initial provider for supported Kiseki games.
- Windows as the initial target platform.

Refer to `ARCHITECTURE.md` for detailed architectural direction and decision status.

## 8. Outstanding technical questions

- Suitability of Rust and its Frida bindings.
- Initial backend technology selection.
- Existing Agent hook compatibility and reuse requirements.
- Practical starting game for the first text-hooking prototype.
- Reusability of existing application components.
- Feasibility of native character-position extraction.
- Feasibility of native script identifier extraction.
- Frontend and Yomitan integration approach.

These questions are not necessarily blockers to the entire project.

They should be investigated according to the priorities established in `ROADMAP.md`.

## 9. Known blockers and limitations

No confirmed implementation blockers have been identified yet.

Technical feasibility has not been independently established for the proposed Shizuru architecture.

GitHub-based task exchange and local Codex access to GitHub issues have not yet been verified.

## 10. Next planned actions

1. Complete foundational repository documentation.
2. Review the documentation collectively using local Codex.
3. Resolve significant ambiguities or contradictions identified during review.
4. Establish the GitHub-based task and reporting workflow.
5. Begin Phase 0 technical investigations.
6. Select an initial implementation approach based on verified findings.

These planned actions do not constitute authorization to begin implementation.

## 11. Active tasks

None.

Future active tasks should reference their corresponding GitHub issues where applicable.

## 12. Recent significant changes

### 2026-12-03

- Established the initial Shizuru project vision.
- Established permanent development instructions.
- Prepared the preliminary architecture and development roadmap.
- Defined English translation retrieval as a general application capability independent of TITDB.
- Established the intended cloud ChatGPT, local Codex and GitHub development workflow.

## 13. Status document maintenance

Update this document when significant development progress occurs, including:

- Completion of a development task or milestone.
- Changes to the active development phase.
- Introduction of working application capabilities.
- Addition of supported games.
- Discovery or resolution of significant blockers.
- Approval of major architectural decisions.
- Changes to immediate development priorities.

Keep this document focused on the current project state.

Detailed task history belongs in GitHub issues and commits.

Detailed technical findings belong in `docs/investigations/`.

Architectural decisions belong in `ARCHITECTURE.md` or `docs/decisions/`.

Do not report planned or untested functionality as implemented and verified.

Update the last-modified date whenever this document is revised.