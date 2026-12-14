# Official English for CS3 green system messages

The [owner's amendment to #40](https://github.com/KventinDorvardJP/project-shizuru/issues/40#issuecomment-7666340571) extends the [native lookup checkpoint](../cs3-system-color-qualification.md) at `4df702a2d1dd99f55ae17ba126b4a19c85c2109f`. Its evidence and limitations stand. The question here is whether the current green page can be tied to its installed English counterpart under the [approved independent lookup policy](../../decisions/2026-12-09-cs3-official-localization.md).

## Installed correspondence

The earlier overlay logs gave `execution-conflict` and `identity-unavailable` on every target. They did not record an executed PC or a loaded-resource hash for those pages. For the 11 green targets in session `ecaf825c9b5b4d3793c1e30f76802449`, the [offline check](check_pairs.py) matches captured Japanese and measured rows to the #36 specimens from session `b9b6c97688e34a6fb841ff68dae63f2f`. For #37 it checks the receipt timestamp and capture against session `6fd140ab76f342fa8e7e796e8d4bf7f7` p1.

Kotarou scanned the six installed JP script directories, checked all 460 indexed JP file hashes, walked both languages' reachable instructions with the pinned decoder and recomputed command correspondence. Kagari ran that check and independently inspected the 1,253-resource catalog, enclosing commands, decoded spans, hashes, selected text and actual reader results. The 12 examples yielded 13 candidates. All have one readable page per language, opcode `0x22`, a leading JP `0b` and a final `02`. Each has a conservative single-page result. No candidate lacked a command mapping or had a pagination or decoder conflict.

The file column gives the same `scena` filename in JP `dat` and EN `dat_en`. PCs are hexadecimal offsets from the file start. Spans are decimal bytes from the operand at PC + 3, including the final `02`. All rows in this table are **offline candidates**. A new live run can establish its own execution identity only.

| Original page | Archive | File | JP PC | JP span | EN PC | EN span | Command method |
| --- | ---: | --- | --- | --- | --- | --- | --- |
| #40 p1 | 153 | t0200.dat | `21b34` | [0, 121) | `20b8a` | [0, 148) | whole-function |
| #40 p2 | 154 | t0240.dat | `3a12` | [0, 106) | `3a1b` | [0, 86) | local-context |
| #40 p3 | 155 | a2003.dat | `29fc` | [0, 115) | `27f9` | [0, 88) | whole-function |
| #40 p3 | 155 | t0240.dat | `3a81` | [0, 115) | `3a76` | [0, 138) | local-context |
| #40 p4 | 156 | t0250.dat | `5221` | [0, 95) | `4fb2` | [0, 102) | local-context |
| #40 p5 | 157 | t0250.dat | `5285` | [0, 124) | `501d` | [0, 118) | local-context |
| #40 p6 | 158 | t0250.dat | `5306` | [0, 121) | `5098` | [0, 126) | local-context |
| #40 p7 | 159 | t0210.dat | `2b322` | [0, 63) | `28b8e` | [0, 44) | projected-selector-graph |
| #40 p8 | 335 | t0210.dat | `86b46` | [0, 96) | `7df92` | [0, 73) | whole-function |
| #40 p10 | 337 | t0210.dat | `3071e` | [0, 165) | `2d8a1` | [0, 100) | local-context |
| #40 p11 | 338 | t0210.dat | `307c8` | [0, 132) | `2d90a` | [0, 99) | local-context |
| #40 p12 | 339 | t0210.dat | `30851` | [0, 144) | `2d972` | [0, 103) | local-context |
| #37 p1 | receipt | t2200.dat | `c337` | [0, 75) | `b88b` | [0, 71) | whole-function |

The repeated JP page in #40 p3 has two different official English counterparts. Text or position in the scene alone cannot choose one. The reader obtained each exact EN projection when given the respective candidate identity and abstained when the two PCs were swapped. All 91 metadata mutations were rejected across the 13 candidates. They changed the start, end, boundary, PC, opcode, resource length or hash one at a time. A modeled duplicate digest in the catalog also prevented qualification on each candidate. The original #20 index, reader and page policy suffice for these examples.

## Why the earlier path abstained

Kagari and Lucia inspected the installed Japanese x64 build 16668702. Its SHA-256 was `d9016f20dc5b7edee40c1e8128d8badc0103491296b343984d687e2317411f53`. The following RVAs can be checked with x64 Visual Studio `dumpbin /disasm` using image base `0x140000000`.

| RVAs | Evidence |
| --- | --- |
| `3bdd71–3bdd8a` | Dispatch loads the opcode from base + PC and writes it to VM + `84`. |
| `3d94e3–3d950e`, `48cc25–48cc34`, `48cd94–48cd99` | RBP retains the VM. R15 is base + PC. The walker starts at R15 + 3, consumes the terminating zero and returns the end retained in RSI. |
| `3d95cd–3d95d8`, `493090`, `3d96d3–3d96f8` | The setter targets RDI + `42870`. R8 reloads the same external source at `+7b8`. The preparation call precedes the next PC write. |
| `3c02ae–3c0333` | Loader alignment, source and line tags and current and successful load pointers agree with the [identity contract](../../specifications/cs3-script-identity.md). |

The old generic preparation required the popup vtable `814de8` for the embedded `MsgWindow`, whose vtable is `7f7e90`. Its display checks repeated the popup assumption. The old combined status alone cannot prove the other predicates on those historical occurrences. Replaying the old hooks with compatible modeled VM/loader inputs and the 13 real installed resources reproduced the conflict. The new live identities below establish that the other required predicates held on those new occurrences.

The system branch uses only the #40 source plan. It checks the opcode in the VM and loaded bytes, PC, operand, walker end, typed slot, source, owner pointers, allocation and complete resource digest. A display conflict or wrong cursor blocks publication. The initial guarded owner can be missing. A fresh qualified mode-3 invocation must bind the current occurrence, validate the saved owner, manager and command owner and return with the same owner. The second snapshot must match in size and digest and reproduce the displayed bytes and boundary. The host requires a unique installed JP match. The separate existing subtitle layer receives only the provider's current page.

### Checks and corrections

Kagari independently exercised each installed candidate through the hooks with modeled execution, loader and parser inputs, both with and without OCR. The owner conflict, incorrect PC/opcode, incorrect record end, changed resource, wrong cursor, close and reset controls withheld identity. Each of #37 invocations 4, 10, 466 and 477 also qualified independently with the installed candidate and a modeled loader. The first two had no draws. No receipt supplies the original VM or allocation state. These checks establish that native cell publication is unnecessary for identity. They leave the [original strict verdict](../cs3-system-window/README.md) unchanged. Auto placement still needs safe positioning evidence.

At `f5f9d40`, Lucia found that a scratch or cursor failure could prevent a later conflicting saved manager or owner from being checked. Kagari reproduced the combined faults. [The correction](https://github.com/KventinDorvardJP/project-shizuru/commit/ea040d263fa2e956f58db03c78a000c715b4d502) checks the observed second dispatch independently of geometry success. The conflict cases now retire identity and OCR polling. A geometry-only miss can still retain a valid binding. This failure was synthetic. The host fixture also keeps ordinary continuation separate from the exact-start case and verifies that no identity update is emitted after close.

## Live qualification on 13 December 2026

The owner operated Japanese Steam CS3 in 1920 × 1080 borderless. Kagari started the overlay before preparation, waited for the terminal acknowledgement, monitored the private logs and detached it between runs. Both runs used Auto placement, character borders, indices, persistent status, Shift/Yomitan, mouse lookup, hybrid OCR and the original local index. Specimen collection and shadow mapping were off. Both reported `full-client fullscreen-window`.

| Runtime and session | Terminal ready (JST) | Live green pages | Corresponding original #40 pages | Bound cells | Explicit native closes |
| --- | --- | --- | --- | ---: | --- |
| [`f5f9d40`](https://github.com/KventinDorvardJP/project-shizuru/commit/f5f9d40953da59c5b794a014cb8b1027f5d8b967) · `94e5048d92174eb6986577fc4e7ce40c` | 14:10:14.670 | 1–6 | 1–6 | 221 | 1, 3, 6 |
| [`ea040d2`](https://github.com/KventinDorvardJP/project-shizuru/commit/ea040d263fa2e956f58db03c78a000c715b4d502) · `5948ac7916da43218aa0961a68e6639b` | 14:14:03.681 | 1, 3–5 | 8, 10–12 | 176 | 1, 5 |

All ten admitted green occurrences went from `awaiting-textbox` to qualified, with a conservative official English result on the same page. The five green pages without an explicit close were invalidated immediately before replacement. Their invalidation events gave no reason. The first run's p3 identified `t0240.dat` at JP PC `3a81`, selecting EN PC `3a76`. Only that result matches the execution observed on this run. The earlier #40 p7 and #37 p1 examples were checked offline only.

Kagari correlated the session and page IDs, qualified JP identities, provider results, native revisions and dictionary requests. For each result, Kagari rechecked the file digests and sizes, decoded the executed JP instruction and selected EN instruction, checked the displayed spans and reproduced the reader output from disk. On the green pages the decoded JP matched capture and the reconstructed cells matched the counts. The log stores EN source metadata. The text comparison used the provider in memory. The live checks establish the source, displayed page and physical behavior, without an independent pixel transcription.

- **First run.** The owner confirmed correct current-page visibility, clear placement and dismissal. English stayed visible through Shift lookup on p4–5 and updated with the page. Real results included p4 mouse index 16 (request 4) and keyboard index 1 (request 16).
- **Corrected run.** The owner confirmed visibility through lookup and clearing on dismissal, including transitions to excluded pages. Real mouse results included p1 indices 0 and 18 (requests 4 and 6). Ordinary p7 and p8 returned conservative official results from `talk/tk_common.dat`, 21 and 7 bound cells and two native closes. The owner confirmed normal ordinary subtitles and controls. Page 7 also returned keyboard and mouse dictionary results.
- **Four misses in `5948ac7916da43218aa0961a68e6639b`.** Pages 2, 6 and 9 recorded unsupported controls with zero visits. Their captures matched archived p336 (inline color), p340 (trailing control) and p371 (`#1U#K`). Page 9 was replaced after 4 ms. Page 10 exhausted 640 visits and matched archived p372, the [intermittent ordinary separator case](../cs3-system-color-qualification.md#pages-without-native-cells). All four withheld English. The matches are by captured text. No raw live slices were collected.
- **Shutdown and limits.** Both runs ended with exit code 0 and zero unresolved pages. CS3 stayed running and responsive. The owner confirmed normal input after detachment. The extension emitted a startup `chrome.tabs.create` warning, but JMdict loaded and real lookups succeeded. Background suppression and the fresh-page gate appeared in the logs. No live reset or resize during a visible green subtitle is claimed.

Kagari separately replayed the ten measured green layouts with the corresponding provider results through overlay state in Auto, Top and Bottom modes. Lookup hold retained the subtitle. Modeled close, reset, replacement, binding loss, focus change, resize and detach cleared or suppressed it, including after a stale result. Isolated Electron checks covered actual bitmap presentation, placement, lookup continuity, stale results and clearing with fixture data. Manual placement and reset remain offline checks for green pages.

## Reproduction

Use the same installed game and private files, the [pinned decoder bridge](../../specifications/cs3-local-official-english.md), project CPython 3.12.10, Frida 17.30.1, Node 24.22.2 and Electron 44.10.1 on Windows. Run from the repository root. The correspondence check emits only locators and decisions.

For the 492-record comparison, set `SHIZURU_K4_SPECIMENS` to the separate `.local/repro/i27-nine-attachments` snapshot matching [the #27 nine-attachment inventory](../cs3-native-mapping-family.md#what-survives). Keep the original evidence and active collector directory untouched.

```powershell
$env:PYTHONPATH = '.'
$env:SHIZURU_K4_SPECIMENS = '.local/repro/i27-nine-attachments'
$env:SHIZURU_K_PREFIX_SPECIMENS = '.local/i21-chapter2-evidence/specimens'
$env:SHIZURU_TEST_PYTHON = (Resolve-Path '.venv/Scripts/python.exe').Path
$env:SHIZURU_SYSTEM_RECEIPT = '.local/i37/6fd140ab76f342fa8e7e796e8d4bf7f7.jsonl'
$game = 'C:/Program Files (x86)/Steam/steamapps/common/The Legend of Heroes Trails of Cold Steel III'
.\.venv\Scripts\python.exe docs/investigations/cs3-system-english/check_pairs.py `
    $game .local/i20-index.json.gz .local/cs3-decoder/cs3_decoder.dll `
    $env:SHIZURU_K4_SPECIMENS $env:SHIZURU_SYSTEM_RECEIPT `
    .local/logs/2026-12-12_10-39-50_full.log .local/logs/2026-12-13_13-33-08_full.log
node --test tests/*.test.cjs
.\.venv\Scripts\python.exe -m unittest discover -s tests
node tests/overlay-renderer.cjs
node tests/overlay-subtitle-layers.cjs
node tests/overlay-subtitle-layers.cjs prefix-composition
```

For a live check, pause before a fresh green page and wait for `sen3: ready` after launching. The runs used the normal launcher with a private wrapper that signals its Ctrl+C handler for shutdown.

```powershell
node overlay/launch.cjs --full-client --indices --yomitan --mouse-lookup --hybrid-ocr --official-english --official-index .local/i20-index.json.gz --log
```

Hold Shift for lookup. Check the current official page, clear placement, continuity through dictionary use, normal dismissal and ordinary input. Compare each `script-identity` event to the installed JP resource and each `translation-page` source to the selected EN record under the same session and page. Keep private material local.

The archive-enabled suites passed 146 Node tests with zero skips and 103 Python tests. The three Electron checks passed. The result supports combined owner acceptance for the qualified family on this build. Other renderer families, localization coverage across the game and independent live OCR recovery on these pages remain outside the evidence.
