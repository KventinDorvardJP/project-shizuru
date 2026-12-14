# Rewrite+ in-game Yomitan

[Issue #50](https://github.com/KventinDorvardJP/project-shizuru/issues/50) · [Setup and controls](../../README.md#rewrite-yomitan-lookup) · [Accepted capture](rewrite-capture.md) · [Native eligibility](rewrite-positioning.md)

**Result, 2026-12-14.** Shift-hover and popup wheel scrolling worked over ordinary speech on the tested Japanese build. The owner also reported successful lookup on wrapped dialogue. Wrapped narration and first-character dictionary matches have replay evidence. The live sample does not establish everyday replacement readiness.

## What supplies a lookup

The [Rewrite+ adapter](../../shizuru/engines/siglus/rewrite/overlay.py) shares the standalone diagnostic's [validation](../../shizuru/engines/siglus/rewrite/diagnostics.py). Capture can print the consumed Japanese before reveal. Only the first complete eligible map supplies cells to Electron. With lookup enabled, that sample includes the unchanged body. Each cell's index is the zero-based code-point offset in that body. Native wraps and indentation do not introduce spaces or line breaks. The [DOM adapter](../../overlay/lookup-dom.js) converts to UTF-16 when building the range for GSM.

One attachment, occurrence, viewport epoch and position revision identify a map. Repeated samples of identical cells extend the deadline without reissuing the lookup. Changed cells retire the occurrence. The host, [Electron](../../overlay/rewrite.cjs) and [presenter](../../overlay/native/RewriteInput.cs) enforce freshness, allowing at most 300 ms from sampling, including transit. An expired map cannot resume. Native invalidation, replacement, focus or viewport loss and shutdown revoke presentation and input. A new eligible page is required. Shift release dismisses the selection and popup without retiring an otherwise current map.

The shared lookup request identifies the current selection. Each offscreen scene has a bitmap marker. The presenter checks the mapped frame against the active map and checks a selection against the Shift hold. Visible popup bounds travel with a new frame. Only a nontransparent point inside that popup on the foreground client during Shift lookup can route the wheel. The popup takes priority over cells underneath it. The selected word remains available as the pointer crosses the gap to the popup. Moving onto another cell briefly waits for the pointer to settle.

## Interaction correction

In the first live run at [`1ea3738`](https://github.com/KventinDorvardJP/project-shizuru/commit/1ea37384ecbc92413cc9b15d6cad150df4962ef4), two spoken pages yielded 34 cells. All 22 visible result queries matched the beginning of the captured suffix at their selected index. Page 2 kept one request while the wheel moved the popup from 0 to 369 pixels and back. The owner reported that arrows already move the game cursor. On page 1 a keyboard step to index 3 was followed 153 ms later by cursor selection of index 2. Independent navigation could compete with the game.

Following the [owner's direction](https://github.com/KventinDorvardJP/project-shizuru/issues/50#issuecomment-7699728361), [`b5e906c`](https://github.com/KventinDorvardJP/project-shizuru/commit/b5e906ce8dadc74f392c6fe7c9ffb382bed4890c) leaves all arrow handling to Rewrite+. The presenter observes Shift and cursor position. The overlay ignores independent arrow actions. The wheel scrolls a visible result. CS3 retains its keyboard and optional mouse behavior.

## Qualification method

Windows x64, CPython 3.12.10, Frida 17.30.1, Node 24.22.2, Electron 44.10.1 and .NET SDK 10.0.402. The running Japanese PC installation matched the [1.1.101.0 fingerprint](rewrite-capture.md#target-and-method). The game used the existing 1280 × 720 client and font. The overlay loaded GSM Yomitan 26.10.12.0 and the existing Shizuru JMdict profile. No dictionary was imported.

```powershell
npm.cmd --prefix overlay start -- --game rewrite --full-client --yomitan --indices --log
```

I used the same launcher under a private wrapper to redirect output and deliver a host-only interrupt. The owner operated Rewrite+. After `rewrite: ready`, advance to a fresh page, wait for reveal, hold Shift and target a word. Try the start and a later cell, both rows when available, the popup wheel and release. Try normal advance, hide, Save without saving and focus change on separate pages. Expect a fresh page after retirement. Keep the full log private. It includes Japanese text and queries.

For each reported visible result, correlate the session, page, request and captured index with the current map and the original terminal body. Compare the reported query with the start of the suffix at that index. The full log records row starts on initial publication, selection, popup bounds, scrolling and invalidation. It omits routine renewals. A renderer report establishes dictionary content and bounds. User observation establishes what was visible over the game.

## Corrected results and limits

The second attachment used `b5e906c`. Five fresh spoken pages yielded 18, 17, 14, 18 and 18 cells respectively, **85 cells** in total. Each observed capture length matched its map. The first map appeared in the event stream 1,122 ms after its start. That interval includes reveal. All seven cursor selections with visible results matched the current page, request and Japanese suffix. The first page included indices 3, 6 and 11. Request 3 stayed on index 6 through 14 wheel reports. Twelve changed the scroll position from 0 to 288 pixels and back. The last two were at the upper limit. Four dismissals were logged.

Four maps retired on native invalidation before subsequent starts and the last retired on focus loss. The owner reported that everything was working fine. I observed no stale result in the recorded sequence. Neither run replayed the page held on attachment. Both launches exited 0. The backend and presenter exited and the original game process remained running.

**Wrapped narration replay.** In a separate hidden 720p run I supplied the private bodies from pages 11 and 21 of [#49's second attachment](rewrite-positioning.md#live-diagnostic-qualification) to the shared DOM and the actual local extension. The first anchor was (240,560). I modeled row two from index 26 at (240,602) using the observed 30 px advance and logged endpoints. I verified the DOM suffix at every tested index. Both pages returned entries at index 0. Page 21 also returned a result at 26. On page 11 the first check expected a popup at 26 and got none. A direct local Yomitan `termsFind` check on the same suffix returned zero entries there and 24 at index 27, where the popup worked. No captured text or dictionary data is published.

**Owner observation.** The [owner subsequently reported](https://github.com/KventinDorvardJP/project-shizuru/issues/50#issuecomment-7700257954) that physical Yomitan lookup worked on wrapped dialogue in Rewrite+. This supplements the replay evidence. No page identifiers, counts, log correlation or additional lifecycle checks accompanied that observation.

**Limits.** Physical targeting of the first character of narration remains unconfirmed. The owner checked hide and Save with the [accepted #49 diagnostic](https://github.com/KventinDorvardJP/project-shizuru/issues/49#issuecomment-7699262407). The #50 log cannot distinguish those actions from other native invalidations. No separate physical confirmation of a visible popup on hide, Save or detach, a deliberately delayed live reply, or wheel pass-through away from the popup was recorded. Reveal guards and stale-result races also have fixture coverage. The clear gameplay view was exercised offscreen. No frame-level timing, new fonts, other resolutions, unsupported layouts, speaker lookup or broad route coverage is claimed.

## Focused checks

Run from the repository root with the existing Python environment and the presenter already restored.

```powershell
dotnet build overlay/native -c Release --no-restore
dotnet run --file tests/rewrite-presenter.cs
.\.venv\Scripts\python.exe -B -m unittest tests.test_rewrite_capture tests.test_rewrite_diagnostics tests.test_rewrite_overlay tests.test_capture tests.test_overlay_backend tests.test_battle_backend tests.test_sen3_notebook tests.test_sen3_reading
node --test tests/rewrite-overlay.test.cjs tests/rewrite.test.cjs tests/rewrite-positioning.test.cjs tests/overlay.test.cjs tests/lookup.test.cjs tests/diagnostic-log.test.cjs tests/sen3-mouse.test.cjs
node tests/overlay-renderer.cjs
node tests/overlay-subtitle-layers.cjs
node tests/overlay-resize.cjs
```

- [Python fixtures](../../tests/test_rewrite_overlay.py) exercise real pipes with simulated events, renewal without replacement, expiry with a quiet queue, stale viewports, same-PID reattachment, changed cells and continued capture without lookup. A simulated capture failure initially led to a fatal CPython shutdown error while the parent's pipe was open. The reader now owns a separate buffer for the same descriptor. The regression fixture exercises an open parent pipe in-process.
- [Node fixtures](../../tests/rewrite-overlay.test.cjs) and the [hidden renderer](../../tests/overlay-renderer.cjs) cover suffixes across an indented wrap, UTF-16 conversion, obsolete replies, hover during popup arrival and map loss. The [tracker fixture](../../tests/rewrite-presenter.cs) uses simulated Windows calls to check release, gate and epoch expiry, wheel scope, teardown, zero Rewrite+ arrow polling and preserved CS3 arrow behavior.
- I also used a private hidden Electron fixture with the real extension and synthetic backend and presenter streams. The gameplay path sent no idle bitmap. Cursor selection at index 0 and on a modeled second row yielded the expected suffixes and entries. Independent arrow events had no effect. The wheel moved the same entry, movement over an overlapping popup kept the selection, and stopped renewals cleared the popup. With a deliberately missing bundle path, a diagnostic border bitmap still arrived with input disabled. These checks do not establish physical targeting.
- Shared paths received focused regression checks. The Siglus collection scripts, CS3 positioning and OCR algorithms, translation providers and PowerShell presets were unchanged in the [original lookup revision](https://github.com/KventinDorvardJP/project-shizuru/commit/8b23ef3e8bc4c19208c3358b1520f0f718ef7190). No historical CS3 specimens, live CS3 retest or unrelated full regression run was needed.

## PowerShell launcher amendment

The [Rewrite+ presets](../../README.md#everyday-powershell-launcher) run the same overlay with logging. Run `pwsh -NoProfile -File tests/shizuru-launcher.test.ps1` for the [isolated launcher checks](../../tests/shizuru-launcher.test.ps1). The fixture substitutes npm and the required files in a temporary directory. It exercises command selection and caller state without starting either game or the overlay.
