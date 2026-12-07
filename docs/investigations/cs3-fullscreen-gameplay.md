# Cold Steel III 1080p fullscreen gameplay

Issue #14 started at `139317e018e17a72b0822d5d4f57b1bc3e8cbd7b`. The December 7, 2026 test used the qualified Japanese Steam build 16668702, Windows x64, Electron 44.10.1, the pinned GSM Yomitan 26.10.12.0 bundle with local JMdict, and the 512-file, 4096 MiB, 16-control recording configuration. The owner continued from their current save. [Assignment](https://github.com/KventinDorvardJP/project-shizuru/issues/14) · [Gameplay setup](../../README.md#1080p-fullscreen-gameplay)

## Display and interaction

The CS3 launcher wrote `ScreenMode=BORDERLESS` and a 1920 × 1080 resolution. The presenter acquired the unframed foreground HWND on a 1920 × 1080 monitor, the capture helper returned a full-client 1920 × 1080 crop, and OBS Display Capture showed Shizuru's separate desktop notice over the game. These observations establish a working native borderless workflow. True exclusive fullscreen was outside the tested setup. The tracker uses window geometry for admission and does not identify the DXGI presentation mode.

The main run observed 130 fresh occurrences, including 33 that published qualified native cells and 67 that published OCR cells. There were 84 occurrences with an explicit native failure, of which 63 also published OCR cells. Source counts can overlap. The game continued through focus loss and return, and presentation waited for fresh page captures after the viewport epoch changed. The clean idle view had no Shizuru panel or character outlines. Native failures produced a short notice. Synthetic tests exercise expiry, retirement, stale results, unsupported geometry and OCR arbitration. The game remained open after a clean overlay shutdown.

The hidden 1× Electron fixture exercised the 720p → 1080p → 720p surface resize, selection near the lower-right edge, notice and debug panel. A separate fixture used the real pinned Yomitan extension and JMdict with synthetic Japanese text. At 1920 × 1080, a selection at (1850, 1010) yielded a 400 × 250 popup at (1520, 743). A selection at (90, 80) yielded the same size at (90, 139). The 720p check at (1200, 660) placed the popup at (880, 393). Switching back to 1080p also yielded a result. The first live run captured native and OCR cells and notices. Its log contains no completed keyboard-triggered live lookup. Visible border and popup alignment, game-side arrow effects during lookup and a live fullscreen-to-framed transition still require an operator check. The #13 framed live results remain the 720p baseline. [720p baseline](cs3-ocr-fallback-validation.md)

## OBS

An isolated OBS Studio 33.0.3 session compared a Display Capture source on the game monitor and a Windows Graphics Capture Window Capture source on the CS3 HWND. Both returned 1920 × 1080 snapshots. During a native failure notice, the display frame showed the notice and had 98 exact pixels of the notice text color in the upper-right area. The game-only frame had zero. OBS was used locally and streaming and recording stayed off. Game Capture was outside this check. It captures the game's graphics output, while Shizuru owns a separate desktop window. [OBS Display Capture](https://obsproject.com/kb/display-capture-sources) · [Window Capture](https://obsproject.com/kb/window-capture-sources) · [Game Capture](https://obsproject.com/kb/game-capture-source)

## Retention and cost

