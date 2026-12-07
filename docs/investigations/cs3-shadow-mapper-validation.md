# CS3 shadow mapper validation

Issue #11 started at `962b0d0`. Validation used Windows x64, CPython 3.12.10, Frida 17.30.1, Node.js 24.22.2, Electron 44.10.1 and the existing private observations from Japanese Steam CS3 build 16668702. [Assignment](https://github.com/KventinDorvardJP/project-shizuru/issues/11) · [Technical reference](cs3-renderer-research/technical-reference.md)

## Supported shadow paths

The plan covers nonempty authored rows, the verified binary newline, an optional leading voice instruction with qualified operands, and exact starts or the preceding separator within the same preparation. Its bounded command subset includes line-leading `#4S`, initial voiced `#5S`, initial `#1P`, and the narrow timing waits already omitted by capture. It uses exact contiguous source spans when possible and validates the ordered byte projection across confirmed command gaps. The renderer must produce the complete expected body for the page in one invocation. For retained commands, the shadow result also reports the projected lookup indices.

The runtime requires typed active textbox ownership, exact current bytes, a mode-3 invocation, accounted-for wrapper calls, the current body scratch buffer, verified newline or terminal flush cursor, enabled command state when used, reverse font keys and untransformed finite metrics. Four windows of up to 400 ms bound the observation. Each window caps parser, wrapper and drawer callbacks, and a page plan has at most 16 rows and 96 drawn bytes per row. Counters include callbacks from other native work during the windows. The mapper abstains on partial reveals, missing or conflicting routes, unknown controls, general ruby, wrapping, empty and whitespace-only rows, and unfamiliar surfaces. The established paths still handle their separately qualified ruby and trailing empty row cases.

## Archived observations and modeled decisions

Issue #10 packets supplied real renderer source, stack-route observations and glyph metrics. The replay applies the production source plan and completion rules. It derives a wrapper count from the archived draws because the packets predate the independent wrapper hook. The earlier dispatch trace is available on some invocations. The final draw-only `#5S` passes lack contemporaneous command state. The modeled run explicitly supplies the missing state to test the resulting cells.

| Occurrences evaluated | Replay result |
| --- | --- |
| Three fresh preparations | Zero met the recorded prerequisites. The voiced `#5S` occurrence had three early partial draws, all rejected. Its three final passes mapped 3/3 body scalars at captured indices 3–5 when modeled with the missing gate enabled. The other two preparations produced no completed eligible draw. This gives 1/3 fresh candidate occurrences under the modeled gate and wrapper assumptions. |
| Three held layouts with native draws | The repeatedly partial 13-of-26-glyph layout was rejected. A complete voiced layout mapped 13/13 at native x 660–1080.875, y 906–948, matching the established measured-advance model. A held voice-plus-`#1P` layout mapped 10/10 at captured indices 3–12 and native x 660–983.75, y 906–948. Both complete layouts lacked current preparation ownership and qualify only as geometry comparisons. |
| Original physical images for the held `#1P` row | Re-running the independent crop and rotation check placed 27/27 recognized scalar centers inside the corresponding native cells. Nine distinct scalars were recognized in each of three frames. The cell bounds used the same origin, height and advance vector as the shadow replay. |

