# CS3 separator-entry presentation mapping (#32)

The owner accepted the implementation at `125c49c` after Kagari’s technical review and closed #32. Physical targeting was checked on one new pairing. General coverage, frame pacing and #30’s added-form live qualification remain open. The owner assigned retained P-command projection to #33. [Review](https://github.com/KventinDorvardJP/project-shizuru/issues/32#issuecomment-7591659284) · [Owner acceptance](https://github.com/KventinDorvardJP/project-shizuru/issues/32#issuecomment-7591754201) · [Issue #33](https://github.com/KventinDorvardJP/project-shizuru/issues/33)

[Issue #32](https://github.com/KventinDorvardJP/project-shizuru/issues/32) implements the voice-sensitive pairings accepted from the #31 assessment at `f0f7efd`. The following entries are motion digits for `#M_0`, `#M_2` and `#M_4`. Each row requires the listed expression followed by one motion and `#B_0`.

| Expression | New unvoiced motion digits | New voiced motion digits |
| --- | --- | --- |
| `#E_0` | 2 | 0 |
| `#E_2` | 2, 4 | — |
| `#E_4` | 0 | 0, 4 |
| `#E_8` | 0, 4 | 0, 2, 4 |
| `#E[1]` | 0 | 0, 2, 4 |
| `#E[3]` | 0, 2 | 4 |
| `#E[5]` | 0, 4 | — |
| `#E[9]` | 0, 4 | 0, 2 |

The display cursor must follow the saved same-preparation `03` by one byte. A later mode-3 invocation must enter at the separator under the current typed textbox. Voice requires `11`, a nonzero little-endian low word and a zero high word. The sampler observes enabled dispatches at the separator, optional voice, all three commands and the first body byte before the first wrapper. Each nonblank, distinct body row requires one paired wrapper and guarded draw. The checks account for exact prepared and scratch bytes, cursor anchors, binary `01`/final `02` routes, glyph keys and measured advances. The [positioning contract](../specifications/cs3-positioning-contract.md) governs publication, capture indices and retirement.

## Offline validation

Windows x64, Node 24.22.2 and CPython 3.12.10. The production source reader matched capture on all 492 retained occurrences. Current admission was 308/492, up from 205/492 at the reviewed baseline. All 103 added admissions were the assessed separator candidates. The #31 archive contained 86 with prefix and reconstructible rows, including 78 historical OCR receipts. Source admission and archive correspondence are independent of live publication.

The normal production hooks ran in a VM with shadow and specimen collection off. Each listed invocation used its own modeled sampling window. All pages are from Japanese Steam CS3 build 16668702, Chapter 2 session `b9b6c97688e34a6fb841ff68dae63f2f`, recorded at `d05b07e`.

| Occurrence | Source admission | Passes emitting bound runs |
| --- | --- | --- |
| p42, voiced `#E_0#M_0#B_0` | Added | 1/6, pass 27533, 17 cells |
| p59, same prefix with missing retained transitions on the complete rows | Added | 0/6, also withheld when passes ran together |
| p185, unvoiced `#E[5]#M_4#B_0` | Added | 1/6, pass 128393, 28 cells |
| p343, existing separator control | Existing | 3/6, 30 cells per emitted run set |
| p368, incomplete reveal | Added | 0/5 |

Two of four newly admitted occurrences emitted runs, from 2/23 later invocations. Including p343, three of five admitted occurrences emitted runs from 5/29 invocations. The ordinary p346 and K controls p26 and p351 each emitted 3/5. The older exact-start control replay emitted 52/108 `#4K` and 15/30 `#3K` run sets.

- **Recorded.** Preparation and display cursor, per-pass prefix callbacks and command flags, saved prefix command-owner bytes, typed owner receipts, wrapper and draw operands, source cursor anchors and font records. P59's prefix and rows occur in separate passes. P368 has no complete retained body.
- **Reconstructed.** The VM lays out the supplied operands in sparse memory and the production reader reconstructs the measured runs. The positive separator passes use their recorded callbacks and saved command-owner bytes.
- **Modeled.** The five separator packets lack an initial display invocation ID. The VM supplies an unreadable initial frame and obtains binding from a later pass. Code-site checks, individual typed caller slots, scratch termination, wrapper-time command state, scheduling and publication-time state use modeled prerequisites. The separate #30 p198 fixture supplies a missing callback in a labeled model. That fixture contributes zero recorded successes for p198.

Synthetic cases assert the source decision for the 25 supported pairings, nearby excluded combinations, malformed voice, extra or reordered controls and wrong framing. Production-hook cases cover distinct display and parser cursors, stale preparation, missing or invalid dispatches, source and ownership changes, missing wrappers and draws, cutoff, layout conflict, recovery and delayed publication. The Python and overlay suites cover captured scalar zero and newline gaps, stale geometry, keyboard and mouse lookup, OCR and independent official English. The Electron fixture exercised subtitle continuity and retirement.

```powershell
$env:PYTHONPATH = '.'
$env:SHIZURU_K4_SPECIMENS = '.local/cs3-specimens'
$env:SHIZURU_K_PREFIX_SPECIMENS = '.local/i21-chapter2-evidence/specimens'
.venv/Scripts/python.exe docs/investigations/cs3-renderer-research/rank-mechanisms.py .local/cs3-specimens
node --test tests/*.test.cjs
.venv/Scripts/python.exe -m unittest discover -s tests
node tests/overlay-subtitle-layers.cjs
```

All 113 Node tests and 98 Python tests passed. The Electron fixture passed from the regular Windows environment.

## Short natural-play check

The owner played naturally available dialogue on the qualified Japanese Steam build 16668702 at 1920 × 1080 borderless after the terminal reported `sen3: ready`. The run used the production code in this change on the `f0f7efd` baseline. Indices, character borders and persistent status were visible. Specimen collection and shadow positioning were off.

```powershell
npm.cmd --prefix overlay start -- --full-client --indices --yomitan --mouse-lookup --hybrid-ocr --official-english --official-index .local/i20-index.json.gz --log
```

Session `1bf38da388174d7fb475ac2b9fa20450` captured 45 pages. Fifteen pages across ten new pairings emitted native cells. These were p3, p5, p7, p8, p11, p13, p16, p19, p23, p24, p27, p39, p42, p43 and p44. Each retired on replacement or native close.

- **Targeting and lifetime.** Voiced `#E_0#M_0#B_0` p43 published 30 dismissal-bound native cells. The log recorded 22 native-attributed physical mouse selections, keyboard navigation and real Yomitan results. The owner confirmed both inputs targeted the intended characters, the results matched and the cells cleared on advance. P44 of the same pairing cleared on close. Normal dialogue advance and close continued, and the owner reported no input issue. The overlay wrote its exit-0 summary after Ctrl+C and CS3 stayed running. The npm wrapper returned 1 on interruption.
- **OCR.** Native admission withheld p1, p6, p12, p17, p21, p22, p28, p31, p32 and p40 for unsupported controls. Sampling exhausted on p33 and p34. Windows OCR localized ten of these pages, with real Windows OCR-attributed Yomitan results on p31–p33. PP-OCRv5 localized p28. P17 retired with zero cells.
- **Official English.** The local indexed provider returned an official page for all 45 occurrences. Auto placement found no reliable area on p17. Official retrieval was independent of those positioning outcomes.

Live targeting was checked on one of the 25 pairings. The other observed pairings have native publication and retirement evidence, and unencountered pairings have offline source checks. General coverage and frame pacing remain unmeasured. The run identified none of #30's additional K forms, so their live targeting and retirement gap remains open.
