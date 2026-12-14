# CS3 system reading assistance and subtitle commands

[Issue #42](https://github.com/KventinDorvardJP/project-shizuru/issues/42) · [Positioning](../../specifications/cs3-positioning-contract.md#system-reading-without-measured-geometry) · [Execution identity](../../specifications/cs3-script-identity.md#embedded-green-system-messages) · [Reader and Auto](../../specifications/cs3-local-official-english.md) · [Launch](../../../README.md#official-english-subtitles)

**Result on 2026-12-14.** All four targeted Chapter 2 forms supported practical reading across two owner-assisted checks. Each held target supplied Japanese capture, a current dismissal binding, first and later Yomitan results and the corresponding installed English page at a safe measured position. Two needed Shift for placement. The owner confirmed the highlights, subtitle continuity and clearing once English appeared. Native geometry remains unqualified for all four. These checks establish feasibility on this build and subset. They give no game-wide coverage estimate.

Kagari started at the [accepted #41 revision](https://github.com/KventinDorvardJP/project-shizuru/issues/41#issuecomment-7667334697) `ee5514c29cc527536255066b40f09a35f9804f3d`. Astra researched the original transitions. Lucia implemented the binding and OCR changes. Sol implemented the reader and subtitle projection. Kagari checked the executable, retained evidence, installed pairs, live receipts and combined changes. [Assignments and settings](https://github.com/KventinDorvardJP/project-shizuru/issues/42#issuecomment-7684074277) · [Effective settings](https://github.com/KventinDorvardJP/project-shizuru/issues/42#issuecomment-7684131890)

## Where assistance stopped

The original regression run was unlogged. The numbers below identify candidate pages in the earlier Chapter 2 archive `b9b6c97688e34a6fb841ff68dae63f2f`. The retained source and live checks can be compared independently of the owner's page numbers. Matching text alone cannot identify a historical execution.

| Archive page | Preparation and input | Complete retained parser sequence | Baseline failure |
| --- | --- | --- | --- |
| 161 | Generation 101, input 127, `03 0b` | 111253, 32 dispatches, no draws | The separator excludes the #40 plan. Capture can continue without a bound owner. |
| 163 | Generation 102, input 93, `03 #1C` | 112929, 47 dispatches, no draws | The ordinary literal sampler expects the retained tag as text and a popup owner. The embedded renderer consumes the tag. |
| 336 | Generation 231, input 0, `0c`, inline colors and `06 02` | 229911, 48 dispatches, four body runs | The prefix, two color flushes and tail fall outside #40. The old reader also rejects the frame. |
| 340 | Generation 235, input 0, `0b`, one line and `06 02` | 233917, 22 dispatches, one body run | The extra terminal control excludes both the plain #40 plan and the old reader. |

P163 has 416 visits in this archive. The 286 visits on a later text match and 544 reported by the owner belong to separate observations. The additional green separator in `1164cce1` p24 repeats one continuation. A visit count provides no binding evidence. [Astra's analysis](https://github.com/KventinDorvardJP/project-shizuru/issues/42#issuecomment-7684257881)

The system preparation at RVA `3d96e1` uses the embedded slot at manager + `42870`, vtable RVA `7f7e90`. The setter stores the original operand at owner + `7b8` and clears output + `7c0` and input + `7c8`. At `301e76` RSI names the dispatched byte before increment. The update writes the output at `304cca`. On a separator advance the code at `3e7422` copies that output into input. Thus input points to `03` while the continuation's displayed span starts on the next byte. An internal mode-3 walk can visit the same address. The parser frame's traversal flag, source, input address, owner argument and manager distinguish it from a genuine entry.

On each held target the initial update lacked the guarded drawing owner. The typed slot was active, the source and cursor were current and the manager and forwarded arguments agreed. A fresh guarded body invocation qualified later. The observer checked the ordered sequence, consumed byte count, enabled command state and restored owner on return. A known owner conflict blocks publication. The lifetime watch remains through matching close, reset, binding loss, replacement or detach. Reset is modeled. The predecessor can retire on an observed input advance before the next display callback.

The retained continuations have no single jointly qualified transition and measured body. The single-page traces lack the full typed lifetime and measured proof for inline seams and the final flush after `06`. The live observer collected no new draw specimens. No callback from another pass fills those gaps. #40 exact-start geometry and #41 popup gates retain their existing qualification boundaries.

## Installed correspondence

Kagari compared the complete retained slices with 1,253 installed JP scripts, verified all 460 indexed JP files, decoded the containing functions on both sides and checked the production reader. Each row gives the **live** executed scenario file, JP and EN opcode offsets, and half-open byte spans relative to their respective operands. Each target used opcode `22` and boundary `02`.

| Archive | File | JP PC and span | EN PC and span | Command and page evidence |
| --- | --- | --- | --- | --- |
| 161 | `t0210.dat` | `2b530 [128,215)` | `28da7 [120,194)` | Projected selector graph, inferred equal count |
| 163 | `t0260.dat` | `acd9 [94,226)` | `a012 [75,160)` | Whole function, inferred equal count |
| 336 | `t0210.dat` | `30676 [0,136)` | `2d82e [0,83)` | Local context, conservative single page |
| 340 | `t0210.dat` | `871b2 [0,60)` | `7e512 [0,38)` | Whole function, conservative single page |

The first two predecessors used the same respective PCs with JP spans `[0,127)` and `[0,93)` and EN spans `[0,119)` and `[0,74)`. The original index already maps both pairs. Equal counts can mask moved clauses. P340 matches **13** installed locations across seven files. The loaded resource hash, executed PC and verified span select the current one.

A separately prepared v2 index retained all 72,491 prior mappings and existing command metadata. It added 25 command entries and 61 single-page mappings, 60 with `0b` and one with `0c`. Each new pair passed the production reader. Both languages require the narrow no-speaker frame for these new records on this installation. Neither original index was overwritten. The verification covers 18 target and predecessor locations, including all 13 p340 candidates, and seven changed identity fields per location. The correspondence policy is unchanged.

## Live qualification

Windows x64, Japanese Steam build 16668702, executable SHA-256 as pinned in `shizuru/engines/phyre/sen3/sen3.py`, 1920 × 1080 borderless, CPython 3.12.10, Frida 17.30.1, Node 24.22.2 and Electron 44.10.1. Both sessions used the separately prepared v2 index, indices, boundaries, persistent status, Yomitan with JMdict, mouse lookup, hybrid OCR and Auto. Specimen and shadow collection stayed off. Kagari waited for terminal readiness and managed logging and shutdown. The owner operated CS3. A temporary read-only observer recorded targeted preparation and dispatch checks, binding, measured subtitle bounds and token-matched paint and replacement events. The second check also recorded the first and last matched index and vertical extent. Private data stayed local.

**First run** · `7e8448fbd6a817ab4c727ba940acafd5c8660f88` · session `70b0169b67294136ad778379b8a1de28`. The exact-start predecessors p7 and p9 supplied 41 and 30 bound native cells and retired on advance. The target bindings consumed 88, 133, 136 and 60 bytes respectively. Indices below refer to captured Japanese. The request numbers pair actual selections with Yomitan results, independently of OCR publication.

| Live / archive | Bound OCR cells | Successful mouse indices (requests) | Auto band and measured paint after pending | Native close after pending |
| --- | ---: | --- | --- | ---: |
| 8 / 161 | 27 Windows | 0, 16 (1, 5) | y=664–870 after Shift, top at 7.633 s | 27.576 s |
| 10 / 163 | 40 Windows | 3, 35 (35, 42) | y=664–916 before Shift, top at 1.739 s | 33.184 s |
| 12 / 336 | 36 Windows | 0, 26 (66, 68) | y=435–639 before Shift, top at 0.829 s | 29.147 s |
| 16 / 340 | 17 PP | 13, 15 (84, 87) | No accepted area or paint despite official retrieval | 61.734 s |

On p10 the first visible glyph is index 3. The retained `#1C` occupies indices 0–2. P12 omits only `[18,21)`, `[23,26)` and `[41,44)` from lookup input. On p8 both first and later keyboard results were also observed, and p10 had later keyboard results. The three measured top blocks occupied y=59–163. All remained painted through the observed lookup requests with concealment at the logged close or 1 ms later. These are application event times. Physical confirmation comes from the owner.

**Corrected run** · `8f4918f1069cba55deff0f4c2982c993e695e4cd` · session `8014a34a59634a838dfeda2cc4533b5a`. P12 repeated the executed p340 locator. Windows missed at +457 and +2,018 ms. Shift requested dictionary OCR at +5,866 ms. The existing PP-OCRv5 Mobile fallback returned all 17 projected tokens on one row at y=510–562. The new reuse check supplied y=406–666. The measured top block at y=59–125 painted at +7,877 ms and remained current through 26 mouse results including index 0 (request 23) and index 15 (request 40). Native close at +46,476 ms cleared the scene 1 ms later. The earlier p8 inline notice on the way closed at +394 ms, before the first Auto opportunity. It qualified and retrieved English but had no dictionary publication or paint. This accounts for the second session's one logged diagnostic failure.

Kagari independently checked all 16 and 12 captured pages respectively against the loaded JP identity and installed data, including the English locator, method, source digest, page and reader output. Both sessions exited 0 with no unresolved occurrences. CS3 stayed running. A Yomitan startup warning about `chrome.tabs.create` occurred in both sessions. Dictionary results succeeded. The final display-only correction at `55ff1996f6faf58e6ca3a6f51d94164b6f28b2ce` produced identical subtitle text to both live revisions on all four targets. Only the mail notice received a held live repeat after the runtime corrections.

## Offline review and limits

- **OCR.** Bound replay on the original Chapter 2 images localized 21/28, 0/42, 36/41 and 10/19 visible glyphs with Windows OCR. All returned centers landed in their reconstructed glyph boxes. The p163 image sampled at +6.918 s had little contrast in the recorded rows. The held live check resolved the practical uncertainty. On p336 removing only the confirmed spans increased matches from 21 to 36. With a modeled Windows miss and the real retained p340 image, the production hybrid worker and corrected host localized 17/17 projected tokens and protected the full line. Punctuation can lack lookup tokens.
- **Lifecycle.** [Focused review](https://github.com/KventinDorvardJP/project-shizuru/issues/42#issuecomment-7684269015) found provisional ownership loss, a changed owner argument, internal traversal at the same cursor and predecessor mutation. [Corrections](https://github.com/KventinDorvardJP/project-shizuru/issues/42#issuecomment-7684369233) passed fresh probes. The [Auto correction](https://github.com/KventinDorvardJP/project-shizuru/issues/42#issuecomment-7684422099) preserves the two Windows attempts and adds no neural request. Only a current, complete, unconflicted trailing-notice dictionary result can supply the additional band. The first three targets did not receive a second held timing test. Safe placement can still be unavailable.
- **Subtitle commands.** [Sol's source audit](https://github.com/KventinDorvardJP/project-shizuru/issues/42#issuecomment-7684406427) covered 72,491 original mapped EN slots and a separate decoder walk of 75,580 readable EN pages, with three functions withheld. Kagari checked the [final command boundaries](https://github.com/KventinDorvardJP/project-shizuru/issues/42#issuecomment-7684546934) against paired sources. Of 72,552 v2 slots, 32,669 projections changed from the #41 renderer. No authored line break changed or nonempty page became blank. The verified `#T` preserved the following initial and hyphen. The 1,689 slots containing `#1P` and 2,022 containing `#2P` retained neither spelling. These counts measure the projection. They cannot prove every removal or literal choice correct. The renderer preserves possible icons, unrecognized brackets and ambiguous forms. Reader text and provenance stay intact.
- **Controls.** The #40 installed comparison retained 13 candidates for 12 examples. The #41 comparison retained 477 native source admissions of 492 failure-biased records, 102 cells in nine joint receipts and withheld twelve split receipts. Its twelve popup forms retained 697 indexed candidates. The archive-enabled suites exercise both paths, ordinary continuation, stale jobs and lookup revisions, interrupted passes, ownership and digest conflicts, close/reset, viewport changes, malformed markup and clearing.
- **Introduction.** No identifiable logged introduction repeat was present in the local full-log store before these checks. The latest previous log was the #41 session `57389a68…` at `0d6b240`. The owner counted 12 native misses. The denominator, Japanese capture, OCR publication, actual lookup, English retrieval and visibility, early retirement and complete assistance failures remain unknown. The other five reported Chapter 2 OCR recoveries and animated geometry remain outside this work.

## Reproduction

The integrated runtime passed 165 Node tests with no skips, 113 Python tests and all three offscreen Electron fixtures. Use the [private inputs and environment variables from #41](../cs3-native-recovery/README.md#reproduction-and-review) and [prepare v2 separately](../../specifications/cs3-local-official-english.md#prepare-and-check-an-installation). Use a separate snapshot of [the 492 historical records](../cs3-native-mapping-family.md#what-survives) for `SHIZURU_K4_SPECIMENS`. Leave the active collector and original evidence untouched. From the repository root run the following checks. The optional display pass pipes installed English directly to a local Node process and prints only counts. Use the two older comparison commands in #41 with the original index for their historical controls.

```powershell
$env:PYTHONPATH = '.'
$env:SHIZURU_K4_SPECIMENS = '.local/repro/i27-nine-attachments'
$env:SHIZURU_K_PREFIX_SPECIMENS = '.local/i21-chapter2-evidence/specimens'
$env:SHIZURU_TEST_PYTHON = (Resolve-Path '.venv/Scripts/python.exe').Path
$env:SHIZURU_SYSTEM_RECEIPT = '.local/i37/6fd140ab76f342fa8e7e796e8d4bf7f7.jsonl'
$game = 'C:/Program Files (x86)/Steam/steamapps/common/The Legend of Heroes Trails of Cold Steel III'
.\.venv\Scripts\python.exe -B docs/investigations/cs3-system-reading/check_pairs_42.py `
    $game .local/i20-index.json.gz .local/i42/reading.json.gz .local/cs3-decoder/cs3_decoder.dll `
    $env:SHIZURU_K4_SPECIMENS --display
node --test tests/*.test.cjs
.\.venv\Scripts\python.exe -B -m unittest discover -s tests
node tests/overlay-renderer.cjs
node tests/overlay-subtitle-layers.cjs
node tests/overlay-subtitle-layers.cjs prefix-composition
```

For an authorized live check, use the [indexed hybrid command](../../../README.md#official-english-subtitles) with `--log`. Wait for the terminal acknowledgement, advance from an accessible save, let Auto settle, hold Shift and check the first visible and a later character. Confirm alignment, subtitle continuity and normal clearing. Join private events by session, page, epoch, revision and request. Standard logs distinguish provider and area outcomes. A positive area alone cannot establish a visible subtitle. Keep game files, indexes, private receipts, images and dialogue local.
