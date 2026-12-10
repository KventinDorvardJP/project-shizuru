# CS3 Shift-held mouse lookup

Issue [#25](https://github.com/KventinDorvardJP/project-shizuru/issues/25), 2026-12-10. Local and remote `main` both matched the assigned `d50877f7c189d8fae268251ec375082925ce30db`. Windows x64, Japanese Steam build 16668702 (1.0.7), SHA-256 `d9016f20dc5b7edee40c1e8128d8badc0103491296b343984d687e2317411f53`. The launcher saved 1920 × 1080 BORDERLESS at 60 fps. The attached presenter measured `fullscreen-window` at physical origin (0, 0). The two-monitor desktop extended left to −1920. The trial used Frida 17.30.1, Electron 44.10.1 and the existing GSM Yomitan 26.10.12.0 profile with JMdict [2026-11-25].

## What CS3 does

**Feasible on the two tested dialogue pages.** Holding Shift freed the physical pointer, a visible cross followed it, and both native and OCR cells produced real dictionary entries. Release and detach restored the game's center lock. CS3 continued reading relative mouse input throughout lookup. Production approval should be limited to dialogue with eligible geometry and should require a separate decision on contexts where the camera or a choice responds to motion.

The ordinary diagnostic launch attached to the running game and acknowledged readiness. On session `62081678b4fc499987f1ea85b6b1834f`, page 1, CS3 supplied 33 bound native cells. Three Shift gestures produced dictionary results through the keyboard path. The owner reported that the mouse was unresponsive. During the longest hold, the external observer recorded 834 position changes or heartbeats over 8.84 s, including 46 readings exactly at (960, 540). Positions ranged from x=692 to 1219 and y=523 to 586. The cursor visibility flags were zero. The clip rectangle spanned the desktop, including the second monitor. Focus loss retired the page and return required a fresh capture. Private evidence: `.local/i25-cursor.jsonl` and `.local/logs/2026-12-10_19-17-41_full.log`.

Read-only inspection with MSVC `dumpbin /imports` and `/disasm` found two game paths that read the active window rectangle, halve its dimensions and call `SetCursorPos` at the center (image-relative call sites `320d7e` and `320f4b`). A display setup path calls `ShowCursor(FALSE)` at `5996b6`. The build imports DirectInput8. Its mouse reader requests 20 bytes of device state, then branches at `6bd82a` between client-relative cursor coordinates and device X/Y deltas. Wheel and button fields are handled separately. These are distinct mechanisms. Releasing desktop clipping alone cannot undo the repeated center moves. The visibility sample does not identify which component last changed the cursor display count.

## Generated-input results

The prototype attached to the same PID 42276. The controlled test reopened the nearby Aurelia conversation and used generated **relative mouse movement** toward independently chosen cell centers, with no clicks during lookup. The owner supplied the physical-mouse baseline. The prototype results below come from the input driver, the foreground HWND, desktop pixels, and the actual dictionary runtime. Private log `.local/logs/2026-12-10_19-22-21_full.log`, session `ba2696c76377474a94c0eb2bbd43dab5`.

| Occurrence | Target and observation |
| --- | --- |
| Page 1, revision 1, 33 native cells | First-row index 5 at (1099, 99) stayed there through a 900 ms dwell and returned **雛鳥** (request 4). Second-row index 17 at (941, 140) returned **例の件** (request 9). Release returned to (960, 540). A new hold reached index 17 again. With the mouse still, Right moved to index 18 and returned **の** (request 14). |
| Page 2, revision 2, 38 Windows OCR cells | An ordinary confirmation retired page 1 and opened page 2. Native positioning was unavailable. Holding Shift requested dictionary OCR. The first result arrived 490 ms after the gesture, with the hold still down. Using word positions read independently from the game window, pointing at (1195, 96) selected index 9, **授業** (request 27), and (907, 140) selected index 15, **大変** (request 37). Both dwelled for one second. Release recentered. |

The game remained foreground through those movements. Neither page advanced from motion. Both had current official English. The private desktop frame `.local/i25-held-desktop.png` shows the cross on the native character, the outlined cells, JMdict definitions, the status panel and the English subtitle at once. The cross center and its upper arm were white with a black edge. The game scene behind them stayed visually fixed during the tested dialogue movement. One 500 × 330 background crop was pixel-identical before and during the hold. This substantiates the sampled scene only.

With the permit active, the probe visited the second center site and set its predicate to false 541 times on page 1 and 1,070 times on page 2. It recorded zero permit-active visits at the first site. The probe did not record the incoming predicate value, so the number of cursor moves those overrides prevented is unknown. Of 540 and 1,069 relative-mode mouse reads respectively, 105 and 56 had nonzero X/Y. The absolute branch recorded zero reads. Counts are flushed in one-second batches and keyed to the page at receipt. The two independent paths explain why visible pointer freedom can coexist with game input. No button or camera filtering was necessary for these two pages. [Kagari’s counter review](https://github.com/KventinDorvardJP/project-shizuru/issues/25#issuecomment-7583472157)

## Owner's physical-mouse check

On `5d9633440b28c64d7bd4326d152632172577d018`, the owner operated the physical mouse and keyboard after the terminal acknowledged attachment. The run used the research command below, including the custom index, labeled borders, persistent status, hybrid OCR and official English. Specimen collection was off. Private log `.local/logs/2026-12-10_19-52-38_full.log`, session `8e702d8c90a44eb4af21bc801849f783`.

The owner described the Shift-held interaction as “behaving flawlessly” and reported no cursor pull, camera movement, unexpected focus loss or unwanted game action. On Aurelia page 1, the log identified 33 native cells. Physical targeting selected index 5, **雛鳥** (request 11), then index 17, **例の件** (request 16), on the same occurrence. After release and re-press, stationary-mouse keyboard navigation moved from index 0 to 1, **日** (request 58), and continued through index 8. The passive cursor trace recorded the pointer returning to (960, 540) between holds.

Page 2 opened with native geometry unavailable. During the Shift hold, Windows OCR supplied 38 bound cells. The first dictionary popup appeared 3.70 seconds after the gesture. Index 15 returned **大変** (request 71) and index 9 returned **授業** (request 78). The owner found the targets comfortable, confirmed the popups matched, and reported that default control returned on Shift release. Both targets on each page belonged to the same occurrence. The private cursor trace for this physical check is `.local/i25-owner-1952-cursor.jsonl`.

The launcher exited 0 and the private log ended with both observed pages bound. CS3 remained responsive in the same process (PID 42276). The owner confirmed that the lookup cross was gone and ordinary field camera control worked after shutdown.

## Restoration and limits

- **Focus and lost geometry.** A dedicated test window took foreground during a hold. The gate cleared, the former page was suppressed in the background, and focus return required a fresh page. The cursor moved from (1056, 540) before the switch to center by the first sample in the fixture and stayed there. Timing does not establish which update produced that transition. The probe never calls `ClipCursor` or restores a saved desktop rectangle. [Windows clipping semantics](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getclipcursor)
- **Orderly shutdown.** The first Ctrl+C test restored the center while Shift was still held but exposed a presenter exception while concealing an already-disposed marker. The correction guards its HWND lifetime. In the corrected run, session `3c86bf510f584ef2906c558f9c3623df`, page 1, the normal launcher stop handler closed the control pipe. The pointer went from (1199, 389) to (960, 540) with Shift held and centered again after another motion. The launcher exited 0, the private log ended with an exit-0 summary, and no presenter exception was recorded. Log `2026-12-10_19-35-48_full.log`.
- **Interrupted launcher.** A test wrapper exited the Node launcher immediately during a fresh native hold, bypassing its signal handler. The cursor again returned from (1199, 389) to center while Shift remained down and recentered after a further motion. CS3 survived and the presenter and Electron host exited. The interrupted log lacked its summary as expected for this run. Session `3ef27bf803464e7195ae60550eede1ae`, page 1, log `2026-12-10_19-37-15_full.log`. A separate Win32 event fixture showed that an in-flight reader can retain the signal across abrupt owner exit until its handle closes. The game probe closes its handle after each check. [Windows event lifetime](https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-createeventw)
- **Ordinary game input after teardown.** Normal confirmation closed the conversation. At the original Talk prompt, a horizontal mouse movement rotated the field camera from the desk to the side wall. The reverse movement returned it to the desk, with the Talk prompt still present. The game remained running. Private comparison `.local/i25-field-restore.png`.
- **Still open.** Physical comfort was checked on these two fixed dialogue pages. Choices, menus, camera-active dialogue, simultaneous buttons, other builds and display modes remain unqualified. A click can still reach CS3. No live game exit or abrupt capture-backend kill was induced. On game exit the hooks disappear with the target, and the presenter retires its target and gate through the existing lifecycle. Those are inspection findings. Frame pacing and the less-used center site need separate evidence before wider use.

## Reproduce

Use revision `701e486` to reproduce the isolated prototype. From that revision's repository root, build the private presenter and run the research entry. It uses the existing local dictionary profile, OCR installation and custom official index. The two index files on the test machine had identical SHA-256 digests. Current releases use the normal launcher with `--mouse-lookup`. [Production setup](../../../README.md#optional-shift-held-mouse-lookup)

```powershell
.\.venv\Scripts\python.exe docs/investigations/cs3-mouse-lookup/build.py
node docs/investigations/cs3-mouse-lookup/launch.cjs --full-client --indices --yomitan --hybrid-ocr --official-english --official-index .local/i20-index.json.gz --log
```

Wait for the terminal `sen3: ready` acknowledgement, open a fresh page, hold Shift and point at two numbered cells without clicking. Pause at each long enough to read a result. Leave the mouse still to use the arrows. Release Shift, press again, and compare ordinary mouse behavior after release and Ctrl+C. For a separate timestamped physical trace, run the following in the same interactive desktop. The observer records coordinates only while CS3 is foreground and ends on game exit or timeout.

```powershell
$gamePid = (Get-Process ed8_3_PC_JP).Id
.\.venv\Scripts\python.exe docs/investigations/cs3-mouse-lookup/observe.py $gamePid --seconds 90 > .local/i25-observation.jsonl
node --test docs/investigations/cs3-mouse-lookup/checks.cjs tests/lookup.test.cjs tests/overlay.test.cjs
node docs/investigations/cs3-mouse-lookup/popup-fixture.cjs "../rewrite-reader/.local/JMdict_english.zip"
```

## Prototype boundary

The private presenter draws a click-through cross at the physical Windows pointer. In the foreground 1080p client, a physical Shift hold plus the current lookup gate opens a session-specific kernel event. At two verified CS3 predicate tests the capture probe skips that update's center move only while the event is signaled, Shift is down, and the game thread's active window is foreground. It observes mouse state without consuming keys, deltas, button presses or wheel events. It leaves the OS display count, game files and clip rectangle alone. Ordinary game updates decide where the pointer goes when the permit ends.

The presenter sends client-local coordinates tagged with the same gate as arrow input. Only a unique hit in a current half-open cell selects a character. Leaving the cells clears a pointer selection. The existing lookup state supplies captured-to-projected indices and the renderer performs UTF-16 conversion, request validation and popup placement. Holding Shift can still request OCR while the gate is zero. A new accepted revision can arm the pointer on that same hold. A stationary pointer leaves keyboard navigation available. [Positioning contract](../../specifications/cs3-positioning-contract.md) · [Earlier keyboard evidence](../cs3-yomitan-feasibility.md)

The private presenter build passed. The full runs passed 96 Python and 93 Node tests. The 26 focused Node checks passed, including partial OCR projection, ambiguous boundaries, changed revisions, old popup IDs, Shift/repress and missing foreground or permit. In the separate real-extension fixture a pointer at (914, 319) selected captured index 7, projected index 2, following a supplementary character and a newline. JMdict returned **東京** in a 400 × 250 popup.

For production review, keep recenter handling confined to the fingerprinted CS3 adapter. Let the presenter own physical coordinates, the marker and its revocable permit. Let the existing lookup state own eligible cells and all dictionary requests. Retain the keyboard path and permit OCR requests before cells arrive. Qualify physical input in any additional dialogue context that responds to mouse motion before enabling it there. A separate decision is required for integration.
