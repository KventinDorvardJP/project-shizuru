# Native lookup for CS3 system messages

[Issue #40](https://github.com/KventinDorvardJP/project-shizuru/issues/40) covers exact-start leading binary color `0b` on Japanese Steam build 16668702. The [positioning contract](../specifications/cs3-positioning-contract.md#system-messages-with-leading-color) describes admission, binding and retirement. [#37](cs3-system-window/README.md) established feasibility on the Chapter 2 example. [#38](https://github.com/KventinDorvardJP/project-shizuru/issues/38) remains cancelled.

## Build and evidence

Kagari inspected the installed x64 image on Windows, the Steam build ID and the original private #37 receipt and overlay log. The executable SHA-256 matched `d9016f20dc5b7edee40c1e8128d8badc0103491296b343984d687e2317411f53`. The starting main revision was `22fd28cf292257ddc7d9857f022887bb1782658e`. The checks used CPython 3.12.10, Frida 17.30.1, Node 24.22.2 and Electron 44.10.1.

The installed image and its RTTI distinguish the embedded `MsgWindow` from the ordinary popup. Both point to the same body renderer. The following RVAs use image base `0x140000000`. The ranges can be inspected with x64 Visual Studio `dumpbin /disasm` on `bin/x64/ed8_3_PC_JP.exe`.

| Site | Installed behavior |
| --- | --- |
| `2a51c0–2a51de`, `3d95d1–3d95dd`, `493090–4930ad` | The manager's slot at `+42870` uses vtable `7f7e90`. The setter writes the external source at `+7b8` and resets the cursor at `+7c8`. |
| `3d96d3–3d96e6`, `3019c0–3019c5`, `301b20–301be4` | RDI supplies the preparation manager and R8 the source. The body parser's command owner supplies the manager at `+1ce8`, saved at RBP−`20`. |
| `48a7a9`, `48ca04`, `305dd8`, `29e9de` | The body returns are `48a7ac` and `48ca09`. The unshifted draw returns are `305ddd` and `29e9e3`. |
| `489270–489286` | The 32-bit close store at `489280` writes `(old & 0xffffffe5) \| 4` from EAX to RCX + `b0`. The #37 pre-write and readback on the same owner show the masked flags changing from 1 to 5. |
| `48a2c0–48a2cf`, `48a348–48a34f` | Reset zeroes EDI and uses the 64-bit RDI store at RBX + `b0`. This is static evidence with modeled retirement. |

## Production replay

The unchanged [#37 comparator](cs3-system-window/compare.py) still returns **`joint=false`** for both terminal passes in session `6fd140ab76f342fa8e7e796e8d4bf7f7`, p1, preparation generation 1, viewport 2. The initial guarded saved-owner read yielded no owner. Each wrapper had one caller-rejected visit before its qualified draw. The precise reason for the initial guard failure and the role of the two rejected visits remain unknown.

Each [production-hook replay](../../tests/sen3-k4.test.cjs) starts with a new VM and the recorded preparation and display. A fresh typed parser invocation establishes binding. All four visits count toward the budget. Only the two unshifted draws supply measured rows. The Python host projects the result at captured indices 0–9 and 11–24. Index 10 is the authored newline.

| Invocation | Enabled dispatches | Wrapper → qualified draw | Identity cells | Retirement |
| --- | --- | --- | ---: | --- |
| 466–475 | 467, 468 | 469 → 471 and 472 → 474 | 24 | Recorded close operand |
| 477–486 | 478, 479 | 480 → 482 and 483 → 485 | 24 | Recorded close operand |

The two layouts agree. The receipt provides actual entry, dispatch and exit owner evidence, manager, command, prefix scratch, wrapper registers, guarded source anchors, glyphs and metrics. The VM models readable memory, executable sites, the failed initial guard and stack slots consistent with later guard outcomes, one synchronous thread, wrapper-time state between reads, a scratch terminator, scheduling, clock conversion and publication-time persistence. No callbacks were borrowed across passes. Only four of 62 relevant invocations were retained by #37.

In a separate source-only check, the decoder reproduced all 492 archived captures. Of 26 system preparations, 21 additional slices met the new source policy, taking total source admission from 440 to 461. This comparison used the saved slices, preparation site and a modeled manager. It measures neither live binding nor lookup coverage. In the [#36 controls](cs3-system-window-recovery.md), p153 supplies body and slot evidence but lacks complete current ownership and dispatch proof. P161, p163, p336 and p340 remain excluded. P22 retains ordinary popup binding and close. Its size directive stays outside supported native geometry.

### Verification and corrections

At [`6d6f83a`](https://github.com/KventinDorvardJP/project-shizuru/commit/6d6f83ae9abb3d5bcacf73638643d4cd4d8e1a82), the archive-enabled run passed 140 Node tests with zero skips and 102 Python tests. The negative cases include contradictory display evidence, missing or disabled dispatches, nonempty scratch, stale ownership, invalid metrics, incomplete rows, extra guarded draws, cutoff during a pass, conflicting layouts and late work after retirement.

Kagari also ran all four recorded invocations in order with OCR enabled and disabled, checked cleanup after the recorded close, and separately changed the manager, flags, type, source, cursor and bytes after publication. Each modeled loss retired the occurrence and stopped polling. Independently reconstructed host inputs for both complete passes passed the positive, replacement, duplicate and retirement checks and rejected 18 invalid variants per pass.

The first fixture run exposed two test errors. One mutation did not reach the emulated entry register, and the p22 fixture expected native geometry despite a retained size command. The corrected fixtures drive the intended register and check p22's actual popup binding and close. A separate modeled exit-register conflict exposed a production defect. Native rows were withheld, but a previously established OCR binding survived. The fix compares restored RBX with the bound owner on a qualified return and retires that occurrence on disagreement. A draw miss with valid ownership still allows OCR. [Correction and review](https://github.com/KventinDorvardJP/project-shizuru/issues/40#issuecomment-7665953286)

## Live qualification

The owner operated CS3 on 13 December 2026 JST. Kagari launched the production overlay at `6d6f83a`, monitored the private log and managed shutdown. The terminal reported `sen3: ready` at 13:33:22.238, before the first new preparation. Session `ecaf825c9b5b4d3793c1e30f76802449` used the 1920 × 1080 full-client fullscreen window, default borders and persistent status, indices, JMdict, mouse and keyboard lookup, hybrid OCR and the prepared local official index. Shadow and specimen recording were off.

All 11 pages admitted as `system-color` published dismissal-bound native cells, 417 in total. Pages 1–8 published 39, 34, 37, 32, 40, 39, 20 and 31 cells respectively. Pages 10–12 published 55, 43 and 47. Their captures and measured rows matched Chapter 2 pages 153–159, 335 and 337–339 in archived session `b9b6c97688e34a6fb841ff68dae63f2f` in order. Kagari compared origins, heights and the full advance vectors, then reconstructed the cells and checked client bounds. Script identity independently reported `execution-conflict` on those pages, so official English remained unavailable.

The owner confirmed alignment, clearing on dismissal and normal game input. On p5, viewport epoch 6, native revision 2 supplied all three rows. An OCR attempt was cancelled after native publication. On p8, viewport epoch 11, native revision 1 supplied both rows. The full log correlates each selection with a visible Yomitan result by request ID. Mouse requests have an explicit pointer selection record. Keyboard attribution follows the remaining selection changes in the Shift and arrow sequence.

| Page and input | First character | Later character |
| --- | --- | --- |
| p5 mouse | Index 0, request 118 | Index 9, request 132 |
| p5 keyboard | Index 0, request 120 | Index 1, request 119 |
| p8 mouse | Index 0, request 197 | Index 7, request 190 |
| p8 keyboard | Index 0, request 266 | Index 25, request 242 |

On p4 and p6, focus loss suppressed presentation. Returning to the game required a fresh page. Pages 1, 3, 6, 7, 8 and 12 retired with explicit `native-close` receipts. Pages 2, 4, 5, 10 and 11 were invalidated immediately before the next page with no reason recorded. Those boundaries are excluded from the native close count.

Ordinary dialogue on p14 and p15 published 21 and 7 bound native cells, returned conservative official English matches and retired by native close. The owner confirmed normal dialogue and controls. No ordinary dictionary popup or independent OCR result was logged in this run.

### Pages without native cells

The following four cases in `ecaf825c9b5b4d3793c1e30f76802449` were outside the admitted system family. The archived page numbers refer to the Chapter 2 session above. Captured text matched. With collection off, the comparison cannot establish live source-byte identity.

| Live page | Visits | Logged result and matching archived evidence |
| --- | ---: | --- |
| 9 | 0 | Unsupported controls. Archived p336 has an inline color flush. |
| 13 | 0 | Unsupported controls. Archived p340 has a trailing control. |
| 16 | 0 | Unsupported controls, replaced after about 1 ms. Archived p371 has `#1U#K`. |
| 17 | 640 | No complete corresponding body draw within the sampling limit. Archived p372 uses an ordinary E/M/B separator entry. |

Kagari compared the production decoders at `22fd28c` and `6d6f83a` on archived p336, p340 and p369–372. Capture, entry data, admission and plans agreed, including the two ordinary `#K` controls. For the p17 text, earlier sessions `daae437aec7b4fdbab3076486fc5f811` p21 at `b68317a` and `dc5e3e63f4de4b1ab509d46e36bc2853` p4 at `ee95e4a` also reached 640 visits without binding or cells. The archived p372 at `d05b07e` published 14 native cells. This matches an intermittent ordinary-page limitation predating #40. The cause remains unproven.

At 13:40:42 JST the overlay finished with exit code 0. Of 17 captures, 13 had bound native cells, four were unavailable and none remained unresolved. The launcher, overlay and presenter exited. CS3 remained running and responsive. The owner confirmed normal controls after detachment.

## Reproduction and scope

Run from the repository root with the original private inputs and installed game. The two archive paths enable the existing ordinary and prefix controls. The receipt and project interpreter enable the two independent system replays and host validation. The Electron checks use the installed overlay dependencies.

```powershell
$env:PYTHONPATH = '.'
$env:SHIZURU_K4_SPECIMENS = '.local/cs3-specimens'
$env:SHIZURU_K_PREFIX_SPECIMENS = '.local/i21-chapter2-evidence/specimens'
$env:SHIZURU_TEST_PYTHON = (Resolve-Path '.venv/Scripts/python.exe').Path
$env:SHIZURU_SYSTEM_RECEIPT = '.local/i37/6fd140ab76f342fa8e7e796e8d4bf7f7.jsonl'
$gameDir = 'C:/Program Files (x86)/Steam/steamapps/common/The Legend of Heroes Trails of Cold Steel III'
.\.venv\Scripts\python.exe docs/investigations/cs3-system-window/live_checks.py $env:SHIZURU_SYSTEM_RECEIPT .local/logs/2026-12-12_10-39-50_full.log
.\.venv\Scripts\python.exe docs/investigations/cs3-renderer-research/system_window_checks.py .local/cs3-specimens $gameDir .local/i20-index.json.gz
node --test tests/*.test.cjs
.\.venv\Scripts\python.exe -m unittest discover -s tests
node tests/overlay-renderer.cjs
node tests/overlay-subtitle-layers.cjs
node tests/overlay-subtitle-layers.cjs prefix-composition
```

For a live check, pause before preparation in Japanese CS3 at 1920 × 1080 borderless. Use the normal launcher with the same options. The qualification run used a local wrapper to signal the launcher's normal Ctrl+C handler for orderly shutdown.

```powershell
node overlay/launch.cjs --full-client --indices --yomitan --mouse-lookup --hybrid-ocr --official-english --official-index .local/i20-index.json.gz --log
```

Wait for the terminal ready acknowledgement. Check the borders, hold Shift for dictionary lookup and OCR, target index 0 and a later character with the mouse and arrow keys, then dismiss normally. Check ordinary dialogue and game input before and after detachment. Correlate the private log by session, page, viewport, position revision and request. Keep the log and game material local.

The evidence supports owner acceptance for the specified system family on this build. The exact #37 page was replayed offline. The physical check used other naturally available pages of the same family. Reset remains a static and modeled path. This run establishes no game-wide coverage rate or additional renderer support.
