# Project Shizuru

Project Shizuru is a desktop application for Japanese-language immersion while playing PC games, particularly visual novels and the Kiseki (Trails) series.

Named after Shizuru from Rewrite, the project aims to integrate language assistance directly into the gaming experience.

## Project status

Shizuru captures Japanese dialogue from **Trails of Cold Steel III** and supports in-game Yomitan lookup and optional official English subtitles. For a configured 1080p installation, use [`shizuru -sen3` or `shizuru -sen3 -debug`](#everyday-powershell-launcher). See [setup](#building-and-running) for a new installation.

CS3 support varies by text surface. Active Voice has official English only. [In-battle monster descriptions](#in-battle-monster-descriptions) support lookup and English. Japanese lookup is available without English subtitles in the [Battle Notebook](#battle-notebook-monster-descriptions) and on [book and character profile pages](#books-and-character-profiles). Scene captions and title cards are outside the current scope. [Qualification evidence and limitations](STATUS.md)

For **Rewrite+**, [`shizuru -rewrite`](#everyday-powershell-launcher) combines [Shift-hover lookup](#rewrite-yomitan-lookup) with [official English subtitles](#rewrite-english-subtitles), including labelled candidates for evaluation. Use `shizuru -rewrite -nosubs` for dictionary lookup alone. Add `-ost` for [BGM cards and terminal announcements](#optional-rewrite-bgm-announcements) or `-ost-terminal` for terminal output alone. [Console capture](#rewrite-console-capture) and [native character borders](#rewrite-character-borders) also work independently.

## Planned features

- Trails in the Database (TITDB) fallback and optional independent machine translation.
- Passive reading statistics and dialogue history.
- Game library and game-specific configuration.
- Support for additional Japanese games.

## Initial target games

| Game | Status |
|---|---|
| 英雄伝説 閃の軌跡III (Trails of Cold Steel III) | Japanese Steam build 16668702. Maintenance follows observed gameplay needs. |
| Rewrite+ | Japanese PC build 1.1.101.0. [Console capture](#rewrite-console-capture), [native character borders](#rewrite-character-borders), [Yomitan](#rewrite-yomitan-lookup) and [local English](#rewrite-english-subtitles). |

## Background

Shizuru builds upon the experience and existing functionality of two applications:

- **[Rewrite Reader](https://github.com/KventinDorvardJP/rewrite-reader)** — Immersive in-game dictionary lookup and reading statistics.
- **[kiseki-texthooker](https://github.com/KventinDorvardJP/kiseki-texthooker)** — Japanese dialogue extraction, Yomitan integration and official English translation retrieval.

Shizuru aims to unify their functionality around independent game-specific capture while preserving proven components and algorithms. Both game adapters use Frida.

## Documentation

| Document | Description |
|---|---|
| [AGENTS.md](AGENTS.md) | Development instructions and working principles |
| [VISION.md](VISION.md) | Project vision and product requirements |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Architectural direction and technical decisions |
| [ROADMAP.md](ROADMAP.md) | Development phases and milestones |
| [STATUS.md](STATUS.md) | Current development progress |

## Technology and references

- [Frida](https://github.com/frida/frida)
- [Agent](https://github.com/0xDC00/agent)
- [Agent game scripts](https://github.com/0xDC00/scripts)
- [Yomitan](https://github.com/yomidevs/yomitan)
- [Trails in the Database](https://trailsinthedatabase.com/)
- [tomoyo](https://github.com/46daishi/tomoyo)

The current CS3 workflow uses Python and Frida for capture, Electron for the offscreen overlay and a Win32 presenter. See [the adapter layout](ARCHITECTURE.md#5-game-and-engine-adapters) for source locations and reuse decisions.

## Building and running

If the overlay is already set up, use the [PowerShell launcher](#everyday-powershell-launcher) from any directory for either game.

Both games use the same environment. With x64 CPython 3.12 installed, run these commands once from the repository root in PowerShell.

```powershell
py -3.12-64 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: --require-hashes -r requirements.txt
```

If the Python launcher is unavailable, use the full path to your x64 Python 3.12 executable for the first command.

### Rewrite+ console capture

```powershell
.\.venv\Scripts\python.exe -m shizuru --game rewrite
```

Use the Japanese PC Rewrite+ installation (`Rewrite_PLUS`). Start the game before or after the command. Leave only one `SiglusEngine.exe` running. Shizuru checks the [supported executable’s SHA-256](docs/investigations/rewrite-capture.md) before attaching. Harvest festa! uses the same filename and is unsupported. LunaTranslator, Agent and Rewrite Reader can stay closed.

Wait for `rewrite: ready`, then advance to a fresh page. A page already visible at attachment is not replayed. Read Japanese on standard output in UTF-8, with a blank line between events. Status and errors go to standard error. Press Ctrl+C to detach without closing the game. Rerun the command to reattach. After a normal game exit the host waits for a new instance. If setup fails, check the diagnostic and retry once the supported game is running.

The console works independently of positioning, Yomitan and subtitles. See [tested cases and limits](docs/investigations/rewrite-capture.md). Specimen collection remains specific to CS3.

### Rewrite+ character borders

For a visual check, install the x64 .NET 10 SDK with Windows Desktop support alongside the [Python environment](#building-and-running). Build the Win32 presenter once from the repository root, then run the diagnostic. This mode needs no Electron or dictionary setup.

```powershell
dotnet build overlay/native -c Release
.\.venv\Scripts\python.exe -m shizuru --game rewrite --indices
```

Use the Japanese build above with a **1280 × 720 game client** fully within one monitor. The same diagnostic works when [Windows scales that window to 1600 × 900](#rewrite-display-scaling). Wait for `rewrite: ready`, focus the game and advance to a fresh page. Let the text finish appearing. Check the first and last outlines and the start of each wrapped row. The numbers are zero-based Unicode code-point positions in the captured body. A visual wrap adds no character. The speaker label is separate.

The diagnostic is click-through. Advancing, hiding dialogue, opening Save or leaving the game clears the outlines. After returning to the game or restoring the window, advance to a fresh page. Press Ctrl+C to detach. Unsupported or incomplete layouts can still print in the console. See [native mapping evidence and limits](docs/investigations/rewrite-positioning.md).

### Rewrite+ Yomitan lookup

Use the verified [Japanese game and Python environment](#rewrite-console-capture) with a **1280 × 720 client** fully inside one monitor. Keep the current font and make sure the picture fills the client. No calibration, OCR or separate reader process is needed.

1. Install x64 Node.js 22.12 or later and the x64 .NET 10 SDK with Windows Desktop support. For a new overlay installation run `npm.cmd --prefix overlay ci` from the repository root.
2. **Build the presenter** with `npm.cmd --prefix overlay run build:native`. Rebuild once when upgrading from before [#57](https://github.com/KventinDorvardJP/project-shizuru/issues/57) for display scaling support.
3. Use the [GSM Yomitan bundle and dictionary setup](#in-game-yomitan-lookup). An existing Shizuru dictionary works for both games. Close settings before playing.

With the [PowerShell alias](#everyday-powershell-launcher), run `shizuru -rewrite -nosubs` for lookup alone or add `-debug` for borders, zero-based indices and page status. Both save a private log. To run lookup alone without logging, use one of these commands from the repository root.

```powershell
npm.cmd --prefix overlay start -- --game rewrite --full-client --yomitan --gameplay
npm.cmd --prefix overlay start -- --game rewrite --full-client --yomitan --indices
```

Wait for `rewrite: ready`, focus the game and advance to a **fresh page**. Let the text finish appearing.

- Hold **Shift** and rest the game cursor over a character. A yellow border marks the selection. A dictionary match opens Yomitan.
- Keep Shift held to move between words or rows. A visual wrap or indent adds no characters. The game uses the arrow keys to move its cursor. Shizuru leaves those keys to Rewrite+.
- Move onto the entry while holding Shift and use the **mouse wheel** to scroll. Away from the popup the wheel goes to the game. Clicks still reach the game, even over the popup.
- Release **Shift** to dismiss. Advance to a new page after hiding the text, opening Save, switching away or changing the viewport. Press **Ctrl+C** in the terminal to detach.

Lookup needs a [complete, eligible native map](docs/investigations/rewrite-positioning.md) for an ordinary horizontal body of 1–128 BMP characters. The speaker is separate. The [owner confirmed lookup on wrapped dialogue](https://github.com/KventinDorvardJP/project-shizuru/issues/50#issuecomment-7700257954). See [lookup qualification and limits](docs/investigations/rewrite-yomitan.md).

If the game keeps the first part of a page and **adds more text after an advance**, the previous map clears. The diagnostic reports `existing text in layout`. Lookup and subtitles resume on a fresh eligible page. An ordinary line wrap within one submission still works.

Unsupported pages can still print in the terminal. If lookup is unavailable, check the bundle location, Japanese scanning and enabled dictionaries in `--yomitan-settings`. The [Python diagnostic](#rewrite-character-borders) also works without Yomitan.

### Rewrite+ display scaling

Keep the game at **1280 × 720** with its picture filling the window. Use the same `shizuru -rewrite` command on the laptop at **125%** and on the usual external display. No Windows scaling, game compatibility, profile or launcher changes are needed. Shizuru checks the foreground window and uses its measured client size.

| Game client | Physical client | Expected behavior |
| --- | --- | --- |
| 1280 × 720 | 1280 × 720 | Original one-to-one positioning. |
| 1280 × 720 | 1600 × 900 | Windows scales the window from 96 to 120 DPI. Shizuru maps borders and lookup to the displayed pixels. |

When switching displays, keep the entire client on one monitor. Refocus the game, then advance to a **fresh page** after the window settles. The old page, popup and subtitle clear when the monitor, DPI, client size or focus changes. Moving the window within one monitor keeps the current page eligible.

If nothing appears, run `shizuru -rewrite -debug` and check the terminal after `rewrite: ready`. Look for `viewport windowed`, the physical and logical sizes, and the window and monitor DPI. On the 125% laptop expect `physical 1600x900, logical 1280x720, DPI window 96, monitor 120`. If measurements are missing, stop Shizuru and rebuild the presenter. For an unavailable or mismatched viewport, check that a single monitor contains the full game client and the game is showing ordinary dialogue. Native 1600 × 900, letterboxed and unconfirmed layouts are withheld. The existing 1920 × 1080 path has offline evidence only. [Measurements and limits](docs/investigations/rewrite-dpi.md)

### Rewrite+ English subtitles

Use the same 720p game, Python environment, Electron and rebuilt presenter as for [lookup](#rewrite-yomitan-lookup). For subtitles, check that the supported Japanese `Scene.pck` and the official English **`SceneEN.pck`** are already beside the Japanese executable. See [supported files and provider limits](docs/specifications/rewrite-official-english.md). Shizuru reads both archives locally. The English game and the standalone preview can stay closed.

Install the optional pinned reader once from the repository root. Launching Shizuru never installs it.

```powershell
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: --require-hashes -r requirements-rewrite.txt
npm.cmd --prefix overlay run build:native
```

**Prepare the private index once** for faster first lookup and the additional voiced candidates. Run this at the repository root with Shizuru stopped, under the Windows account you use to play. Substitute the folder containing the supported Japanese executable. Repeat after an incompatible generator change or to replace a damaged index.

```powershell
.\.venv\Scripts\python.exe -m shizuru.engines.siglus.rewrite.english_index build 'C:\Games\Key\Rewrite_PLUS'
```

Shizuru uses `.local/rewrite/english.sqlite` automatically. Keep it private and build it yourself. It holds correspondence metadata. Both paths still read the original literals. If the index is absent, stale or unreadable, the [#52 reader](docs/specifications/rewrite-official-english.md#lookup-and-fallback) computes the match on demand. A rejected correspondence stays withheld. [Reviewed corrections](docs/specifications/rewrite-official-english.md#reviewed-corrections) live separately and survive regeneration. `-nosubs` skips the entire English path.

Run `shizuru -rewrite` for the combined session. Wait for `rewrite: ready`, focus the game and advance to fresh dialogue. Let the Japanese finish appearing. The first English lookup in a scene can take a few seconds. The top-center subtitle stays independent of Shift and the popup. Advancing, hiding dialogue, opening Save or leaving the game retires the page. After returning, advance again.

The presets explicitly select **record-candidate** evaluation. A small amber **?** marks an uncertain candidate. Use `-debug` to see its page and method in the status panel.

- **RECORD ONLY** links one English literal by a unique voice and matching speaker after an unresolved script call.
- **NARRATION** links one unvoiced literal after one of two matching helper calls, with matching surrounding script structure and a single following wait.
- **VOICED CANDIDATE** uses the private index for a unique matching voice between two strict results. Both scripts have the same intervening instructions and wait structure despite differences in source line spacing.
- **INFERRED POSITION** relies on position within matching script structure and passes the script boundary checks.

Strict mode withholds the first three cases. Even a matching script wait cannot establish English window pagination. A candidate can include more or less than the English game would show. No adjacent records are added.

For strict mode with lookup, or strict subtitles alone without Yomitan, run either command below. Replace `--gameplay` with `--indices` for diagnostics. Add `--rewrite-policy record-candidate` to either command to include the limited evaluation cases.

```powershell
npm.cmd --prefix overlay start -- --game rewrite --full-client --yomitan --gameplay --official-english
npm.cmd --prefix overlay start -- --game rewrite --full-client --gameplay --official-english
```

If a file or the reader is missing or incompatible, check the terminal message, correct the setup and restart Shizuru. Japanese capture and configured dictionary lookup continue independently. A page without a complete native map or supported correspondence gets no English literal. The [standalone #51 preview](docs/investigations/rewrite-english/PREVIEW.md) remains a separate research tool.

If neither borders nor English appear in `-debug`, check the [display measurements](#rewrite-display-scaling). English still requires an eligible new Japanese page and a qualifying English result.

### Cold Steel III console capture

The default is `sen3`. You can also select it explicitly with `--game sen3`.

```powershell
.\.venv\Scripts\python.exe -m shizuru
```

Start the Japanese Steam executable `ed8_3_PC_JP.exe` for app 991270, build 16668702, version 1.0.7. Keep Agent closed. Wait for the ready message and start a fresh conversation. Japanese dialogue goes to standard output in UTF-8. The terminal separates textboxes with a blank line and prints diagnostics to standard error.

Press Ctrl+C to detach. Run the same command again to reattach to the running game. If the game exits normally while capture is running, Shizuru waits for a new instance. An unsupported executable, multiple Japanese instances or a failed hook check stops capture with a diagnostic.

CS3 capture can attach a verified Japanese script file, instruction offset and page byte span to a displayed occurrence. Use `--native-positioning` to inspect this optional metadata. [CS3 execution identity contract](docs/specifications/cs3-script-identity.md)

In a multi-page ChrTalk popup, CS3 can inspect later pages while it lays out the current page. When Shizuru recognizes that walk, it keeps the current page available and starts the next page's lookup and subtitle work on [verified entry](docs/specifications/cs3-positioning-contract.md#ordinary-continuation-timing). A page still needs a valid binding for Shift lookup and usable placement evidence for Auto subtitles.

Plain continuations and [additional popup commands](docs/investigations/cs3-popup-geometry/README.md) can now supply measured positions when one draw accounts for every row. Indices still refer to the captured Japanese, so the first visible character can have a nonzero index. Hold Shift on a bound page to use lookup, including OCR fallback when native positions are unavailable.

For [supported item notices](docs/investigations/cs3-item-notices/README.md), the console and overlay insert the game's current Japanese item name before each literal suffix. The icon has no character index. A changed selection retires the old lookup. Shizuru withholds the notice if it cannot verify the substitution. The recipe notice was tested live. The three-row reward has recorded draw evidence and the changing chest selection has modeled evidence.

Text capture omits the verified leading `#E[I]` expression, line-leading `#4S` size command and inline `#18W` and `#1000W` waits. Japanese literals such as `㈱` and authored line breaks are preserved. Of these cleanups, only a single leading `#4S` in an [admitted popup composition](docs/investigations/cs3-native-recovery/README.md) can qualify for measured lookup. A size token after K stays in capture. The overlay skips retained command characters and reports positions in the captured text. [Capture rules](docs/investigations/cs3-control-family-coverage.md#verified-text-projection-checkpoint-c3)

The console entry point remains `.\.venv\Scripts\python.exe -m shizuru`. For CS3 diagnostics, the existing `-m shizuru.sen3_localization`, `-m shizuru.sen3_sample` and `-m shizuru.sen3_specimen_replay` commands forward to the [CS3 package](shizuru/engines/phyre/sen3/). The [documented reader imports](docs/specifications/cs3-local-official-english.md#python-contract) still work. Use the new package paths for other direct imports.

Run the host tests with the project Python and both sets of decoder fixtures with Node.js.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
node --test tests/sen3.test.cjs tests/rewrite.test.cjs
```

See [STATUS.md](STATUS.md) for validation coverage. The CS3 adapter includes its [MIT notice](licenses/agent-scripts-MIT.txt).

### Local CS3 official English lookup

Prepare a metadata-only index for the supported Steam installation, then use a qualified Japanese page identity to retrieve its official English page. The [setup and Python contract](docs/specifications/cs3-local-official-english.md) include the decoder build and a local diagnostic command.

### Automatic native positioning diagnostic

Run this on the same supported Japanese build and start a fresh conversation after the ready message. At the 4/23 field exercise camp, fully reveal Jessica’s first textbox and hold it for about seven seconds. Advance to the second page, then repeat the conversation to see separate page IDs for the identical first page.

```powershell
.\.venv\Scripts\python.exe -m shizuru --native-positioning
```

The capture command still writes dialogue to stdout. Stderr includes JSON lines with a session ID, page ID, decoded text, state, and any native cells. Indices are zero-based Unicode code points. Authored newlines have no cells. A bound textbox can invalidate on native close or reset. Honor invalidation and session end, and treat positive visibility as unverified. The diagnostic requires fully revealed, exact body runs. Dismissal-bound ordinary pages and the verified separator forms can use measured advances. The verified ruby forms below retain their own run-role and segment checks. See [the original live checks and limits](docs/investigations/cs3-native-character-positioning.md#automatic-association-issue-5).

### Shadow native positioning

Add `--shadow-native` for bounded diagnostics on additional authored CS3 dialogue forms. The direct diagnostic prints one `position-shadow` decision per occurrence, with rejection counts, observation time and candidate geometry when available. The overlay emits the decision and cell count to the terminal and the optional diagnostic log. Qualified cells drive the outlines and Yomitan.

```powershell
.\.venv\Scripts\python.exe -m shizuru --native-positioning --shadow-native
npm.cmd --prefix overlay start -- --full-client --shadow-native --log=failed
```

The overlay requires a rebuilt native presenter after updating to issue #11. [Positioning contract](docs/specifications/cs3-positioning-contract.md) · [Replay results and supported forms](docs/investigations/cs3-shadow-mapper-validation.md)

### Automatic native failure specimens

Enable the private recorder before playing. It captures prepared source, timed parser and draw samples, and positioning decisions. In the CS3 overlay, hold **Left Ctrl** to see [native mapping, official English and subtitle placement failures](docs/specifications/cs3-native-specimens.md#session-and-pending). Recording continues when you release the key. `--shadow-native` adds shadow mapper decisions for inspection.

```powershell
.\.venv\Scripts\python.exe -m shizuru --native-positioning --specimens
npm.cmd --prefix overlay run build:native
npm.cmd --prefix overlay start -- --full-client --yomitan --specimens
```

The rolling store at `.local/cs3-specimens/` defaults to 24 records and 16 MiB with up to four successful comparisons. Set `SHIZURU_SPECIMEN_FILES`, `SHIZURU_SPECIMEN_MIB` or `SHIZURU_SPECIMEN_CONTROLS` before a direct launch to change the limits. Private [session archives](docs/specifications/cs3-native-specimens.md#archives-and-recovery) at `.local/cs3-collection/archives/` are separate and grow with play. They can contain original dialogue, native memory excerpts, logs and game images. Keep these directories local. The native console command saves diagnostic packets without contributing to overlay failure counts.

Add `--ocr` to an overlay launch with `--specimens` to save the first eligible game-window frame for an occurrence, even when localization fails. The resulting private `.bgra.gz` sidecars share a 64 MiB default retention budget with their metadata. The offline reader can extract verified original pixels with `--extract-bgra`. [Build the OCR helper](#optional-cs3-ocr-fallback) · [Specimen format and replay](docs/specifications/cs3-native-specimens.md#version-2-with-ocr)

After detaching, inspect a specimen or recompute literal source spans and native advances from its raw operands. The reader's default output omits the original dialogue. `--raw` prints the complete private payload.

```powershell
$specimen = Get-ChildItem .local/cs3-specimens -Filter '*.json.gz' | Sort-Object LastWriteTime -Descending | Select-Object -First 1
.\.venv\Scripts\python.exe -m shizuru.sen3_specimen_replay --replay $specimen.FullName
```

[Specimen format, limits and validation](docs/specifications/cs3-native-specimens.md) · [Issue #12](https://github.com/KventinDorvardJP/project-shizuru/issues/12)

### Live diagnostic character boundaries

Set up the same x64 Python 3.12 venv and Frida 17.30.1 as above. Install x64 Node.js 22.12 or later and the x64 .NET 10 SDK with Windows Desktop support. The npm lockfile pins Electron 44.10.1. From the repository root in an interactive Windows terminal:

```powershell
npm.cmd --prefix overlay ci
npm.cmd --prefix overlay run build:native
npm.cmd --prefix overlay start -- --full-client --indices
```

Use the qualified Japanese Steam game with a framed 1280 × 720 or 1920 × 1080 **client** fully inside one monitor, or use the native 1920 × 1080 Fullscreen mode described below. Pass `--full-client` if the game content fills that client without bars. Win32 measures the client rectangle. The overlay waits for a fresh captured page after the game window is detected. Keep other capture frontends closed during the check so Shizuru owns the capture session.

Cyan outlines and a compact status panel are on by default. `--indices` adds zero-based decoded code-point indices. `--no-status` and `--no-boundaries` turn off their respective displays. Dialogue still prints in the terminal. The panel shows the backend outcome, visits and dismissal binding for each session and page. Terminal `active-page` JSON includes `detail` or `reason` when supplied. An omitted `visits` or `dismissal_bound` field means the backend did not report it. A visit count of zero is explicit. Console-only capture still writes dialogue to stdout. The overlay logs presentation suppression separately and labels native visibility as unverified.

At the 4/23 field exercise camp, fully reveal Jessica’s first multiline textbox and hold it for about seven seconds. Expect 33 outlines when the sample binds, with index gaps at the two authored newlines. Advance to her second page and hold it fully revealed. The two captured lines begin with `その、お目にかかれて`. Expect 18 bound cells, with index 10 skipped at the authored newline. Dismiss the second page and check for `native-close` and cleared outlines without another capture. Reopen the conversation and check for fresh page IDs.

The second page uses the exact leading combination `#E_2#M_A#B_0`. Geometry for that form requires a preceding `0x03` consumed in the same prepared buffer and agreement between the qualified parser cursor and the verified textbox source. Ordinary pages and this form still require one exact body run per authored line and consistent, finite positive advances. When measured vectors are nonuniform, the terminal includes them in `native_lines`. [Control compatibility evidence](docs/investigations/cs3-dialogue-control-compatibility.md)

Fully reveal Michael’s three camp pages in order and hold each for about seven seconds. Expect 20, 24 and 21 bound body cells. The middle page uses measured advances for the exact `#E_0#M_0#B_0` form. The first and final pages use the verified ruby forms, with `#k` and one `#6R…#` at the exact start or `#E_6#M_0#B_0` and one `#4R…#` after a verified separator. Ruby glyphs receive no cells. Compare the body outlines on either side of the split, then advance or dismiss and check that the old cells clear.

For the new presentation policies, replay Randolph’s and Sandy’s second camp pages and the first spoken Hamel page after the green narration. Hold each fully revealed for about seven seconds. Expect 29, 26 and 19 dismissal-bound cells. The terminal reports the `presentation` family and entry and the measured `native_lines`. The two camp forms use a verified separator. Hamel’s `#3K` uses the exact start. Each new policy requires the authored `0x02` boundary and exact ordinary body runs. Check the newline gaps and dismiss each textbox to verify clearance. [Presentation policies and replay](docs/investigations/cs3-control-family-coverage.md#production-replay-checkpoint-c2)

For measured results, `native_lines` records raw origins, heights and advance vectors. Ruby results also record run roles and `ruby_boundary` with the preceding cell’s raw and corrected right edges. The correction applies only where the next run starts at the verified integer accumulation of the preceding run’s measured width. Other ruby layouts, wrapping and general segmented text remain unsupported. [Role and boundary evidence](docs/investigations/cs3-ruby-segmented-body.md#c1-follow-up--live-role-and-join-verification)

For a voiced example, replay the Hamel cutscene and fully reveal and hold the two consecutive identical voiced pages, the next voiced line and the later two-page exchange. Check for 10, 10, 11, 26 and 11 body cells, separate page IDs for the identical text, a gap at the authored newline in the 26-cell result, and cleared outlines on advance and native close. The terminal reports `voice_entry` as `exact-start` or `separator` and prints the measured `native_lines`. This path requires a single leading `0x11` with a nonzero little-endian voice key, two zero high bytes and an ordinary body ending at `0x02`. The bound textbox and full prepared bytes must still match at publication. Voice metadata has no body indices. [Replay targets and source evidence](docs/investigations/cs3-control-family-coverage.md#isolated-replay)

For the verified trailing empty row, replay Lecter’s April 23 camp conversation and hold Rean’s first reply fully revealed. Expect 11 bound cells at indices 0–10 and an unmarked trailing newline at index 11. The terminal reports `trailing_empty_line` and retains the newline in capture. This path requires an exact-start `#k` page with a single nonempty authored row and the binary ending `01 02`. [Replay steps and measurements](docs/investigations/cs3-authored-empty-lines.md#production-overlay-checkpoint-d2)

Move the game window within the same monitor and check alignment again. After Alt+Tab, minimize/restore, a monitor or DPI change, or a change of client size or window mode, open a fresh page to resume outlines. An unconfirmed full-client setting, unsupported size or client outside one monitor suppresses outlines. The terminal reports the viewport reason. Press Ctrl+C in the terminal to shut down. Game exit clears the display and capture waits for the game to restart.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
node --test tests/*.test.cjs
pwsh -NoProfile -File tests/shizuru-launcher.test.ps1
node tests/overlay-renderer.cjs
node tests/overlay-subtitle-layers.cjs
node tests/overlay-subtitle-layers.cjs prefix-composition
node tests/overlay-subtitle-layers.cjs collection
node tests/overlay-subtitle-layers.cjs collection-gameplay
node tests/overlay-subtitle-layers.cjs collection-no-subs
node tests/overlay-subtitle-layers.cjs collection-gameplay-no-subs
node tests/overlay-resize.cjs
dotnet run --file tests/rewrite-presenter.cs
```

The Electron checks use hidden windows in an interactive Windows session. The native presenter fixture simulates input and game windows. The launcher regression uses a temporary npm stub. Some Node tests require [private archive inputs](docs/investigations/cs3-native-recovery/README.md#reproduction-and-review) and skip when those inputs are absent.

See [overlay validation and limitations](STATUS.md#live-diagnostic-overlay-issue-6) and [code provenance](licenses/overlay-provenance.md).

### In-game Yomitan lookup

Use the overlay setup above with either supported client size. Shizuru loads the existing, Electron-compatible **Yomitan for GSM Overlay 26.10.12.0** from the sibling Rewrite Reader checkout at `../rewrite-reader/.local/gsm/GSM_Overlay/yomitan`. The tested GameSentenceMiner revision is `bb62e5b799ce0b02662d3b92964bc6d784916945`. Set the `SHIZURU_YOMITAN_DIR` environment variable for a different local location of that bundle. [Pinned bundle and license](https://github.com/bpwhelan/GameSentenceMiner/tree/bb62e5b799ce0b02662d3b92964bc6d784916945/GSM_Overlay/yomitan)

Open isolated settings and import and enable a local Japanese Yomitan dictionary. The `--import-dictionary` option loads an existing ZIP into an empty Shizuru profile. JMdict English is the trial dictionary.

```powershell
npm.cmd --prefix overlay start -- --yomitan-settings
npm.cmd --prefix overlay start -- --yomitan-settings --import-dictionary "../rewrite-reader/.local/JMdict_english.zip"
```

Either command opens the same settings. Confirm Japanese scanning and the dictionary are enabled, then close settings. The persistent partition is `.local/overlay-electron/Partitions/shizuru-yomitan`. The trial loads a local extension and blocks HTTP and HTTPS in that partition. Launch from an interactive Windows account whose Electron sandbox can read the installed runtime. Settings can still work when Electron reports unsupported `contextMenus` or `tabs.create` APIs.

```powershell
npm.cmd --prefix overlay start -- --full-client --yomitan --indices --log
```

Focus CS3 and open a fresh supported page after capture is ready. Fully reveal it and wait for the outlines. Hold **Shift** to select the first native cell. **Left/Right** move in reading order across authored lines and stop at the endpoints. **Up/Down** scroll a visible result and repeat when held. Release **Shift** to dismiss. Page replacement, native close/reset, loss of focus and viewport suppression clear the selection. After returning to the game or restoring the viewport, start a fresh page. Geometry, selection and popup share the click-through Win32 presenter.

The input observer polls Shift and the arrows only when lookup can activate. These keys still reach the game and taps shorter than the polling interval may be missed. The trial uses the existing geometry admission rules and positive native visibility remains unverified. If Yomitan or its dictionary data is unavailable, the launcher prints the cause and continues with diagnostics. See [the issue #9 trial record](docs/investigations/cs3-yomitan-feasibility.md) for replay results and limitations.

### Books and character profiles

With [Yomitan configured](#in-game-yomitan-lookup), use the existing `--yomitan` option. The following command enables diagnostic outlines, captured character indices, mouse lookup and [hybrid OCR](#opt-in-hybrid-ocr-trial) on Japanese Steam build 16668702 in 1920 × 1080 borderless mode.

```powershell
npm.cmd --prefix overlay start -- --full-client --indices --yomitan --mouse-lookup --hybrid-ocr --log
```

Wait for `sen3: ready` and the `book-hook` and `profile-hook` reports. Focus CS3 and choose an entry inside a notebook category. A category preview alone does not activate lookup.

- **Books.** Select a book and turn pages normally. A separately drawn title has its own indices and lookup text. Go back or reopen the book to look up a page again.
- **Character profiles.** Select a character. The name, title, main description and each visible unlocked heading and description are separate dictionary targets. Let scrolling finish before targeting an entry. Locked details stay unavailable.

Hold **Shift** and point at a character. With the mouse still, **Left/Right** step through the available characters in reading order. A query stops at the end of its block. Keys still reach CS3. Release **Shift** to dismiss the popup. After switching away from the game or changing viewport, select a fresh entry or page.

The status panel shows the session and Book or Profile occurrence. When reporting a miss, include those IDs, the affected text block and its character index. The same index can appear in several blocks. Native measurement takes priority. If a bound block lacks geometry, keep **Shift** held for OCR. Unmatched characters may have no outline.

Both surfaces are dictionary-only. No English index is required for them. The usual official English options still apply to other supported surfaces. [Evidence and limits](docs/investigations/cs3-reading/README.md) · [Positioning contract](docs/specifications/cs3-positioning-contract.md#books-and-character-profiles)

### Quest lookup and official names

On Japanese Steam build 16668702, start Shizuru before opening a quest. For **1920 × 1080 borderless** with [Yomitan](#in-game-yomitan-lookup), the current native presenter and [official English](#official-english-subtitles), run the following from the repository root. Use the path to your own prepared dialogue index.

```powershell
npm.cmd --prefix overlay start -- --full-client --indices --yomitan --mouse-lookup --hybrid-ocr --official-english --official-index .local/i42/reading.json.gz --log
```

Wait for `sen3: ready` and the `quest-hook` ready report. With **Shift** held, point at a character or use **Left/Right** to move through the visible text. Each dictionary query stays within its own block.

| View | Japanese lookup with `--yomitan` | One top-center name with `--official-english` |
| --- | --- | --- |
| Teacher’s Notebook → クエスト | On the right page, the 件名 value, visible 内容 and unlocked progress bullets. Let scrolling finish first. | Selected quest |
| Envelope | Every visible name, including unhighlighted rows | Highlighted quest, even when looking up a different row |
| Open request | The 件名 value and request text, including lines after gaps. The envelope names remain separate targets. | Open quest. Back restores the highlighted name. |

The two options work independently. Releasing Shift closes the popup and leaves the quest name visible. Official names come from the installed quest tables and need no index rebuild. The dialogue placement setting does not move them. An uncertain match suppresses English while Japanese lookup remains available. Prose, progress, labels, badges, rewards and the left navigation list receive no English.

Quest lookup uses native positions only. Blank lines keep their character offsets without adding targets. Hidden, locked or unverified text stays unavailable. After switching away or changing the display, make a fresh selection. For a miss, report the session and Quest number from the status panel, the field and the character index. [Lookup details](docs/specifications/cs3-positioning-contract.md#quests) · [Official names](docs/specifications/cs3-local-official-english.md#quest-names)

### Vantage Masters selected card

On Japanese Steam CS3 build 16668702, use **1920 × 1080 borderless**. Select a card in a match and leave the normal full-size preview open on the right. Keep gamepad **X** released. Shizuru reads the printed effect bodies in that preview. The opening hand, small board cards, deck and enlarged panel are outside this feature.

Use the existing [Yomitan setup](#in-game-yomitan-lookup) and [official English options](#official-english-subtitles). For example, from the repository root with the prepared custom dialogue index, run

```powershell
npm.cmd --prefix overlay start -- --full-client --indices --yomitan --mouse-lookup --hybrid-ocr --official-english --official-index .local/i42/reading.json.gz --log
```

Wait for `sen3: ready` and the `vm-hook` ready report. If the preview was already open when Shizuru attached, select a card again. Hold **Shift** and point at the Japanese body text. With the mouse still, **Left/Right** step through eligible characters. Queries can cross a printed line break within one effect. Headings, colored costs, stats and icons have no targets. The boxes are estimated from audited print. No OCR runs on the strip. A character can be selected even if the dictionary has no entry.

With `--official-english`, the original English strip appears below the preview. It stays when you release Shift and yields to a popup that would overlap it. Omit `--official-english` and `--official-index` for lookup alone. English alone needs neither Yomitan nor OCR. Both paths prepare from installed files in memory. There is no VM index to build.

With `--indices`, the guide below the card shows **B0** for the skill and **B1** for the ability. Magic cards have one effect, **B0**. Wrapped lines repeat the block label. The numbers count Japanese character positions from zero within each block. A line break takes a position without a box, so the numbers can skip. Yellow marks the current lookup.

To report a problem, note the session, **VM occurrence**, **card key**, block and highlighted index. A revisit can show the same key with a new occurrence number. [Installed checks and coverage](docs/investigations/cs3-vm-preview/README.md) · [Positioning](docs/specifications/cs3-positioning-contract.md#vantage-masters) · [English](docs/specifications/cs3-local-official-english.md#vantage-masters)

### In-battle monster descriptions

Open a monster's **full-screen information panel during battle**. Shizuru reads the Japanese description in the bottom-left box. With `--yomitan` it maps the characters for dictionary lookup. With `--official-english` the corresponding installed English appears at **top center**, even with Auto or Bottom selected for dialogue. Either option works independently. No new index is needed.

For the tested Japanese Steam build 16668702 at 1920 × 1080 borderless, follow the [Yomitan](#in-game-yomitan-lookup), [hybrid OCR](#opt-in-hybrid-ocr-trial) and [official English](#official-english-subtitles) setup. The qualification run used the existing local dialogue index at the path below. Use your own index path if it differs.

```powershell
npm.cmd --prefix overlay start -- --full-client --indices --yomitan --mouse-lookup --hybrid-ocr --official-english --official-index .local/i42/reading.json.gz --log
```

Wait for `sen3: ready`, focus CS3 and open a fresh panel. Hold **Shift** and hover a character, or leave the pointer still and use **Left/Right**. Input still reaches the game. If native positions are unavailable, keep holding Shift for OCR. It can miss words or rows. Releasing Shift dismisses the dictionary while the English stays visible. Close and reopen the panel after a focus or display change.

Manual openings and immediate Battle Scope reveals are supported. Only a visible description on a directly identified target qualifies. Hidden placeholders, monster names, stats, rewards, resistances and other battle text are excluded. [Qualification and limits](docs/investigations/cs3-battle-panel/README.md)

### Battle Notebook monster descriptions

On Japanese Steam build 16668702, use **1920 × 1080 borderless** with [Yomitan set up](#in-game-yomitan-lookup). The existing `--yomitan` option includes the Battle Notebook (戦闘ノート). For mouse lookup, [hybrid OCR](#opt-in-hybrid-ocr-trial) and diagnostic outlines, run this from the repository root.

```powershell
npm.cmd --prefix overlay start -- --full-client --indices --yomitan --mouse-lookup --hybrid-ocr --log
```

Wait for `sen3: ready`, focus CS3 and **select a monster inside a category**. An unlocked description gets character outlines when the game supplies a complete mapping. Hold **Shift** and hover a character. With the mouse still, **Left/Right** step through the mapped characters. If outlines are missing, keep holding Shift for OCR. It can locate only part of a description. Release Shift to dismiss the popup. Input still reaches the game.

Changing monsters, returning to the category list or leaving the notebook clears the old lookup. After a focus or display change, select a monster again. The status panel identifies the session and notebook occurrence. Character numbers include the original line breaks, which have no box. The category preview, hidden descriptions, names, statistics and other menus have no lookup. Notebook descriptions generate no English requests or subtitles, even with `--official-english`. [Qualification and limits](docs/investigations/cs3-battle-notebook/README.md)

### Optional Shift-held mouse lookup

Use the qualified Japanese Steam build 16668702 in **1920 × 1080 borderless** mode. Build the current native presenter with `npm.cmd --prefix overlay run build:native` and set up the Yomitan profile above. Add `--mouse-lookup` to the normal lookup launch. `--hybrid-ocr` and official English can be enabled in the same launch.

```powershell
npm.cmd --prefix overlay start -- --full-client --indices --yomitan --mouse-lookup --hybrid-ocr --official-english --log
```

Hold **Shift** and pause the cross over a Japanese character. Where dictionary OCR is available, keep holding Shift while it runs. **As soon as the entry appears, roll the wheel anywhere in the CS3 window.** You can leave the pointer on the character or move onto the popup. Scrolling keeps the same word selected, even at the top and bottom of the article. With no visible entry the wheel goes to CS3. Clicks and mouse movement still reach the game, even over the popup.

With the mouse still, use **Left/Right** for reading order and **Up/Down** to scroll a visible popup. Release **Shift** to dismiss and restore normal wheel input. After a focus or viewport change, open a fresh page or make a new selection. Camera-active dialogue and choices remain unqualified. Omit `--mouse-lookup` for keyboard-only lookup. If mouse setup fails, the terminal reports the cause and keyboard lookup and capture continue. [Mouse lookup contract](docs/specifications/cs3-positioning-contract.md#opt-in-mouse-lookup)

### Optional CS3 OCR fallback

Install the Japanese Windows OCR language capability and Visual Studio C++ Build Tools with a Windows SDK that includes C++/WinRT. The helper was built with SDK 10.0.26100.0. Build both Windows components and launch the opt-in fallback from the repository root.

```powershell
npm.cmd --prefix overlay run build:native
npm.cmd --prefix overlay run build:ocr
npm.cmd --prefix overlay start -- --full-client --yomitan --ocr
```

Open fresh dialogue in a supported client and hold **Shift** on a revealed page. Shizuru can scan the game window while native sampling is pending, and a later qualified native result takes priority. **Left/Right** steps through the localized native characters in reading order. Gaps can remain where OCR cannot reliably identify individual characters. Character selection and JMdict use the captured Japanese. Release **Shift** to dismiss the popup. After focus or viewport changes, start a fresh page.

Add `--specimens` to capture private evidence automatically, including early or unsuccessful recognition and a few native controls. For diagnostics without Yomitan, use `--full-client --ocr --specimens`. Windows Graphics Capture reads the tracked game window and Windows OCR runs locally. Independent capture and qualified native lookup continue if the OCR helper or Japanese capability is unavailable. [Implementation and live evidence](docs/investigations/cs3-ocr-fallback-validation.md)

If the OCR positions are still missing or incomplete after the page reveals, release **Shift** and press it again for one fresh scan on that page.

### Opt-in hybrid OCR trial

Build the OCR helper again and install the isolated x64 Python 3.12 environment from the repository root. The detector and recognizer are the ONNX exports used in the comparative study. The worker verifies both hashes before initialization and keeps the CPU model loaded while the game attachment is active. Expand **Reproduce the comparisons** in the [OCR study](docs/investigations/cs3-local-ocr-comparison.md) for the verified hashes. [License notices](licenses/ocr-provenance.md)

```powershell
npm.cmd --prefix overlay run build:ocr
.\.venv\Scripts\python.exe -m venv .local/ocr-env
& .local/ocr-env/Scripts/python.exe -m pip install -r requirements-ocr.txt
$registry = 'https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.8.0/onnx/PP-OCRv5'
foreach ($task in 'det','rec') {
    $name = "ch_PP-OCRv5_${task}_mobile.onnx"
    curl.exe -fL "$registry/$task/$name" -o ".local/$name"
    if ($LASTEXITCODE) { throw "Download failed for $name" }
}
npm.cmd --prefix overlay start -- --full-client --gameplay --yomitan --hybrid-ocr --log
```

Each attempt uses one foreground game frame. Windows OCR tries the detected textbox crop, then the full client if the crop supplies no positions. If both are empty, the optional CPU-only PP-OCRv5 worker can try the full client with a 960 px long-side cap. Battle descriptions, books and profiles use the eligible row bounds for their first crop.

For ordinary dialogue, keep **Shift** held through the retry if a row is missing. The first scan can show a partial map quickly. The next scan uses a fresh frame and can check the full client even when the crop returned some positions. It can add targets when the providers agree on the earlier positions in that frame. Loading the optional model can take a few seconds. Some characters can remain unavailable.

PP estimates character positions. The captured Japanese supplies the lookup text. A missing environment or failed model still allows full-client Windows OCR. `SHIZURU_OCR_PYTHON` can point to another compatible isolated environment. Use `--ocr` for Windows-only lookup. [Eligibility and limitations](docs/specifications/cs3-positioning-contract.md#ocr-fallback) · [PC retry measurements](docs/investigations/cs3-ocr-reliability/README.md)

### 1080p fullscreen gameplay

Set the CS3 launcher to **Fullscreen**, with a 1920 × 1080 resolution on a 1920 × 1080 display. This launcher option saves `BORDERLESS`. Shizuru presents a separate Windows desktop overlay and requires a desktop-composited game window. True exclusive fullscreen falls outside the supported setup.

After building both Windows components and setting up Yomitan and Japanese OCR, launch from the repository root:

```powershell
$env:SHIZURU_SPECIMEN_FILES = '1024'
$env:SHIZURU_SPECIMEN_MIB = '8192'
$env:SHIZURU_SPECIMEN_CONTROLS = '16'
npm.cmd --prefix overlay start -- --full-client --gameplay --yomitan --ocr --specimens
```

Hold **Shift** for the selected character border and Yomitan, and release it to dismiss them. Hold **Left Ctrl** to see the failure counts at the top right, even between pages. A native positioning failure briefly shows a notice there, including when the tracker is hidden or OCR supplies lookup. Use `--indices` for all-cell outlines, indices and a persistent status panel. Omit `--specimens` to play without the recorder, its counters or session archives. [Retention limits and replay](docs/specifications/cs3-native-specimens.md#operational-limits)

In OBS, Display Capture can include the desktop overlay in the stream. Game Capture and Window Capture targeting CS3 alone capture the game source separately from Shizuru's desktop window. Use local preview to check what your scene includes. [OBS Display Capture](https://obsproject.com/kb/display-capture-sources) · [Game Capture](https://obsproject.com/kb/game-capture-source) · [Window Capture](https://obsproject.com/kb/window-capture-sources)

### Everyday PowerShell launcher

In **PowerShell 7**, use the same `shizuru` alias from any directory. If it already points to this checkout, no profile change or re-registration is needed. Run one command at a time.

```powershell
shizuru -rewrite
shizuru -rewrite -debug
shizuru -rewrite -nosubs
shizuru -rewrite -debug -nosubs
shizuru -rewrite -ost
shizuru -rewrite -ost-terminal
shizuru -sen3
shizuru -sen3 -debug
shizuru -sen3 -nosubs
shizuru -sen3 -debug -nosubs
shizuru -sen3 -ost
shizuru -sen3 -ost-terminal
```

Choose one game first. The optional switches can follow in any order, once each. Use the full names.

- Both games enable English by default. **`-nosubs`** disables all Shizuru subtitles, including CS3 dialogue, Active Voice and in-battle English. It skips the CS3 English index or the Rewrite+ reader, index, corrections, archives and English identity checks. Capture and dictionary controls stay enabled.
- **`-debug`** replaces `--gameplay` with `--indices` to show character borders, indices and the persistent status panel, independently of subtitles.
- **`-ost`** shows brief music cards and prints candidates for [Rewrite+](#optional-rewrite-bgm-announcements) or [CS3](#optional-sen3-music-detection) after local preparation. **`-ost-terminal`** prints candidates alone. Choose one music switch or omit both to leave detection off.

All presets run from the repository root and save [full logs](#automatic-overlay-diagnostic-logs) in `.local/logs/`. Keep these logs private. Press **Ctrl+C** in the terminal to detach. When npm exits, the launcher restores your directory and environment.

**Rewrite+.** Follow the [720p lookup setup](#rewrite-yomitan-lookup) and, for English, the [one-time reader setup](#rewrite-english-subtitles). Wait for `rewrite: ready`, advance to a fresh page and let it finish appearing. Hold **Shift** and hover with the game cursor. Rewrite+ handles the arrows. Only the subtitle-enabled presets pass `--official-english --rewrite-policy record-candidate`. All Rewrite+ presets skip OCR, CS3 indexes and specimen collection.

```powershell
npm.cmd --prefix overlay start -- --game rewrite --full-client --yomitan --gameplay --official-english --rewrite-policy record-candidate --log
```

**Cold Steel III.** Start Japanese CS3 in [1080p borderless mode](#1080p-fullscreen-gameplay). Wait for `sen3: ready` before opening fresh dialogue. Hold **Shift** for [mouse or keyboard lookup](#optional-shift-held-mouse-lookup). Only the CS3 presets set the [three specimen variables above](#1080p-fullscreen-gameplay).

```powershell
npm.cmd --prefix overlay start -- --full-client --gameplay --yomitan --mouse-lookup --hybrid-ocr --official-english --official-index .local/i42/reading.json.gz --specimens --log
```

All CS3 presets enable collection. From the repository root, `.\tools\shizuru.ps1 -sen3` works without an alias. The active limits are **1,024 records, 8,192 MiB including images and 16 native comparison records**. Use the explicit npm command for custom options, including [agent-assisted tests](#agent-assisted-live-validation) without collection.

**Reading the counters.** Hold **Left Ctrl** while CS3 has focus. Release it to hide the tracker. Right Ctrl alone leaves it hidden. Shizuru observes the key without blocking the game's own controls. Collection continues in the background while the tracker is hidden.

Session counts saved failures since launch. Pending includes all unassessed failures across launches. A page can contribute to several rows and only once to the unique total. A count can arrive after you advance, and a later recovery can revise it. Green at 50, yellow at 100 and orange at 200 are reminders only. If the panel reports gaps, keep the files and note the session and page if available.

**Ending play.** Press **Ctrl+C** once and let the terminal finish verifying each session archive. It reports archive size, remaining free space and any problems. Archives have no automatic deletion. Restarting preserves Pending. Kagari can [freeze a batch, preview it and mark only owner-accepted results processed](docs/specifications/cs3-native-specimens.md#assessment-workflow). See [recovery](docs/specifications/cs3-native-specimens.md#archives-and-recovery) if a write or shutdown was interrupted.

**One-time CS3 setup.** Install the [overlay and presenter](#live-diagnostic-character-boundaries), configure [Yomitan and a dictionary](#in-game-yomitan-lookup) and set up [Windows OCR](#optional-cs3-ocr-fallback) and [hybrid OCR](#opt-in-hybrid-ocr-trial). For subtitles, the launcher selects `.local/i42/reading.json.gz` even if a default index exists. [Prepare or upgrade that file](docs/specifications/cs3-local-official-english.md#prepare-and-check-an-installation) to v5 for the full set of supported pages. With `-nosubs`, the launcher omits both `--official-english` and `--official-index <path>`.

**Updating an existing checkout.** Leave the checkout on its current revision during play or collection. After owner approval and an orderly stop, confirm the checkout is on `main` and clean with `git status --short --branch`. Run `git fetch origin`, verify the reviewed commit against the issue report and use `git merge --ff-only <reviewed-commit>` with that exact hash. Stop if the history diverges. Keep the existing alias, index and private data. For the Left Ctrl tracker, rebuild the presenter once with `npm.cmd --prefix overlay run build:native`. For Rewrite+ subtitles, [install the reader and rebuild the presenter](#rewrite-english-subtitles) once.

**First registration only.** In a PowerShell 7 session that loads local profiles, run this once from the repository root. It adds one alias to your user profile.

```powershell
if (Get-Command shizuru -ErrorAction SilentlyContinue) {
    throw 'A shizuru command already exists.'
} else {
    $launcher = (Resolve-Path -LiteralPath .\tools\shizuru.ps1 -ErrorAction Stop).Path.Replace("'", "''")
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $PROFILE.CurrentUserAllHosts) | Out-Null
    Add-Content -LiteralPath $PROFILE.CurrentUserAllHosts -Value "`nSet-Alias -Name shizuru -Value '$launcher'"
}
```

Open a new PowerShell 7 window and check `Get-Command shizuru`. To unregister, remove just the `Set-Alias -Name shizuru` line from `$PROFILE.CurrentUserAllHosts` and reopen PowerShell. If you move the checkout, update the path on that line.

### Optional Rewrite+ BGM announcements

For Japanese Rewrite+ 1.1.101.0, [prepare the private lookup with titles](docs/specifications/rewrite-music.md#prepare-the-lookup). An existing #79 lookup with 56 menu labels works unchanged. Those labels now supply titles for all 57 sources. An ID-only lookup supports terminal diagnostics alone.

For cards, stop Shizuru and rebuild the presenter once from the repository root. The second command is optional. It [preloads the album cover](docs/specifications/rewrite-music.md#prepare-offline-artwork) for the reviewed private release map.

```powershell
npm.cmd --prefix overlay run build:native
pwsh -NoProfile -File tools/preload-rewrite-art.ps1
```

| PowerShell command | Result |
| --- | --- |
| `shizuru -rewrite -ost` | Terminal updates and a click-through card for up to five seconds, including the fade. |
| `shizuru -rewrite -ost-terminal` | Terminal updates alone. No card surface or artwork needed. |
| `shizuru -rewrite -debug -nosubs -ost` | Cards, diagnostic borders, indices and status, with English disabled. |

Without the alias, use `.\tools\shizuru.ps1 -rewrite -ost` from the repository root. Either music switch works with `-debug` and `-nosubs`. For dialogue and announcements without the overlay, run `.\.venv\Scripts\python.exe -m shizuru --game rewrite --ost`.

Keep the game in front during startup to see a track already in progress. Wait for **`rewrite: ready`** before advancing dialogue. At both [supported display sizes](#rewrite-display-scaling), the card stays **above English subtitles**. It can temporarily cover part of a long line. The subtitle remains underneath as the card fades. A fresh Japanese page can briefly hide the card while Shizuru locates the text. The original five-second limit still applies. Japanese text and Shift lookup have priority. Missing artwork leaves a text card. No cover requests run during play.

A line containing `[native-position] rewrite:BGM016` means the engine advanced that source. `OST unknown` clears the previous candidate, including during fades and audio-capable movies. It makes no claim about silence. [Evidence, limits and troubleshooting](docs/specifications/rewrite-music.md)

### Optional Sen3 music detection

Music detection is **off by default**. On the Japanese Steam build, [prepare or upgrade the private lookup](docs/specifications/cs3-music.md#prepare-the-lookup) to include the pre-opening. For cards, close Shizuru and run these commands once from the repository root in PowerShell 7.

```powershell
npm.cmd --prefix overlay run build:native
pwsh -NoProfile -File tools/preload-sen3-art.ps1
```

The [cover setup](docs/specifications/cs3-music.md#preload-the-covers) downloads missing or damaged covers from Falcom. To prefer local copies, add `-LocalArtwork <folder>` on the first run. You can play offline and skip the cover step for text-only cards.

| PowerShell command | Result |
| --- | --- |
| `shizuru -sen3 -ost` | Show a click-through card for up to **five seconds** per track change and print terminal updates. |
| `shizuru -sen3 -ost-terminal` | Print the same candidates without cards. |
| `shizuru -sen3 -debug -nosubs -ost` | Show cards with the diagnostic panel, borders and indices, without English subtitles. |

These presets keep collection enabled. Use either music option with `-debug` or `-nosubs`. Plain console capture accepts `.\.venv\Scripts\python.exe -m shizuru --ost` and prints candidates only.

For the [owner-assisted check](#agent-assisted-live-validation) without collection, run this from the repository root.

```powershell
npm.cmd --prefix overlay start -- --full-client --indices --yomitan --mouse-lookup --hybrid-ocr --official-english --official-index .local/i42/reading.json.gz --log --ost
```

Replace `--ost` with `--ost-terminal` for terminal output alone. Wait for `sen3: ready` before testing dialogue. Hold **Shift** for dictionary lookup and OCR. The card gives reading and lookup priority. Its five seconds include the fade. A new track, loss of evidence or loss of focus can clear it earlier.

A **streaming candidate** means a reviewed BGM file, the opening or the pre-opening showed repeated read progress. Buffering can put reads ahead of what you hear. **Unknown** clears the last candidate and makes no claim about silence. A missing or outdated lookup leaves reading available. Keep terminal logs private because they can include track titles. Press **Ctrl+C** once to detach.

### Official English subtitles

Use the qualified Japanese Steam build and its original installed English resources. The overlay uses the running game's installation and defaults to `.local/cs3-localization.json.gz`. Select a different file with `--official-index`. Existing v1–v4 indexes keep their original coverage. [Prepare a v5 index](docs/specifications/cs3-local-official-english.md#prepare-and-check-an-installation) to add 35 pages from `t0010.dat` function 150. It retains the earlier quest-start, voiced and item notices. Item notices require matching direct item IDs and the verified installed English item table. A runtime-selected item can supply Japanese without a subtitle.

```powershell
npm.cmd --prefix overlay start -- --full-client --gameplay --yomitan --ocr --official-english
```

With `--official-english`, a new [Active Voice](docs/specifications/cs3-local-official-english.md#active-voice) line also gets a **top-center** English subtitle while it is displayed. This uses the installed Japanese and English Active Voice tables directly and needs no new index or extra flag. It ignores the dialogue placement setting and provides no character outlines or dictionary lookup for that line. After a focus or display change, wait for a new line.

[In-battle monster descriptions](#in-battle-monster-descriptions) and [quest names](#quest-lookup-and-official-names) also use fixed top-center English from verified installed tables. They support independent Yomitan lookup. The Battle Notebook remains dictionary-only.

For ordinary and system dialogue, open a fresh page in framed 1280 × 720 or borderless 1920 × 1080. Auto placement is the default. It tries top center first, then bottom center if the wrapped English block would overlap the protected Japanese area. It waits for current placement evidence and hides English when neither position is safe. Use `--subtitle-position top` or `--subtitle-position bottom` to force a position, which can cover Japanese text.

Auto uses bound native geometry first. When needed, it can use the Windows OCR helper and Japanese language capability from the [OCR setup](#optional-cs3-ocr-fallback). This placement check runs independently of the `--ocr` and `--yomitan` flags and needs no Shift press. An optional panel detector can help on the second attempt when full-window OCR misses the Japanese text. With `--hybrid-ocr`, Auto can also check a multi-row dialogue page using PP-OCRv5 on the retry when Windows has located a strong part of the text. English stays hidden if placement is uncertain. [Panel detector setup](docs/specifications/cs3-local-official-english.md#optional-panel-assisted-retry)

For [system messages](docs/investigations/cs3-system-reading/README.md), [quest-start and voiced notices](docs/investigations/cs3-system-notices/README.md) and [item notices](docs/investigations/cs3-item-notices/README.md), use the [hybrid OCR setup](#opt-in-hybrid-ocr-trial). This example assumes a v4 or v5 index at the path shown. Substitute the path you prepared. The game can reveal a notice over several seconds. Give it time to finish drawing before advancing.

```powershell
npm.cmd --prefix overlay start -- --full-client --indices --yomitan --mouse-lookup --hybrid-ocr --official-english --official-index .local/i42/reading.json.gz --subtitle-position auto
```

Hold **Shift** on a fresh page for dictionary OCR. Wait for the character outlines, then hover or use the arrow keys. Only matched characters receive outlines. Auto can show English before lookup. When Windows OCR misses the Japanese area, English may appear only after Shift supplies a usable dictionary result. A quickly dismissed page may never show English. Use `--official-index <path>` for another index, or omit `--official-english` to disable English subtitles.

The dialogue subtitle clears on advance or observed native textbox close/reset. Start a fresh page after returning focus or changing display mode. When identity, correspondence, the index or installed resources are unavailable, that page's English stays hidden and Japanese capture and lookup continue. Conservative and inferred correspondence and the English source span are available with `--log`. Printable markup outside the recognized display rules can appear literally. [Source, lifecycle and presentation limits](docs/specifications/cs3-local-official-english.md#live-overlay)

### Agent-assisted live validation

For agent-requested tests, replace `--gameplay` with `--indices`. The options are mutually exclusive. Keep the default character borders and persistent status panel enabled. Retain the assignment's feature flags and any custom index selection. Enable `--specimens` only for assigned collection. For combined official English and hybrid Yomitan validation, run:

```powershell
npm.cmd --prefix overlay start -- --full-client --indices --yomitan --hybrid-ocr --official-english --log
```

The native and OCR paths share the border and index renderer. Only currently accepted cells are drawn. Hold **Shift** to request dictionary OCR when testing fallback. `--indices` enables labels for positions in the captured text. Report a mapping failure using the session and page IDs from the status panel, and correlate them with the matching private log. The panel marks active OCR results, and the terminal and log record per-provider attempts and failures.

Add `--test-target p-prefix` with `--full-client --indices --yomitan` and the default borders and status enabled to flag a current native P page ready for lookup. The banner shows the form and page number before Shift. While Shift is held, the status panel retains the form, source and session/page details. The cue identifies a candidate for the interaction check.

For the #35, #41 and #63 prefix compositions, use the prepared local index and run this command from the repository root.

```powershell
npm.cmd --prefix overlay start -- --full-client --indices --yomitan --mouse-lookup --hybrid-ocr --official-english --official-index .local/i20-index.json.gz --test-target prefix-composition --log
```

On the qualified Japanese Steam build in 1920 × 1080 borderless, wait for `sen3: ready` and advance a few fresh pages. At a naturally encountered mixed-prefix page marked **TARGET PAGE — TEST IT!**, hold **Shift** and check first and later characters with the mouse and Left/Right. Confirm the dictionary results and look for clearing on advance or close. Quit the overlay with Ctrl+C. Report the full session, page and form shown in the status panel, plus any lookup, input or subtitle issue. The terminal prints the private log path under `.local/logs/`. [Qualification and test details](docs/investigations/cs3-prefix-composition-qualification.md)

Wait for the terminal's capture-ready acknowledgement before opening fresh dialogue. The status panel can appear before attachment, and border visibility reflects accepted character geometry. Use the terminal message to confirm hook readiness.

### Automatic overlay diagnostic logs

```powershell
npm.cmd --prefix overlay start -- --full-client --indices --log
npm.cmd --prefix overlay start -- --full-client --indices --log=failed
```

Omit both the logging option and `--specimens` to run without a log. CS3 overlay collection defaults to `--log=failed` when no mode is given. The everyday launcher selects `--log`. Both modes keep the usual terminal output and print the exact path of the new log. Files are UTF-8 JSON Lines under the repository's git-ignored `.local/logs/` directory. Names use the local start time and mode, such as `2026-12-05_08-50-41_full.log`. Launches in the same second get a numeric suffix when needed. Shizuru retains files locally until you remove them.

- `--log` saves application-forwarded dialogue, backend and presenter diagnostics, overlay messages, geometry failures and the session summary. Console records identify the source and stream. A forwarded stream can span records. Concatenate its `message` strings in file order to recover the text, including original line breaks.
- `--log=failed` saves lifecycle and overlay diagnostics, final geometry failure records and the same session totals. Each failure has the capture session and page ID, the Japanese page, outcome, reason and available diagnostic details. JSON `null` means a field was unavailable. A visit count of `0` is an explicit measurement. Successful dialogue still goes to the terminal.

The final `session-summary` record includes numeric fields and a readable message. The observed denominator counts unique captured pages by attachment session UUID and page ID. Identical dialogue on separate occurrences counts separately. Each observed occurrence contributes to exactly one outcome:

- **Sampled** includes dismissal-bound, explicitly unbound and unknown-binding counts. Only dismissal-bound samples can qualify for the overlay. Overlay presentation still depends on viewport and other display gates.
- **Failed** counts explicit final `unavailable` outcomes. A later result for the same occurrence can revise its outcome. The logger records recovery and the preceding reason without retaining dialogue in the recovery record. Retirement preserves the latest outcome. Common failures have stable reason keys, with other diagnostics grouped under `other-diagnostic` and their original detail retained.
- **Retired or interrupted** counts pages that close, are replaced or lose their capture session before a conclusive result.
- **Unresolved at shutdown** counts a page still pending when the overlay shuts down.

The summary reports sampled/observed and sampled/conclusive as counts, including on zero-page runs. Conclusive is sampled plus failed. Presentation suppression has its own totals for unique occurrences and for each observed reason, so one page can contribute to several suppression reasons. Focus loss, minimize and unsupported viewports alone leave the backend geometry outcome unchanged. This summary describes the logged geometry outcomes. With collection enabled, `collection-counts` records the separate Session and Pending totals, which also include native misses recovered by OCR and failures specific to English or its placement.

The header records overlay settings, Electron version and Git HEAD when available. Capture starts identify the verified game executable by SHA-256. Git HEAD identifies the checked-out commit and excludes local edits. The file covers application-owned forwarding after logging starts. npm and launcher output, operating-system messages, Chromium diagnostics written directly to stderr and failures before the logger starts can appear outside the file. Normal shutdown and Ctrl+C drain the owned streams and close the file. A crash, forced termination, drain timeout or I/O failure can leave an incomplete log. File errors appear in the terminal while capture can continue.

### One-shot native positioning diagnostic

On the supported build, fully reveal Jessica’s first textbox at the 4/23 field exercise camp and leave it visible. Save its exact decoded text locally as UTF-8 with one authored line per row. You can capture the text with the usual Shizuru command, then detach with Ctrl+C before taking the sample.

```powershell
.\.venv\Scripts\python.exe -m shizuru.sen3_sample .local\page.txt
```

The diagnostic writes one JSON result containing native rectangles indexed by zero-based Unicode code point in the supplied page. Authored newlines have no cells. It requires distinct lines and exact full-line matches from consecutive body draws in page order. Sampling stops after 128 visits or 400 ms and detaches. The diagnostic is scoped to a fully revealed ordinary textbox with one fixed-advance run per authored line.
