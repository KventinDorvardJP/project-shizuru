# CS3 early native placement evidence

**Safe placement coverage is inconclusive. Early acquisition of a current body origin is feasible on the tested route.** On seven fresh pages the existing textbox binding supplied the body parser's vertical origin in 2.0–6.3 ms from capture, including both upper and lower textboxes. A single glyph is insufficient as the protected area. On four chapter 2 pages that lacked an Auto area, that rule would place the actual wrapped English across a measured Japanese run.

The promising input for #21 is the bound textbox's layout at the first body parser dispatch. It requires no additional game hook. A full-width area derived from that layout warrants qualification on a specific textbox style. The lower edge through reveal, speaker/ruby clearance on other styles, and movement between observations remain open. Keep production Auto's existing native/OCR gates pending that qualification. [Assignment](https://github.com/KventinDorvardJP/project-shizuru/issues/22) · [Accepted chapter 2 analysis](../cs3-live-official-subtitles.md#chapter-2-opening-evidence)

## What a publication decision can know

| Moment | Available evidence | Limit |
| --- | --- | --- |
| Display and first successful typed bind | Attachment, fresh page ID, prepared source span and bytes, active textbox, display cursor, capture clock and admitted viewport. On the body route, the parser already has its layout origin. The current page's authored breaks are available. | English identity can still be pending. The parser can run before it emits any glyphs. Authored rows alone do not bound visual wrapping or command-driven layout. |
| First qualified body run | Current parser frame and thread, unshifted native callers, body scratch, saved source cursor, exact run bytes inside the current span, terminated glyphs, matching font keys and finite untransformed metrics. The run locates body text independently of complete character mapping. | The first observed run can be on a later row. One run cannot establish the maximum extent or exclude future movement. |
| Later in the occurrence | Further draws, terminal/partial classification at exit, exit-owner check, native geometry, timestamped frame recognition and any changed positions. | These can falsify an earlier decision. Using a terminal result, a stable multi-invocation union, later ownership or a later frame to select the earlier anchor would leak future information. |

The qualified executable is Japanese Steam build 16668702. In the body call at RVA `0x48ca04`, the textbox passes vertical input from `object+0x7c` plus `object+0xe4`. The wrapper forwards it to the parser. At `0x301c54` the parser saves it at `RBP-0x64`. An initialization branch can adjust that value before the bound dispatch where the probe reads it. Verify the dialogue parser return, body virtual-call chain, mode 3, typed active flags, exact effective entry (page start or preceding continuation separator), and unchanged preparation bytes. This excludes the separate speaker draw, auxiliary ruby scratch, other surfaces and obsolete textboxes. The diagnostic also reads the textbox variant, vertical layout fields and label-presence operands at that bind. [Binding implementation](../../../shizuru/engines/phyre/sen3/sen3_active.js) · [Renderer reference](../cs3-renderer-research/technical-reference.md)

The draw replay adds a stricter text witness where available. It uses the current parser's body buffer at `RBP+0x190`. A guarded saved cursor plus the newline, terminal or direct partial-flush route identifies the byte span. The scratch must have a unique literal match in the capture. The active source was checked at parser entry and the owner at first dispatch. The archive has no atomic reread of both at each draw. An implementation relying on a draw would need to recheck both before publishing.

## Chapter 2 replay

The private snapshot records the 1080p borderless run on `d05b07e49d31ec8eb7bcd8c32656f1a2f96870af`. The baseline for this investigation was `afde9939f58ec3ce1c80eaeff18eedbc524d2ac5`. All 634 manifest receipts verified, including the full log, 329 specimens and 304 image sidecars. The join uses attachment and page ID. All retained capture viewports were full-client epoch 2. The replay takes the earliest eligible retained observation by QPC and gates it against retirement and viewport change. Each later retained typed body or auxiliary run with measurable geometry can challenge the trial area, including runs from incomplete invocations and disagreeing redraws.

