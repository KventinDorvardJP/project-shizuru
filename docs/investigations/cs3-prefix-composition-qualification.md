# CS3 measured prefix composition qualification (#35)

The shared measured-body sampler supports the 47 short entry, voice and ordered-token forms accepted in #34. A complete result preserves the original Japanese capture and gives each visible cell its captured scalar index. Dictionary lookup starts at the first body scalar. The host publishes cells and the verified projection in the same positioning revision. [Issue #35](https://github.com/KventinDorvardJP/project-shizuru/issues/35) · [Accepted research and forms](cs3-leading-prefix-compositions.md#recommended-implementation-assignment) · [Positioning contract](../specifications/cs3-positioning-contract.md)

## Offline results

Baseline `bbd94e47c7ef41dc7999865a1bc398fa53d06d0d`, Windows x64, Node 24.22.2, CPython 3.12.10 and Electron 44.10.1. The installed Japanese Steam build 16668702 executable matched the qualified image fingerprint. The nine-session archive supplies the original #34 operands.

- **Source admission.** The production decoder reproduced all 492 saved captures. It admitted 440 sources, up from 333, including 107 new occurrences. The 47 enabled forms comprise 10 exact unvoiced, five exact voiced, 19 separator unvoiced and 13 separator voiced. Admission checks the source snapshot and capture correspondence. #34 found 92 joint observations among the 107 sources.
- **Production hooks and host geometry.** One retained joint invocation per form ran through the ordinary hooks in isolated VM windows, with shadow and collection off. All 47 selected passes emitted dismissal-bound measured runs and the host published all 47 results, totaling 1,158 cells at the expected indices. All 47 retired on a modeled native close. The [receipt table in the test](../../tests/sen3-k4.test.cjs) records the session prefixes, page and invocation IDs, independent offsets and cell counts.
- **Binding controls.** The production path withheld split observations, missing transitions, capped or unfinished bodies, and cases outside the source plan. Synthetic fixtures also withhold after stale source or preparation, mismatched entry and command owners, disabled, missing or reordered dispatches, nonempty or unreadable scratch, unmatched wrappers, partial or capped bodies and conflicting complete layouts. A fresh, complete and consistent pass can recover.
- **Lookup and presentation.** Host and overlay fixtures exercised exact capture, empty and variable retained prefixes, multiline and supplementary scalar indices, malformed and stale metadata, OCR-to-native replacement, late OCR, mouse and keyboard targeting, popup retirement and viewport loss. Both target selectors ran through the Electron surfaces and private full-log path. The composition fixture covers Shift release across a page and input gate replacement. The independent English layer continues through lookup changes and retires on placement, page or focus changes.

### Representative receipts

The page and pass IDs below refer to Chapter 2 session `b9b6c97688e34a6fb841ff68dae63f2f`.

| Page and pass | Offline result |
| --- | --- |
| p46 / 30670 | Voiced separator, byte start 24 with 10 retained scalars. The 23 cells address captured indices 10–20 and 22–33. The authored newline at captured 21 maps to lookup scalar 11. |
| p150 / 102276 and p318 / 217763 | Voiced exact start. P150 starts at byte 17 with identity projection and 20 cells. P318 starts at byte 12 with five retained scalars and six cells. |
| p92 / 60822 and p331 / 226649 | P92 capture cleanup removes the exposed `#M_A`, leaving three retained color-command scalars and 32 cells. P331 retains ten bracket-command scalars and yields 24 cells. |
| p28 / 18717 and 18956, p229 / 159084 | P28's prefix and rows are in separate passes. P229 records only the initial dispatch on its complete rows pass. Both voiced forms are outside the allowlist. |
| p95 / 63203 and p371 / 252433 | P95 is source-admitted and withheld because its capped record lacks a complete terminal body. P371 is unfinished and its form remains outside the allowlist. |
| p336 / 229911 and p165 / 115147 | Source admission withheld alternate ownership with inline color flushes on p336 and the long bracket operand on p165. |
| p178 / 123467, 123712 and 123721 | The existing P source policy admits p178. Its recorded row layouts disagree and its retained prefix callbacks are incomplete. The production VM withheld all geometry. A separate composition fixture tests rejection of conflicting complete passes. |

**Recorded operands.** Preparation bytes and display cursor, parser entry, mode and source offset, per-step dispatch cursor and flags, saved command-owner bytes, observed prefix scratch, typed owner receipts, wrapper and draw operands, row cursor anchors, scratch bytes, glyph keys and metrics. The selected positives use their own recorded prefix callbacks and body draws.

