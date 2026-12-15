# Rewrite+ positioning at 125% Windows scaling

[Issue #57](https://github.com/KventinDorvardJP/project-shizuru/issues/57) · [Setup and troubleshooting](../../README.md#rewrite-display-scaling) · [Native layout and visibility](rewrite-positioning.md) · [Lookup](rewrite-yomitan.md)

**Result, 2026-12-15.** The laptop can use the ordinary Rewrite+ launcher at 125%. Windows displayed the game's 1280 × 720 client at 1600 × 900. The owner confirmed mapping and Yomitan. The usual external display was unavailable for this check. The 1:1 path and display changes have separate fixture evidence below.

Work started from [`6898014`](https://github.com/KventinDorvardJP/project-shizuru/commit/6898014d6dd5e9d1f456ae8564d3850e80122b95). The [implementation and tests at `41fef5f`](https://github.com/KventinDorvardJP/project-shizuru/commit/41fef5ff9b5ae76a7c241bdb8ef85109e436c7fd) include the rejection messages added after the owner-assisted runs. Those runs exercised the corrected presenter and projection before the diagnostic wording change. The normal and debug presets, English correspondence policy and game settings stayed unchanged.

## How the coordinates fit together

| Stage | Measurements and checks |
| --- | --- |
| [Siglus collector](../../shizuru/engines/siglus/rewrite/positioning.js) | The observed scene and viewport were both 1280 × 720 with offset (0, 0). The collector checks scene, extents, offset and HWND on entry and during collection. Its existing scene-to-game projection yields logical client cells. A visual wrap keeps the original body indices. |
| [Win32 presenter](../../overlay/native/Program.cs) | The presenter reads the physical client rectangle and desktop origin as per-monitor-v2 aware. For the same HWND it reads the client size in the [window's DPI context](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getwindowdpiawarenesscontext) and [restores its own thread context](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setthreaddpiawarenesscontext) immediately. A separate hidden 1 × 1 nonactivating window reports the current monitor DPI. Only one probe is retained and its monitor is checked on each measurement. |
| [Python host](../../shizuru/engines/siglus/rewrite/diagnostics.py) | The native HWND and entire viewport must match the logical client. The host verifies the original ordered cells before mapping their edges once to physical pixels. A renewal must match the original cells. Both the standalone bitmap and Electron use this same physical map. |
| [Electron](../../overlay/rewrite.cjs) and [input](../../overlay/native/RewriteInput.cs) | The offscreen renderer uses 1× pixels at the physical client size. Borders, indices, selection, Yomitan range and popup bounds share that space. The presenter subtracts the physical origin from desktop input and adds it when placing both layers. Wheel routing checks Shift, focus, the current popup rectangle and pixel opacity. The subtitle has its own top-center layer and cue. |

Previously the Win32 candidate and frame checks and Electron's shared viewport check admitted only the two original physical sizes. Python also required the physical dimensions to equal the native map. The new windowed case requires a 1280 × 720 logical client, a 1600 × 900 physical client within one monitor, an unaware or system-aware game window at 96 DPI and a monitor at 120 DPI. Both dimension ratios must agree with the DPI ratio. A native 1600 × 900, an offset viewport or inconsistent evidence remains ineligible. The existing 1280 × 720 and 1920 × 1080 1:1 paths retain their original cells. CS3 keeps its own size rules.

For each axis the host computes `ceil(edge × physical_extent / logical_extent)` with integer arithmetic. A cell spans its projected start up to, but excluding, the projected end. For example, logical x edges 240, 270 and 300 become 300, 338 and 375. The two widths are 38 and 37. Pixel 337 belongs to the first cell and 338 to the next. Mapping the last edge independently keeps the end of each row selectable. The text, lookup suffix and index never pass through a coordinate conversion.

Moving the window within a monitor moves both layers. Changes in focus, monitor, client size, DPI or measured context revoke the viewport epoch and require fresh dialogue. The tracker rechecks the view when accepting input and during presentation. The map deadline remains 300 ms including transport. The existing page permit protects against a late English bitmap, and stale lookup and translation results cannot restore a retired page.

## Laptop observations

Windows x64, one 1920 × 1080 display at 125%, verified Japanese Rewrite+ 1.1.101.0, CPython 3.12.10, Frida 17.30.1, .NET SDK 10.0.402, Node 24.22.2 and Electron 44.10.1. I launched the registered PowerShell alias with private redirection and a launcher-only interrupt, waited for `rewrite: ready` and audited the private logs. The owner controlled the game.

**P1 corrected during testing.** The first build withheld two submissions. In a minimal .NET process [GetScaleFactorForMonitor](https://learn.microsoft.com/en-us/windows/win32/api/shellscalingapi/nf-shellscalingapi-getscalefactorformonitor) returned success with 100% even before WinForms initialization. A separate Python probe reported 125%. The cause of the discrepancy remains undetermined. [GetDpiForWindow](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getdpiforwindow) on a per-monitor-aware window on that monitor returned 120, while the DPI-unaware game reported 96. The corrected presenter uses the separate window and checks both client measurements.

The same game window measured (49, 52) logical and (61, 65) physical at first, later (3, 26) and (4, 33). During debug play I measured both visible presenter layers at the latter physical origin, each 1600 × 900, matching the game. A separate held-page check verified the same HWND and full zero-offset engine extent.

| Check | Evidence |
| --- | --- |
| `shizuru -rewrite -debug` | Five fresh submissions, five maps, 110 cells. Page 5 wrapped at index 26. All three visible popup reports matched the captured suffix at the selected index. Four native retirements and one focus retirement. Page 1 returned an inferred English result. Pages 2–5 had no matching structure. |
| `shizuru -rewrite` | Eight submissions, six maps, 154 cells and three wraps. Eight visible popup reports matched their suffixes, including index 0. Focus loss retired page 5 and fresh page 6 mapped after return. The owner reported lookup and scrolling worked. No wheel event was logged. All six mapped submissions lacked matching English structure. |
| Standalone diagnostic with private count instrumentation | Four original submissions produced 47, 20, 32 and 21 cells. The first origin was (300, 700). The last cell of the 47-character page began at (1050, 753). The following continuation was withheld. |
| `shizuru -rewrite -nosubs` at `41fef5f` | Startup and clean detach with lookup enabled and no translation events. No fresh page was requested in this smoke check. |

The English provider used the private SQLite index. The owner reported unavailable English and did not confirm the on-screen candidate or cue. A successful provider result and aligned layer bounds cannot establish which text was visible. The extension emitted a startup warning about `chrome.tabs.create` while the local JMdict profile and lookup still worked. Each attached launcher session exited 0. The private probes detached and the game remained running.

### Continuation observed during the check

The owner reported a page that initially mapped and then lost selection when more text appeared. Normal p3–4 and p6–7 were two occurrences of the same sequence. The standalone observer counted 21 records before the second submission and 43 after it. The new 22 units matched the suffix exactly. At the completed wait, the first and second captured bodies matched offsets 0 and 21 in the 43 revealed records. Rows started at indices 0 and 26.

This is the [existing exclusion for a populated layout](rewrite-positioning.md#diagnostic-contract). The second submission invalidates the old occurrence before projection. Treating the 22-character suffix as a full map would break the index binding. The **P2 diagnostic gap** was corrected with an explicit `existing text in layout` message and a separate unsupported-viewport reason. The continuation still has no map. A new ordinary page can map again. English correspondence and multi-submission support are outside this change.

## Verification and remaining limits

The Release build had zero warnings or errors. The presenter fixture, 249 Python tests, 94 focused Node tests, launcher checks and seven hidden Electron runs passed. From the repository root with the [existing environment](../../README.md#building-and-running), run the following checks.

```powershell
dotnet build overlay/native -c Release --no-restore
dotnet run --file tests/rewrite-presenter.cs
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p 'test_*.py'
node --test --test-reporter=spec tests/rewrite.test.cjs tests/rewrite-positioning.test.cjs tests/rewrite-overlay.test.cjs tests/overlay.test.cjs tests/lookup.test.cjs tests/diagnostic-log.test.cjs tests/sen3-mouse.test.cjs
pwsh -NoProfile -File tests/shizuru-launcher.test.ps1
node tests/overlay-renderer.cjs
node tests/overlay-resize.cjs
node tests/overlay-subtitle-layers.cjs rewrite
node tests/overlay-subtitle-layers.cjs rewrite-only
node tests/overlay-subtitle-layers.cjs rewrite-no-subs
node tests/overlay-subtitle-layers.cjs p-prefix
node tests/overlay-subtitle-layers.cjs prefix-composition
```

- The [tracker fixture](../../tests/rewrite-presenter.cs) simulates monitor-only and DPI-only changes, delayed frames, offsets, pointer and wheel hits and misses, probe failure and recovery, and stale input. I separately called the Release tracker's measurement routine with hidden, captioned Windows clients on the laptop. It accepted a per-monitor-aware 1280 × 720 client at 1:1, rejected a per-monitor-aware 1600 × 900 client, accepted an unaware 1280 × 720 client displayed at 1600 × 900, then accepted 1:1 again.
- The [Electron fixture](../../tests/overlay-subtitle-layers.cjs) reuses the offscreen surfaces through a simulated 720p → 125% → 720p transition. It checks actual bitmap pixels, the selected suffix, DOM anchor, top-center English, amber cue and retirement. The [Python fixture](../../tests/test_rewrite_overlay.py) holds an English request across a viewport change and verifies that only the next page can receive its result.
- In a separate private gameplay replay with the real local Yomitan extension and simulated backend and pointer input, popups started at (300, 433) and (338, 487) on two rows. One simulated wheel step scrolled the entry from 0 to 48 pixels. The subtitle centered at x=800, top y=49.5 with an amber question mark. Invalidation and lease loss cleared the corresponding output.

The owner had only the laptop available. Live external 1280 × 720, a physical display switch and a complete visual check of both row ends, wrapped-row targeting and eligible English clearing remain unverified. The existing 1080p path has offline coverage only. To finish the display check when available, use the [same presets](../../README.md#rewrite-display-scaling) on each display. Watch the old page clear on the switch and check the next fully revealed ordinary page, including its first and last characters and any wrap. Check the wheel inside a long result with Shift held and a naturally eligible subtitle before and after focus loss.
