# CS3 rendered item names

[Issue #67](https://github.com/KventinDorvardJP/project-shizuru/issues/67) · 2026-12-18 · [accepted #66 base](https://github.com/KventinDorvardJP/project-shizuru/commit/ce03939d64e1100e27e656f7d2bdd59d3851b743) · [live runtime](https://github.com/KventinDorvardJP/project-shizuru/commit/ebb287c9ccb0765161daafe35e07118d3e1add11) · [regressions](https://github.com/KventinDorvardJP/project-shizuru/commit/c8a735b38a967170662070abaae1348ab9f569a5)

**Result.** The game generates these Japanese names from its item table. Both decoder failures are recoverable for a bounded system notice. The recipe was verified live twice. The reward has recorded Japanese draws and a successful replay under both possible execution identities. The current chest selection can also be read at display time. That path has executable and modeled evidence only.

## Original failures

I checked the frozen log and all 130 retained packets from [#60 Session A](https://github.com/KventinDorvardJP/project-shizuru/issues/60#issuecomment-7773362635), `a5f71301bcb74cfda0f6db919a238e94`, against the manifest. The log names `3c19c6573fa7f11579564de9729fe1fcff729475`. The historical working tree is unknown. **r172 and r206 are failure records.** Neither received a page ID among the 377 displays. The other 128 retained display slices, each replayed in isolation with a synthetic NUL, gave the same text, span length and boundary under the accepted and updated decoders.

| Record | What the accepted decoder inspected | What the game consumed | Qualified result |
| --- | --- | --- | --- |
| r172, recipe learned | Four bytes. Advancing one byte at `10` began a supposed UTF-8 sequence at operand byte `d3`. The following `0b` was an invalid continuation. | One item ID 3027. Dispatch at byte 1 resumes at 4. The ten generated glyphs precede nine literal glyphs. | 19 characters and 19 measured cells. Live verification below. |
| r206, three ingredients | Three bytes. The first operand byte produced `unknown control 0x1f at byte 2`. | IDs 3103, 3104 and 3105. Dispatch at 1, 15 and 29 resumes at 4, 18 and 32. The three generated runs contain 8, 8 and 7 glyphs. | 40 captured characters including two line breaks, 38 measured cells in replay. Historical script choice unresolved. |

I reproduced each error using both the exact retained prefix and a complete matching installed operand. The recorder preserved only the bytes the decoder inspected. Later game dispatches reach the terminal boundary in each case. There is no evidence of a truncated game script. The short prefixes alone remain insufficient for recovery. The generic decoder rejects `10` without a qualified resolver.

## Dispatch, value and lifetime

Windows x64, Japanese Steam 16668702, version 1.0.7. I checked the pinned executable fingerprint, [Astra's analysis](https://github.com/KventinDorvardJP/project-shizuru/issues/67#issuecomment-7826820122), the disassembly and the retained parser and drawing data. The following code addresses are hexadecimal image-relative offsets for this build.

1. The `22` command calls the walker at `3d9502 → 48cbf0`. It consumes the lead and **two** operand bytes even when either looks like `00`, `01`, `02` or `03`. At the system preparation site `3d96e1`, R8 is the text source, RSI is past its true NUL and RDI is the manager. Check its embedded window at `+42870`, type `7f7e90`, source and initial input offset. Bound the snapshot to 4,096 bytes.
2. The display parser dispatches at `301e76`, advances once at `301e85` and routes `10` through table `304e58` to `3022ec`. The little-endian read and two-byte increment at `302415–30241d` agree with the walker. Only `270e` (decimal 9998) reads the manager's current 16-bit selection at `+5a6c0`. This slot starts at 9999 and can change when a record is selected at `2be2d7`.
3. The direct lookup `30243e → 3339e0 → 277fc0` uses a zero variant and IDs 0–4999. Verify the current application against the saved command owner, manager and table at app `+20d920`. Check its type `7fdbf8`, direct slot `+58 + 8 × id`, array at `+40`, count at `+38`, stride `d0` and row ID at `+18`. Remove the low pointer tag at row `+28`. The game copies up to 255 bytes into scratch at frame `+190`. Require a nonempty, complete UTF-8 name terminated **within** that bound. A missing row cannot justify inserting text.
4. The icon is separate. The name flush at `302601 → 304ef0` returns at `302606`, with the cursor three bytes after `10`. This precedes the next `07`. A literal suffix flushes at a newline or the terminal boundary. The final `06` adds no glyph. A pending literal before an item would take another path. Mixed inline layouts remain unsupported.

[Lucia's implementation](https://github.com/KventinDorvardJP/project-shizuru/issues/67#issuecomment-7826909611) admits only the [documented frame](../../specifications/cs3-positioning-contract.md#measured-item-notices) and uses the same resolver for console and overlay. At current mode-3 display it expands each name and appends the original suffix. There is no script search or persistent name cache in capture. Revalidate the source, owner, table, slot, selected ID, name pointer and bytes during sampling, on redraw, at publication and on the existing lifetime poll. A changed selection or a conflicting complete generated run invalidates the old occurrence. A new preparation reads afresh.

Binding requires a current, guarded parser return. The [executed script](../../specifications/cs3-script-identity.md#embedded-green-system-messages) qualifies separately. Geometry additionally requires the complete dispatch and every measured run in one invocation. Incomplete reveals may retry. The observer never joins runs from different passes. A name or literal over the existing 96-byte measured-run limit cannot authorize geometry. No new hooks, OCR behavior or specimen collection were needed.

## What the draws establish

Each failure has a complete non-drawing pass and one detailed drawing pass. I matched the dispatch leads, suffix bytes and termination against 1,253 installed Japanese scripts, then matched each generated scratch string against the installed Japanese table. None of those four names is present literally in the candidate operand. The glyph keys and advances agree. Other terminal drawings corroborate the strings but lack complete intermediate dispatch records. [Kotarou's independent installed-data check](https://github.com/KventinDorvardJP/project-shizuru/issues/67#issuecomment-7826729936) found the same candidates.

| Record and row | Captured name indices | Literal indices | Saved cursor after name / literal | Measured x origins | y |
| --- | --- | --- | --- | --- | --- |
| r172 | 0–9 | 10–18 | 4 / 34 | 677 → 1000 | 517 |
| r206 first | 0–7 | 8–10 | 4 / 14 | 726 → 985 | 471 |
| r206 second | 12–19 | 20–22 | 18 / 28 | 726 → 985 | 517 |
| r206 third | 24–30 | 31–39 | 32 / 61 | 726 → 952 | 563 |

The detailed passes have 14 and 28 dispatches, respectively. All runs have height 42. Indices 11 and 23 of r206 are newlines without cells. Each suffix starts after the integer part of the preceding run's total advance. For r172, `677 + 10 × 32.375 = 1000.75`. The game starts the suffix at 1000. Only the right edge of cell 9 is clipped by 0.75. The lookup index remains in expanded Japanese. Each source span still counts encoded bytes.

I replayed the production hooks with the retained dispatches, wrappers, scratch, glyphs and advances. The complete scripts came from the installation. Missing VM and loader state, window type and flags, input arguments, caller checks, terminators, item slots, timing and dismissal were modeled. The retained owner relationships alone cannot certify a historical binding. Console and positioned output agreed. The Python host reproduced every independently calculated rectangle. For the three candidate executions, the overlay model checked every cell center, both sides of each join, forward and reverse traversal, empty points, Auto protection, stale input, stale OCR and late English. Those are software checks of selection and placement.

**Negative controls.** All 95 positive shorter walker lengths for the two operands withheld capture. All 28 changed dispatch, caller, owner, cursor, scratch, glyph, source or table cases withheld geometry. Incomplete recorded passes also withheld geometry. The committed synthetic checks cover repeated occurrences and rows, operand bytes resembling delimiters, invalid names and frames, changes during publication and already active selections.

**Changing items.** The installed chest command in `scena/system.dat`, function `LP_tbox`, PC `4847`, span `[0,28)` uses 9998. I supplied three different valid selections at display to the model. Console and overlay returned the corresponding Japanese names with the same authored suffix. A complete modeled non-drawing return bound reading and execution without producing cells. Changing the selection then retired each binding. Five invalid or absent selections withheld the notice. The separate inline full-inventory layout at `47d1` is unsupported. The dynamic path lacks live visual or physical confirmation and has no qualified English projection.

## English correspondence

The following installed `scena` candidates are no-speaker `22 ff ff` commands. PCs are hexadecimal file offsets. Half-open spans are **decimal** bytes from the operand start, including `02` and excluding `00`. The complete JP operands of the two reward commands are identical. Their English pages have different line structure and punctuation. Nearby historical displays suggest `t0030` but cannot select it.

| Record | Japanese PC and span | v3 result | English PC and span in v4 | Command evidence |
| --- | --- | --- | --- | --- |
| r172 | `t0100.dat 39f4 [0,34)` | command-unmapped | `38bf [0,33)` | local-context, also verified on a fresh live execution |
| r206 | `t0030.dat 8b4d [0,61)` | command-unmapped | `74a3 [0,46)` | local-context, installed and replayed |
| r206 | `c0400.dat 3e79 [0,61)` | page-unmapped | `38cd [0,47)` | whole-function, installed and replayed |

[Sol's reader](https://github.com/KventinDorvardJP/project-shizuru/issues/67#issuecomment-7826856813) checks [the complete frames and ordered direct IDs](../../specifications/cs3-local-official-english.md#item-notices). The selected English script supplies its own literals and breaks. The verified installed English table supplies its names. The output reproduces the installed projection. No historical English execution or on-screen comparison with an English game was observed.

I prepared a second v4 index and compared the metadata for all 460 script pairs. Both builds agreed. Running the accepted v3 reader and the new reader over all 72,687 previous results gave field-for-field equality. The new index contains 50,562 command rows, up from 50,465. Of the 97 new rows, 96 have a page. Another 152 previously empty rows now have a page. All 248 additions use conservative single-page matching across 119 whole-function, 96 local-context and 33 verified-block pairs. The total is **72,935 page mappings**. These counts describe installed resources.

I independently expanded the scripts and tables, checked structural counterparts and matched all 248 returned pages. Altering the digest, start, either end direction or boundary withheld all 1,240 invalid requests. With owner authorization, the verified v4 file remains at `.local/i42/reading.json.gz` and the byte-identical v3 backup at `.local/i42/reading-v3-before-67.json.gz`.

## Owner-assisted verification

Session `4f9e329632bb4bafbc4e77ef176fc869`, runtime `ebb287c`, 1920 × 1080 borderless. I waited for `sen3: ready` and confirmed the lookup and English providers. The owner operated CS3. The overlay used boundaries and the persistent status panel with the collector off. Private diagnostics observed capture, host and renderer events. The equivalent launch is below.

```powershell
npm.cmd --prefix overlay start -- --full-client --indices --yomitan --mouse-lookup --hybrid-ocr --official-english --official-index .local/i42/reading.json.gz --subtitle-position auto --log
```

- **p3 and p6, recipe learned.** Both matched the complete reconstructed Japanese and the `t0100` execution above. All 19 native cells matched the retained origins and every advance. Reading bound after about 3.7 and 4.2 ms. Both samples arrived after about 169 ms. Auto submitted the corresponding English above the Japanese after 187 and 185 ms, respectively. Text digests and provenance matched fresh installed lookup. Both subtitles cleared on native close. These timings describe the logged events of two occurrences.
- **Physical check.** p3 had no dictionary request. On p6 Shift and mouse selected 9 and 15. Keyboard requests followed at 14, 13, 12 and 11. Matching popup responses were logged at 9, 15, 14, 12 and 11. There was no separate response recorded for 13 before subsequent input. The owner confirmed that p6 looked right. The exact 9/10 transition was exercised in replay. No dictionary OCR was needed for these two notices.
- **Other displays.** p2 and p5 had 14 native cells each and English. **P2 coverage gap** on p1 and p4, the 900-mira purchase prompt matching [Session A p170](../cs3-system-notices/README.md#recorded-evidence-and-remaining-gaps). This separate inline-color form retained printable commands, reported `execution-conflict` and supplied neither bound lookup nor subtitles. Keep it excluded until a complete draw, lifetime and corresponding execution are established.

The owner ended the live check here. I detached Shizuru cleanly with exit code 0 and left CS3 running. Neither the three-row reward nor the changing chest selection was encountered. Further live coverage remains open for both.

## Reproduction

The integrated Python suite passed 272 tests. Node passed 314 with five optional archive checks skipped. Two of those passed separately on the Chapter 2 subset. The full 492-record inventory, all split records and a capped P case were unavailable. The available #35/#41 records reproduced 42 of 56 named joint passes (948 cells) and withheld all nine available splits of 12 named. The #63 replay still mapped 82 of 112 popups (2,129 cells). The private timing and lifecycle checks passed 16 combinations and 26 cases respectively.

The verification environment used project Python 3.12.10, Frida 17.30.1, Node 24.22.2 and Electron 44.10.1. Run from the repository root. The [#63 instructions](../cs3-popup-geometry/README.md) describe the optional private archive variables. The #67 fixtures are synthetic.

```powershell
$env:SHIZURU_TEST_PYTHON = (Resolve-Path '.venv/Scripts/python.exe').Path
.\.venv\Scripts\python.exe -B -X utf8 -m unittest discover -s tests
$files = (Get-ChildItem -LiteralPath tests -Filter '*.test.cjs' -File).FullName
node --test $files
node tests/overlay-renderer.cjs
node tests/overlay-subtitle-layers.cjs
node tests/overlay-subtitle-layers.cjs prefix-composition
```

For the [installed-data audit](check_index.py), use a retained v3 file and a separately prepared v4 file. Set `$game` and build the pinned decoder as described in [reader setup](../../specifications/cs3-local-official-english.md#prepare-and-check-an-installation). The checker reads the installed scripts and both item tables locally. Its generated identities test lookup only.

```powershell
.\.venv\Scripts\python.exe -B docs/investigations/cs3-item-notices/check_index.py `
    $game .local/i42/reading-v3-before-67.json.gz .local/i42/reading.json.gz `
    .local/cs3-decoder/cs3_decoder.dll
```

The archived replay requires the private Session A material. Verify the manifest before comparing the preserved prefixes and complete installed candidates. Match every dispatch lead and literal run before inspecting the generated bodies, then check the source offsets, cell indices and joins above. Keep game assets, raw evidence, logs, instrumentation and indexes local.
