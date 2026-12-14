# In-battle monster descriptions in CS3

**2026-12-14 · [Issue #44, Stage 2](https://github.com/KventinDorvardJP/project-shizuru/issues/44#issuecomment-7691204601)**

The full-screen monster information panel supports Japanese character lookup and **fixed top-center official English** for the bottom-left prose. The name, stats, items, resistances and other fields are outside this assignment. The [Battle Notebook](../cs3-battle-notebook/README.md) remains dictionary-only. [Launch instructions](../../../README.md#in-battle-monster-descriptions) · [Positioning](../../specifications/cs3-positioning-contract.md#in-battle-monster-descriptions) · [English](../../specifications/cs3-local-official-english.md#in-battle-monster-descriptions)

## Environment and evidence

The starting revision was the Stage 1 checkpoint `b29013705e778069f80c3bf6a45c8e3b791ed7ff`. Windows x64, Japanese Steam CS3 build 16668702, x64 v1.0.7, 1920 × 1080 borderless. The executable SHA-256 was `d9016f20dc5b7edee40c1e8128d8badc0103491296b343984d687e2317411f53`. Checks used CPython 3.12.10 in the project environment, Frida 17.30.1, Node 24.22.2, Electron 44.10.1 and GSM Yomitan 26.10.12.0 with JMdict.

Astra traced ownership and implemented the guarded observer. Sol contributed the installed reader. Lucia integrated the host, lookup, OCR, subtitle layer and regression fixtures. Kagari checked the installed code and tables, designed the private probes, ran Shizuru and audited the integrated results. The owner operated CS3. [Assignment](https://github.com/KventinDorvardJP/project-shizuru/issues/44#issuecomment-7691322181) · [Settings and identity checks](https://github.com/KventinDorvardJP/project-shizuru/issues/44#issuecomment-7691424262)

## Source and display

Addresses are hexadecimal RVAs. The [second Agent hook](https://github.com/KventinDorvardJP/agent-scripts/blob/e65473c7b616749924aa0a9af0bcaeb244f35361/PC_Steam_Sen_no_Kiseki_III.js#L67-L106) and [MIT license](../../../licenses/agent-scripts-MIT.txt) use the Stage 1 pin. The signature matched once at `20260e`. The complete five-byte call at `20261c` receives R9 and calls `301410`. Its time-based filter is unnecessary here.

1. The actual panel dispatch passed through `2e3063 → 2e1d90`, the window list call at `2e1f47` and virtual draw at `48a7a9`. The observed return chain was `48a7ac`, `2e1f4a`, `2e3068`. An alternate list returns via `2e2eb9` and is excluded. The observer checks the current field pass, battle, panel, actor and record. Target assignment at `2063d1` can rewrite the same pointer. Only a change displaces the current actor.
2. The game resolves the actor row at `156410`. For a direct actor the row is embedded at offset `18`. R12 holds that row. The description is the untagged pointer at row offset `a8`. Alias routes can redirect through another actor and remain excluded. At `2064eb` the panel looks up the player's record by key. The copy at panel offset `13b0` must corroborate the selected row for English.
3. Without the learned bit or visibility bonus, `20253f` draws a placeholder. It shares the return site `202621` with the real call. Only the actual opaque description draw can start an occurrence. A bonus with no copied key can still support shown Japanese, with English withheld. Placeholder, bonus, redirection and changed-source controls have fixture coverage.
4. The caller uses the current box and scaled insets. The initial parser path returned through `30182a`. The sampler pairs the original bytes, LF/NUL flush, scratch buffer, saved cursor, wrapper and font keys in one synchronous call. The shadow from `305c5f` has a one-pixel offset on both axes and opacity 160/255. The body from `305dd8` has unit opacity. Only its measured advances supply cells. Observed rows started at x 100, y 728 plus 40 per row, height 36.
5. Close, open, changed selection, a missing draw in a completed pass or loss of binding invalidates current assistance. The field-pass listener uses entry `2e2a50` with return notification. It leaves the Active Voice and notebook exit sites alone. The installed-code audit checked 22 whole instruction spans across the three observers and two shared temporary listeners. No decoded direct branch entered a span's interior. An apparent interior RVA at `696a9` was an operand of the call at `696a8`.

The first private probe (`7483ca91f5c449ef811ced15c542e8d3`) established the dispatch but attempted to decode a fixed-width key past its terminator. After a bounded key comparison, session `50b1a89b33fc4ddfba0e14bc26d0075f` observed five opaque displays, including four closes and reopens, three changes of actor and the intervening fades. The owner confirmed normal navigation. These displays shared a single key and description. Session `7a455e9c31c74857aa99f951cf9fda13` additionally measured the shadow route. Across both successful probes, the first and sixth draws of each display supplied 12 complete calls, 48 rows and 528 body glyph observations, including redraws.

## Official source and modeled geometry

The [reader](../../../shizuru/engines/phyre/sen3/sen3_battle.py) at `266713c5023a513fccdcb7a81cc5f0f636cf0a10` verifies the executable and both installed `t_mons.tbl` snapshots. It parses forward through the key, two metadata strings, the fixed status fields and helper string, then the name and description. The [independent checker](check_panel.py) uses the Stage 1 table framing and finds the last two fields backwards. It compares the complete preceding metadata per key, then checks the reader's English bytes and half-open span.

- Each language has 333 unique status keys. There are 277 distinct Japanese descriptions. Of 37 repeated bodies, 15 correspond to different English across 38 records. The two languages differ in row count on 66 pairs. Selection requires the bound key and exact Japanese. It uses neither runtime array position nor meaning.
- All 333 results matched the keyed installed English and spans. All 333 altered Japanese inputs were withheld. The renderer's existing subtitle projection preserved all 333 bodies including their line breaks. No new index or exported text collection is needed.
- Modeled runs from the installed font and observed origin gave 14,018 cells on 332 records. One record outside the Stage 1 notebook set has four identical rows. The shared mapper correctly withheld ambiguous positions. The maximum advance was 29.25 over all 333 records. This constrains OCR exclusions. It never fills a missing character. These are offline counts only.

## Live qualification

Private diagnostics compared source digests and every published box against separately decoded installed records and font metrics. They correlated each visible Yomitan response with the current session, occurrence, request, input and captured scalar index. A matching query must be a nonempty prefix of the selected Japanese suffix after removing LF. English was checked against the installed file span and the text sent to the subtitle renderer. The trace distinguished a provider result from a top-position scene, a bitmap sent to the presenter, and the owner's physical observations.

### Initial integration

Runtime `af26689c1f7d4222e2f969148afd925cafc946b1`, session `6d9fee79a3144784ad78f64574457ab8`. Battle 1–6 yielded 44, 44, 44, 37, 44 and 42 native positions. All 255 matched. Each of the three distinct records returned its own exact English. Battle 1 preceded foreground eligibility. Battle 2–6 supplied five top subtitle bitmaps, each cleared on exit or foreground loss. Five panel closes were observed. The 37 matching live mouse results on Battle 2–4 included indices 0 and 37. The same current subtitle remained presented through every result. There was no live keyboard response in this first run.

**P2, immediate reveal.** The owner reported that both outlines and English were absent immediately after a Battle Scope reveal and worked after reopening. The owner considered reopening acceptable. No occurrence was recorded for the missed draw, so its exact cause is unknown. [Correction assignment](https://github.com/KventinDorvardJP/project-shizuru/issues/44#issuecomment-7691724664)

### Action-driven opening

The initial observer required manual mode 2. Two callers of `2037d0` pass zero or one in DL. The manual route calls from `19baf2`. The action route clears and rebinds the target then calls from `3c8488`. At `204849` the game stores that argument plus two. Modes 2 and 3 share the full-screen dispatch at `201e90 → 201eb0`, visibility checks, draw and close. The [correction](https://github.com/KventinDorvardJP/project-shizuru/commit/8e020de0108898dab10b30ccf92346c18956c7ef) applies the same guards to both. A mode change retires the old occurrence, including mid-measurement. It adds no listeners.

**Corrected live run.** Runtime `8e020de0108898dab10b30ccf92346c18956c7ef`, session `ac5da12ccf8d42418f4be1c6a76d3798`. The owner identified the action as **Battle Scope** and confirmed lookup, alignment, English and clearing. A private diagnostic recorded the panel mode independently of the owner report.

| Battle | Opening | Verified native positions | English and presentation |
| --- | --- | ---: | --- |
| 1 | Manual, before foreground eligibility | 42 | Matched but suppressed |
| 2 | Manual reopening | 42 | Matched and presented at top center |
| 3 | Immediate Battle Scope reveal | 59 | Matched and presented at top center, with no manual reopening |

Battle 3 passed from a fading mode 3 display to an opaque mode 3 draw with a learned record. Ten real keyboard results covered indices 0–9. Eleven mouse results ranged from 6 to 54. The same English bitmap stayed current throughout. All three occurrences ended on panel close, both foreground subtitles were cleared and no battle occurrence remained at shutdown. Shizuru exited cleanly and left CS3 running.

**Detector crafts.** The installed item and magic tables support the expectation that Detector-α, Detector-β and Detector-Δ use the same analysis effect. In both Japanese and English, item 38 and magic records 2105, 2254 and 2603 share a 22-byte block including the value `0xcb` at offset 18. To compare, read the flags string at payload offset 4 through its terminator, then advance 10 bytes for the item or 4 for magic. The files are `t_item.tbl` (English `t_item_en.tbl`) and `t_magic.tbl` under the respective text directories. This comparison was offline. The observer binds the actual full panel independently of which action opened it. No craft-specific change is indicated for that panel. Individual crafts were not exercised live.

## Qualification limits and regressions

- Across the two integrated runs, all 398 native positions matched in nine occurrences over four distinct keys. All nine returned the corresponding installed English. Seven foreground occurrences reached the presenter. All 48 mouse and 10 keyboard results matched the current Japanese with the subtitle still presented. These counts include reopens. The initial missed reveal was outside these counts. The immediate reveal defect was corrected and retested on Battle Scope.
- The tested configuration and direct actor route are the qualified scope. Hidden or redirected records, bonus-only displays, stale completions, viewport changes, interrupted OCR, hook rollback and concurrent sources have controlled tests. No separate physical battle placeholder or bonus-only case was confirmed. New live observations did not establish simultaneous battle, dialogue and Active Voice presentation.
- Native measurement succeeded throughout the battle sample. Shift OCR was exercised with controlled workers for battle. It was not forced in live battle. The [Stage 1 partial OCR limitation](../cs3-battle-notebook/README.md) remains. Missing or uncertain positions are withheld. English requires no native or OCR success.
- Stage 1 live evidence is retained. The combined tests exercise the shared sampler, distinct occurrence lifetimes, absence of notebook English requests and subtitle continuity. Ordinary/system dialogue and Active Voice used installed and archived regression controls and prior live qualification. No new live playthrough of those paths was required.

## Reproduction

From the repository root, set `$game` to the installation root. Use the [archive environment](../cs3-system-reading/README.md#reproduction) for the full suite. The installed checkers need only the project environment and the verified game files. The [observer fixtures](../../../tests/sen3-battle.test.cjs), [reader tests](../../../tests/test_sen3_battle_reader.py) and [backend tests](../../../tests/test_battle_backend.py) use synthetic inputs.

```powershell
$env:PYTHONPATH = '.'
.\.venv\Scripts\python.exe -B docs/investigations/cs3-battle-panel/check_panel.py $game
.\.venv\Scripts\python.exe -B docs/investigations/cs3-battle-notebook/check_notebook.py $game
node --test tests/*.test.cjs
.\.venv\Scripts\python.exe -B -m unittest discover -s tests
node tests/overlay-renderer.cjs
node tests/overlay-subtitle-layers.cjs
node tests/overlay-subtitle-layers.cjs prefix-composition
node tests/overlay-resize.cjs
```

Repeat the [Active Voice](../cs3-extended-text/README.md#reproduction), [native and system](../cs3-native-recovery/README.md#reproduction-and-review) and [v2 archive comparisons](../cs3-system-reading/README.md#reproduction) with the existing private inputs. The [configured overlay](../../../README.md#in-battle-monster-descriptions) used these arguments with boundaries and persistent status enabled, collector and shadow off.

```powershell
npm.cmd --prefix overlay start -- --full-client --indices --yomitan --mouse-lookup --hybrid-ocr --official-english --official-index .local/i42/reading.json.gz --log
```

Wait for terminal `sen3: ready`, the notebook, battle and mouse acknowledgements and the three English providers. Have the owner focus CS3, open the full panel, check the bottom-left character outlines and top-center English, hold Shift for first and later mouse positions, then use Left/Right with the mouse still. Check changes of target, reopening and dismissal. An available analysis action can exercise the immediate reveal. Correlate `battle`, `translation-battle`, `battle-selection` and `battle-popup` by session and Battle number. The dialogue summary counts a separate source. Keep diagnostic evidence local.
