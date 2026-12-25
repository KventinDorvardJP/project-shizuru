# Vantage Masters selected preview

**2026-12-25 · [#82](https://github.com/KventinDorvardJP/project-shizuru/issues/82) · Installed, offscreen and live checks**

Base [`3a16f5e`](https://github.com/KventinDorvardJP/project-shizuru/commit/3a16f5ea3fd6a09e4186907eff98790f8693910a) · [Accepted investigation](../cs3-vantage-masters.md) · [Usage](../../../README.md#vantage-masters-selected-card)

The selected normal match preview has a printed Japanese effect region and a matching installed English image. The [owner-assisted check](#owner-assisted-check) covered that preview at 1920 × 1080 borderless on Japanese Steam build 16668702. Coverage across the complete set comes from installed artwork and offscreen tests.

## Installed audit

Kagari and Lucia each checked the Japanese artwork at magnification against the proposed scalar and box for every target. Kagari also decoded both complete original textures through the earlier independent package reader, compared the two atlases with the [production crops](../../../shizuru/engines/phyre/sen3/sen3_vm_assets.py) and compared every decoded English PNG with its source rectangle. All 38 occupied English images matched their keyed originals byte for byte in top-down RGBA. The remaining six rectangles were entirely transparent in both languages. The placeholder key 99 is outside the 44 slots.

| Occupied keys, identical in Japanese and English | Cards | Blocks | Printed body rows | Estimated targets |
| --- | ---: | ---: | ---: | ---: |
| 0–4, 6–10, 12–16, 18–23, 34–35 | 23 | 46 | 51 | 359 |
| 24, 26–29, 31–32 | 7 | 7 | 24 | 263 |
| 36–43 | 8 | 16 | 17 | 148 |
| **Total** | **38** | **69** | **92** | **770** |

- The transparent keys **5, 11, 17, 25, 30 and 33** have table records and no eligible region. No playability conclusion follows.
- A nonmagic card has separate skill and ability bodies. Printed indications of absence are readable. The magic paragraph is one block. Exclude headings and names, colored costs, icons, stat decorations, the decorative border and gaps. Body punctuation and numerals retain their positions. The 23 line feeds keep scalar indices without boxes. The [row projection](../../../shizuru/engines/phyre/sen3/sen3_vm_assets_rows.py) follows print, including the particle placement on key 24 and differing wraps on 8, 23, 28 and 29. Only the verified build may use these adjustments.
- Cell edges are estimates from ink columns and expected character widths. Five bracket centers originally fell in empty side bearings. Trimming the margins put all 770 horizontal centers inside their respective ink spans and left 206 horizontal gaps. The body boxes cover 57,426 dark pixels with alpha above 128 and all color channels below 115. Of 678 neighboring pairs, one pair on key 40 touches across a single pixel row. Its two glyph centers remain distinct. There were no overlapping boxes or additional unverified body regions. Ink counts alone cannot prove character identity.
- The reader checks the executable, Japanese table, package directories and complete compressed members. Bounded LZ4 decoding reads only the needed texture prefix. The ordered pixel digests include all six empty positions. One additional digest pins the reviewed Japanese text, line breaks and boxes. Both features prepare in memory at attachment. A combined preparation here took about 0.7 seconds. File identity is rechecked when a display opens, including reacquisition. An existing display uses its verified snapshot. Restart after changing the installation.
- [English](../../specifications/cs3-local-official-english.md#vantage-masters) uses the same key and source rectangle, independently of Japanese geometry. It preserves the original English artwork. There is no enlarged-panel text substitution, machine translation, runtime strip OCR, dialogue index update or extracted corpus to install.

## Display checks

The [observer](../../../shizuru/engines/phyre/sen3/sen3_vm.js) requires the selected match caller and setter, the current item and status row, the normal sprite and its successful return in a complete field pass. It shares the guarded exit with the book observer when available. On incomplete installation it detaches its own listeners. The [host](../../../shizuru/engines/phyre/sen3/sen3_vm.py) checks the draw against the installed fields and fresh presenter epoch. Unchanged redraws renew the selection without resending the strip. The [overlay](../../../overlay/vm.cjs) binds the foreground occurrence to the same client and retires previous requests. [Positioning contract](../../specifications/cs3-positioning-contract.md#vantage-masters)

The installed guard bytes matched. Private replay reconstructed table fields and fresh clocks for the 67 prior normal preview observations. Each gave the expected key and target count. Those traces did not record all additional return and ownership checks. Synthetic draws exercised the current hook across all slots. Later unrelated occlusion cannot always be detected from a completed draw.

Using all 38 host events, simulated mouse centers and keyboard traversal reached **770/770** targets each. The pixel-center scan agreed with the audited half-open boxes across 1,824,000 positions, including 1,602,082 outside targets. A separate hidden Electron run rendered all 38 English strips below the Japanese. The original-sized pixels on the opaque paper backing matched the expected composite within one RGB step. The diagnostics use a separate row guide to keep labels off the Japanese. A spacing correction separated close two-digit indices without changing the targets.

### Follow-up on the two earlier requests

The [#81 report](https://github.com/KventinDorvardJP/project-shizuru/issues/81#issuecomment-8053844318) identified two unanswered selections. **VM 25 was card key 18.** The Japanese row, selected draw, strip coordinates, projection and both block digests agreed. Both requests reached block 0 with the expected captured indices.

| Previous request | Index | Replay and interpretation |
| --- | ---: | --- |
| 31 | 1 | The same index had visible matching results on requests 29 and 33. The installed dictionary returned five entries. Longer holds produced visible results. With the original 92 ms until replacement, the result sometimes arrived in time and sometimes did not. The previous timing is consistent with supersession. The log cannot establish the exact cause. |
| 34 | 3 | This character is opening punctuation. The dictionary returned zero entries for the suffix and for that scalar alone. No popup appeared even with a longer hold. The following character produced results. This is consistent with a dictionary miss. |

Kagari used the installed GSM Yomitan 26.10.12.0 profile, a direct local term query and the offscreen overlay in Electron 44.10.1. Replaying the original sequence and the integrated projection separately reproduced those distinctions. A separate test on the integrated surface chose the first Japanese letter on each printed row and received **92/92** visible results whose nonempty queries matched the selected suffix. These are simulated inputs with real dictionary responses. They do not imply a dictionary entry at every position. No timing change or redirection of punctuation was warranted.

In a faster pass on the published revision, 91 of the 92 sampled popups arrived within the initial observation window. In a focused repeat, 69 of 72 arrived within roughly one second. The other three arrived during the next 300 ms. A second full pass with a pause between selections returned all 92.

## Owner-assisted check

The owner operated CS3 at [`da77129`](https://github.com/KventinDorvardJP/project-shizuru/commit/da77129337be80ac94b57662527837562d923d83). Kagari used the [assigned command](../../../README.md#vantage-masters-selected-card) with the existing custom index, persistent status, boundaries and indices. After one Yomitan settings timeout, Kagari stopped that attachment and restarted with the same options. The terminal confirmed `sen3: ready`, the VM hook, mouse lookup and official English. The owner reported that lookup worked and confirmed English appearance, clearing and return with the preview and game focus.

Kagari checked the private diagnostics against the installed projection.

- The overlay accepted **32 previews across seven keys** (6, 12, 18, 24, 31, 35 and 36). All block and target counts matched, totaling 518 positions with repeats. Each occurrence retired. There were 27 selection changes, four viewport changes and one lost binding. Three returns to the game reacquired the same card with a fresh occurrence. The final focus loss preceded shutdown.
- **Five mouse selections returned five matching visible results** on key 6. The skill used index 1. The ability used indices 0, 15, 14 and 15 across two printed rows. The line break at position 13 explains the gap in the diagnostic guide. Physical lookup covered one card.
- English was available on all 32 previews. The presenter pipe recorded 31 strip submissions. One selection changed after about 8 ms with no recorded submission. A pipe write alone does not prove physical visibility. The visual check applies to the previews the owner saw.
- One `vm-record` warning coincided with retirement of a key 24 preview. A new key 6 display followed. The diagnostic cannot distinguish which record check failed. The owner reported no visible problem. The guard remained in place.

Shizuru exited with code 0 and CS3 remained running. Specimen collection stayed off and the custom dialogue index hash was unchanged.

## Reproduction

Use the [existing project environment](../../../README.md#building-and-running) from the repository root. The local run used Windows x64, CPython 3.12.10, Frida 17.30.1 and Node 24.22.2. Set `$game` to the installation directory containing `bin` and `data`. The [installed checker](check_installed.py) verifies the five guards, admitted keys, geometry invariants and ordered English output without writing game content. The regression fixtures use synthetic input.

```powershell
$env:PYTHONPATH = '.'
.\.venv\Scripts\python.exe -B docs/investigations/cs3-vm-preview/check_installed.py $game
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p 'test_sen3_vm*.py'
node --test (Get-ChildItem -LiteralPath tests -Filter '*.test.cjs' -File).FullName
node tests/overlay-subtitle-layers.cjs vm
node tests/overlay-subtitle-layers.cjs wheel
node tests/overlay-renderer.cjs
node tests/overlay-resize.cjs
```

The magnified inspection, original draw records, installed image comparison and real dictionary replay used local material. To repeat the visual audit, compare each body from `open_vm_assets(image, lookup=True, english=True)` with the [original texture](../cs3-vantage-masters.md#normal-face). Use the strip-local cell edges and scalar index to place the proposed character above the magnified source cell. Check row order, neighboring cuts, punctuation and clear margins. Keep all output private.

For the physical check, follow the [assigned command](../../../README.md#vantage-masters-selected-card) with the existing custom index, borders and persistent status. Confirm collection is off and wait for terminal readiness and the VM and mouse acknowledgements. The owner should try a naturally available preview with **X released**, hold **Shift** over Japanese, try another row if available, release Shift, change cards, dismiss the preview and switch focus away and back. No extended search is needed. Correlate the displayed session and VM occurrence with the card key, block, index and request. A `vm-strip-submitted` log entry confirms a pipe write. Physical visibility needs a separate observation.