| Chapter 2 cohort | Occurrences | Retained | Retrospective stable terminal cells | First anchored draw in prefix | Typed dispatch with recorded origin |
| --- | ---: | ---: | ---: | ---: | ---: |
| English, no recorded Auto area | 80 | 80 | 74 | 80 | 69 |
| English, existing Auto evidence | 286 | 231 | 223 | 230 | 212 |
| No qualified English | 18 | 18 | 0 | 0 | 0 |

Of the 80 first draws, 39 ended at a newline, 40 at the terminal delimiter and one at a partial flush. Collector QPC times were 462–3,218 ms from capture, median 1,353 ms. In contrast, 69 specimens retained the typed first-dispatch local in at least one invocation, at 2.6–1,370 ms, median 9.1 ms. Forty were within 100 ms. The other eleven lack that local on a qualifying dispatch. The collector samples windows, evicts invocations and takes detailed locals selectively. These clocks date retained observations. The prior 1,010 ms median selected the first terminal invocation supporting the eventual stable-cell set, a different measurement.

### Geometry and the actual English bounds

The archive does not record the owner's panel origin/size fields. We therefore tested a full-width **hypothesis** using only the parser origin and the captured page's authored row count. In native 1080p units the vertical interval is `[y−96, y+48+52×(rows−1)+96]`, clipped to the client. The trial allows 48 for a body row, a nominal advance of 52, and two row heights above and below. The 42-unit body and 46-unit advance are documented on this build, and a 48-unit body occurs in this run. A second trial starts at the first anchored glyph and adds the row-count allowance above as well, since its row ordinal may be unknown. These constants are test parameters. No native maximum follows from them. [Earlier row measurements](../cs3-native-character-positioning.md)

For each trial the installed reader reproduced the logged English source and methods. The hidden 1920 × 1080 Electron surface used #21's actual markup handling, CSS, wrapped bounds, debug-status inset and top-then-bottom picker. The 69 origin trials on missing-area pages chose 38 top and 31 bottom. The 80 draw trials chose 41 top and 39 bottom. For the 69 origin trials the band contained all 284 later measured body runs and all 360 later published/replaced OCR cells available on 32 of those pages. For the 212 covered-page origin controls it contained 1,029 body runs, 12 auxiliary runs and 4,757 such OCR cells. Repeated draws and OCR attempts count separately. Across both English cohorts, 269 dispatch origins had a stable terminal body comparison and all 269 equaled its minimum y. The draw-band check had later native measurements on 79 of the 80 gap pages and found no vertical escape. In both trials the edge could only be considered once the current official English was also available and measured. English visibility in the original session remains unknown. [Placement contract](../../specifications/cs3-local-official-english.md#automatic-placement) · [Placement picker](../../../overlay/subtitle-placement.js)

| Occurrence | Observation and consequence |
| --- | --- |
| 5, continuation | The bound dispatch gave y=906 at 5.5 ms. A typed newline draw arrived at 1,353 ms. Later runs extended to 994. A three-token row in the sidecar's Windows result spans y=857–889 above the body, consistent with the speaker label. The actual top English ends at 162.94. |
| 19 and 28 | On 19 the bound origin was 75 at 4.6 ms. Top English spans 59.39–124.84 and intersects the upper body, so the picker chooses bottom. On 28 the first-dispatch local is missing. Its typed draw at 609 ms gives y=533, and top fits. The original-frame recognizer found short rows at 26–58 and 485–516 respectively, consistent with label clearance. OCR alone cannot assign their native roles. |
| 84 and 238 | On 84 the first glyph ends at x=536.38. Top English begins at 709.29, but the same body run extends to 893.38 at y=108–150. The first-cell decision overlaps it. This control failed on 4/80 gap pages and 13/230 covered pages with draws. On 238 even padding the first row by twice its height ends at y=376 while the third row reaches 384. This is an extent failure even when a particular English box clears it. |
| 34, 72, 151 and 178 | On 34, repeat source spans move slightly in x. On 72, truncated/incomplete passes retain the first two of three authored rows. On 151 an anchored partial flush is on row two at y=952, height 48, while an earlier bound parser origin is 906. On 178 the same span moves from y=166.76 to 167.93. Neither stable terminal cells nor a first-row assumption describes all four. |
| 153 | A terminal invocation had actual body draws but failed current textbox ownership. It contributes no anchor. The identity conflict independently precludes official English. |
| 249, 252 and 264 | Each had a Windows-positioned dictionary popup and lacked a production Auto area. Retained origin y=75, two measured body rows through 163, and independently recognized upper rows at y=26–56 or 27–56. All three wrapped English blocks fit at bottom. |
| 382, ruby control | The auxiliary route at `0x303c70` drew y=70–91 at height 21. Body runs start at y=85 and 131. The sidecar attempt recognized a short row at 73–87. The band covers both roles, and only a body draw can qualify the draw anchor. |

