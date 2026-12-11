# CS3 retained P-command mapping (#33)

The normal native sampler handles sole exact-start unvoiced `#1P` and `#2P` and voiced `#1P`, `#2P`, `#4P` and `#7P`. The original capture retains the command. A complete, dismissal-bound result publishes measured cells beginning at captured scalar 3. The accompanying dictionary text starts at its own scalar zero and preserves the authored newline gaps. The projected text and cells share one positioning revision. [Issue #33](https://github.com/KventinDorvardJP/project-shizuru/issues/33) · [Positioning contract](../specifications/cs3-positioning-contract.md)

## Retained evidence and offline replay

Baseline `125c49c287f34e78077155fc47f238c4bd4fd8d5`, Windows x64, Node 24.22.2, CPython 3.12.10. The cases below use retained Japanese Steam build 16668702, Chapter 2 session `b9b6c97688e34a6fb841ff68dae63f2f`, recorded at `d05b07e`. The existing source planner and body correspondence helper checked prefix transitions and consistent complete rows for each enabled voiced value. The VM then ran the normal production hooks for all seven occurrences with shadow and specimen collection off. [#31 archive and sampling limits](cs3-remaining-native-mechanisms.md) · [#29 source correspondence](cs3-exact-start-prefix-correspondence.md)

| Form and page | Pass with recorded prefix and complete rows | Isolated production VM passes emitting bound runs | Host cells |
| --- | ---: | ---: | ---: |
| Unvoiced `#1P`, p227 | 157965 | 1/5 | 16 |
| Unvoiced `#2P`, p87 | 57985 | 1/5 | 20 |
| Voiced `#1P`, p74 | 50135 | 1/5 | 17 |
| Voiced `#2P`, p12 | 8443 | 1/5 | 27 |
| Voiced `#4P`, p6 | 4084 | 1/5 | 24 |
| Voiced `#7P`, p67 | 45870 | 1/5 | 28 |
| Unvoiced `#1P`, p178 | — | 0/5 | 0 |

Seven Chapter 2 sources were admitted. Six emitted bound runs from 6 of 35 isolated later passes. The real host projected those runs, including p227’s captured indices 3–7 and 9–19 with the newline at 8. P178’s three complete row comparisons disagreed on layout and retained only dispatch offset 0. Running its passes together also withheld geometry. The incomplete p6 pass 4457 had one observed wrapper and no exit. In session `aa8c0e777f7744ada72a2a92d7040c5b`, the extra p72 control was source-admitted but pass 48716 dropped six draws and emitted no runs. The Chapter 2 p153 control retained a non-current, untyped owner and emitted no runs under its existing policy. P-specific wrong-owner and fully qualified layout conflicts were exercised with synthetic fixtures.

- **Recorded inputs.** Prepared bytes and display cursor, parser entries, mode, prefix dispatch order and offsets (`0 → 3` or `0 → 5 → 8`), saved command-owner bytes and observed command flags, typed owner receipts, wrapper and draw operands, scratch bytes, cursor anchors, glyph keys and metrics. Positive cases use their own recorded prefix callbacks. Rows-only and capped passes supply no missing callbacks or draws.
- **Modeled prerequisites.** The VM reconstructs sparse native memory, qualified code sites, stack readability and caller slots inferred from typed binding receipts. It supplies the source-read backing memory, scratch terminators and wrapper-time command state carried forward from the preceding observation. Retained invocations run in isolated modeled sampling windows, with modeled cutoff, publication-time memory and ownership. The unreadable initial display frame, intervening changes, delayed retirement and competing complete layouts also have targeted synthetic fixtures. The historical #30 control with an added modeled callback contributes no recorded P evidence.

The host and lookup tests pass actual P VM output through the production cell mapper, overlay state and pointer/keyboard selection. They verify captured and projected scalar indices on supplementary text, authored line gaps and DOM UTF-16 conversion. OCR tests exercise fallback after malformed native results, native replacement, late OCR completion, and retirement of selections and popup requests. The Electron fixtures cover the lookup DOM, frame updates and independent official-English continuity and retirement.

```powershell
$env:SHIZURU_K4_SPECIMENS = '.local/cs3-specimens'
$env:SHIZURU_K_PREFIX_SPECIMENS = '.local/i21-chapter2-evidence/specimens'
$env:SHIZURU_TEST_PYTHON = (Resolve-Path '.venv/Scripts/python.exe').Path
node --test tests/*.test.cjs
.venv/Scripts/python.exe -m unittest discover -s tests
node tests/overlay-renderer.cjs
node tests/overlay-subtitle-layers.cjs
```

All 121 Node tests and 99 Python tests passed. Both Electron fixtures passed in the regular Windows environment. The retained tests use the two local archives configured above. The counts describe these selected invocations and cannot quantify live recovery, coverage or frame pacing.

## Natural-play check

The owner operated the qualified Japanese Steam build at 1920 × 1080 borderless after the terminal reported `sen3: ready`. The launch used indices, character borders and persistent status, with specimen collection and shadow positioning off. The live run preceded a readability cleanup of the source and host conditionals. The full offline suites were rerun after that cleanup.

```powershell
npm.cmd --prefix overlay start -- --full-client --indices --yomitan --mouse-lookup --hybrid-ocr --official-english --official-index .local/i20-index.json.gz --log
```

In session `a379446ecf374422b0355d7d999528b5`, the private log records 20 P pages publishing dismissal-bound native cells, across all six enabled forms. Every one retired on replacement or native close. The following pages are representative.

| Form | Live page and native cell count | Retirement |
| --- | --- | --- |
| Unvoiced `#1P` | p33, 24 | Close |
| Unvoiced `#2P` | p87, 20 | Close |
| Voiced `#1P` | p74, 17 | Close |
| Voiced `#2P` | p12, 27 | Replacement |
| Voiced `#4P` | p6, 24 | Replacement |
| Voiced `#7P` | p67, 28 | Replacement |

- **Lookup, input and shutdown.** The owner focused on pages without native mapping and did not check targeting on a native P page. The log shows native Yomitan results on other dialogue. First- and later-character mouse and keyboard targeting and Yomitan results on a native P page remain qualified offline only. Normal advance and close produced the expected retirement events. The overlay logged exit 0 and CS3 stayed running.
- **OCR.** On unvoiced `#2P` p34, the sampler withheld native geometry after fully sampled layouts conflicted. Two early Auto area attempts abstained. Windows OCR subsequently published 14 cells, and the log records OCR-attributed physical selection before close. Windows OCR and PP-OCRv5 also supplied cells on other pages. Real Windows OCR-attributed Yomitan results were observed elsewhere in the session.
- **Official English and placement.** The local provider returned an official page for each of the 89 occurrences. Auto placement evidence was recorded separately from provider success.

The #30 added-form gap and #32 interaction limits remain as recorded in their qualification reports. General coverage and frame pacing remain unmeasured. #33 remains open for Kagari review and owner acceptance.

## Focused interaction follow-up

The opt-in `--test-target p-prefix` cue uses the current sampled, dismissal-bound native P result and its usable lookup projection. The diagnostic surface shows the exact form, voice status and page number. The large banner collapses during Shift-held lookup while the persistent status marker remains. [Assignment](https://github.com/KventinDorvardJP/project-shizuru/issues/33#issuecomment-7605946397)

All 34 affected Node tests and both Electron fixtures passed. The fixtures cover target eligibility, OCR replacement, retirement, banner rendering and independent English continuity. The launcher help was also checked.

The live log identifies revision `61e13e03ac1dd106f3fccdd290bcde0416c3d06e`. Session `f5bc9b18d06b423690d78b46cc263f94` attached after `sen3: ready` at 1920 × 1080 borderless. The launch used the same flags and index above with `--test-target p-prefix` added. Specimen collection and shadow positioning were off.

| Native P page | Input | Captured scalar → dictionary scalar | Evidence |
| --- | --- | --- | --- |
| p69, unvoiced `#1P`, 7 cells | Mouse and keyboard first and later | Both 3 → 0, mouse 6 → 3, keyboard 5 → 2 | Real Yomitan results on all four selections; cleared and retired on native close |
| p6, voiced `#4P`, 24 cells | Keyboard first and later, mouse later | Keyboard 3 → 0 and 6 → 3, mouse 6 → 3 and 20 → 17 | Real Yomitan results; cleared and retired on replacement |
| p12, voiced `#2P`, 27 cells | Mouse and keyboard later | Mouse 22 → 19, keyboard 21 → 18 | Real Yomitan results; cleared and retired on replacement |
| p17, voiced `#2P`, 2 cells | Mouse and keyboard first | 3 → 0 with each input | Real Yomitan results; cleared and retired on native close |
| p67, voiced `#7P`, 28 cells | Mouse first and later | 3 → 0 and 21 → 18 | Real Yomitan results; cleared and retired on replacement |

These representative receipts join native-attributed selections to their popup requests. The p6 keyboard trace also crossed the authored newline gap at captured index 13. Ordinary advance and close appear as normal retirement events in the log. The owner reported no issues on the tested dialogue lines. The local official-English provider returned a page for all 89 captured occurrences in the follow-up session. The check qualifies the exercised lookup paths and lifecycle on these pages.
