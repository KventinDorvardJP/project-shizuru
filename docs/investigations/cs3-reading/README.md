# CS3 book and character profile lookup

**2026-12-14 · [The owner accepted both stages of #45 at `afb4252`](https://github.com/KventinDorvardJP/project-shizuru/issues/45#issuecomment-7693361679).** Shift-held mouse and keyboard lookup worked on the tested Japanese books and profiles. A scroll defect found during qualification was corrected and retested. Both surfaces are dictionary-only. [Usage](../../../README.md#books-and-character-profiles) · [Positioning and lifetime contract](../../specifications/cs3-positioning-contract.md#books-and-character-profiles)

## Build and evidence

- Starting revision `5180425cef1ce03a9b2ffd760be0a3ca42b35526` matches the [accepted #44 revision](https://github.com/KventinDorvardJP/project-shizuru/issues/44#issuecomment-7692049661). Combined runtime `9f85d2b07e5851a5d69467ac3e164223b43bbe60`.
- Japanese Steam build 16668702, x64 v1.0.7, executable SHA-256 `d9016f20dc5b7edee40c1e8128d8badc0103491296b343984d687e2317411f53`. Windows 11 x64, 1920 × 1080 borderless. Project CPython 3.12.10, Frida 17.30.1, Node 24.22.2, Electron 44.10.1, GSM Yomitan 26.10.12.0 and JMdict.
- The owner operated CS3 and checked alignment. Kagari managed the overlay and private diagnostics, inspected the installed executable and data and reran the agents' checks. A separate checker matched each block by projected source digest, captured indices and row geometry against installed Japanese resources and `font_48.itf`. For native cells it compared all four edges within 0.001 game units. This verifies the measured layout. Physical alignment depends on the owner's observation.
- Popup counts include only visible responses matching the current request, occurrence, block and captured cell, with a query starting at that projected scalar. Rapid input can replace a request before it returns. Cell counts include repeated displays. The standard dialogue summary counts neither of these surfaces.

### Extraction leads and site safety

Used the owner's [modified Agent CS3 script](https://github.com/KventinDorvardJP/agent-scripts/blob/e65473c7b616749924aa0a9af0bcaeb244f35361/PC_Steam_Sen_no_Kiseki_III.js#L527-L633). The raw script blob was `6199e4f9dbd7e37c875610c2068a28949e9f9673` and the [MIT notice](../../../licenses/agent-scripts-MIT.txt) matched license blob `091bd36a77c30736078f6d7dc0c37f82f0fed2fd`. Each signature matched a single five-byte direct call in executable code. Addresses below are hexadecimal RVAs.

| Agent signature | Call | Verified operand and use |
| --- | --- | --- |
| `bookSig` | `446bd8 → de920` | RBX points to the UTF-8 page after the image descriptors. This is preparation and also runs for previews. Use the selected draw loop for publication. |
| `characterNoteTitleSig` | `45b1d0 → 301880` | R9 points to the displayed title variant. |
| `characterNote1Sig` | `45b297 → 301410` | R9 points to the primary description. |
| `characterNote2Sig` | `45ba72 → 301410` | R9 points to the unlocked entry description. Verify the visible slot separately. |

The [installed checker](check_reading.py) verifies 24 calls and the bytes and non-overlap of 49 guard spans across five observers. A separate local disassembly pass included the two shared renderer sites. All 51 spans ended on instruction boundaries. A scan for relative calls and jumps to interior bytes produced 53 raw candidates. Decoding in the enclosing code found no such branch. Six 32-bit matches were unrelated operands or crossed instructions. There were no interior pointer matches at 64 bits. This is build-specific evidence. A guard or attach failure disables the affected optional observer and rolls back its listeners.

An initial private diagnostic stopped before interaction to fix a field collision. A second counted exits twice and sampled the same category preview 25 times. Both were excluded. The corrected baseline probe, session `008d54d607a4469288411a6fde79d366`, checked the notebook dispatcher return at `39af69` and traced actual selected draws separately from previews. No raw captures or game data are included here.

## Stage 1 · Books

[Book observer](../../../shizuru/engines/phyre/sen3/sen3_book.js) · [Fixtures](../../../tests/sen3-book.test.cjs)

The preparation routine at `446ad0` selects a record with an image count and 38-byte descriptors. The game splits the authored separators into rows at `42aa20` and can add empty padding at `443080`. Both page directions reach preparation. The notebook calls the renderer at `450f0b → 4583f0`. Help uses the renderer too. Require the actual notebook panel and either the selected child on tab 7 or the dedicated embedded scripted book on tab 10. Compare the current and loaded page numbers, total, item, record, script, row array and draw bytes. The selected book can remain available while the list has focus. A collapsed category can retain a preview and is excluded.

Sampling covers the complete `458a93 … 458bca` loop. Each `458bad` call supplies a distinct R9 row. The measured wrapper and body path through `305970` and `29e890` must agree with the row, stack, parser flushes and actual origin. At the tested viewport the prose began at (784, 348), height 36, pitch 48. A last row displaced by −656, −706 or −810 can be a title above the prose. Preserve it as an independent block. The sampled path drew one current page. No facing page or adjacent record is inferred.

**Installed and modeled.** Kotarou identified 99 groups across 12 Japanese files with 691 page records. The declared ranges contain 667 pages. The 24 outside those ranges include 12 empty records, ten with a single delimiter and two with only ideographic spaces and row separators. The initial byte-count check classified the latter two as prose. Decoding and checking Unicode whitespace resolved that discrepancy. Kagari verified the declared pages and replayed Astra's fixtures with installed metrics. They supplied 740 blocks including 73 titles, 6,904 nonblank rows and 190,567 cells. The baseline live probe matched 18 selected invocations over seven pages, 220 draws and 6,098 positions. Four category-preview invocations were excluded.

**Live.** At `d7243ee438348d0a3552ebaf82e66f1ccb047a08`, session `4ee02faa744c40acacbe5ba1c6cfc75e`, all 36 displays reached foreground scenes. They matched 29 distinct pages from eight books. The owner reported perfect alignment and no noticed missing text. Navigation included 1 → 2 → 3 → 2 → 1, renewed targets on revisits, 28 page changes, six list exits and two selection changes. Mouse responses included title indices 6 and 7. Keyboard responses covered prose indices 117–123. The combined run reopened two books and exercised another six pages, including the first mapped prose character at captured index 29 after blank rows. The two runs covered **33 distinct pages in eight books**.

**Segment joins.** Book occurrences 13–16 included color controls. Occurrences 34 and 36 included ruby. An independent continuous-width calculation differed at 12 right edges by 0.25–0.75 units. Each was exactly the next measured start when the preceding run width was truncated as in `3039a5` and `303d65`. The corrected comparison matched every cell. The production mapper already used those integer joins. A separate P3 correction in `9f85d2b` aligned defensive host validation with the observer's one- or two-digit positive ASCII ruby length.

## Stage 2 · Character profiles

[Profile observer](../../../shizuru/engines/phyre/sen3/sen3_profile.js) · [Fixtures](../../../tests/sen3-profile.test.cjs)

The notebook calls `45abf0` at `450e7f`. Bind the stable tab 3 child, its selected record and the saved word used by `308f90` and `473340`. Numeric IDs can be shared by variants. The name goes directly to the wrapper at `45ada5`. The title uses the saved `0x1000` choice and skips the leading five color scalars for lookup. The main description and each unlocked entry retain their own authored rows. The first heading is drawn at (802, 574) and its detail at (1026, 574) on this viewport. The second pair starts 176 units lower. A heading can have two lines or be compressed horizontally using the measured integer width and a 180-unit slot. Body and detail rows use pitch 44.

Each settled window has two slots. A visible heading and its detail require the corresponding `0x100 << slot` bit. The unlocked heading source at `45b70a` and the UI placeholder both use the stack buffer at `45b984`. Verify the branch and copy before admitting the heading. Skip locked text and withhold the display during movement. The baseline probe matched 14 selected settled invocations, 86 draws and 1,178 cells. It also observed 24 locked calls with no collected text. Ten previews and one moving invocation were excluded.

**Installed and modeled.** The 67 Japanese records have 64 numeric IDs. Entry capacities are two for 58 records, three for one and four for eight. Astra's profile replay exercised both title choices and each possible settled window using modeled unlocks. Kagari reran it through the observer and host and verified 168 sets, 1,176 blocks and 31,342 cells. These include 100 compressed and 22 multiline heading presentations. The model exercises geometry and routing independently of the player's progress.

**P1 corrected.** At `833dfd52076e50575b8a233da4d6a2e77286cdc1`, session `88c2c89b1ea34fbe83ffba189f8d7543`, the 22 published displays matched 16 distinct names. Mouse responses covered all five block kinds. Keyboard results included name and body index 0 and later indices. Scrolling retired Profiles 1, 2 and 19–21, but no settled scrolled position was observed. The loop at `45b4cf … 45b545` can still submit earlier slots with **negative opacity** because it skips exactly zero. The original observer rejected the entire display on that slot. A synthetic replay reproduced the failure for both nonzero offsets. [Correction](https://github.com/KventinDorvardJP/project-shizuru/commit/5df704c58f89e45ce0d1d51c5c719fec192f859e) checks the slot, bit and draw arguments and skips the negative-opacity calls before reading their text. Tests poison both earlier source pointers and R9 and reject unexpected visible or malformed calls.

**Live recheck.** Combined session `44c5c008e2594f18bf739819c97959d0` covered 12 distinct profile names. Profile 1 was sampled before foreground eligibility and suppressed. Profiles 2–6 showed the two unlocked entries, then only the second with its origin moved from y=750 to 574, then both again, twice. Profiles 7–9 and 10–12 retained the main blocks when no unlocked entry was in view. Compressed headings matched the installed scale. The trace recorded 11 scroll retirements, ten selection changes and four list exits. It then recorded fresh book occurrences. The owner reported everything worked on the recheck, including the requested alignment and clearing check.

## Integrated qualification

| Run and surface | Displays reaching a foreground scene / sampled | Sampled blocks | Verified native cells | Mouse results | Keyboard results |
| --- | ---: | ---: | ---: | ---: | ---: |
| Book stage | 36 / 36 | 44 | 10,572 | 99 | 13 |
| Initial profiles | 22 / 22 | 102 | 2,524 | 59 | 30 |
| Corrected profiles | 24 / 25 | 115 | 2,956 | 15 | 3 |
| Books in corrected run | 6 / 6 | 8 | 1,107 | 1 | 22 |

The 24 foreground profiles in the corrected run accounted for 108 blocks and 2,756 cells. The initial profile row counts only published displays and therefore omits the missed scrolled views. None of the runs requested translation or a subtitle area for either new surface. The three provider-ready events were for pre-existing features. The overlay exited with code 0 in all three runs and left CS3 running.

- **Input and lifetime.** Live checks exercised both input methods and dismissal. In the combined run the first title selection at index 6 changed before a result, and responses covered indices 7–24 within that title. The first mapped prose character and later ones returned results. A private offscreen replay used the actual two-block Book 1 and seven-block Profile 22 layouts from the earlier runs with Japanese reconstructed locally by digest. Modeled keyboard and pointer input produced real JMdict responses at book indices 6 and 7 and profile indices 0 and 2. Both directions traversed all 348 and 200 cells respectively. Queries stayed within their selected blocks. Old popup requests failed after dismissal.
- **OCR.** All sampled blocks qualified natively. [Controlled tests](../../../tests/test_sen3_reading.py) separately exercised Shift eligibility, book title and body crops, actual profile crop and alignment logic with mocked recognition, repeated same-row text in different blocks, unmatched cells, native takeover, scroll and stale completions. Live fallback accuracy on either new surface remains unmeasured. A missing source binding precludes fallback.
- **Regression controls.** The archive-enabled run passed 222 Node and 152 Python tests and four offscreen Electron checks. These include optional observer rollback, repeated and rapidly replaced content, focus, viewport changes, disconnect, keyboard and mouse gates, delayed results, resize recovery and independent English presentation. Existing installed checks passed for 299 Battle Notebook candidates, 333 battle-panel pairs and 586 Active Voice spans. The retained native and system comparisons passed, including preservation of the 72,491 original index pages in the existing 72,552-page v2 index. Previous live evidence for [Battle Notebook](../cs3-battle-notebook/README.md), [battle](../cs3-battle-panel/README.md), [Active Voice](../cs3-extended-text/README.md) and [dialogue](../cs3-system-reading/README.md) still applies within its recorded limits. Those interactions were not separately replayed in CS3 for this issue.
- **Limits.** The embedded scripted book route, every title variant, multiline headings and all unlock combinations were not physically exercised. The installed replay does not establish visibility in live play. No claim is made for other builds, resolutions, missing glyphs, general frame pacing or unrelated menus. Shift and arrows still reach the game. Electron reported existing extension compatibility warnings for context menus and tab creation. Dictionary responses worked in the tested profile.

## Reproduction

From the repository root set `$game` to the installation directory. For the signature check, save the exact pinned Agent file privately at `.local/agent-sen3.js` and check its blob. Use the [archive environment](../cs3-system-reading/README.md#reproduction) for the complete suites. The installed checker prints counts and does not require private gameplay logs.

```powershell
$env:PYTHONPATH = '.'
git hash-object --no-filters .local/agent-sen3.js
.\.venv\Scripts\python.exe -B docs/investigations/cs3-reading/check_reading.py $game --reference .local/agent-sen3.js
node --test tests/*.test.cjs
.\.venv\Scripts\python.exe -B -m unittest discover -s tests
node tests/overlay-renderer.cjs
node tests/overlay-subtitle-layers.cjs
node tests/overlay-subtitle-layers.cjs prefix-composition
node tests/overlay-resize.cjs
```

Repeat the installed [battle and notebook](../cs3-battle-panel/README.md#reproduction), [Active Voice](../cs3-extended-text/README.md#reproduction), [native and system](../cs3-native-recovery/README.md#reproduction-and-review) and [v2](../cs3-system-reading/README.md#reproduction) controls with their existing inputs. The corpus replays, private draw traces and real dictionary replay are local evidence. The committed fixtures use synthetic text.

For an assigned live check, use the configured Shizuru overlay with boundaries and persistent status enabled, collector and shadow disabled. The private instrumented launcher used the same arguments as this command.

```powershell
npm.cmd --prefix overlay start -- --full-client --indices --yomitan --mouse-lookup --hybrid-ocr --official-english --official-index .local/i42/reading.json.gz --log
```

Wait for `sen3: ready`, the notebook, battle, book, profile and mouse acknowledgements and the three existing providers. Have the owner focus CS3, select a fresh book, check a title and body with Shift, hover, step with Left/Right, turn forward and back, exit and reopen. Repeat with profiles, checking available headings and details, locked slots, settled scroll positions, profile changes and close. Record the displayed session and Book or Profile ID. Correlate private events by occurrence, block, position revision, viewport epoch and request. Keep logs and game content local. Detach the overlay cleanly.
