# CS3 quest-start and voiced system notices

[Issue #66](https://github.com/KventinDorvardJP/project-shizuru/issues/66) · 2026-12-18 · [accepted #63 base](https://github.com/KventinDorvardJP/project-shizuru/commit/706147e4f48051eea80d8fe3fba1958cf78c05c4) · [live runtime](https://github.com/KventinDorvardJP/project-shizuru/commit/b6b7a6d3c54fa36320e262b7b414ae817882d074) · [regressions](https://github.com/KventinDorvardJP/project-shizuru/commit/116f2f12a8b1b60e819e1b0f72f4520da6b5a036)

**Feasible on the tested build.** The quest-start notice and six voiced pages all bound, supplied 128 native character cells in total and submitted their own installed English at a safe Auto position. Two of the voiced pages were continuations. The owner confirmed successful physical checks on the pages tested. The trailing-color form has measured replay evidence. The post-envelope example has only a modeled reading pass. Three other #60 forms remain unsupported.

## Which observations belong together

I checked the linked reports, original logs and available private specimens before requesting gameplay. All page numbers below are local to their session. I matched #60 packet checksums to the frozen manifest and joined by session, page, capture clock and captured Japanese. The catalog search compared complete bytes where available. A match by capture or installed bytes is a lead only.

- [#62](https://github.com/KventinDorvardJP/project-shizuru/issues/62#issuecomment-7795200329) `811cdb38f3db484abb5a00483ef2dcc6` p47 and [#63](https://github.com/KventinDorvardJP/project-shizuru/issues/63#issuecomment-7825326617) `0db3e115e26f4bb9ac2ef35cbc78fe9f` p51 match A p83 by Japanese capture. Both lacked a dismissal binding, positions and execution identity. Their host page intervals of 327 and 53 seconds overlapped later quest UI activity. Those intervals cannot establish how long the notice was visible.
- #63 p76 matches A p190. The earlier live page bound and resolved via `t0040.dat`, JP `12ce1 [0,48)` → EN `106f0 [0,45)`. There was no geometry or Auto submission before shutdown about 769 ms later. That interval remains inconclusive.
- [#60 A](https://github.com/KventinDorvardJP/project-shizuru/issues/60#issuecomment-7773362635) is `a5f71301bcb74cfda0f6db919a238e94`. **All 11 exclusions** originally reported `execution-conflict`, no dismissal-bound positions and no English. A p190 and p374 are additional #42 controls, outside the 11.
- [#58](https://github.com/KventinDorvardJP/project-shizuru/issues/58#issuecomment-7726148064) `c4d8048e239744f68c9047cd30c47691` p2 follows the envelope. Its capture and two installed candidates support a different frame. Neither establishes the historical execution.

## Recorded evidence and remaining gaps

| Pages | Owner, parser and native evidence | Reading, English and presentation |
| --- | --- | --- |
| A p83, p239 | One page with two plain segments separated by binary `07`. Invocations 57822 and 164012 each have 26 dispatches and two terminal runs of 16 and 6 cells. | Replaying those joint passes with modeled prerequisites yields bound cells. Stored OCR proposals covered five characters per attempt. Both have installed v3 candidates. Only the p83 route has fresh live proof. |
| A p316–321 | Four preparations, generations 196–199. Six complete dispatch sequences survive without terminal draws. The retained terminal draws have only dispatch zero. | Reading can bind in the complete passes with modeled ownership. Isolated terminal passes yield **zero** native cells. Modeling the missing steps yields 106 cells. Fresh live evidence below verifies all six independently. |
| A p170 | Printable color transitions with a different layout and tail `06 08 02`. Only 48 of 58 steps survive in the terminal pass. | Withhold. The installed candidate has a changed block and no qualified command pair. Need the complete dispatch, control-to-run correspondence, lifetime and executed counterpart. |
| A p240 | A `#0G` substitution draws four digits absent from the source. Even a complete dispatch cannot yield source indices for this run. | Withhold. Of 70 byte-identical JP candidates, 27 lack command rows and 43 lack page mappings. Need the live substitution and its relation to original indices plus independent execution and EN proof. |
| A p377 | Icon-bearing page with `#180I` and `#160I`. Checkpoint at game exit, no matching parser invocation. | Withhold. An installed pair exists. Need a fresh owner, invocation, icon and body advances, dismissal and executed PC. |
| A p190, p374 | Plain single line after `0b` with trailing `06`. Joint passes 129950 and 252997 yield 15 and 19 cells in replay. | Already bound with English in A. P190 had no OCR cells, p374 had ten. The new measured path and Auto were checked offline only. |
| #58 p2 | Reconstructed `0b`, three rows, one `#3C…#1C` pair in each of the first two rows, plain third row, direct `02`. No retained matching draw. | Binding and projected Shift input require all 60 modeled dispatches and a current owner. No native plan. `c1010.dat 8208` and `t1410.dat 7954` have identical returned EN. Neither may be chosen from text. Live binding, Shift coverage, identity and presentation remain unverified. |

For p316–321 the complete dispatch counts were 29, 29, 17, 35, 16 and 17. The first stored images around 0.7 s for p316, p317 and p319 were uniform under the final 9, 9 and 12 eventual cells, consistent with partial reveal. Reapplying the projected indices to the two stored OCR observations per page gave 9/18, 9/6, 10/10, 15/26, 8/8 and 0/0 proposed cells respectively. The centers fell within the corresponding measured rectangles where matched. These pairs of counts are **offline proposals**. They do not establish a live OCR publication or full coverage.

## Why the original notices failed

The #40/#42 preparation gate did not recognize the new frames. That left the system page without a typed plan for late identity and sent the controls down the unsupported ordinary path. The v2 installation also lacked the required English spans. The fixes address separate decisions.

1. **Current window and dismissal.** At system preparation RVA `3d96e1`, require the embedded `MsgWindow` at manager + `42870`, vtable RVA `7f7e90`, external source and actual input. The existing parser and dispatch sites check mode, frame, traversal, current manager, argument, saved owner, enabled commands, exact cursor sequence and restored owner. The complete current return can bind before reveal finishes. Close `489280`, reset `48a348`, binding loss, replacement or detach retires it. If the input advances first, clear output and retain only the guarded handoff. A continuation still needs a fresh pass.
2. **Native cells.** Verify every segment and dispatch within one current invocation. For p83 and p239 the scratch slices were `[1,49)` and `[50,68)`, with saved cursors 50 and 70 and return RVAs `30274b` and `301fc2`. The second origin is the exact integer advance from the first. On live p51 the first run started at x 604 with width 518.875. Only the overlap ending at the next origin, x 1122, was trimmed. Preserve the two source segments as one row. Voice and printable commands get no cells. [Formats, guards and indices](../../specifications/cs3-positioning-contract.md#measured-system-notices)
3. **Executed instruction and official page.** Keep the [#40 execution checks](../../specifications/cs3-script-identity.md#embedded-green-system-messages). The observed VM opcode, instruction at base + PC, R15, operand at R15 + 3, R8 and window source must agree. Recheck the loaded allocation, size, digest and displayed bytes. Failure withholds English independently of a good Japanese binding. Use the selected page only. Printable controls remain in the official result and are removed by the existing display projection.
4. **Fallback and presentation.** A good binding permits Shift OCR even when native draws fail. The original Japanese and captured indices remain intact. Auto waits for a protected area and actual wrapped bounds. It can withhold an already resolved translation. Focus loss conceals output until a fresh eligible page. No decoder, OCR thresholds, presenter behavior, quest-list provider or ordinary popup policy changed.

## Installed scripts and index

Kotarou identified 138 JP quest-start leads. The independent comparison and exact EN frame admit 129. Two had control-flow differences, three had indistinguishable commands and four lacked the required EN frame. Sol implemented the [paired reader](../../specifications/cs3-local-official-english.md#quest-start-and-voiced-notices). I rebuilt the index separately and compared the complete metadata for all 460 resource pairs. The owner authorized a byte-verified v2 backup before the v3 file went into the requested location.

| Installation result | v2 | v3 |
| --- | ---: | ---: |
| Paired commands | 50,408 | 50,465 |
| Single pages | 32,451 | 32,582 |
| Anchored pages | 3,910 | 3,914 |
| Equal-count pages | 36,191 | 36,191 |
| Total page mappings | 72,552 | 72,687 |

All 72,552 earlier results matched field for field when I ran the accepted reader with v2 and the new reader with v3. I also checked Sol’s comparison using the new reader with each index. The 129 quest additions use 51 whole-function, 25 verified-block, 51 local-context and two edited-block-context matches. Of these, 76 fill previously empty command rows. Four new whole-function voiced commands add two single and four anchored pages. The independent installed-data check verified all 135 added pages in 69 resource pairs and rejected 945 mutations. The display projection removed the expected commands on all 135. The totals measure installed mappings. Live evidence is limited to the seven executions below.

PCs and RVAs are hexadecimal. Spans are half-open **decimal operand byte offsets**, including the final `02`. A continuation input starts at the preceding `03` but its displayed span starts one byte later. All eight rows are installed no-speaker Talk candidates in `scena`. The live column records proven executions in the new session only.

| A page | Live page | Resource | JP PC and span | EN PC and span | Page match |
| --- | --- | --- | --- | --- | --- |
| 83 | 51 | `t0030.dat` | `861d [0,70)` | `7004 [0,53)` | single |
| 239 | — | `t0030.dat` | `99cf [0,70)` | `7fce [0,55)` | single |
| 316 | 124 | `t0010.dat` | `169ec [0,84)` | `15a6c [0,124)` | single |
| 317 | 125 | `t0010.dat` | `16a59 [0,84)` | `15b01 [0,124)` | single |
| 318 | 126 | `t0010.dat` | `16ac6 [0,50)` | `15b96 [0,108)` | anchored |
| 319 | 127 | `t0010.dat` | `16ac6 [51,153)` | `15b96 [109,239)` | anchored |
| 320 | 128 | `t0010.dat` | `16b80 [0,47)` | `15ca6 [0,54)` | anchored |
| 321 | 129 | `t0010.dat` | `16b80 [48,98)` | `15ca6 [55,141)` | anchored |

## Owner-assisted check

Windows x64, Japanese Steam build 16668702, 1920 × 1080 borderless, CPython 3.12.10, Frida 17.30.1, Node 24.22.2, Electron 44.10.1. Session `b5967146d66a4a1d81c43ea42474f50d`, [quest-start checkpoint](https://github.com/KventinDorvardJP/project-shizuru/issues/66#issuecomment-7826082261) and [completion](https://github.com/KventinDorvardJP/project-shizuru/issues/66#issuecomment-7826182062). I launched and monitored the production bundle with a private wrapper recording existing host callbacks, renderer tokens, bounds, lookup responses and presenter writes. No extra game hooks or specimens. The owner operated CS3 after the terminal ready acknowledgement. The following is the equivalent normal launch.

```powershell
npm.cmd --prefix overlay start -- --full-client --indices --yomitan --mouse-lookup --hybrid-ocr --official-english --official-index .local/i42/reading.json.gz --subtitle-position auto --log
```

Borders and the persistent status panel were enabled. The v3 reader, JMdict and mouse lookup were ready. For repetition, open a fresh notice, allow time for reveal, hold Shift and test the mouse and arrow keys. Check both sides of the quest join, the first visible index of each voiced page, the subtitle change on each advance and clearing on dismissal. Ctrl+C detaches Shizuru.

Bind times use the native capture and bound clocks. Other times below are milliseconds from overlay pending to the observed event, including scheduling and reveal. Auto means the first submitted subtitle command for that page. I matched its text digest to the selected installed page, checked the renderer’s measured top bounds against the protected area and verified the active owner at submission. No dictionary OCR supplied target cells.

| Page | Bind ms | EN available ms | Native cells and captured range | Native ms | Auto ms | End observed ms |
| --- | ---: | ---: | --- | ---: | ---: | --- |
| 51 | 3.19 | 4 | 22, 0–21 | 252 | 268 | close 35,277 |
| 124 | 4.36 | 10 | 22, 10–32 | 2,051 | 2,072 | close 15,743 |
| 125 | 3.61 | 11 | 22, 10–32 | 2,071 | 2,090 | close 13,472 |
| 126 | 3.57 | 6 | 11, 10–20 | 1,104 | 1,119 | replacement 9,523 |
| 127 | 5.61 | 7 | 29, 8–37 | 2,076 | 2,099 | close 11,994 |
| 128 | 3.43 | 13 | 10, 10–19 | 1,104 | 1,127 | replacement 4,930 |
| 129 | 6.51 | 11 | 12, 8–19 | 2,204 | 2,226 | close 4,175 |

All seven submissions used the top position. Line feeds explain the gaps in captured ranges. During the six voiced pages, the overlay issued conceal within 0–1 ms of each invalidation. The two fresh continuation events arrived 6 and 1 ms after predecessor invalidation. On p51, focus loss already concealed the subtitle at 14,493 ms. No stale subtitle returned. The later observed native close provides no in-focus close-to-conceal measurement. These times measure delivery to the presenter. They cannot time screen scanout.

- **Lookup.** P51 returned five visible mouse results on both sides of the join. P124 returned two mouse results on different rows and eight keyboard results on the lower row. P125 returned four mouse results. P126 returned two mouse and three keyboard results. P127 returned five mouse results for six selections. At captured index 31, an ellipsis had no visible response before the next selection. All 29 visible queries matched projected Japanese at the actual selected index. P128–129 had no lookup requests. The owner confirmed the borders, interactions, subtitle changes and clearing on the pages tested.
- **Other dialogue.** The owner reported partial OCR on p130 and p132 and no English on p132. P130–132 share `t0010.dat` ChrTalk opcode `24`, PC `16d01`, with `#1U` outside the new system frames. Bound Windows Shift OCR supplied 13, 12 and 9 cells. Both indexes resolve EN `15e52` spans `[0,119)`, `[120,172)` and `[173,285)` via the existing inferred equal-count method. P130 and p132 each logged two `no-reliable-area` outcomes. Auto submitted neither. P131 localized and submitted at 895 ms. This is a separate positioning gap. Keep the safe placement rule.
- **Session limits.** Of 147 observations, 68 reached sampled positions, 64 native and four OCR. The other 79 retired or were interrupted. Six brief pages, p63, p76–78, p103 and p105, retired in 64–67 ms with `display-unverified`. This p76 differs from #63 p76. The session included rapid advances, no quest list and no post-envelope target. Totals do not estimate everyday coverage. Shizuru exited 0 with no unresolved pages at shutdown. CS3 stayed running.

## Verification and reproduction

Astra investigated system ownership and replay, Kotarou audited installed candidates, Lucia implemented the observer and host, and Sol implemented the reader and preparation changes. I reviewed the frozen inputs, production changes and private probes, reproduced the material results, verified the installed delta independently and correlated the owner-assisted run. [Assignments and settings](https://github.com/KventinDorvardJP/project-shizuru/issues/66#issuecomment-7825777345) · [Reader assignment and settings](https://github.com/KventinDorvardJP/project-shizuru/issues/66#issuecomment-7825884206)

- **Observer.** I reran Astra’s comparison with the accepted base and 400 grouped checks on the candidate. The replay used sparse memory, retained invocation fields and modeled preparation, argument, manager, loader, return and timer state. Missing dispatches and lost ownership withheld reading. Wrong flushes, scratch, glyphs or capped draws withheld positions. A conflicting PC or resource withheld identity independently. Synthetic tests use identical text at two PCs, traversal, interrupted reveals, advance, close/reset, changed predecessors and late callbacks.
- **P3 corrected.** An unexpected wrapper or draw before the first dispatch could lose its error flag at dispatch zero. I reproduced false geometry on all four archived joint examples. Lucia preserved the failure for the invocation. Retesting suppressed all four maps while retaining independent reading. The committed negative test covers the premature wrapper.
- **Host and overlay.** I independently recomputed 184 rectangles over the ten replay pages, including six with modeled terminal steps. The modeled UI checked 188 mouse points including four join probes, ten empty points and 358 keyboard selections, Auto protection, stale input, stale OCR and late English. The #63 replay still yielded 82 maps and 2,129 cells across 112 retained popups. The private #62/#63 replay passed 16 timing combinations and 26 lifecycle cases. The #42 v2 display audit found no lost bodies or line-break errors across 72,552 pages. Quest list behavior is covered by the existing automated tests.
- **Suites.** Python passed 267 tests. Node passed 307 with five optional archive skips. Two skipped checks passed separately with the Chapter 2 subset. The full 492-record inventory, all split receipts and one capped P case were unavailable. Checking the available #35/#41 records separately recovered 42 of 56 named joint passes with 948 cells and withheld all 9 available split cases out of 12 named. All three offscreen Electron checks passed.

Run the following from the repository root. The [#63 test configuration](../cs3-popup-geometry/README.md) gives the optional private evidence variables and separate subset command. A public checkout can omit archive inputs. The #66 hook tests use synthetic fixtures.

```powershell
$env:SHIZURU_TEST_PYTHON = (Resolve-Path '.venv/Scripts/python.exe').Path
.\.venv\Scripts\python.exe -B -m unittest discover -s tests
node --test tests/*.test.cjs
node tests/overlay-renderer.cjs
node tests/overlay-subtitle-layers.cjs
node tests/overlay-subtitle-layers.cjs prefix-composition
```

For [the installed-data check](check_index.py), set `$game` and build the bridge as described in [reader setup](../../specifications/cs3-local-official-english.md#prepare-and-check-an-installation). Use the actual paths of a retained v2 index and a separately prepared v3 file. These are the two local files used for the live verification. The earlier #42 comparison expects v2 as its updated input.

```powershell
.\.venv\Scripts\python.exe -B docs/investigations/cs3-system-notices/check_index.py `
    $game .local/i42/reading-v2-before-66.json.gz .local/i42/reading-v3-before-67.json.gz `
    .local/cs3-decoder/cs3_decoder.dll
```

The checker compares metadata and installed digests, redecodes the affected functions, verifies command pairing, compares the added page outputs with the exact EN bytes and changes the digest, size, PC, opcode, start, end and boundary separately. Its generated identities test lookup only. A real occurrence still requires execution evidence. Private specimens, installed assets, logs, index files and local instrumentation stay outside the repository.
