# CS3 Battle Notebook monster descriptions

**2026-12-14 · [Issue #44](https://github.com/KventinDorvardJP/project-shizuru/issues/44) · [Accepted at `5180425`](https://github.com/KventinDorvardJP/project-shizuru/issues/44#issuecomment-7692049661).** Native character mapping and Shift-held mouse and keyboard Yomitan worked on the tested Japanese descriptions. When native measurement is unavailable, Shift OCR can recover some positions. It can miss entire rows or descriptions.

The [Stage 1 amendment](https://github.com/KventinDorvardJP/project-shizuru/issues/44#issuecomment-7690159945) covers the selected unlocked description in 戦闘ノート. It excludes notebook English and other fields. The [Stage 2 amendment](https://github.com/KventinDorvardJP/project-shizuru/issues/44#issuecomment-7691204601) subsequently authorized the second hook for [in-battle reading](../cs3-battle-panel/README.md). There is no notebook translation request, index, subtitle or new input mode. See [usage](../../../README.md#battle-notebook-monster-descriptions) and the [positioning contract](../../specifications/cs3-positioning-contract.md#battle-notebook-descriptions).

## Conditions and revisions

- Japanese Steam CS3 build 16668702, x64 v1.0.7. Executable SHA-256 `d9016f20dc5b7edee40c1e8128d8badc0103491296b343984d687e2317411f53`. Windows x64, 1920 × 1080 borderless, project CPython 3.12.10, Frida 17.30.1, Node 24.22.2, Electron 44.10.1, GSM Yomitan 26.10.12.0 and JMdict.
- Private diagnostics used the accepted [#43 baseline](https://github.com/KventinDorvardJP/project-shizuru/issues/43#issuecomment-7689933673) `2e7d14783ac1e542b81a698c2f1d30e495e56e25`. The initial integrated runtime was `df601100ec5be4df12886a96bbd325a35441fe67`. The [correction](https://github.com/KventinDorvardJP/project-shizuru/commit/6608889d2eb08a2e9f5ad76ae08a43cc465fe51b) changed only hybrid OCR and its tests. Native sampling, selection, presentation and lookup are identical across these two runtime revisions.
- Astra traced the binding and contributed the bounded observer. Kotarou investigated glyph correspondence. Lucia integrated the host, overlay and OCR. Kagari checked the installed code, resources, private traces and combined implementation, ran the live sessions and repeated the tests. The owner operated CS3 and judged physical alignment and clearing. [Assignments](https://github.com/KventinDorvardJP/project-shizuru/issues/44#issuecomment-7690229344) · [Verified settings](https://github.com/KventinDorvardJP/project-shizuru/issues/44#issuecomment-7690309215)

## What the game draws

All addresses are hexadecimal RVAs. The [pinned Agent script](https://github.com/KventinDorvardJP/agent-scripts/blob/e65473c7b616749924aa0a9af0bcaeb244f35361/PC_Steam_Sen_no_Kiseki_III.js#L26-L65) and [MIT license](../../../licenses/agent-scripts-MIT.txt) matched the local Git blobs. Each of the two reference patterns occurred once. The separate `20260e` pattern and `20261c` call were reference leads at the Stage 1 checkpoint. Neither reference application changed.

- `455689` is a complete five-byte call to `301880`. Both a real description and a placeholder arrive in R9. The caller resolves the row and player record via `27b040` and `3325c0`. A missing player record or clear bit 3 at offset `21` takes the UI string `9d` route. The eligible route loads the untagged description at row offset `a8`. [The observer](../../../shizuru/engines/phyre/sen3/sen3_notebook.js) checks the dispatcher, active menu and tab, child selection, panel, matching keys, unlock bit, pointer and draw arguments before reading the Japanese.
- A category preview can keep drawing the previous panel. Redraws alone cannot start a new selection. Panel assignment, list exit, tab change, close and a completed field pass without the draw supply separate retirement signals. The observer compares the binding, source bytes and origin without a time gap. The common pass exit at `2e31d5` covers two whole register restores after Active Voice's `2e31cc` site. Disassembly confirmed complete instructions at all seven permanent sites and both temporary sites. No decoded direct branch entered their interiors.
- The renderer uses the shared mode-3 parser at `301b20`. The adapter watches `305970` and `29d8b6` on the calling thread for a single synchronous invocation, ending at `45568e`. It uses the existing flush and glyph checks, including scratch bytes, saved cursor, LF and final NUL, font keys and advances. It rechecks the source on return. Only a complete measurement supplies native positions. A watchdog bounds temporary listeners. A failed measurement leaves a separately verified binding eligible for OCR. Loss of that binding forbids both paths.

The first private probe recorded row evidence but lost its ownership summary to a diagnostic field collision. The second repeated the checks with separate fields. Across sessions `3fd4ae50dc6c422f877128fae44d7824` and `ccd045c486064aac9384af8a2023dd4c`, 52 complete invocations contained 182 rows and 2,254 glyph observations **including redraws**. Paired samples agreed. Observed x was 768, initial y 558, pitch 36 and height 32. Production reads the current origin. Of 97 draw changes in the second probe, 52 were stable unlocked selections covering 49 different runtime rows, one was locked, ten were category previews with a selection mismatch and 34 were transitions. The owner confirmed normal navigation and checked a hidden entry.

## Independent source and position checks

[The offline checker](check_notebook.py) verifies the executable, seven guard sequences, 15 call destinations, two Japanese tables and the font. Joining the installed notebook keys to the 333 status records yielded 299 candidates with 258 distinct descriptions. The observed runtime array had 381 records. Neither table ordinal nor identical prose proves display ownership.

Using the installed `font_48.itf` metrics and observed origin, the host produced 13,349 **modeled** character positions. Two candidates have two rows, 66 have three and 231 have four. The maximum advance was 26. This bounds the OCR search area. It never supplies a guessed position. These counts do not measure live coverage.

For the live comparisons, a private observer matched source digests to the installed Japanese and compared positions with separately reconstructed font runs. It correlated attachment, occurrence, request, input and captured scalar index with the renderer's visible popup response. It required a nonempty query prefix of the Japanese suffix at that index after removing line breaks. Line breaks keep their original indices but receive no cells. Session logs omit notebook text. No game assets, extracted text, private traces or frames are included here.

### Native reading

At `df60110`, session `a6c83c5e00a647a089d8df01efbc6958` produced 15 occurrences, 12 distinct bodies and 669 native cells. Every body matched an installed candidate. All coordinates agreed to the recorded thousandth of a pixel. The first occurrence preceded foreground eligibility. The remaining 14 supplied 621 cells to overlay scenes.

| Notebook occurrence | Live input | Matching visible Yomitan responses | Captured indices tested |
| --- | --- | ---: | --- |
| 2 | Mouse | 21 | Including 0 and 49 |
| 6 | Keyboard | 13 | 0 through 6 and back |

The owner confirmed alignment, both input methods and clearing. The trace contained 12 selection changes and two list exits, including repeated text with fresh identities. The last occurrence lost foreground eligibility. The direct menu-close callback, tab changes and concurrent subtitle cases have fixture coverage. No notebook English was requested. A scene submission alone does not establish physical visibility.

### Forced OCR and correction

A private diagnostic made only the notebook's optional native measurement sites unavailable. The production binding and Shift requirement stayed in place. No such switch ships. These runs measure fallback behavior under an induced failure.

- At `df60110`, session `3b48a24f46514cb8b945d5ece8c165f2` localized eight of ten attempted occurrences. All 286 published centers fell within their corresponding modeled cells. Notebook 3–5 gave 42 matching live mouse results. Notebook 11 and 13 had no reliable full-client Windows match and the optional neural stage timed out on both attempts. The owner reported missing rows and entries.
- **P2, partial recovery.** At `6608889`, hybrid OCR first crops the current description instead of searching for a dialogue panel. It retains the per-row check and full-client fallback. The first validated subset ends the search on a frame. Unmatched cells stay unavailable. The owner confirmed improvement on one entry and persistent gaps.

In session `627c5a1abc314a70ac32dba250e3d1bf`, a private comparison also ran full-client Windows OCR on the same in-memory frame. This extra work precludes normal latency claims. The table counts one publication per attempted occurrence. All 189 centers matched the corresponding modeled cells. OCR alignment ignores weak anchors such as punctuation, so the counts differ even on rows with good recognition.

| Notebook | Native text excluding LF | Full-client cells | Crop cells | Rows with crop matches |
| ---: | ---: | ---: | ---: | ---: |
| 3 | 50 | 34 | 34 | 3/4 |
| 4 | 50 | 46 | 46 | 4/4 |
| 5 | 57 | 53 | 53 | 4/4 |
| 6 | 38 | 22 | 22 | 2/3 |
| 7 | 51 | 0 | 34 | 3/4 |

With native sampling restored at `6608889`, session `d91ebfcd25104bdbbff651ba9dbe211d`, notebook 1 matched the source digest of the preceding notebook 7. Native measurement supplied all **51** positions over four rows. All matched the font model. CS3 was in the background, so this comparison establishes capture only.

No live keyboard popup was recorded in either forced run. The corrected run supplied positions without a live popup. A separate offscreen replay used the corrected cells from notebook 4 and 7, the matching installed source, production overlay and lookup state, and real Yomitan. Simulated Left/Right traversed all 46 and 34 positions in both directions. Eleven responses matched the selected text, including keyboard results on every mapped row and two pointer results. Both retirements rejected late responses. This does not qualify physical keyboard input on the fallback path.

## Regression checks and limits

At `6608889d2eb08a2e9f5ad76ae08a43cc465fe51b`, all 188 archive-enabled Node tests passed with zero skips, all 131 Python tests passed and all four offscreen Electron runs exited successfully. The layer fixtures simulate dictionary events. The separate replay above used the actual extension.

- Native admission remained at 477 of 492 archived records. Nine joint samples supplied 102 body cells. The 12 split samples still withheld geometry.
- System English retained 13 candidate occurrences for 12 selected archive slices. The v2 check preserved all 72,491 earlier pages. The display check over 72,552 pages reported zero lost bodies and zero line-break errors.
- Active Voice passed six installed site checks, selected 586 spoken spans, withheld six markers and rejected 3,516 changed identities.

The observer, host and overlay fixtures cover altered guards and source, failed installation, redraws, locked entries, repeated content across records, incomplete rows, lost returns, stale OCR and popup responses, native takeover, foreground and viewport changes, detachment and shutdown. Dialogue and Active Voice retain their own identity and subtitle state. The existing controls exercise ordinary native admission, system English, v2 preservation and Active Voice. There was no new live ordinary/system or Active Voice sample during #44. Their [#41](../cs3-native-recovery/README.md), [#42](../cs3-system-reading/README.md) and [#43](../cs3-extended-text/README.md) qualification limits stand.

The owner can use the native path on the tested surface. OCR is partial assistance. Other builds, other menus, exhaustive monster coverage and extended performance remain unqualified. A suspended game cannot signal a missed draw until rendering resumes. After a focus or viewport change, make a fresh selection. Each live session ended with an orderly detach and CS3 remained running.

## Reproduction

From the repository root, set `$game` to the installation directory. The first two checks require the project environment and the fingerprinted installed files. Use the [#42 archive environment](../cs3-system-reading/README.md#reproduction) for the complete suite. Repeat the [#43 regression controls](../cs3-extended-text/README.md#reproduction) with the existing indexes and private inputs.

```powershell
$env:PYTHONPATH = '.'
.\.venv\Scripts\python.exe -B docs/investigations/cs3-battle-notebook/check_notebook.py $game
.\.venv\Scripts\python.exe -B docs/investigations/cs3-extended-text/check_active_voice.py $game
node --test tests/*.test.cjs
.\.venv\Scripts\python.exe -B -m unittest discover -s tests
node tests/overlay-renderer.cjs
node tests/overlay-subtitle-layers.cjs
node tests/overlay-subtitle-layers.cjs prefix-composition
node tests/overlay-resize.cjs
```

Use the [configured overlay](../../../README.md#battle-notebook-monster-descriptions). The local diagnostic wrappers used the following launch arguments with boundaries and status enabled, shadow and specimen collection off. The existing v2 index is for dialogue regression only.

```powershell
npm.cmd --prefix overlay start -- --full-client --indices --yomitan --mouse-lookup --hybrid-ocr --official-english --official-index .local/i42/reading.json.gz --log
```

Wait for terminal `sen3: ready`, notebook and mouse readiness and the enabled English providers. The combined build also reports battle hook and battle English readiness. Have the owner select a fresh unlocked entry, hold Shift over first and later characters, then use Left/Right with the mouse still. Change rapidly, revisit an entry, check a hidden entry if accessible, return to categories and close. Correlate `notebook`, `notebook-selection`, `notebook-popup` and `notebook-ocr` with the displayed session and notebook number. The dialogue page summary counts a different source. For deterministic fallback and failure controls, see [host tests](../../../tests/test_sen3_notebook.py) and [observer fixtures](../../../tests/sen3-notebook.test.cjs).
