# CS3 popup recovery and ordinary continuation timing

[Issue #41](https://github.com/KventinDorvardJP/project-shizuru/issues/41) · [Production selection](https://github.com/KventinDorvardJP/project-shizuru/issues/41#issuecomment-7666932174) · [Timing selection](https://github.com/KventinDorvardJP/project-shizuru/issues/41#issuecomment-7666995476) · [Positioning contract](../../specifications/cs3-positioning-contract.md)

Kagari verified the [accepted #40 baseline](https://github.com/KventinDorvardJP/project-shizuru/issues/40#issuecomment-7666701478) at `9a6641eec8723f0f1e388a56feca85d3836ac982`, integrated the popup changes at `be64e94` and tested the combined runtime at `0d6b2401704f9adedd893c85339062d019f126cd`. On the fingerprinted Japanese Steam build 16668702, all three selected Chapter 2 opening pages and the delayed ordinary continuation published native cells. The first page of the delayed pair still requires OCR. Keep the evidence boundaries below when assessing other gameplay.

## What was actually missing

The two copies of the Chapter 2 manifest agreed on all 634 digests. Count the 329 Chapter 2 metadata records just once within the 492 unique session/record and session/page keys from nine attachments. This archive deliberately overrepresents failures. Two occurrences can have identical bytes and different lifetimes.

[The comparison](check.py) applies [both production decoders](gates.cjs) to the saved preparation slices. It checks the captured Japanese, offsets and entry, then also runs the #40 gate at the recorded system preparation site with a modeled non-null manager. No typed binding follows from this model. Decoder-only admission went from 440 to 456. Including the same 21 conditional system admissions on both sides gives **461 → 477 of 492**. No previous admission was lost. The remaining 15 rejections represent 11 distinct slices, down from 31 and 20. All 492 saved captures matched.

| Baseline source decision | Historical native terminal outcome | Bound publication during that historical occurrence |
| --- | --- | --- |
| 461 admitted | 332 zero-visit rejections, 28 sampled, 9 exhausted, 92 with no terminal decision | 28 native, 324 OCR only, 109 neither |
| 31 excluded | 31 zero-visit rejections | 13 OCR only, 18 neither |

A prior publication does not establish that the user performed lookup. A zero-visit rejection predates sampling. Exhaustion can include complete unrelated draws. Replacement can end an occurrence before a terminal decision. Seven of the nine old exhaustions concern P forms subsequently addressed by [#33](../cs3-p-prefix-qualification.md). The others are an embedded window with retained `#1C` at Chapter 2 p163 and the ordinary timing case below. In the [#36 assessment](../cs3-system-window-recovery.md), p34 and p178 had conflicting layouts. Preserve the veto. Truncated traces, including p93 and p95, cannot establish a final complete pass.

We preferred recurrent pages with time for reading over rapid replacements. In `2ca5d1a3e7714611bb039cecf6bc52d2` (#35), p1, p22 and p28 stayed about 5.57, 3.35 and 2.80 seconds respectively. All three had English but zero native visits and no dictionary recovery. In #33, `a379446ecf374422b0355d7d999528b5` p1 and `f5bc9b18d06b423690d78b46cc263f94` p75 had actual OCR-backed lookup. Both runs exhausted 640 visits on the bound p75. In the latter run p90–150 lasted at most 100 ms each and 40 had no terminal decision. Extending a global sampling budget would provide little help there.

## Twelve exact-start popup forms

The 21 selected occurrences cover 12 distinct slices. Sixteen were rejected. Five already admitted as literal text include printable T commands consumed without corresponding glyphs. Treating those commands as invisible during lookup repairs a failure that admission counts miss. The same [#35 measured renderer](../cs3-prefix-composition-qualification.md) can prove the complete body for these commands, including size-dependent advances. The first three rows account for 137 indexed candidates. The K/F and size cases justify checking a few more exact spellings. No arbitrary token combinations enter the policy.

The table uses Chapter 2 session `b9b6c97688e34a6fb841ff68dae63f2f`. The first six rows give a page and a recorded parser invocation sequence. The remaining rows have separate prefix and row evidence. Offsets give the first body **byte / captured scalar index** after cleanup. Cell counts describe one comparable layout per listed page.

| Voice | Commands | Page / invocation | Byte / index | Cells | Indexed slots |
| --- | --- | --- | ---: | ---: | ---: |
| No | `#0T#2C` | 75 / 50680 | 6 / 6 | 22 | 2 |
| No | `#T` | 79 / 52718 | 2 / 2 | 4 | 6 |
| No | `#0T` | 212 / 147817 | 3 / 3 | 4 | 129 |
| No | `#4K#4S` | 22 / 14969 | 6 / 3 | 19 | 5 |
| Yes | `#4S#0T` | 166 / 115706 | 11 / 3 | 4 | 4 |
| No | `#4S#T` | 279 / 191719 | 5 / 2 | 4 | 1 |
| No | `#2K#F` | 286 and 287, split | 5 / 2 | 11 | 298 |
| Yes | `#4K#F` | 229, split | 10 / 2 | 9 | 40 |
| Yes | `#T` | 1, split | 7 / 2 | 10 | 10 |
| Yes | `#T#3C` | 105, split | 10 / 5 | 12 | 4 |
| Yes | `#3C#1P` | 28, split | 11 / 6 | 12 | 1 |
| Yes | `#4S` | 152, split | 8 / 0 | 12 | 197 |

The existing capture cleanup removes a single leading `#4S` before numeric K cleanup. After K it remains in capture. The JS planner and Python host agree on retained scalar count, projection and source body. The first body byte and every command transition require the same typed popup, enabled command state and empty scratch before any wrapper. The same invocation must present exact source, rows, wrapper/draw pairs, glyphs and metrics. A failed snapshot cannot revert to literal command geometry.

- **Recorded together.** Nine occurrences across six forms including the repeated p22, p75 and p79 in `aa8c0e77` supplied prefix and body together. Replaying each through the production hook VM and Python host yielded 102 bound cells and retirement. The original 47 #35 controls yielded 1,158 cells. As in #35, the VM supplies missing caller slots and entry registers consistent with binding, sparse memory between reads, scratch termination, scheduling, publication state and close.
- **Recorded separately.** Twelve occurrences across six other forms supplied 135 reconstructible body cells. Their terminal passes recorded only dispatch zero. Nine have enabled prefix steps in separate no-draw passes. The three voiced `#3C#1P` occurrences lack the enable flag in the detailed steps. Every split replay withheld geometry. Synthetic complete passes independently exercised all twelve forms through hook, host, keyboard and mouse. The live run below supplies fresh evidence for two split forms.
- **Installed correspondence.** Of 72,491 indexed JP page slots, 697 ChrTalk slots (690 distinct slices) match these exact voice/prefix and body shapes. The production decoder agreed with the host projection and original Japanese body on all 697 isolated slices. The unchanged reader reproduced indexed English text, resource, PC, span and methods on all 697, with 603 conservative and 94 inferred. Thirteen selected archived occurrences have matching recorded identities. The other eight have candidates only. Slot counts establish neither play frequency nor runtime identity. English stays independent of geometry.

## Why the ordinary continuation missed

[Astra's investigation](https://github.com/KventinDorvardJP/project-shizuru/issues/41#issuecomment-7667018015) and Kagari's independent reproduction identify a race between capture and page entry. An earlier parser invocation can walk beyond the visible first page. Capturing the next page at that point retires its predecessor and starts the five sampling windows too early. The sampler spends visits before rejecting unrelated callers.

- Both archived pairs match installed `talk/tk_common.dat`, ChrTalk at JP PC `0x39a4c`. The predecessor spans `[0,45)`, followed by `03` at 45 and the ordinary unvoiced E/M/B page at `[46,101)`. In both, a nested mode-3 parser returning to `30182a` started at offset zero and reached `02` at 44 and `03` at 45. The second capture followed the first by about one millisecond. These were the only two of 190 retained separator occurrences with no matching invocation. Each recorded 423 aggregate draw callbacks across four windows through about 3.34 seconds.
- In `dc5e3e63f4de4b1ab509d46e36bc2853` p4, 640 visits exhausted unbound at 6.13 seconds. The retained frame at 6.398 seconds still showed p3. In Chapter 2 p372, identity arrived at 4.245 seconds. The 6.110-second frame showed the continuation. It published 14 bound cells after 640 visits at 6.128 seconds and closed at 8.521 seconds. Independent PP-OCRv5 checks on the private frames matched 11/13 consecutive predecessor characters (all nine normalized alphanumerics) and 14/14 continuation characters respectively. Opposite comparisons matched at most one consecutive character.
- In #40, `ecaf825c9b5b4d3793c1e30f76802449` p17 and `5948ac7916da43218aa0961a68e6639b` p10 exhausted 640 visits at 6.122 and 6.107 seconds with neither binding nor English. Matching capture and timing support the explanation. Those logs lack the actual parser frames and screens.

**Differential.** Using the same two retained operands and installed resource with the production VM and Python host, a modeled qualifying entry during the fifth window gave 14 cells on the baseline. Entry after five spent windows gave none. On the corrected runtime either schedule produced 14 bound cells in 128 visits with independent script identity and retirement. The failure case also passed with OCR off. Retained ordinary controls p375 and p380 each preserved three successful passes. The archive stops the earlier frame at offset 45. We modeled the traversal flag, callbacks at 46 and later, VM, loader and owner state, scheduling, unrelated visits, future typed pass, glyph operands from recorded advances and close. The committed regression uses synthetic text at a different offset.

**Correction.** On this executable the parser at RVA `301b20` sets RBP to entry RSP minus `488h`. Source, optional input-offset pointer and mode occur at RBP plus `4b0h`, `510h` and `558h`. The byte at `4f8h` controls stopping at `302048` and traversal at `3020d5`. Both investigators checked these branches. Only a positively identified walk from offset zero in the same typed ChrTalk preparation can defer the first ordinary E/M/B continuation. The predecessor keeps identity retries, English and OCR until actual replacement. At resumption the adapter rechecks the owner, source and byte pair. Stale candidates retire. An unknown frame alone retains normal capture. This costs a bounded snapshot for matching pairs and a local check at the existing display hook. No timer, extra hook, cross-pass join or budget increase was introduced. [Hook and lifecycle tests](../../../tests/sen3-k4.test.cjs)

## Live qualification

The owner operated CS3 at 1920 × 1080 borderless on 2026-12-13. Kagari launched Shizuru, waited for the terminal ready acknowledgement, verified the full-client viewport and dictionary, monitored the private log, and detached after normal close. Session **`57389a68f3e445399497650899c39bc0`** used indices, borders, persistent status, Yomitan, mouse, hybrid OCR and the installed English index with collection off. No extra live diagnostic was necessary.

For each target, the installed operand at the logged JP resource, PC and span matched its retained slice byte for byte. The reader reproduced the recorded English locator and method. Mouse and keyboard entries below are **captured indices with a Yomitan result**, with one example per first or later position. For composition targets, the selection, viewport epoch, native revision, request, result and visible-popup event agree. Captured indices 2, 3 and 6 correspond to lookup index 0 on p1, p22 and p28 respectively.

| Page | JP execution and change | Bound cells / visits | Mouse | Keyboard | English | Retirement |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | `c3030.dat` at `0x501`, voiced `#T` | 10 / 194 | 2, 4 | 2, 4 | conservative | native close |
| 22 | `c3030.dat` at `0x1052`, `#4K#4S` | 19 / 227 | 3, 4 | 12 | inferred | replacement |
| 28 | `c3030.dat` at `0x1301`, voiced `#3C#1P` | 12 / 198 | 8 | 10 | conservative | native close |
| 45 | `tk_common.dat` at `0x39a4c`, `[0,45)` | 9 OCR / 0 native | 3 | 2 | inferred | replacement |
| 46 | same PC, `[46,101)` | 14 / 256 | 0, 4 | 0, 2 | inferred | native close |

P22 measured two 48-unit rows of 7 and 12 cells. P28 mouse request 68 selected the first symbol at captured index 6. There is no positive dictionary result for that request. First-character keyboard use on p22 and p28 remains unverified live. On p45, the unsupported `#1U#K` predecessor stayed current for 28.89 seconds. Shift lookup used OCR revision 2. P46 appeared separately and published native revision 1 in 919 ms. Mouse requests 93 and 96 and keyboard requests 100 and 98 returned results on the same native page. This demonstrates the correction on the formerly intermittent pair well past the old cutoff. It cannot determine the unrecorded frames in #40.

The owner confirmed correct alignment on both checks, visible English throughout lookup, clearing and normal input. Kagari verified the event and request sequence independently. The three opening pages supplied 41 native cells and the continuation supplied 14 more. Ordinary p43–44 published 21 and 7 cells with conservative English. Green #40 controls p32 and p37 published 34 and 31 with conservative English.

Of 55 occurrences in this one run, 43 published 834 bound native cells in total and one published only OCR. Nine (p6, p31, p33–36 and p39–41) retired within 1.48 seconds without a sampled result. P38 and p42 failed at zero visits with unavailable identity. Their captures match the excluded inline color p336 and trailing control p340. P42 stayed current for about 14.8 seconds. All 49 available English results matched independent local reader locators and methods (28 conservative, 21 inferred). The log ended with zero unresolved, exit code 0. CS3 remained running. These figures describe one route.

## Remaining value and limits

| Excluded occurrences | Evidence and decision |
| ---: | --- |
| 2 | Clean green separators, Chapter 2 p161 and `1164cce1` p24, repeat one continuation. Five terminal passes agree on 28 cells, but the transition steps occur separately. The saved manager-relative address cannot prove embedded type, activity or retirement. |
| 2 | Other short separator compositions p261 and p302 lack joint proof. Each matches five indexed slots. Their entry and control variants have little demonstrated demand. |
| 2 | Unfinished `#1U#K` p371 and `dc5e3e63` p3 lack a complete body. Live p45 shows practical OCR recovery after the timing change. |
| 1 | Long bracket operand p165 has a joint pass and historical OCR. A single operand gives little reason to extend the grammar. |
| 2 | Size with wait, p151 and `1164cce1` p14, ends in partial reveal. |
| 4 | Ruby p292, p363, p382 and `d04c2b9d` p23. Three truncate. P382 requires a separate segmented join and annotation exclusion. |
| 2 | Inline color p336 needs flush and seam checks. Trailing control p340 needs a verified end transition. The long p42 visit makes the latter worth watching for recurrence. |

Kotarou and Kagari checked the [green separator evidence](https://github.com/KventinDorvardJP/project-shizuru/issues/41#issuecomment-7666966087). Installed `scena/t0210.dat` gives JP PC `0x2b530`, span `[128,215)`, and EN PC `0x28da7`, span `[120,194)`. All 109 indexed shape matches have inferred local reader results. Neither the installed candidate nor the earlier no-draw steps prove current embedded ownership. Keep the exact-start #40 system gate and [local-first correspondence](../../specifications/cs3-local-official-english.md) unchanged. A future natural miss would need one typed separator-to-body pass with the manager, transition flags, complete draws, matching executed page span, replacement and retirement. [#40 regression](../cs3-system-english/README.md) still gives 13 conservative English candidates for 12 examples. The strict #37 research verdict stands.

**Recommendation.** Accept the bounded recovery. Do not spend another implementation round solely to eliminate the 15 source rejections. Prioritize a new native case if a recurring, readable miss justifies collecting the missing evidence. Of these candidates the clean system continuation and persistent trailing-control case have the clearest potential. No wider system support, universal coverage or everyday replacement qualification follows.

## Reproduction and review

Windows x64, Japanese Steam build 16668702 (SHA-256 in `shizuru/engines/phyre/sen3/sen3.py`), Node 24.22.2, CPython 3.12.10, Frida 17.30.1 and Electron 44.10.1. Use the repository root, the baseline Git object, and the private archives and installed index described in [#40 reproduction](../cs3-system-english/README.md). Keep the original specimens, logs, installed game, index and frames local. The audit prints decisions and locators only.

Use a separate snapshot matching [the nine-attachment #27 inventory](../cs3-native-mapping-family.md#what-survives). These checks expect 492 historical metadata files, including the 329 Chapter 2 files counted once. The rolling collector can gain new sessions and retire old controls. Point `SHIZURU_K4_SPECIMENS` at your snapshot and leave the original evidence and collection directory untouched.

```powershell
$env:PYTHONPATH = '.'
$env:SHIZURU_K4_SPECIMENS = '.local/repro/i27-nine-attachments'
$env:SHIZURU_K_PREFIX_SPECIMENS = '.local/i21-chapter2-evidence/specimens'
$env:SHIZURU_TEST_PYTHON = (Resolve-Path '.venv/Scripts/python.exe').Path
$env:SHIZURU_SYSTEM_RECEIPT = '.local/i37/6fd140ab76f342fa8e7e796e8d4bf7f7.jsonl'
$game = 'C:/Program Files (x86)/Steam/steamapps/common/The Legend of Heroes Trails of Cold Steel III'
.\.venv\Scripts\python.exe docs/investigations/cs3-native-recovery/check.py $env:SHIZURU_K4_SPECIMENS $game .local/i20-index.json.gz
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

Use the [README overlay command](../../../README.md) with `--full-client --indices --yomitan --mouse-lookup --hybrid-ocr --official-english --official-index .local/i20-index.json.gz --test-target prefix-composition --log`. On a fresh target hold Shift, check the first visible character and a later one with each input, then check clearing. For the timing check leave the predecessor current past the previous cutoff, then advance normally. Correlate session/page, source, position revision, requests and results before retirement. A command or symbol can be correctly targeted without producing a dictionary hit.

The archive-enabled suites passed 156 Node tests with zero skips and 105 Python tests. All three Electron fixtures passed. Controls include ordinary and #40 native/identity paths, stale source, same-address replacement, owner conflict, incomplete or contradictory draws, OCR on and off, viewport, stale lookup, visible subtitle continuity and retirement. In addition to the P1 timing correction, review resolved a host validation gap for missing or substituted composition metadata, including voiced `#4S` with zero retained scalars, and cells outside native bounds. Tests isolate those failures from alignment and projection errors and require an existing subtitle before comparing continuity. [Popup implementation](https://github.com/KventinDorvardJP/project-shizuru/issues/41#issuecomment-7667019796) · [Timing implementation](https://github.com/KventinDorvardJP/project-shizuru/issues/41#issuecomment-7667100464) · [Focused test corrections](https://github.com/KventinDorvardJP/project-shizuru/issues/41#issuecomment-7667004619)
