# Rewrite+ Japanese console capture

**Result, 2026-12-14.** Independent capture worked on the tested Japanese PC build. The x64 host received Japanese scenario bodies from the 32-bit game, including quoted speech and visually wrapped narration. It recovered after a normal exit and restart. The observations cover a short owner-operated sequence and a repeated save. General route coverage, unusual text controls and everyday replacement of Rewrite Reader remain unqualified.

[Issue #48](https://github.com/KventinDorvardJP/project-shizuru/issues/48) · [Setup and command](../../README.md#rewrite-console-capture) · [Adapter](../../shizuru/engines/siglus/rewrite/) · [Shared host](../../shizuru/capture.py)

## Target and method

Investigation began on [`3fd4435`](https://github.com/KventinDorvardJP/project-shizuru/commit/3fd4435878962e7b2c417cafec1fc42244e32e71). Live console checks used [`e3c4d25`](https://github.com/KventinDorvardJP/project-shizuru/commit/e3c4d25fc23ec88fc6feff92cee6170bd6def645). [`af709bc`](https://github.com/KventinDorvardJP/project-shizuru/commit/af709bcefff697bee6ec713bbe8c64f46a335e96) adds the fixtures. The environment was Windows x64, CPython 3.12.10 x64, Frida 17.30.1 and Node 24.22.2. The target handshake reported IA-32, four-byte pointers and QJS.

Both installed games use `SiglusEngine.exe`. I checked file size, version resource, PE machine (i386, `0x14c`), optional header (PE32, `0x10b`) and SHA-256. Running the production file check against each installed binary gave these results.

| Installation | Version | Bytes | SHA-256 | Result |
| --- | --- | ---: | --- | --- |
| Japanese Rewrite+ | 1.1.101.0 | 6,003,200 | `739153681fbb0bc1d98f8a41f4e4ee94b35b01c4f61f47b99ba9bbd97ccc5570` | Supported |
| Rewrite Harvest festa! | 1.0.17.19 | 5,677,056 | `9eade9151e0db6a4864970d7215ed28a94c007f01372ed7e9d404fee4a27785b` | Rejected offline |

The host requires a single matching process, an absolute image path and the supported digest before attaching. It rechecks the PID and path after attachment. No Harvest festa! process was launched. The adapter checks the mapped architecture, executable ranges, argument-reading instructions and direct call destination. It polls for up to eight seconds at startup within the host’s ten-second readiness deadline. A mismatch or installation error stops initialization. The ready acknowledgement follows hook installation and an interceptor flush.

## Evidence for the capture point

The saved `EmbedSiglus` profile supplied a candidate module-relative address. The packed on-disk image and the running image differed. Astra analyzed the installed file and prepared focused diagnostic scripts. I ran the diagnostics on the fingerprinted game, inspected the mapped instructions and call sites with Frida, and correlated events with owner advances and the actual game window. Addresses below are relative to the main module. No static image base is required.

1. **Select the scenario call.** A search for direct calls to `0x1b5740` in the mapped interval `[0x1000, 0x400000)` found four. The calls at `0x1aae2c`, `0x1aaeb8` and `0x1b6009` pass a null second argument. The call at `0x2234e6` selects an active destination and passes a caller-local empty string by reference alongside the input. All seven fresh narration events in the diagnostic returned to `0x2234eb`. The production hook ignores every other return address before reading strings. The scan does not rule out indirect calls or additional surfaces.
2. **Read the input.** At `0x1b5770` the callee fetches the first stack argument from its frame at `+8`. This points to a 24-byte object. Its 32-bit UTF-16 unit count is at `+0x10` and capacity at `+0x14`. Zero length takes the empty branch. At `0x1b57fd` capacity below eight selects inline data. Otherwise the object starts with a 32-bit pointer to the buffer. At `0x1b581e–0x1b582c` the end is the data address plus twice the count. The adapter snapshots exactly the declared text without a terminator scan.
3. **Separate breaks from wrapping.** Ordinary source units advance two bytes at `0x2242d3–0x2242df`. The renderer handles LF at `0x1b5879`, has a separate code-7 path and can wrap on width at `0x1b599a`. The adapter preserves input units, spaces, punctuation, width and line endings. Visual rows do not add newlines. The input is the string reaching the renderer after engine processing. It cannot establish the spelling of pre-expansion script commands. Uncommon markers and control effects were not qualified.
4. **Wait for consumption.** Reading only on entry could reveal future text. On overflow the paths through `0x1b59f0` and `0x1b5e84` construct the unconsumed suffix from the current source pointer to the exclusive end. Both reach `0x1b5ed4–0x1b5ee2` and copy it into the second argument. The caller tests the result at `0x223516`. A path through `0x223820` stores a string and two arguments in fields also read before `0x1288f2` calls the scenario wrapper. That layout suggests later continuation. Its scheduling remains an inference.

On return the adapter verifies the second string is an exact suffix of the entry snapshot. It sends the nonempty consumed prefix once and keeps no pending text. Another invocation can legitimately repeat identical dialogue. The unit of capture is one qualifying renderer submission. Capture can precede completion of the typewriter animation. The probe did not measure frame-level visibility or establish that every scene uses a single submission per textbox.

Each header or payload snapshot must fit one readable mapping. The adapter checks address arithmetic, length against capacity, a 64 KiB payload budget per string and UTF-16 surrogate pairing. The budget limits work on the game thread. It is not a measured engine maximum. A failed read, invalid string or inconsistent remainder yields a diagnostic without printing a partial page. The hook never replaces text or changes game state.

## Live checks

The owner operated Rewrite+. I managed startup, readiness, private logging, comparison and shutdown. The reference applications were absent from the initial process check. The research observer recorded lengths and call metadata separately from the production console. For the console I invoked the unmodified Python module with `--game rewrite`, redirected its two streams privately and delivered a Python keyboard interrupt to that host only. Physical Ctrl+C was not exercised.

| Run | Observed result |
| --- | --- |
| Diagnostic, already in play | No replay on attachment. Seven narration submissions, one inline (5 units, capacity 7) and six pointer-backed (14–49 units). First and seventh matched the displayed bodies. The first wrapped across two rows with no LF. About 38 seconds passed before the next event. Clean application-requested detach. |
| First console run | Four bodies. The first matched a five-unit quote, including ellipsis and fullwidth punctuation. The separate speaker name was absent from the body. The owner reported three quick advances. Three more events arrived, with the final page matching the screen including its fullwidth space. |
| Second console run, same game process | No stale text on reattachment. Three fresh bodies. The last matched the paused narration. On owner exit the host reported exit and waiting. It automatically attached to a different PID, acknowledged readiness and produced no dialogue at the title screen. |
| Same console run, restarted game | The owner loaded a save and advanced once, then repeated both actions. The console produced two equal pairs of 36 and 49 units. The last body of each pair matched the visible wrapped narration and was identical to the first diagnostic body. No extra events appeared during the holds. |

The two console runs produced **11 bodies** with no decode or setup error. Both hosts stopped cleanly and the restarted game remained running. The intermediate rapid pages were counted without individually inspecting their screens. There was no observed future page while paused. True overflow, authored line breaks, a long spoken quote, consecutive identical script lines and supplementary characters were not separately observed in play. The repeat check used a reload. Invalid inputs and unexpected session loss were tested offline. These limits leave broader coverage open while supporting the tested console workflow.

## Reproduction

Use the [project environment](../../README.md#building-and-running). With the supported Japanese installation, run the command below from the repository root. Keep LunaTranslator, Agent and Rewrite Reader closed.

```powershell
.\.venv\Scripts\python.exe -m shizuru --game rewrite
```

Wait for `rewrite: ready`. Hold a fresh page, compare its completed body to stdout and check that no further text arrives until advancing. Try short speech, wrapped narration, rapid advances and a repeated page when convenient. Detach and reconnect while paused. If progress is safe, exit normally with capture active, relaunch, wait for readiness and load a save. Keep dialogue and logs private.

```powershell
.\.venv\Scripts\python.exe -B -m unittest tests.test_rewrite_capture tests.test_capture -v
node --test tests/rewrite.test.cjs
```

The [host tests](../../tests/test_rewrite_capture.py) cover both CLI selections, CS3-only modes, ambiguous instances, bad builds, changed paths, lifecycle errors, stale messages and restart. The [script fixtures](../../tests/rewrite.test.cjs) model memory, startup, return gating, exact suffix handling, repeated and nested invocations, malformed reads and Unicode boundaries. See the [regression commands](../../README.md#live-diagnostic-character-boundaries) and [fixed CS3 archive setup](cs3-native-recovery/README.md#reproduction-and-review).

## Provenance

[Phase 0](phase-0-frida-feasibility.md#rewrite) identified the saved hook and the [GPLv3 LunaTranslator project](https://github.com/HIllya51/LunaTranslator/blob/1d4480f32d4eeaec02a23a4d1118d8f590d83ef3/LICENSE). The saved address was a lead. The argument layout, caller selection, page handling and checks above came from the installed target and the observations described here. No LunaHook or reader code was copied or ported. Rewrite Reader’s transformed feed was not used to establish code points. The existing [Frida Python binding](https://github.com/frida/frida-python/blob/d536dc00fedf9b438a1f30885700b6a019f1b0f7/COPYING) reports wxWindows Library Licence 3.1. No new dependency or redistributed game resource is required.
