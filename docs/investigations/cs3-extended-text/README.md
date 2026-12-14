# CS3 Active Voice and scene-card research

On 2026-12-14 the owner [narrowed #43](https://github.com/KventinDorvardJP/project-shizuru/issues/43#issuecomment-7689557101) to Active Voice. **Active Voice is implemented and verified on the two accessible lines.** Scene captions and title cards stopped at offline research. The owner [accepted the amended scope at `2e7d147`](https://github.com/KventinDorvardJP/project-shizuru/issues/43#issuecomment-7689933673).

## Active Voice

The [subtitle contract](../../specifications/cs3-local-official-english.md#active-voice) covers the Japanese Steam build 16668702 (x64 v1.0.7). The executable SHA-256 is `d9016f20dc5b7edee40c1e8128d8badc0103491296b343984d687e2317411f53`. Checks used Windows x64, CPython 3.12.10 in the project venv, Frida 17.30.1, MSVC 14.44 dumpbin, Node 24.22.2 and Electron 44.10.1. The initial checkout was [#42's accepted revision](https://github.com/KventinDorvardJP/project-shizuru/issues/42#issuecomment-7684774726) `dd8892350139e7a07d458726fa8f8d33bb9e3e5f`. Addresses below are hexadecimal RVAs.

### Which line is on screen

The [pinned MIT Agent script](https://github.com/KventinDorvardJP/agent-scripts/blob/e65473c7b616749924aa0a9af0bcaeb244f35361/PC_Steam_Sen_no_Kiseki_III.js#L168-L188) gave the starting signature. Kagari verified the pinned script and license against the local reference by Git blob ID. The pattern occurs once at `4932e6`, inside a shared setter at `4932d0` with twelve direct calls. Several callers handle other windows. Shizuru uses its own [observer](../../../shizuru/engines/phyre/sen3/sen3_active_voice.js) at the specific caller and draw path. The reference applications remain untouched.

1. The loader at `135c80` builds a table with row stride `38` hex. The game uses the first match for a secondary key. At `136206` the observer checks the typed owner, embedded window, table, selected row in RBP, source pointer, slot and command. A preparation replaces the previous occurrence, even for identical text. Queue insertion, the setter and audio playback alone publish nothing.
2. Sixteen queue slots feed a single window. Two FieldMap routes reach text dispatch `136eab`. The matching current slot must be in state 1 or 2. The observer verifies the binding, row, inline original Japanese and positive opacity. The first matching visible draw starts one occurrence. Subsequent draws keep it current. Opening with zero opacity can wait. Attaching mid-line without a fresh preparation cannot qualify it.
3. Window close at `489270` retires before the outgoing fade. Window reset at `48a2c0`, queue reset at `1374a0`, loss of binding, replacement or a render pass without a matching draw also retire. Unrelated windows do not retire the line. A stray redraw cannot revive it. A completely suspended render loop provides no pass-end signal. Foreground, viewport, detach and shutdown checks remain necessary.

### Which English record corresponds

The [reader](../../../shizuru/engines/phyre/sen3/sen3_active_voice.py) verifies two original files on attachment. The dialogue index is independent.

| Installed file | Bytes | SHA-256 |
| --- | ---: | --- |
| `data/text/dat/t_active.tbl` | 66,583 | `4d9b852bbaec72976a5110114830a0ab78b21365d9c92bd72d7a26f2cd7b0c01` |
| `data/text/dat_en/t_active.tbl` | 60,469 | `67a696c4aa89ad5848d2cedc5d041bfad46a79d0656e5cb57b2a90123e105f96` |

Both tables frame to EOF as 592 length-prefixed `ActiveVoiceTableData` entries. At each ordinal the three leading words, terminated stem, two following words and 20-byte tail match across languages. The first three words form unique tuples. The secondary key has only 572 distinct values. Three identical-Japanese groups have different English. Even Japanese plus voice ID would conflate rows 10 and 12. The resolved ordinal selects the pair, corroborated by the tuple, voice ID and exact Japanese. The provider returns that English span with its source metadata. Only the renderer applies the [#42 projection](../cs3-system-reading/README.md).

Independent framing checked 586 exact English spans, six voice-zero abstentions and 3,516 single-field identity changes. A private run through the JS fixture exercised all 592 ordinals and then 592 modeled first-key selections. Both passes yielded 586 starts and matching retirements. The latter reached 570 distinct voice-bearing rows. These counts describe installed records and models. They cannot establish game-wide visibility or reachability.

### Pass-exit correction

After the first live run, [Astra identified a P1](https://github.com/KventinDorvardJP/project-shizuru/issues/43#issuecomment-7689450761). Kagari independently decoded the installed FieldMap routine `[2e2a50,2e31ea)`. A skip from `2e2aa8` goes to `2e31ca`, which clears EAX. On error, `mov eax,edi` is followed by a jump from `2e2d22` directly to `2e31cc`. A detour at the old site could send that jump into patched instruction bytes. No game crash was observed.

[Lucia’s correction](https://github.com/KventinDorvardJP/project-shizuru/issues/43#issuecomment-7689663831) at `25153e29305222db34cd0a8b07f431afd6fa6377` observes the complete five-byte `lea r11,[rsp+50h]` at the common exit `2e31cc`. Both paths keep their return values. The skip still passes through the observer and the error route now reaches it directly. A missed draw clears only Active Voice. The optional observer now flushes within its own installation rollback so a failure detaches its listeners and preserves ordinary capture.

Kagari checked all six guards on disk and found no direct branch into the interior of the new instruction. To check the actual Frida callback convention separately, a disposable x64 test function branched either through a zero return or around it to the same form of stack restore. It returned 0, `16` hex and three large 32-bit values twenty times each. All 100 return values matched before, during and after instrumentation. All 100 observed EAX values matched. This exercised a synthetic function. No renderer fault was induced in CS3. The JS fixtures separately verify missed-draw retirement on both exits, rejection of a changed guard and cleanup after attach or flush failure.

### Owner-assisted checks

Both checks used the same known trigger in 1920 × 1080 borderless. The [first run](https://github.com/KventinDorvardJP/project-shizuru/issues/43#issuecomment-7689293207) used `c892e5214431c9221c649dc85090d2d1d44ac90c` in session `4604e1b7b3e54a3a9b057b6f511f8faf`. The corrected run used `25153e29305222db34cd0a8b07f431afd6fa6377` in session `538bb73e7aad4ed1a85a657f5b801960`. In the latter, the live callback at `2e31cc` reported a zero result before the trigger and on the first drawn pass of **each** line.

Kagari joined the existing hook callbacks, provider metadata, selected text hashes and outgoing presenter commands by session, occurrence and frame token. Private diagnostics sampled the subtitle layer at two-pixel intervals. All four frames were centered at x = 960 with sampled y = 60–124. The two lines had group 33, slots 0 and 1, record IDs 88 and 89, and half-open English file spans `[9381,9400)` and `[9464,9475)`. Each started once, returned the exact selected English once and cleared on native close. No ordinary page, placement area or dictionary request was needed for either.

All times below are milliseconds. Result, frame submission and close are relative to the first qualifying draw. Hide is relative to native close. These are application observations, without a monitor latency measurement.

| Run | Row | Draws | Preparation to draw | Result | Frame sent | Close | Hide sent |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Initial | 87 | 98 | 5 | 2 | 25 | 1,628 | 2 |
| Initial | 88 | 172 | 10 | 2 | 15 | 2,855 | 2 |
| Corrected | 87 | 98 | 5 | 7 | 35 | 1,627 | 3 |
| Corrected | 88 | 173 | 4 | 2 | 13 | 2,878 | 1 |

In each session the **owner confirmed** both lines appeared in time at top center and cleared. After returning focus, ordinary pages 1 and 2 each progressed from pending identity to installed English, Auto placement, six and nine bound native cells respectively, then native close. Yomitan returned two results in the initial session and eight in the corrected one. The owner confirmed English, Shift lookup and dismissal in each. Both sessions ended with exit code 0 and no unresolved pages. CS3 remained running.

### Regression evidence and limits

- The corrected runtime passed 176 Node tests with no skips, 122 Python tests and four offscreen Electron runs. JS, Python and Electron fixtures cover fresh repetitions, interruption, replacement, queued and unqualified rows, blocked providers, late results, focus and viewport changes, detach, shutdown, fixed Top with manual Bottom or Auto, lookup continuity and cancellation before paint. The observer stays disabled without official English. Standard logs omit Active Voice text.
- No simultaneous eligible English sources occurred in the live checks. With both modeled, an eligible ordinary subtitle keeps the single English layer. Its page, dictionary and placement state survive. The renderer checks whether the voice is still current when that layer becomes free. No second subtitle surface was added.
- The [#40 and #41 comparisons](../cs3-native-recovery/README.md#reproduction-and-review) retained 13 candidate pairs for 12 system examples, 477 source admissions in 492 failure-biased records, 102 cells from nine joint receipts and 697 indexed popup candidates. The [#42 check](../cs3-system-reading/README.md#reproduction) retained all 72,491 old pages in the 72,552-page v2 index. No projected page lost its body or line breaks. Live ordinary checks used native lookup. System forms, OCR fallback and manual placement relied on offline regressions and prior qualification.
- Two distinct Active Voice lines were repeated across sessions. Identical consecutive lines within a session, interrupted playback, transition resets, the renderer error and focus changes during a line have no physical confirmation. No inference extends these results to other builds, audio alone, ordinary voiced lines, battle chatter or every entry in the table.

## Reproduction

From the repository root, use the [#42 environment and archive inputs](../cs3-system-reading/README.md#reproduction). Set `$game` to the installation root. The first check needs only the project environment and the verified installed files. It decodes the two branch destinations and compares all six production guards to the executable before comparing the table reader to independently framed rows. It prints counts and addresses only.

```powershell
$env:PYTHONPATH = '.'
.\.venv\Scripts\python.exe -B docs/investigations/cs3-extended-text/check_active_voice.py $game
node --test tests/*.test.cjs
.\.venv\Scripts\python.exe -B -m unittest discover -s tests
node tests/overlay-renderer.cjs
node tests/overlay-subtitle-layers.cjs
node tests/overlay-subtitle-layers.cjs prefix-composition
node tests/overlay-resize.cjs
```

Run the two comparison commands from #41 with the original index, then #42's `check_pairs_42.py` with both indexes and `--display`. The private archive, application logs, diagnostic wrappers and synthetic process are local evidence. The repository includes the source checker and modeled regression fixtures.

For an authorized live check, use the [indexed hybrid launch](../../../README.md#official-english-subtitles) with `--log`. Both runs used equivalent arguments with local diagnostic wrappers, character boundaries and persistent status enabled, specimen collection and shadow mode off.

```powershell
npm.cmd --prefix overlay start -- --full-client --indices --yomitan --mouse-lookup --hybrid-ocr --official-english --official-index .local/i42/reading.json.gz --log
```

Wait for terminal `sen3: ready`, both providers and `active-voice-hook` readiness. Have the owner foreground CS3 and trigger a fresh line. Match `active-voice` start and invalidation to `translation-active-voice` by attachment and occurrence. Check the selected ordinal and source span against the installed table. Have the owner confirm visible timing and clearing. Test a fresh ordinary page separately and detach Shizuru cleanly.

## Scene captions and title cards

**Discontinued for this assignment by owner direction.** Offline work at `c892e521` established a way to pair installed resources and distinguish preparation from potential display. The owner decided that the presentation uncertainty and additional complexity of image-based content did not justify proceeding. Faithful plain-text retrieval and live lifetime remain unqualified. The investigation does not rule out another text source or establish infeasibility. No caption observer, reader, transcription, OCR or presentation path ships here.

### Script and asset correspondence

The [resource audit by Kotarou](https://github.com/KventinDorvardJP/project-shizuru/issues/43#issuecomment-7689438856) used the local SenScripts bridge to compare reachable commands by file, function and operand. Kagari checked the opening and Chapter 2 samples against the installed scripts and localized art. The following 52-byte `55` hex commands match byte for byte. Each package operand begins 40 bytes into the instruction. PCs are hexadecimal file offsets.

| Script and function | TVIS IDs | Japanese PCs | English PCs |
| --- | --- | --- | --- |
| `f1000.dat` · `EV_00_00_00` | 0000, 0001, 0002 | 2ff3, 3027, 305b | 2e17, 2e4b, 2e7f |
| `t0230.dat` · `EV_02_01_08` | 0030, 0031 | 9017, 904b | 83ab, 83df |
| `t0210.dat` · `EV_02_01_09` | 0032 | 2b683 | 28ee3 |

The inspected opening and classroom labels are part of localized BC7 texture artwork. The sampled package XML and texture metadata provided no complete caption string. Kotarou found eight fixed binary records in each identical `t_title.tbl`. A matching place name alone does not verify a whole card.

Kotarou compared Japanese `data/asset/D3D11/assets.pka` directory and content descriptors against English loose packages in `data/asset/D3D11_us`. The audit matched ordered member names, identical identifying XML and distinct localized textures, checking decoded Japanese content against archive hashes. All 124 TVIS names and 67 PVIS names paired. Six additional Japanese PVIS packages lacked a same-name loose English file. These are package counts. Only the six script examples and PVIS F1000 received visual inspection. The 19,674,934,750-byte archive directory span `[0,0xaffd28)` had SHA-256 `d1d874478a95b0645f2dda6cb790f4e4a175189d277ee07fab470bd4a5729715`. The local inventory contains offsets and hashes. No game assets or caption text are included here.

### Static lifetime evidence

[Astra’s script and executable investigation](https://github.com/KventinDorvardJP/project-shizuru/issues/43#issuecomment-7689450761) found 127 reachable TVIS preparations per language across 100 functions and 119 names. Both languages matched by family, file, function, asset and slot. The opening prepares three transparent slots before any of them fades in. In 126 cases the same function animates opacity to one and back to zero. TVIS 0026 in `c3000` lacks those local animations. A preparation alone cannot identify a visible card.

Kagari traced the installed handler at `3e0710` through `3b0220` and its success return at `3e08b9`. One of 24 sprites is prepared. Opcodes `56` subtype 3, `57` and `58` animate opacity, wait and release. FieldMap traverses layers through `3b10f0`. The draw at `3b04e0` checks visibility, opacity and texture before dispatch. Release at `3b0ea0`, replacement and transitions can clear slots. The separate PVIS label path opens at `3b0b20`, loads and advances at `3b2dc0`, renders in state 4 at `3b10c0` and can clear at `3b0de0`. PVIS F1000 at PC `4002` belongs to `EV_03_17_02`, a different event from the opening. Neither path received live validation.