- **Original pixels.** The first attachment retained 108 final specimens, including 98 failures and 10 controls. The offline reader verified 94 original BGRA crops by size and SHA-256. All 178 stored recognition alignments with eligible frame evidence reproduced. Of 1,391 OCR cell centers with a renderer comparison, 1,385 fell inside the compared renderer cell. This is a subset with recoverable renderer evidence. Pixel files totaled 391.2 MB compressed with a 4.27 MB median. Compressed metadata totaled 0.93 MB.
- **OCR.** The first run issued 201 requests. End-to-end job time had a 445 ms median and a 344–686 ms range. Successful readbacks had a 7.9 ms median and recognition had a 101 ms median. Seven completions were stale. These are wall-clock times for background work, including worker process startup in the end-to-end time.
- **Presentation.** The first run sent 165 full 1080p bitmaps of 8,294,400 bytes each. Mean scene-to-first-bitmap submission was 10.6 ms, with a 26.6 ms maximum. Mean pipe write completion was 4.4 ms, with a 49.9 ms maximum. This run mainly presented brief notices. These timers end before visible scanout and do not measure GPU frame pacing or continuous lookup interaction.
- **Writer.** The main run executed 495 background saves, with mean 48.1 ms and maximum 277.4 ms per save. Queue high-water was one. There were zero queue or agent transport drops, image-limit omissions or disk errors. The writer reported two OCR observations without a retained packet and completed shutdown. With 512 synthetic metadata/sidecar pairs, the median inventory time across 25 scans was 3.8 ms, versus 17.2 ms for the previous double enumeration and individual file queries. The 512-pair retention fixture also verifies failure-first pruning. A separate fixture verifies that sidecar bytes can trigger pruning even with room under the specimen count.

## Reproduce

Build the presenter and OCR helper and launch the documented gameplay configuration with `--log` for private timing and lookup diagnostics. Use fresh dialogue from the current save. During an OBS display or window-source check, keep CS3 foreground. After exiting Shizuru, run the specimen reader on metadata files from the resulting attachment. [Specimen commands and format](../specifications/cs3-native-specimens.md)

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -q
node --test "tests/*.test.cjs"
npm.cmd --prefix overlay run build:native
npm.cmd --prefix overlay run build:ocr
node tests/overlay-renderer.cjs
node tests/overlay-resize.cjs
```

## Live acceptance follow-up

The owner tested naturally available dialogue in the existing 1080p borderless session with keyboard input and with specimen collection disabled. On occurrence 1, the native mapper rejected the page's controls. OCR published 24 cells. The owner navigated the first row and into the next. The real Yomitan popup stayed inside the physical client, including a 400 × 250 popup clamped to x=1520 near the right edge on later dialogue. The log recorded scrolling from 0 to 48 pixels and back to 0 on another result, and repeated dismissal on Shift release.

The resize regression runs the production Electron main process and the offscreen renderer with fixture worker streams. It holds the surface at 1080p while a 720p scene waits for its bitmap. The original deadline called the application shutdown path. The corrected run reports presentation suppression after four seconds, keeps the application alive and sends a current 1080p bitmap once the fixture returns to that viewport. The separate renderer fixture still passes ordinary 720p → 1080p → 720p resizing. All 62 Python and 80 Node tests passed.

The owner changed display modes through the CS3 launcher while the corrected overlay kept running. Shizuru withdrew presentation on exit from the initial borderless game and attached to the new process in framed 1280 × 720. A fresh page produced actual Yomitan results. On another framed page, the owner navigated from cell 22 on the first row to cell 24 on the next row, moved back, then released Shift and cleared lookup. Two lookups on a later framed page used qualified native cells. After the second game restart, Shizuru reacquired the 1920 × 1080 borderless window. A fresh OCR page produced three real dictionary results and cleared on Shift release.

The restored borderless session also published 35 dismissal-bound native cells on a fresh occurrence. Keyboard navigation produced actual JMdict results. As the selection moved from cell 5 to cell 9, the popup's left edge moved from x=777 to x=907, with y=222 and a 400 × 250 footprint within the client. Up and Down scrolled the same popup through 48-pixel steps from the top to 240 pixels and back. Navigation reached the second row, where the popup moved to y=268. The same dialogue occurrence remained active through navigation and scrolling. Shift release cleared the selection before the owner advanced again.

The owner confirmed that the border and popup aligned in 1080p and that the arrow keys had no visible game-side effect during the tested dialogue. The keyboard observer polls Windows key state, so the game still receives those keys. Shizuru shut down with exit code 0 and the borderless game remained running.