**Modeled prerequisites.** The VM builds sparse process memory, supplies qualified code sites, models stack readability and caller slots inferred from typed binding receipts, and supplies entry RBX from the recorded binding where absent. It also models wrapper-time command state, the draw scratch terminator, intermediate and publication-time memory, the unreadable initial display frame where necessary, and isolated sampling windows and close. No missing prefix or body callback is supplied for a composition positive. The counts describe selected observed invocations. Live publication timing, coverage and frame pacing remain unmeasured.

### Reproduction

```powershell
$env:PYTHONPATH = '.'
$env:SHIZURU_K4_SPECIMENS = '.local/cs3-specimens'
$env:SHIZURU_K_PREFIX_SPECIMENS = '.local/i21-chapter2-evidence/specimens'
$env:SHIZURU_TEST_PYTHON = (Resolve-Path '.venv/Scripts/python.exe').Path
.venv/Scripts/python.exe docs/investigations/cs3-renderer-research/prefix_compositions.py .local/cs3-specimens --details --forms
.venv/Scripts/python.exe docs/investigations/cs3-renderer-research/prefix_composition_checks.py .local/cs3-specimens
node --test tests/*.test.cjs
.venv/Scripts/python.exe -m unittest discover -s tests
node tests/overlay-renderer.cjs
node tests/overlay-subtitle-layers.cjs
node tests/overlay-subtitle-layers.cjs prefix-composition
```

All 130 Node tests, 101 Python tests, 28 research checks and three Electron fixture runs passed. The Electron fixtures used the regular Windows environment because Electron's renderer sandbox could not read its install directory from the Codex process sandbox. The launch flags parsed through npm with `--help`, and the index at `.local/i20-index.json.gz` loaded successfully.

## Representative live check

The owner ran `76867da4b0474f94ce608403478a4e9b8705c09a` on Japanese Steam build 16668702 at 1920 × 1080 borderless after `sen3: ready`. Session `2ca5d1a3e7714611bb039cecf6bc52d2` captured 45 naturally encountered pages. Three new forms published native geometry and logged readiness for the target cue. All three retired on native close.

| Page and qualified form | Native cells | Representative captured → lookup indices with real Yomitan results |
| --- | ---: | --- |
| p21, voiced separator `#E_8#M_0#B[7]` | 28 | Mouse 11 → 6 (request 11), keyboard 28 → 23 (request 18) |
| p32, unvoiced exact start `#1K#F#0T` | 26 | Mouse 7 → 2 (request 36), keyboard 20 → 15 (request 41) |
| p40, voiced separator `#e[4]#E[5]#M_0#B_0` | 28 | Native publication and retirement observed |

The owner reported no issues during the check. The log confirms real mouse and keyboard results on later characters and clearing on close. It contains zero target selections at lookup scalar zero, so first-body physical targeting remains qualified offline only. The overlay wrote its exit-0 summary and CS3 stayed running.

The local provider returned an official English page for all 45 occurrences. Auto placement separately localized an area on p1 and reported no reliable area on other attempts. Windows dictionary OCR published 14 cells on p34, apart from the three native targets. General live coverage, frame pacing and the existing limitations recorded for #30, #32 and #33 remain as documented.

### Test command and private diagnostics

Launch the qualified Japanese Steam build 16668702 at 1920 × 1080 borderless. Run this command from the repository root.

```powershell
npm.cmd --prefix overlay start -- --full-client --indices --yomitan --mouse-lookup --hybrid-ocr --official-english --official-index .local/i20-index.json.gz --test-target prefix-composition --log
```

Wait for `sen3: ready` and advance a few fresh pages. On one naturally encountered **TARGET PAGE — TEST IT!** with mixed prefix tokens, hold **Shift** and check that the first and a later character both give the intended real Yomitan result with the mouse and keyboard. Release Shift and check ordinary input and clearing on advance or close. Observe official English retrieval and placement independently. Stop the overlay with Ctrl+C. If no qualifying page appears in the brief check, report that outcome with the session ID.

The terminal prints the private JSON Lines log under `.local/logs/`, named `<local-start>_full.log`. Report the displayed full session, page and form with any observed problem. `test-target-ready`, `test-target-selection` and `test-target-popup` identify native target readiness, captured/projected indices, input and correlated requests. Capture, positioning, OCR, retirement and official-English events provide the separate lifecycle evidence. Specimens and shadow are off for this check.