The replay also includes two packets with zero applicable invocations. No incorrect cells were observed within the compared runs. General false acceptance, new in-game coverage and frame pacing remain unmeasured. The offline completion function took roughly 0.3–0.5 μs per invocation in warmed microbenchmarks of the mapped layouts. That timing excludes Frida callbacks, native memory reads and game rendering. The original held `#4S` comparison measured 57 draw-only callbacks versus 132 with dispatch tracing. The production observer has a separate wrapper callback to detect missed routes. [Original callback comparison](cs3-renderer-research/round-two.md#recovered-live-comparison-on-a-forced-advance-textbox)

## Reproduce

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
node --test tests/*.test.cjs
dotnet build overlay/native -c Release
node tests/overlay-renderer.cjs
node docs/investigations/cs3-renderer-research/replay-shadow.cjs (Get-ChildItem .local/i10-render-*.json.gz | Sort-Object Name | ForEach-Object FullName)
.\.venv\Scripts\python.exe docs/investigations/cs3-renderer-research/check-image-cells.py .local/i10-pair-4213391495734.json
```

The automated suites exercise source snapshots, omitted and ambiguous runs, callback accounting with synthetic frames, glyph substitution, Unicode projection and same-occurrence geometry replacement. The native presenter built successfully and the Electron fixture verified DOM scanning offsets and removal of the old bitmap. A local Frida QuickJS smoke test verified that the assembled bundle can plan a projected command and read QPC on Windows. The initial implementation was tested with the game closed. [Private input inventory](cs3-renderer-research/CONTINUE.md)

## Review follow-up live smoke

The owner opened naturally available dialogue in the qualified Japanese build in a framed 1280 × 720 client on December 7. The overlay with shadow mode and the existing JMdict profile captured four occurrences in the initial live pass. The established mapper published 28 and 16 dismissal-bound cells on two voiced pages. The first produced real Yomitan popup results across keyboard selections. Releasing Shift cleared lookup, and advancing retired the old page. The shadow observer matched the prepared bytes on the two voiced pages but rejected the wrapper route. It rejected the other two pages at source planning. A second brief pass exercised native close with an established 19-cell layout and obtained another 24-cell layout. Its three fresh pages used printable controls outside the shadow plan.

The passive check isolated two bugs in the shadow observer. Frida's instruction callback at wrapper RVA `0x305970` reported that address as its return address. The return word at native RSP was `0x304fc5` on all 28 wrapper calls, matching the saved draw stack. After switching to the native return word and filtering unrelated drawer calls by the qualified inner and outer returns, the corrected observer verified 28 body draws in 14 typed, bound invocations on the held screen. The saved source cursor agreed in all 28 draws. The command-state pointer agreed with the parser local, and the enable byte was zero on all 28. The held page supplied no supported retained-command case. The passive check used current renderer bytes for comparison and lacked a fresh preparation, so it could not qualify a shadow occurrence.

The corrected overlay then captured 11 fresh occurrences. Nine were outside the supported printable-control plan. The other two supplied 28 and 36 complete candidate invocations with current prepared bytes, typed textbox ownership and paired wrapper/body evidence. The first occurrence ended unavailable after bounded windows that also saw unaccounted draw routes. The second was replaced during sampling. Shadow published no sampled occurrence in this session. The qualified mapper sampled four occurrences, and the corrected overlay again produced real Yomitan results during keyboard selection and cleared lookup on Shift release. The overlay exited cleanly and the game remained responsive. A live supported retained-command occurrence and positive visibility qualification remain open.

The 236 ms passive window timed 185 actual Frida callback bodies. QPC brackets recorded 5.11 ms in aggregate, or about 5.05 ms after subtracting the empty timestamp bracket. This includes the temporary route checks and excludes Frida dispatch outside the bracket. It measures callback work for one held screen. Frame pacing and the incremental effect on normal gameplay remain unmeasured.

All 33 Python and 71 Node tests passed in the follow-up. Regression tests cover contradictory redraws after two matching layouts, failed or unfinished later invocations, a later disabled command gate, lost ownership or changed preparation, the native wrapper return, unrelated drawer calls, and leading, interior, command-only and trailing empty rows.

## Follow-up evidence

Implement the bounded diagnostic collector before ordinary failure-producing gameplay. Prioritize contemporaneous command-state and wrapper evidence, intervening close or source replacement, and the original compositor frame when native mapping fails. Include a few qualified successes for false-acceptance and overhead comparisons. Use targeted OCR feasibility to align failed pages to the same capture projection and measure localization accuracy and latency. General positive visibility and qualification of additional ordinary lookup routes require separate evidence. [Positioning contract](../specifications/cs3-positioning-contract.md)
