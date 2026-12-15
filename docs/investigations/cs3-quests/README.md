# CS3 quest reading and official names

**2026-12-15 · [Issue #58](https://github.com/KventinDorvardJP/project-shizuru/issues/58) · Research for owner review**

Native Japanese lookup is feasible on the selected notebook page, the visible envelope rows and the open request. The same quest key resolved the official name across all three surfaces. **Recommend two game-specific observers, a shared group of lookup blocks and a small local title reader.** The shipped application is unchanged. English placement, long lines and titles with appended status still need qualification before release.

## What worked

| Target | Live blocks | Mapped cells | Matching live Yomitan popups | Official name matched offline |
| --- | ---: | ---: | ---: | ---: |
| Notebook subject | 12 | 77 | 13 | 12/12 |
| Visible description | 12 | 719 | 22 | — |
| Visible unlocked progress | 12 | 583 | 9 | — |
| Envelope names, including beside the sheet | 60 | 405 | 36 | 60/60 |
| Sheet subject | 4 | 27 | 9 | 4/4 |
| Request prose | 4 | 342 | 54 | — |
| **Total** | **104** | **2,153** | **143** | **76/76** |

These are occurrences across 27 displays, including revisits and scrolls. There were five distinct live keys. All 27 complete maps reached the foreground presenter. Kagari independently compared each block with installed Japanese fields, reconstructed its visible lines, recalculated advances from `font_48.itf` and checked the captured scalar index and all four mapped edges within 0.001 game units. The 2,153 cells include 78 spaces on populated lines. Blank rows retain offsets without lookup boxes. The owner checked physical alignment and clearing. The comparison measures layout. It does not measure individual pixels.

- **Mouse.** All 143 visible popup reports matched the active session, viewport, occurrence, block, request and character, with a query starting at the selected position. The log recorded 213 selections, all classed as mouse. Input can supersede a request and some positions have no dictionary entry. Those counts cannot establish a dictionary hit rate.
- **Keyboard.** The owner reported working keyboard lookup and clearing on the notebook. No keyboard-classified result was captured live. An independent offscreen replay used the installed Yomitan and JMdict with simulated Shift and arrows. It returned 16/16 targeted popups, including both copies of a title and text after a gap. Across four recorded displays (`58012`, `58013`, `58017`, `58020`), the harness traversed 396 cells in 20 blocks in both directions, tested every cell center by pointer and rejected stale popup replies after retirement. The replay used a simulated 1920 × 1080 viewport at 96 DPI. Physical envelope keyboard use remains unverified.
- **English.** Kagari checked the 76 observed keys and badge-free Japanese fields against both installed tables and their exact English source spans after capture. Keys 6–9 agreed in all three positions. Each request body matched the same key's notebook description. The owner's notebook example (key 12) matched installed data only. No quest English was rendered in the test.

## How to identify visible text

All addresses below are hexadecimal RVAs on the qualified image. Use current opaque draw calls and their owning objects. Never activate text from a preparation callback, an allocated row, a saved unlock bit or a screenshot alone.

### Teacher’s Notebook

Astra located the [pinned Agent quest signature](https://github.com/KventinDorvardJP/agent-scripts/blob/e65473c7b616749924aa0a9af0bcaeb244f35361/PC_Steam_Sen_no_Kiseki_III.js#L637-L656) once at `476030 → 42aa20`. It appends prepared text from RDX, including rows outside the current window. The script matched the [#45 pin](../cs3-reading/README.md#extraction-leads-and-site-safety).

1. Track preparation from `475e5b`. Saved order (`3b3ae0`, `3b3b10`) and unlock testing (`3b3430`) lead to `476001 → 27a7f0` for a keyed text slot. Bind each append to the selected record and its starting row. Check the actual order and mask. Private row counts helped verify the samples. Reconstruct boundaries from the current preparation and verified source in production. Withhold unproven rows if attaching mid-page.
2. At `450e33 → 464f00` require tab 1, the stable selected child in mode 1, matching list selection and type 3 panel. Read the selected group-1 title record (40-byte stride, little-endian 16-bit key at zero, tagged string pointer at `+0x18`). Check the assembled R9 subject at `465617 → 301410`. Match the entire name before any verified badge. Exclude navigation, labels and metadata.
3. At `46636a → 300e90` verify the source row, current scroll offset, opacity and visible bounds. Use the nine-row window starting at the settled top. Keep description lines together and separate progress bullets with their visible continuations. Split at the decorative divider. Never include a hidden prefix or suffix in a query. Preserve Japanese punctuation, indentation, authored line breaks and original character positions within each visible block.

**Live `58001–58012`.** Five keys, 83 nonblank runs. The subject began at (858.88, 286) and content at (736, 498), height 36 and content pitch 48. Key 2 showed all four tops of a 12-row page in descending order, 3 through 0. The observed append plan agreed with ordered unlocked slots throughout. The 108 content slots included 22 padding, ten blank and five divider rows. Eight selection changes, three scrolls and one list exit retired all 12 displays. Preview and moving scroll states produced no new mapping.

**Other exits.** The probe watched selection (`475af0`), scrolling (`472941`), list exit (`447db5`), direct tab change (`39810a`), close (`39847f`), exit (`398722`) and missing draws at the shared end of pass (`2e31d5`). The last four paths were exercised with the actual probe and a simulated [observer fixture](../../../tests/sen3-description-fixture.cjs). Direct tab and menu changes retired an active display, detached an unfinished sample, ignored another menu and prevented late publication. No separate live direct-tab or menu-close event was attributed.

### Envelope and sheet

Astra traced the FieldMap manager at `2e30a8 → 3b5320`. Track entering (4), list (1), open (2), closing (3) and closed (0). Recheck list and sheet visibility, modal state, scroll and selection before publishing. A retained sheet pointer after Back conveys no visibility.

| Field | Evidence and boundary |
| --- | --- |
| Visible list | `3b535b → 3b6650`, virtual dispatch through `44fab0`, `48a6c0` and `440d00`. At `4414e9 → 301410` check each R9 name against its 32-byte item, key at `+8`, absolute index, slot and actual draw. Exclude the separate badge call at `441983`. The highlight is top plus selected slot. |
| Open request | `3b7a71 → 27a850` supplies the title and `3b7a8a → 27a7f0` supplies text slot `0x1f`. Check the sheet's own key against both records and the selected item. Require open mode and opaque sheet. Suppress disagreement during transition. |
| Sheet fields | Dispatch at `3b549f` reaches `3b59e0`. Subject `3b5bc0` and request rows `3b5fbc` call `300e90`. Match the line pointers from `3b7aae → 3b30f0` to the original request, preserving gaps. Keep list and sheet names as distinct lookup blocks even when their text and key agree. |

**Live `58013–58027`.** Eleven list-only and four open displays, four rows each. All highlights were visited. Keys 9, 8, 7 and 6 opened and returned to the list. Six selection changes and nine transitions including exit retired all 15 displays. Ten list popups were on unhighlighted rows, five with the sheet open. Both copies of the same title returned results on `58020`. List names started at (700, 412), pitch 39, height 36, and ended by x=895, before the badge at x=1092 and paper near x=1153. No list scrolling occurred. Static setup admits up to seven script slots. Other counts, nonzero list tops and occlusion require further evidence.

The sheet subject started at (1260, 250) and prose at (1175, 346), height 29 and prose pitch 32. The furthest measured request edge was x=1690.36. All four sheets had gaps. The next line started at captured offsets 40, 46, 39 and 74 respectively. On `58017` the space-only line at offset 38 had no box and lookup reached offset 41. There were 32 matching popups after the gaps. Synthetic envelope tests also rejected mismatched keys or text, dim, modal and offscreen draws. Those cases were not seen live.

## Official source and presentation

Kotarou verified `data/text/{dat,dat_en}/t_quest.tbl`. Each contains 464 records in seven types. Kagari independently scanned record boundaries and compared all 228 localized title spans with the typed parser. The 13 private negative checks rejected absent or untrusted IDs, wrong or partial titles, added whitespace, prose, progress, duplicate keys, invalid UTF-8 and damaged framing.

- `QSTitle` has 114 unique keys in both languages. Read a little-endian `u16` key, one flags byte, NUL-terminated UTF-8 title, second localized field (requester) and 13 trailing bytes. Flags and trailing bytes agree by key. Only the first string is the official name. **42 English records** (flags 1, keys 200–241) **declare four bytes less than their actual size**. Verify both fingerprints, directory and counts. Derive the end from the typed fields, verify that exact discrepancy only for this pinned set and require exact EOF. A generic size walk loses alignment.
- Keys 71/72 and 204/209 share Japanese names. English also repeats across 55/65. Compare by native key plus exact Japanese field. Never reverse-match text, translate or merge unrelated rows. Require current ownership even if both strings are identical. Only keys 1–72 have associated `QSText` records. The other 42 title records establish no reachable quest views here.
- `QSText` has 317 keyed slots in both languages. Japanese slot 31 carries the request. The 245 other records use slots 0–14, with 74 divider rows, 280 bullet starts and 235 continuation rows. An extra divider occurs in slot 1 on two keys. Of 367 request rows, 48 are empty and 36 contain only whitespace. 71 requests have an interior gap. Key 12 has three nonblank description lines, a space-only gap and four progress bullets below the divider in the owner's example.
- The [#42 reader](../cs3-system-reading/README.md) at `.local/i42/reading.json.gz` uses `cs3-narrow-page-2` (format version 1), 460 script resources and 72,552 page mappings. It returns `unsupported-resource` for this table. Keep that index intact. Follow the [battle reader](../../../shizuru/engines/phyre/sen3/sen3_battle.py) pattern for a separate verified, read-only local title provider under official English. Load once per attachment, check for changed files and return one optional result per visible row identity. Preserve the row and Japanese lookup on any English miss. Never request prose, progress, metadata or machine translation.

### Proposed layout, pending a visual trial

- **Envelope.** In the sampled 1920 × 1080 layout, right-align one high-contrast name per visible row in the left gutter, ending around x=652 ahead of the paper at x≈678. Center each on the measured row, keep the 39-unit pitch and leave a hole for unavailable English. Accentuate the highlighted row. On Open, mark that same row as open only when the independent sheet key agrees. Reuse its English label, retaining two Japanese targets. Restore the highlight alone on Back.
- **Notebook.** Right-align the single name in the verified free end of the subject line after Japanese and any status. Measure the whole formatted title before reserving space. If it would collide, try a separate unobstructed subtitle area. Hide English when no safe space exists. On either interface, give Japanese text, status and dictionary popups priority. Re-evaluate on viewport, focus, visibility or selection changes.
- **Fit evidence.** Offscreen Electron Canvas with `500 26px "Segoe UI", sans-serif` gave maximum rounded-up width 431 and ink height 28 for 114 English names, 411 and 26 for the 72 with text. An illustrative notebook right limit x=1638 (estimated from the example relative to the measured title start) and a 16-unit gap left 70/72 fitting after modeled Japanese and badges. Keys 35 and 55 exceeded the space. Key 55 still exceeded it at 24 px. The proposed boundaries remain estimates. Re-measure in final client coordinates with padding and actual font scaling.

## Implementation recommendation if authorized

1. Isolate the two optional Sen3 observers. Reuse [#44](../cs3-battle-notebook/README.md) ownership and end-of-pass retirement, [#45](../cs3-reading/README.md) grouped lookup, [native metrics](../../../shizuru/engines/phyre/sen3/sen3_sample.js), [block projection](../../../shizuru/engines/phyre/sen3/sen3_positioning.py) and the overlay's existing Shift, pointer, keyboard and popup gates. Give quests their own occurrence type. Keep game-specific fields out of shared lookup.
2. Observe the owning pass and sample only changed, settled content. Scope measurement to the drawing thread and matching source, scratch and caller chain (`29d8b6`, returns `29e9e3` and `305ddd`). Bound work, roll back failed installs and detach temporary listeners on return or timeout. Revalidate content and visible range even when the selected pointer stays constant. A changed unlock mask, scroll, fade, modal, occlusion or missing draw must retire obsolete results immediately. Avoid a permanent per-glyph hook.
3. Key each block by session, viewport, occurrence, surface, field and row or slot. Preserve an explicit captured-index map. Traverse visible fields in reading order. Clear selection, popups and labels together on invalidation and reject delayed work for old identities. Resolve names separately from geometry. Use OCR only with verified current ownership and visible region if later qualified. No quest OCR was exercised.
4. Before release, test rapid revisits, changed contents at reused addresses, horizontal clipping, partial continuations, direct tabs and close, more list sizes, modal occlusion, focus loss, resize, delayed dictionary and English replies, missing or changed tables and coexistence with existing surfaces. Repeat a short owner-assisted run with instrumented keyboard input on each view, all title placements and a naturally available long or badged example. Measure frame cost under sustained navigation.

### Risk assessment

No P0 or P1 blocker for the research decision. The following P2 issues constrain implementation.

| Finding | Consequence and focused check |
| --- | --- |
| Appended status on key 6 (`58002`, `58008`, `58026`) | The name's measured glyphs agreed, but the ordinary `nativeFlush` rejected the color split before `#911c`. The notebook recorded return `303d65`. The sheet recorded the suffix draw without its precise return. Qualify a narrow title split, verify the exact suffix and its actual start, and cap the last cell at that boundary. Of 18 modeled badged notebook titles, 15 have fractional widths. Do not relax the common guard. |
| Wide rows and clipping | One 99-byte source line (key 3) exceeds the current 96-byte sampler bound. At height 29, seven rows reach beyond the approximate 604-unit paper span in a simple advance model, including two by only 0.17. The two widest are 738.90 and 648.27. Wrapping, scaling and clipping on those rows remain unobserved. Use the actual visible draw interval and withhold unsupported text. |
| Lifetimes and placement | Live tests covered four envelope items and one scrollable notebook page. Other heights, direct tab exits, physical keyboard attribution and subtitle collisions need the targeted checks above. No evidence of everyday performance or reliability follows from this run. |

The offline all-slot model used numeric slot order purely for stress testing. It generated 404 nine-row windows, 1,978 blocks and 60,731 positions, including 66 windows beginning inside a bullet and 165 ending before a continuation. Maximum length was 35 rows and 53 keys exceeded nine rows. The envelope fixture projected 609 title cells per location and 5,296 request cells across 72 keys. These are possible inputs. Neither model establishes reachability, actual unlock order or visibility.

## Separate observation after leaving the envelope

**P2 coverage gap outside the quest surfaces.** The owner reported a three-line system notice with no mapping or English. Session `c4d8048e239744f68c9047cd30c47691`, **Page 2**, followed retirement of the envelope. The private log confirms the captured Japanese with two `#3C` / `#1C` pairs, `unsupported-controls`, zero visits and cells, unbound dismissal and no OCR event. [Dictionary OCR](../../../shizuru/engines/phyre/sen3/sen3_ocr.py#L250-L251) requires a binding as well as Shift. There was no recognition result to assess.

The English provider reported `identity-unavailable` / `execution-conflict`. Several [identity checks](../../../shizuru/engines/phyre/sen3/sen3_identity.js#L27-L93) share that status. The log does not identify the first failing predicate. The matching installed form starts with `0b`, contains inline colors and ends directly at `02`. The [current exact-start path](../../../shizuru/engines/phyre/sen3/sen3.js#L169-L237) excludes inline commands. The existing inline variant expects `0c`, a two-line pattern and a trailing `06`.

Kagari searched 1,253 installed Japanese scripts for the exact capture with encoded line breaks. Two `scena` records matched opcode `22` with this framing. Reconstructing their identities separately gave the same official English from the existing reader (decimal JP → EN PCs, `c1010.dat` 33288 → 30502 and `t1410.dat` 31060 → 28450). The active record remains unproved. Recommend a separate narrow test of embedded-window ownership, identity, inline color projection, dismissal, Shift OCR and automatic subtitle placement. Do not guess from text or the preceding page. No system-message change was made.

## Reproduction and limits

- **Baseline.** [`33086b0f11f301dbf0b9ea6d7566522bb3f5e183`](https://github.com/KventinDorvardJP/project-shizuru/commit/33086b0f11f301dbf0b9ea6d7566522bb3f5e183), Japanese Steam 16668702, x64 v1.0.7, Windows, 1920 × 1080 borderless, reported DPI 120. CPython 3.12.10, Frida 17.30.1, Node 24.22.2, Electron 44.10.1, GSM Yomitan 26.10.12.0 and JMdict. [Assignments](https://github.com/KventinDorvardJP/project-shizuru/issues/58#issuecomment-7725416653) · [Settings verification](https://github.com/KventinDorvardJP/project-shizuru/issues/58#issuecomment-7725460899) · [Live checkpoint](https://github.com/KventinDorvardJP/project-shizuru/issues/58#issuecomment-7725849391).
- **Live method.** Two Astra investigations supplied private bounded observers. Kagari checked the installed image, both probes and the existing observers together. A scan of 74 guard spans found no decoded direct branch into an instruction span's interior among 70 raw candidates. The temporary launcher composed the observers in memory, borrowed the existing grouped Profile channel (`58001–58027`) and sent only measured blocks through the mapper, overlay and dictionary. The temporary IDs are independent of dialogue page numbers. A production observer must retain its own identity.
- **Settings.** `--full-client --indices --yomitan --mouse-lookup --hybrid-ocr --official-english --official-index .local/i42/reading.json.gz --log`. Character boundaries and persistent status on, collector and shadow off. Kagari waited for terminal `sen3: ready`, observer, mouse and provider readiness. The owner operated CS3. Shizuru detached with exit code 0 and left CS3 running. Repeating the live experiment requires equivalent instrumentation. The normal launcher alone has no quest feature.
- **Local checks.** From the repository root, set `$game` to the qualified installation directory containing `bin` and `data`. The [read-only checker](check_quests.py) verifies four SHA-256 fingerprints, 17 direct call destinations, record framing, title pairs, duplicate groups and the row and width models. It emits aggregates and numeric identifiers. The existing tests exercise reused paths. These commands need no live game.

```powershell
.\.venv\Scripts\python.exe -B docs/investigations/cs3-quests/check_quests.py $game
.\.venv\Scripts\python.exe -B -m unittest tests.test_sen3_reading tests.test_sen3_notebook tests.test_sen3_battle_reader tests.test_sen3_localization
node --test tests/sen3-profile.test.cjs tests/sen3-book.test.cjs tests/sen3-notebook.test.cjs tests/sen3-battle.test.cjs tests/lookup.test.cjs tests/overlay.test.cjs
```

The installed check passed, as did 39 Python and 81 Node tests. A private comparison matched all 114 names and 317 body identities per language. A truncated input exposed a bounds check after a read in the investigation checker. Moving the check ahead of the read fixed it. Twelve damaged inputs and a mismatched fingerprint were then rejected. The probes, local index, screenshots, game text, private traces and dictionary profile remain local.