The first glyph alone also missed later vertical extent on 40/80 gap pages. The apparent 80/80 availability is an offline candidate count. Sampled redraws do not bound every intervening frame, every speaker or annotation, transformed surfaces or unsupported controls.

## Collector-off live check

On December 10 the owner opened natural dialogue in the qualified Japanese game. The dedicated research launcher used ordinary 1080p borderless gameplay Auto, the default official index, full logging, and the existing placement OCR fallback. Specimens, shadow, dictionary OCR and Yomitan were off. Windows x64, CPython 3.12.10, Frida 17.30.1 and Electron 44.10.1. Attachment `91429061803c446ab46ac9e6fa8b7a89`, viewport epoch 3, PID 42276. Seven displays arrived before detachment.

| Live page | Body y | Origin from capture, ms | Official / first production area from pending, ms | Production evidence | Wrapped trial edge |
| --- | ---: | ---: | ---: | --- | --- |
| 1 | 75 | 1.98 | 4 / 1,864 | 33 native cells | bottom |
| 2 | 75 | 6.32 | 9 / 2,222 | Windows panel retry | bottom |
| 3 | 75 | 6.09 | 6 / 1,835 | 30 native cells | bottom |
| 4 | 913 | 3.90 | 5 / 1,791 | Windows panel retry | top |
| 5 | 913 | 2.57 | 6 / 904 | First full-client Windows attempt | top |
| 6 | 75 | 2.79 | 5 / 1,663 | 25 native cells | bottom |
| 7 | 75 | 5.92 | 7 / — | First OCR miss, session ended | bottom |

Each read had mode 3, variant 10, an active label branch and `parserY == panelY + bodyOffsetY`. The observed triples (panel y, size y, body offset) were (24, 194, 51), (862, 194, 51) and, on page 7, (24, 240, 51). On this branch the label path at `0x48b73a` uses the body input y minus 56 plus 3. Its text origin can therefore be **two units above the panel y** in these examples. A raw panel rectangle also ends short of the production OCR padding on all three pages with accepted Windows areas.

We replayed the real English in gameplay CSS against a full-width trial band from `min(panelY, parserY)−96` to `panelY+sizeY+96`, clipped to the client. Its intervals were 0–314, 766–1080 and 0–360. They contained all three accepted OCR bands and left an edge available on all seven pages. The body call passes the size field by address. A conditional parser path writes a measured vertical value at `0x304c95`. The observed value is a layout candidate, with no established invariant that it encloses all future ink. The chapter 2 archive cannot test this exact field retrospectively.

**Cost and presentation.** The dedicated launcher adds no game interceptor or timer. It adds one read at successful binding and at most twenty comparison reads on the existing 75 ms ownership checks. The bind clock/read brackets took 15.9–25.0 µs, median 19.2 µs. Six pages completed 120 polls with zero observed field changes, 27.7 µs per poll on average. Page 7 had no completed poll summary. Bind receipts reached Python 2.53–7.00 ms after capture, median 4.45 ms. The brackets exclude existing binding work, Frida entry, sending, IPC, presentation and game frame time. Native origin QPC, host receipt QPC and millisecond-resolution overlay log receipts are distinct clocks/measurements. The owner saw English on every page they watched. The log recorded 13 painted scenes and 13 bitmap sends. The owner observation has no per-page timestamps or ID join, and page 7 was interrupted. These observations concern ordinary Auto. The experimental origin was diagnostic only, so its visible subtitle onset remains unmeasured. The log records two native closes, page replacement, and shutdown with exit code 0. The game remained running.

