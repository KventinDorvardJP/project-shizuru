# CS3 Vantage Masters card effects

**2026-12-25 · [Issue #81](https://github.com/KventinDorvardJP/project-shizuru/issues/81) · Research for owner review**

**Use the normal card face first.** The opening hand and the selected preview use printed effect strips. A private prototype anchored Japanese lookup to the strip and obtained live Yomitan results on both surfaces. Enlarging a card switches to separately drawn Japanese with measurable glyphs. The owner cannot comfortably hold the gamepad enlargement button and keyboard Shift while moving the mouse. Enlarged text is a useful second source, but making it mandatory would block this workflow.

Both surfaces have corresponding installed English. The normal face has its own localized image. The enlarged panel has keyed text. Substituting one for the other can change the wording. No VM support ships with this investigation.

## Conditions and method

Kagari checked local and GitHub main at [`126a729ce983af9f84c0545210a8cd3bc9fd0906`](https://github.com/KventinDorvardJP/project-shizuru/commit/126a729ce983af9f84c0545210a8cd3bc9fd0906). Japanese Steam CS3, app 991270 build 16668702, Windows x64 v1.0.7, 1920 × 1080 borderless at 96 DPI. The project used Python 3.12.10, Frida 17.30.1, Electron 44.10.1 and GSM Yomitan 26.10.12.0. The owner operated the game. [Assignments](https://github.com/KventinDorvardJP/project-shizuru/issues/81#issuecomment-8053144948) · [Settings and initial checks](https://github.com/KventinDorvardJP/project-shizuru/issues/81#issuecomment-8053229409)

Astra traced both executables and the controls. Kotarou audited the bilingual tables. Kagari reran both checks, inspected the Japanese selector, independently parsed card fields backwards, decoded the assets, compared game-window pixels and ran the private observer and lookup tests. The [Battle Notebook](cs3-battle-notebook/README.md), [battle panel](cs3-battle-panel/README.md) and [reading blocks](cs3-reading/README.md) supplied measurement and lifecycle precedents.

| Installed file | SHA-256 |
| --- | --- |
| `bin/x64/ed8_3_PC_JP.exe` | `d9016f20dc5b7edee40c1e8128d8badc0103491296b343984d687e2317411f53` |
| `bin/x64/ed8_3_PC.exe` | `f80f2a1cecfb0292443843926d8fc81d56c8fcab70e6061306212b5e9c883376` |
| `data/text/dat/t_mg08.tbl` | `608641583511c05c10972ebd345c4f95dc0a303d7c6361a3fcf3b55d891f9816` |
| `data/text/dat_en/t_mg08.tbl` | `005e44ba4866517ffaca04d4303404c161a32153640b29c4fadff6a9eb62cef8` |

### Which card owns the text

Addresses and object offsets below are hexadecimal. In the Japanese match, the selected preview setter at `375060` takes the source card ID, looks up the matching row at `385140` and sets the status row, ID and detail flag. The table uses a `78`-byte stride. The selected preview returns through `35c8ce`. The opening hand returns through `35c8b3` and can draw several cards in a pass. Its outer card byte at `+2b0` was zero on all three initial cards. The status rows had **three different IDs**. An initial diagnostic that required the outer byte withheld two valid cards.

For the opening hand, the corrected probe required membership in the match's card list, ownership of the status object and agreement between the table row, panel key and drawn rectangle. The selected preview also supplied the setter and held state. Match observations used the complete field pass, a fully opaque panel, the current origin, the status row at `+2b8`, key at `+2c0` and mode 2 at `+2c2`. The probe checked the installed Japanese fields against the live row. A change of card, source or display mode, loss of binding or a pass without the draw retired the previous targets. The opening-hand prototype was deliberately limited to the observed stable three-card arrangement.

### Normal face

At `388d0d` the renderer draws a 300 × 160 rectangle from the 4096 × 4096 card texture and jumps past the text calls. In top-down coordinates, its source starts at `(300 × (key mod 6), 2576 + 160 × floor(key / 6))`. Its destination starts at `(origin.x − 150, origin.y + 80)`. The illustration and effect strip are separate. Icons and numeric stats have other draws. Small board cards in the inspected frame did not show these effect paragraphs.

To check the original assets, resolve `I_MG08_CARD.pkg` in `data/asset/D3D11/assets.pka` and its English counterpart under `D3D11_us`. Verify the Japanese member digest, decompress the LZ4 members and read the top level of `mg08_card.dds.phyre` as bottom-up RGBA8. The lettering is already in the installed pixels. In two game-only frames, compare the three initial strips at x 410, 810 and 1210, y 530 and a selected strip at x 1495, y 660. Within each strip's interior, dark-pixel overlap (Dice coefficient, all RGB channels below 110) was 0.9875–0.9907 at the predicted origin. Every cardinal one-pixel shift scored lower. This measures image registration only.

For Japanese, the prototype used the matching record as a starting point, inspected printed line breaks and wording, then estimated cell edges from vertical ink counts and expected widths. It kept the printed lines within each body and skipped labels, colored costs, icons and stats. The opening magic card has a kana in a different position from the table. The corrected projection followed the printed rows. **An exact row key alone cannot certify a transcription.** On the initial hand, all 65 estimated boxes intersected dark ink. This check cannot verify every glyph boundary. The live dictionary received Japanese from the private projection. It did not use OCR to recognize these cards.

### Enlarged panel

With flag `+2d7` set, `388dea` draws a blank 438 × 400 background. Calls to `301880` pass untagged UTF-8 pointers. The name has its own size and call. The following effect fields use height 32 and row pitch 36. The origin for text is 525 pixels left of the card anchor. The panel top is 135 pixels above the anchor.

| Field | Call | Row pointer offset | Y from panel top | Selection |
| --- | --- | --- | ---: | --- |
| Skill heading or absence | `388fdd` | `40` | 72 | Nonmagic |
| Skill body | `3890ca` | `50` | 108 | Nonmagic with nonzero skill ID |
| Ability including absence | `3891af` | `60` | 180 | Nonmagic |
| Range | `3892a0` | `20` | 288 | Nonmagic with range flag 2 |
| Flight | `38938e` | `30` | 324 | Nonmagic with flight flag 2 |
| Magic | `38938e` | `70` | 108 | Category 1, bypasses the other fields |

A shared call address can represent two different fields. The diagnostic checked the actual pointer and category, the original bytes, scratch buffer, line and terminal flushes, font keys and advances in the active draw. It compared complete measured runs with the installed `font_48.itf` metrics. Each field had a separate query block. Line feeds and indentation retained their source indices and received no hit boxes. No generated effect values or inline icon commands were needed for the sampled fields. The deck caller at `38768c` is a static lead only. A separate notebook image sample contained preprinted lettering. Neither the deck nor notebook view received live qualification.

## Official English

Parse the table directory, declared counts and bounded records to EOF. In each `MG08Card` payload, read fixed groups of 6, 14, 2, 2, 4, 4 and 8 bytes, each followed by one NUL-terminated UTF-8 field in order of name, range, flight, skill heading, body, ability and magic. Join by the initial little-endian 16-bit card key and selected field. Compare all fixed metadata, including category, item link and effect selectors. Both tables contain 44 distinct keys 0–43 plus excluded sentinel 99. In each effect family the nonzero skill, ability and magic IDs are unique in this build (22, 19 and 10). Zero repeats. Eleven nonmagic cards have both a skill and an active ability. Three cards share a complete effect tuple.

- **Enlarged text.** The modeled draw selection gave 113/113 exact English field spans, zero missing and zero ambiguous. This includes 27 authored absence fields and 13 range or flight fields. The prototype withheld all 113 changed Japanese inputs and rejected a missing key, sentinel and inactive field. Seventeen pairs had different line counts. Preserve the English byte span excluding its terminating NUL, including authored spaces and breaks. The 202 Japanese and 219 English lines are resource counts. A whole field is the unit of correspondence.
- **Printed face.** Both atlases have 38 occupied rectangles and six entirely transparent slots among keys 0–43. The six keys (5, 11, 17, 25, 30 and 33) also have no corresponding inventory entry. They still have table data. Playability remains unknown. All 38 occupied Japanese slots have a unique English image counterpart. The private prototype retrieved just the keyed English strip. The table can differ in wording, punctuation and layout, including on keys 23, 26 and 28. For exact face English, preserve the localized image or independently verify a transcription against that image.
- **Variant check.** The English draw at `3916b0` uses the same rectangle arithmetic and field selection. The normalized 2,730-instruction comparison found one different timer displacement outside the selector. English was checked from installed resources and code. No English game run, VM subtitle display, similarity matching, machine translation or change to the active dialogue index was involved.

## Lookup and retirement evidence

Kagari used the issue's [diagnostic settings](../../README.md#agent-assisted-live-validation) with a disposable observer and local presentation tracer. The command was run at the repository root.

```powershell
npm.cmd --prefix overlay start -- --full-client --indices --yomitan --mouse-lookup --hybrid-ocr --official-english --official-index .local/i42/reading.json.gz --log
```

The unmodified launcher alone has no VM observer. Terminal `sen3: ready`, mouse, private probe and provider readiness were checked. Collection was off. The private harness reused the book block protocol, labeled the display VM and separately recorded estimated versus measured positions. Its internal lookup transport label cannot prove a native measurement. Session page totals describe dialogue only.

| Primary live session, including revisits | Scene occurrences | Distinct keys | Targets submitted | Verified live popup responses |
| --- | ---: | ---: | ---: | ---: |
| Opening hand, including a changed hand | 3 | 4 | 219 estimated | 13 |
| Selected normal preview | 67 | 9 | 1,115 estimated | 13 |
| Enlarged panel | 5 | 2 | 132 measured | 0 |

The primary session was `e134683d5f64431db230c318ed493a87`. Counts use one complete set per occurrence that reached an overlay scene. They include a viewport refresh and repeated selections. They do not count every redraw or prove visibility of every cell. The two printed surfaces had nine distinct keys combined. VM 5 yielded 13 results across all three cards and all four rows of the magic effect. The preview supplied 13 more across five keys. Each matched the current session, occurrence, request, block, captured scalar index and a nonempty query prefix. No intervening selection or retirement was found for those responses. Two of 28 mouse selections had no visible result (VM 25, block 0, indices 1 and 3, requests 31 and 34). The next selections came 92 and 310 ms later. The cause is unknown.

The preview showed ten same-key mode switches. The probe observed retirement on replacement and missing draws, including the end of the opening hand. The five enlarged displays supplied 11 live effect fields with matching installed Japanese and exact English spans. The owner reported that holding X and Shift while moving the mouse was impractical. There was no physical enlarged lookup confirmation.

**Offscreen replay.** All 132 measured targets traversed with simulated keyboard and pointer input. Real Yomitan returned 21 matching queries on 21 rows including repeats, 13 by simulated pointer and eight by arrow navigation. Replay rejected stale responses on replacement and dismissal. A separate pre-live model exercised 185 targets and 12 successful queries. The wider offline models produced 770 estimated body cells across 92 printed rows on 38 cards and 1,655 modeled nonblank cells in 113 detail fields on 44 cards. Neither figure is a live accuracy rate.

**Diagnostic limitations.** A settings timeout required a retry. On foreground loss the primary session stopped with exit 1 because the private scene logger dereferenced a cleared scene. CS3 stayed running. Kagari reproduced the error, corrected the logger and tested null scenes, a late popup and return to a visible scene. A separate readiness and shutdown check (`04f3504cb3b140eebb77fcdba266739b`) observed seven compact preview occurrences and exited cleanly. It did not independently repeat the live focus transition. These changes were private.

## Smallest useful next step

If authorized, start with the selected full-size normal preview. Bind the verified key and exact displayed strip. Reuse the existing Shift and mouse lookup, with audited per-row text and position metadata tied to the asset fingerprint. Suppress unverified regions. Retrieve the corresponding installed English strip independently. Recheck the two unanswered targets and focus loss before qualification. Opening-hand groups require separate ownership. The enlarged path can reuse the measured reading blocks and keyed English fields if a practical interaction is agreed. No new input policy, persistent extracted corpus or dialogue index is required for the normal face.

The owner decides acceptance and any implementation scope. All prototypes, screenshots, assets and raw receipts remain private.
