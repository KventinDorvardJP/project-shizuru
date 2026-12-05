# Cold Steel III native Yomitan feasibility trial

Issue [#9](https://github.com/KventinDorvardJP/project-shizuru/issues/9). Started from `555d73c1284d3db53772bd35053c1540dc0727eb` on 2026-12-05. The trial covers the fingerprinted Japanese Steam executable (app 991270, build 16668702, executable 1.0.7), a framed full-client 1280 × 720 window, x64 CPython 3.12 with Frida 17.30.1, .NET 10 and Electron 44.10.1.

## Setup and bridge

Use the [README setup](../../README.md#experimental-in-game-yomitan-lookup). The live run used the existing GameSentenceMiner checkout at `bb62e5b799ce0b02662d3b92964bc6d784916945` and Yomitan `26.10.12.0`. A local JMdict English archive imported into Shizuru's isolated session reported `JMdict [2026-11-25]`. Both reference checkouts and dictionary profiles were left in place. [Bridge provenance](../../licenses/overlay-provenance.md#issue-9-lookup-trial)

Start `npm.cmd --prefix overlay start -- --full-client --yomitan --indices --log` and wait for the capture ready message in the terminal. In the game, reopen Jessica's 4/23 camp conversation, fully reveal the first page and wait for the native cells. Hold Shift, tap Right across the authored rows and press Up and Down over a long result. The presenter and capture backend are the same ones used by diagnostic mode.

The lookup gate requires a fresh occurrence, valid native cells, confirmed client dimensions, foreground game focus and `dismissal_bound: true`. Native cells use code-point indices. The DOM range converts the selected index to a UTF-16 offset and gives GSM the surrounding page text with authored breaks flattened for scanning. The pinned GSM frontend carries the request identifier in the source document title into popup history. The overlay checks that identifier before presenting or scrolling a result. GSM's `hide-popup` also invalidates pending searches and in-flight popup shows. The timer observes key state only while the gate is open. The game receives the original keys.

The first restricted-shell attempt failed at Electron startup because the runtime's ACL denied Chromium's sandbox token. Running under the interactive Windows account resolved it with the renderer sandbox and extension unchanged. Electron reported unsupported `contextMenus` and first-run `tabs.create`; loading the local settings, importing JMdict and querying it all worked.

## Live evidence

The first full diagnostic log is `.local/logs/2026-12-05_16-45-18_full.log` and contains the verified executable SHA-256 (`d9016f20dc5b7edee40c1e8128d8badc0103491296b343984d687e2317411f53`). The file is local and contains dialogue. The timestamps below measure request to popup DOM readiness, before offscreen painting and native presentation.

| Check | Observation |
| --- | --- |
| First Jessica page | 33 dismissal-bound cells in 384 visits, sampled 1.80 s after the pending event. Shift selected index 0 and Yomitan matched a term starting at the selected index. |
| Multiline navigation and context | Left and Right selected native cells. Right moved from 10 to 12 and from 22 to 24 across authored newline indices. Yomitan matched multi-character terms, including a term whose scanned text crossed an authored row break. |
| Popup latency and bounds | The first result was ready after 201 ms. The other results on that first hold were ready in 13–99 ms. Reported popups measured 400 × 250 px and fit the 720p client at the selections tested. |
| Scroll and repeat | Up and Down kept the same request and cell selected. Repeated Down drove `scrollTop` from 0 to 190 px on the same popup and repeated Up returned it to 0. |
| Replacement, close and identical replay | The 33-cell page retired on advance. The following 18-cell page sampled in 256 visits, produced real results and skipped index 10 on Right. Its ordinary close emitted `native-close` without a replacement. Reopening the same conversation sampled the identical first page under a fresh page ID and request number. |
| Focus and viewport | Switching away changed the presenter to `background` and suppressed the page. Switching back required a fresh page, and the next 18-cell page sampled again. |
| Actual over-game presentation | On Randolph's 30-cell measured multiline page, the game-window capture showed a yellow selection around index 0 and Yomitan's rendered JMdict definitions. The owner confirmed seeing the popup. The popup fit the client, overlapped part of the following dialogue line, and left the game title bar active. Right skipped the authored newline at index 14. |
| Input and Shift release | The log showed selection clearing on Shift release. The key and repeat sequences kept the same textbox until deliberate advancement. Ordinary mouse confirmation advanced and closed dialogue with lookup inactive. A brief injected Shift tap on the sampled Randolph page produced no lookup request. The trial leaves Shift and arrows available to the game. Camera movement and input effects in menus, choices or other control contexts remain unverified. |
| Ctrl+C and reattachment | The first run ended with five sampled occurrences and a five-second pipe-drain warning. An isolated live probe showed that the capture process exited normally 276 ms after stdin closed, while an inherited stream handle stayed open. The lookup transport now acknowledges its final record after capture teardown. A fresh run with `--log=failed` attached to the same game, sampled Randolph's 30 cells again, and wrote its exit-0 summary 187 ms after Ctrl+C without a drain warning. The game stayed running. |

## Deterministic validation

The 31 Python tests, 56 Node tests and hidden Electron renderer fixture passed. The tests cover the opt-in transport, lookup admission, multiline reading order and endpoints, Shift release, identical occurrence replacement, stale input and popup results, popup-only scrolling, native close and reset, focus and viewport transitions, session end and the existing geometry and logging paths. The renderer fixture verifies UTF-16 offsets with a supplementary code point, draws the selection mark and clears it with the scene. These fixtures exercise local state and rendering. The live result above used the actual installed dictionary.

## Assessment

Native Yomitan presentation is feasible on the three sampled camp pages at framed 1280 × 720. Positive native visibility remains unverified. The trial relies on dismissal and conservative presentation gates. Short key taps can fall between Win32 polling samples. Hold-repeat is generated by the presenter for scrolling and depends on Windows timer scheduling.

Unsupported geometry, matching resets and game-session exit/restart were exercised in fixtures. Live checks for an unsupported dialogue page, temporary native UI hiding and a full game restart remain open. A follow-up should measure short physical taps and gameplay effects in a scene whose controls respond to the lookup keys, then use that evidence to decide whether narrowly scoped interception is necessary. Issue #9 remains open for review and owner acceptance.
