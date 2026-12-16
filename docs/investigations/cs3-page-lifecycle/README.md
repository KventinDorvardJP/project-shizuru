# Sen3 premature page replacement during layout

The owner [accepted this investigation](https://github.com/KventinDorvardJP/project-shizuru/issues/61#issuecomment-7775574826). See [#62 implementation and verification](production.md) for the subsequent production change.

[Issue #61](https://github.com/KventinDorvardJP/project-shizuru/issues/61) · [Accepted #60 evidence](https://github.com/KventinDorvardJP/project-shizuru/issues/60#issuecomment-7774324518) · [#41 timing guard](../cs3-native-recovery/README.md#why-the-ordinary-continuation-missed) · [Recording checks](https://github.com/KventinDorvardJP/project-shizuru/issues/61#issuecomment-7774893603)

**P2. Shizuru treated inspection of future dialogue as a page change.** It retired p165 before the first visible glyph. The estimated p166 native timeout and both recorded OCR frames fall within p165's display. In a second sequence Shizuru captured all three pages in 3.145 ms. The middle page alone was visible for 3.650 s.

Defer publication of a verified future page until the popup enters it. Keep the existing mapping, OCR and official English checks. This correction is feasible in replay. Implementation requires a separate decision.

## What the player saw

Session A `a5f71301bcb74cfda0f6db919a238e94` logged [3c19c65](https://github.com/KventinDorvardJP/project-shizuru/commit/3c19c6573fa7f11579564de9729fe1fcff729475) before #59. The launch used gameplay without indices, full client, hybrid OCR, official English, Auto and specimen collection. Local edits at capture are unknown. We tested [bc4a8ab](https://github.com/KventinDorvardJP/project-shizuru/commit/bc4a8ab317857a0668fd65add22d0d1f3222312d), which matched local and GitHub main at investigation start. The relevant continuation and identity logic is unchanged. No new game attachment or physical lookup test.

The owner supplied three separate 1920 × 1080 recordings at 60 fps. Kagari checked the frame timestamps, changes in the Japanese text region and individual frames. The video columns use seconds from the start of **each clip** with about one frame of precision. Capture times are relative to the first capture of each group on the performance counter. A page can appear after the capture. Times across columns have no shared origin.

| Clip | Page / record | Capture (ms) | First glyph (s) | Clear or start of fade (s) | Visible English |
| --- | --- | ---: | ---: | ---: | --- |
| Pair | 165 / 165 | 0 | 6.533 | 13.683 | None |
| Pair | 166 / 166 | 3.533 | 13.716 | 31.400 | None |
| Triple | 322 / 324 | 0 | 5.067 | 22.250 | None |
| Triple | 323 / 325 | 2.328 | 22.267 | 25.917 | None |
| Triple | 324 / 326 | 3.145 | 25.933 | 31.517 | None |
| Fast control | 369 / no retained packet | 0 | 4.333 | 7.666 | 5.983–7.650 s |
| Fast control | 370 / 372 | 3,565.120 | 7.800 | 8.850 | None |
| Fast control | 371 / 373 | 4,733.868 | 8.966 | 10.016 | 9.716–10.000 s |

The owner confirmed rapid clicks on the control. The 1,168.748 ms from p370 to p371 agrees with a real advance. P370 was fully revealed by 8.600 s, leaving about 250 ms until clear. Its identity qualified in 18 ms. The page retired before a terminal native decision or a lookup result. P369 published 28 native cells. P371 published 18 OCR cells and a placement area. All three resolved English. A short eligible page can legitimately leave too little time for display.

### Recorded events and clock estimates

* **Pair, preparation 98.** P165's controls excluded native geometry at zero visits. Identity was awaiting a textbox. Its host invalidation arrived 4.124 ms from capture. P166 reported 640 visits at +5.908 s from its own capture, the full five-window budget. The two unbound OCR frames were stamped +6.176 and +7.071 s. The host received qualified identity at +7.392 s and the log shows English 1 ms later. Native close reached the host at +25.098 s.
* **Triple, preparation 200.** All three pages failed native admission at zero visits. P324 was captured just 0.818 ms after p323. The host invalidated p323 at +2.322 ms from its capture. P324 received unbound frames at +0.706 and +1.650 s, qualified identity and English at about +21.055 s, then native close at +26.659 s.
* **Clock alignment is inferred.** In the pair, the p164 subtitle disappearance and p166 fade span 25.134 s versus 25.105 s between logged closes. That places exhaustion near 12.2 s and OCR near 12.5 and 13.4 s, still on p165. Aligning the triple's final fade with close gives a capture near 4.86 s and frames near 5.56 and 6.51 s, both on p322. The two final identities fall near the corresponding visible transitions. These estimates cannot order sub-frame events.

## Why Shizuru advanced early

The [preparation hook](../../../shizuru/engines/phyre/sen3/sen3.js#L823-L854) decodes each group once. The [display hook](../../../shizuru/engines/phyre/sen3/sen3.js#L883-L915) uses [the cursor](../../../shizuru/engines/phyre/sen3/sen3.js#L441-L511) to select the next page. At the first eligible cursor inside an unsent page, it marks the page sent, replaces its predecessor and starts a new occurrence. [#41](../../specifications/cs3-positioning-contract.md#ordinary-continuation-timing) protects only the first ordinary E/M/B separator continuation without a measured-body plan. P166 has a **measured prefix composition**. P323 and p324 lack an admitted plan, and p324 is also the third page. The guard selects none of them.

**Recorded.** Both preparations used ChrTalk at RVA `3e0408` with the display hook at `301e76`. The outer parser's last recorded command was `#1U` at offset 3 in the pair and 5 in the triple. A nested mode-3 invocation entered at offset zero on the same thread and source with matching command owner and prepared bytes. It had no observed draw. It visited `02` then `03` at offsets 87→88 or 113→114. In the pair, capture at 89 followed the separator callback by 82.9 µs. In the triple, capture at 115 followed by 73.5 µs. P324 followed at 193. Replacement interrupted the recorded frames. The recorder saved no matching successor invocation. Its fourth and last observation window ended about 3.34 s after each final capture, independently of the native sampling budget. An aggregate draw count cannot identify the active page.

**Inferred from the fingerprinted executable.** The `#U` route at `302f33 → 303421 → 488e20 → 488fb0` calls layout. Its `0xa80` stack change matches both observed nested frames and both historical #41 misses. The jump table at `304e58` maps `02` to `301eac`. Zero traversal at `302048` sets the stop byte at `302057` and exits at `3049b5` before the next dispatch. Both retained stop bytes were zero at `03`. With stable bytes and normal control flow, this establishes nonzero traversal even though the recorder did not save the flag. The loop leads directly back to dispatch. Continuing through p324 is strongly supported, but its actual frame was lost.

| Native route | Parser return RVA | Traversal / update at RBP + `4f8` / `500` | Relevant effect |
| --- | --- | --- | --- |
| Layout inspection | `30182a` | 1 / 0 | Can walk across a future boundary from an earlier input |
| Popup update | `30182a` | 0 / 1 | Can write the consumed offset through `+518` to popup `+7c0` at `304cca` |
| Body draw | `3019c5` | 0 / 0 | Can establish current binding and supply measured rendering evidence |

The inspected routes pass source at `+4b0`, input pointer at `+510`, popup argument at `+528` and mode at `+558`. Advance sites `3e7556` and `3e795c` copy the consumed offset to popup input `+7c8`. On the inspected paths `+510` points to that input. The external source at popup `+7b8` can stay unchanged. [Qualified late identity](../../../shizuru/engines/phyre/sen3/sen3_identity.js) requires the original typed popup, source, matching script and correct current entry again. This supports continuity at preparation and at the last page's qualification. It cannot prove uninterrupted ownership or the precise draw and input at every intervening visit.

**Controls.** Of 83 retained Session A ChrTalk continuations, only p166, p323 and p324 lacked a first binding. The other 80 bound at the separator on the original source, 77 with a terminal draw. P112–113, p328–329 and p331–333 preserved the typed owner across each sequence. Their nested checks stopped at `02`. P113 and p329 first published from `30182a` at input 37 or 69 before the guarded draw. P370 and p371 shared the same typed popup at inputs 86 and 180 and retained partial reveals. Caller, nesting depth and command spelling alone cannot decide admission. The archive favors failures, so the counts cannot estimate prevalence.

## Why late English did not restore lookup

Each target had just one dialogue capture. On genuine re-entry the sent bit prevents another [sampling cycle](../../../shizuru/engines/phyre/sen3/sen3_active.js). Replacement cancels the old sampling and pending identity. The new page's pending identity can still qualify independently. That allows [English resolution](../../../shizuru/engines/phyre/sen3/sen3_active.py) without restarting native sampling or supplying an OCR binding. The host retired p166 and p324 at native close. The collector finalized those records on later preparations.

The four recorded [OCR jobs](../../../shizuru/engines/phyre/sen3/sen3_ocr.py) were recorder fallbacks. None was bound at request. Shift requires binding and a new gesture can request a retry after automatic attempts. Auto has a separate placement budget. Neither final page had logged bound cells or a placement area. The [presenter](../../../overlay/state.cjs) correctly withheld English. There is no basis to attribute the failure to a missing translation or two failed Shift gestures.

Kagari matched the supplied slices to installed JP operands at `t0100.dat` PC `0xb204` and `t0010.dat` PC `0x16d01`. The [v2 reader](../../../shizuru/engines/phyre/sen3/sen3_localization.py) returned distinct English spans at PCs `0x9afe` and `0x15e52` using local context and equal page counts. All correspondences were classified as inferred. Only p166 and p324 had logged execution identities and returned English. Earlier spans below use their command and the earlier decoded boundaries as **modeled candidates**.

| Page | JP → EN byte spans | Input to reader | Clip sample (s) | OCR cells / projected tokens | Candidate Auto area |
| --- | --- | --- | ---: | ---: | --- |
| 165 | [0,88) → [0,58) | Modeled | 10.250 | 22 / 22 | Yes |
| 166 | [89,187) → [59,136) | Qualified | 16.500 | 22 / 24 | Yes |
| 322 | [0,114) → [0,119) | Modeled | 16.000 | 13 / 28 | No |
| 323 | [115,192) → [120,172) | Modeled | 24.000 | 12 / 18 | Yes |
| 324 | [193,318) → [173,285) | Qualified | 28.000 | 9 / 30 | No |

* **Stored recognition.** On both attempts for each final page, crop and full-client Windows results aligned 22 p165 tokens or 13 p322 tokens and zero on their successors. Only the first frame of each pair of attempts retained pixels.
* **Recording replay.** The table uses one compressed, fully revealed frame per page with the hybrid recognizer, Windows panel stage and modeled binding. OCR token counts exclude punctuation. The two unmatched p166 tokens are retained command letters at indices 1 and 3. All 22 searchable body tokens aligned. The replay supplied first and last available cells to keyboard and pointer selection. Only p165, p166 and p323 had an eligible protected band. These samples cannot certify live timing, physical accuracy, actual Yomitan responses or safe final placement of wrapped English.

## Smallest correction to validate

1. At the verified popup sites, separate timing from native geometry admission. Keep the existing #41 protections. Track contiguous decoded `02 03` successors within the bounded preparation, including third and source-rejected pages. Keep Japanese capture independent of identity and OCR.
2. When the same popup's mode-3 layout pass reaches a future page from an earlier input on the same source, leave the future page unsent. Preserve the predecessor's identity retries, binding, lookup, placement and sampling while current. Do not allocate a successor ID or start its work. Handle repeated walks from later inputs. Preserve normal capture when there is no positive evidence to start deferral.
3. Release a held page exactly once at its own first cursor after genuine input advance. Recheck preparation, unchanged bytes, typed active owner, external source and the parser's input and owner. Validate a genuine update or guarded draw at the target separator or supported body start. Never publish an intervening page merely because it was inspected. Start the normal per-occurrence budgets and independent identity qualification. Keep all same-pass geometry checks.
4. Retire pending candidates on matching close, reset, conflicting ownership, changed source or preparation replacement. Reject late identity, native, OCR, placement and popup results by occurrence and viewport. Avoid a timer or extra visits. Neither prevents the wrong retirement.

## What replay established

Kotarou used the [existing VM harness](../../../tests/sen3-k4.test.cjs) with each Git revision's hook sources. Both reproduced early replacement and the recorded native outcomes. P166 never restarted after 640 visits even when a later entry qualified its identity. The in-memory candidate changed the continuation and retirement checks. For an update it required the consumed-offset output pointer and deeper returns `30128a` and `49428f`. For a draw it used the saved popup and body/draw returns `48ca09` and `48a7ac`. The failure replays used the recorded operands, cursor offsets and page order. The missing callbacks, frame arguments, owner lifetime, update stack, loader and scheduling were modeled.

* **Ordering.** Repeated inspections, including from page two, left the current page eligible. Consecutive genuine updates published all three pages once. A forward skip published only the actual target. Repeating or revisiting an earlier cursor produced no duplicate. P113 and p329 still bound with the recorded later draws and a modeled update. Three existing #41 VM checks and nine cancellation or conflict cases passed. Delayed parser returns after close or replacement could not publish obsolete runs.
* **Pair.** Kagari independently supplied a typed p165 pass after inspection and a complete synthetic p166 prefix, scratch, two rows and metrics. All eight combinations of update or draw release, OCR on or off and complete pass in window one or five qualified both identities. P166 used 2 or 514 visits. The Python host produced 28 cells at captured indices 5–33 excluding the newline. Removing a required prefix step withheld geometry while preserving OCR binding. These are synthetic coordinates.
* **Triple.** With input offsets 0, 114 and 192, Kagari supplied fresh typed parser entries in window one or five after either release route. All four schedules yielded three distinct identities and three lookup bindings in order. Native geometry stayed withheld. With the popup input at a separator, the subsequent typed pass at that separator supplied binding. Without that pass, publication alone gave no lookup.
* **Host and presenter.** Modeled current bindings gave each page a fresh Shift job and a separate Auto opportunity. Replacement and close discarded delayed dictionary and placement results. Late page data and popup responses did not restore old UI. Native results took priority. English alone yielded no Auto subtitle.

### Remaining risks and next observation

**P2 risks for implementation.** These are counterexamples or static possibilities. None was established as an additional failure in the recordings.

* The 75 ms ownership check can see the input advance before a release callback. It clears the predecessor and can leave a gap. A relayout route at `3e7593 → 3e75ce → 3e75f3` also temporarily clears activity. Distinguish relayout from terminal close without displaying stale content after ownership is lost.
* An old display callback can satisfy even strict checks after identical address, byte and offset reuse. Verify invocation lifetime across preparation replacement or demonstrate that the callback cannot overlap. A guard on parser return alone misses this case.
* Sixteen modeled layout visits to an awaiting predecessor's own entry before its first typed draw exhausted the [identity retries](../../../shizuru/engines/phyre/sen3/sen3.js#L862-L878). Fifteen still qualified. Exclude proven inspection visits from retry accounting if this order is reachable.

**Next check under separate authorization.** Follow one naturally available multi-page ChrTalk popup from preparation through close with a bounded private trace. Correlate invocation and preparation generations, owner type/activity, source equality, parser input and output, traversal and update bytes, advance writes, polls, first cursor and guarded draw. Record the order of publication, binding, identity, native result, Shift OCR, Auto area and retirement. The decisive question is whether a current update reliably precedes the first draw and survives transient relayout. If only the draw can be proved, measure the resulting delay and missed short pages. Additional footage alone cannot settle this.

Keep the pair, triple, working and rapid sequences as regressions. Include repeated walks, skips, stale returns and display callbacks, reset, identical replacement, changed bytes, missing or wrong owner, late first draw and no draw. Require a single prompt publication for each entered page and no work for unentered pages. Verify the correct English span and placement separately. Check actual Shift selection and dismissal with the owner using the [issue's live setup](https://github.com/KventinDorvardJP/project-shizuru/issues/61). No P0 or P1 obstacle to accepting the research. Live qualification remains open.

## Reproduction

Windows x64, Japanese Steam build 16668702, Python 3.12.10, Node 24.22.2, MSVC 14.51.36231 and FFmpeg 9.0.2. [Assignments](https://github.com/KventinDorvardJP/project-shizuru/issues/61#issuecomment-7774440808) and [settings](https://github.com/KventinDorvardJP/project-shizuru/issues/61#issuecomment-7774500325) matched local turn metadata. Astra traced the native routes. Kotarou tested the candidate. Kagari checked the executable, packets, log and recordings, reran both agents' checks and exercised the VM, reader, host and overlay separately.

The [read-only checker](check.py) needs the frozen #60 packets and image sidecars, qualified installation and v2 index. It verifies the executable and JP script hashes, operands, nested crossing, recorded binding and retirement, stored recognition and installed spans. The four control groups check owner and input. Run from the repository root with `$game` pointing to the installation containing `bin` and `data`.

```powershell
$env:PYTHONPATH = '.'
.\.venv\Scripts\python.exe -B docs/investigations/cs3-page-lifecycle/check.py .local/i60/snapshot $game .local/i42/reading.json.gz
$env:SHIZURU_TEST_PYTHON = (Resolve-Path '.venv/Scripts/python.exe').Path
$env:SHIZURU_K_PREFIX_SPECIMENS = '.local/i21-chapter2-evidence/specimens'
node --test --test-reporter=spec --test-name-pattern='^#41 (a prior|unknown|a deferred|modeled|voiced|exact)|^composition |^retained separator entries' tests/sen3-k4.test.cjs
node --test --test-reporter=spec tests/sen3.test.cjs tests/sen3-identity.test.cjs tests/sen3-specimens.test.cjs tests/overlay.test.cjs
.\.venv\Scripts\python.exe -B -m unittest tests.test_sen3_active tests.test_sen3_positioning tests.test_sen3_identity tests.test_sen3_ocr tests.test_sen3_ocr_hybrid tests.test_sen3_specimens tests.test_translation
```

The checker passed on 14 packets. The focused suites passed 11 selected K4, 85 other Node and 77 Python tests. The K4 selection uses the private Chapter 2 archive. The separate disassembly, video measurements, OCR on recording frames and experimental VM schedules are described above. The checker does not rerun them. Media, game data, logs, private probes and the prototype stay local.