## Decision for #21

The owner accepted #22. The [variant-10 follow-up](variant10.md) pairs the initial layout with independent speaker and body draws through reveal, tests a pre-draw revision signal, and records the remaining condition for safe publication.

The smallest next qualification is **variant 10 through reveal**. Pair its current panel band with independent same-occurrence body, speaker and ruby extents over an ordinary reveal, including a changed height or moving origin. Verify both the initial band and any revisions against the wrapped edge actually displayed. The archive supports the first-dispatch signal and supplies counterexamples to point placement. It cannot establish this variant's bounds on the 80 historical gaps. Generalizing by glyph height or the count of authored lines would leave the safety question open.

If the owner accepts that bounded qualification, a placement-only producer could read at the existing successful bind, carry attachment, page, viewport epoch, QPC, layout variant, area and increasing area revision, and reuse the existing wrapped picker. Admit only layouts whose full protected extent has qualified. On lost ownership, changed source, conflicting layout, viewport/DPI/focus change, new preparation, page replacement, close/reset or detach, retire the area and reject delayed receipts. Require a fresh page after viewport restoration. Native geometry can then take priority, with ordinary OCR fallback on abstention. Neither a provisional origin nor a placement band qualifies a Yomitan cell. Actual subtitle onset and frame pacing would need a separately authorized integration and visible test. [Occurrence contract](../../specifications/cs3-positioning-contract.md)

## Reproduction

Run from the repository root. All four focused checks passed on synthetic records, including a later conflicting draw, wrong source/owner, auxiliary roles and retirement between observations. The chapter 2 replay uses the private snapshot, and the wrapped comparison also uses the installed reader. The live-log commands use the private log from this investigation. The renderer transfers English through a local child pipe and prints only numeric bounds and decisions. To reproduce the static checks in an x64 Developer PowerShell, disassemble the qualified PE at image base plus the RVAs above. For example, `dumpbin /disasm:nobytes /range:0x14048c840,0x14048ca09 $exe` covers the body call when `$exe` is the verified Japanese executable.

```powershell
.\.venv\Scripts\python.exe docs/investigations/cs3-placement-anchor/checks.py
.\.venv\Scripts\python.exe docs/investigations/cs3-placement-anchor/replay.py --verify
node docs/investigations/cs3-placement-anchor/wrap.cjs
$live = '.local/logs/2026-12-10_16-51-33_full.log'
.\.venv\Scripts\python.exe docs/investigations/cs3-placement-anchor/replay.py --live-log $live
node docs/investigations/cs3-placement-anchor/wrap.cjs --live-log $live
```

For a separate opt-in live run, use `node docs/investigations/cs3-placement-anchor/observe.cjs --full-client --gameplay --official-english --log` with the supported foreground client. Enter or Ctrl+C stops the launcher. It delegates to the normal overlay with a process-local research backend. Each numeric receipt is checked against the current occurrence, capture QPC and admitted viewport, and carries the epoch. The owner poll reuses the normal source/lifecycle check. No experimental area is cached or sent to the renderer.

SHA-256 receipts are `d42f3151cee3017ad9b6e3bc2410dbbf255d6247d75723c4e4a85112c454dcd1` for the snapshot manifest, `4cc4a895cd5ab5827631fb0ab1700c1fc9a242c4fe6c68b920d05441a5973986` for the research agent bundle, and `24407200e2b27f3801112e1ddc8017d6f6798d7496f636a99f7a8d46a70ee8f2` for the fresh full log. Private inputs remain local.
