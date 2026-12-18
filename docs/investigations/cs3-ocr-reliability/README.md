# Sen3 PC dialogue OCR retries

[Issue #68](https://github.com/KventinDorvardJP/project-shizuru/issues/68) · [Positioning contract](../../specifications/cs3-positioning-contract.md#ocr-fallback) · [Auto placement](../../specifications/cs3-local-official-english.md#automatic-placement) · [Offline comparison](replay.py)

**Result on 18 December 2026.** The owner repeated the three pages from [#66](https://github.com/KventinDorvardJP/project-shizuru/issues/66#issuecomment-7826182062). The corrected build mapped **65/65 Japanese targets** across five rows, up from 34/65 across three rows. Auto submitted all three official pages, up from one. The largest improvement came from recognizing two rows that different engines had missed. A broader set of 23 retained frames where native mapping remained unresolved gained four verified targets and no new rows. A more expensive second scan is the main tradeoff. These results support the opt-in hybrid path on the tested PC build. Everyday coverage and frame pacing remain open.

Baseline [`96fd033`](https://github.com/KventinDorvardJP/project-shizuru/commit/96fd033eae28b747194927c8e115d55d0bf2b14e) includes accepted #67. [`298d9df`](https://github.com/KventinDorvardJP/project-shizuru/commit/298d9df8cbf96a3cf0252fd8f8e3d316702f1a00) added the dialogue retry. [`909bfbb`](https://github.com/KventinDorvardJP/project-shizuru/commit/909bfbb727092a5ac2e9b3aa7e3f7786916c26e1) corrected complementary rows. [Regression tests](https://github.com/KventinDorvardJP/project-shizuru/commit/1ab84596bc08202b12004f1f4cc471710e3cd9a9) followed. No changes to the game observer, Japanese capture, official reader, index, capture platform or services. No PS5 work, cloud recognition or new specimen batch.

## Exact dialogue and live results

The three prepared byte slices from [#60 session A](https://github.com/KventinDorvardJP/project-shizuru/issues/60#issuecomment-7773362635) p322–324, records 324–326, match the installed Japanese `t0010.dat` ChrTalk at `0x16d01`. The first two execution identities were unavailable in that original log. All three Japanese captures, resources, program counters and spans agreed across #66 and both #68 runs. The reader returned the corresponding installed English pages at `0x15e52` using equal-count inference. Kagari checked the source metadata and text digests. All spans below are half-open byte offsets within the respective command operands.

| #66 → #68 page | JP / EN spans | #66 targets | First #68 run | Corrected #68 run | Corrected Auto submission | Visible matches / selections |
| --- | --- | ---: | ---: | ---: | --- | ---: |
| p130 → p1 | 0–114 / 0–119 | 13 + 0 | 14 + 12 | 14 + 13 | 4,260 ms, Shift Windows | 7/8 |
| p131 → p2 | 115–192 / 120–172 | 12 | 12 | 12 | 960 ms, first Windows | 8/9 |
| p132 → p3 | 193–318 / 173–285 | 0 + 9 | 0 + 9 | 17 + 9 | 2,733 ms, corroborated PP | 15/16 |

Counts use the final published dictionary revision per page. A plus sign separates rows. The denominator uses the existing Japanese token predicate on captured text. Punctuation, spaces, formatting commands and the Roman numeral are outside these 65 targets. Indices still address captured Unicode scalars. Physical checks sampled the resulting maps.

### Where the failures occurred

1. **Timing and binding.** In #60 the three captures were only 3.145 ms apart. The surviving p324 image showed the start of p322. Neither engine found p324. That is a stale-page control. With [#62](../cs3-page-lifecycle/production.md) in place, the corrected live run separated these entries by 13.699 s and 9.655 s. Each bound within 6 ms of capture.
2. **Native eligibility.** All three recorded zero native sampling visits in the corrected session. The installed prefixes are `#4K#F#1U` at exact start and `#E[E]#M[A]#B_0#H[0]#1U`, `#E[8]#M[A]#B_0#H[0]#1U` after separators. The current [composition list](../../../shizuru/engines/phyre/sen3/sen3_prefix_compositions.json) includes other forms containing `#1U`. Re-decoding this operand gave neither ordinary geometry nor a prepared geometry entry on any page. A future native qualification would need verified command transitions and corresponding body draws in one owned invocation. Raising the visit budget cannot admit these forms.
3. **Recognition and alignment.** In #66 session `b5967146d66a4a1d81c43ea42474f50d`, both Shift scans on each outer page ended at the first Windows panel subset. The p130 frames were stamped 4.87 and 5.67 s after page capture, p132 at 3.76 and 4.57 s. Each page had two `no-reliable-area` results. Only p131 submitted. The historical stage summaries lack the pixels and word lists needed to attribute every lost character.
4. **Publication and placement.** In first #68 session `d5ca52ce7ddf45a5b8c67cdfa173ebd5`, p1 gained the missing row, with 10/10 matching visible responses. Auto submitted at 3,679 ms. P2 kept 12 targets and submitted at 946 ms. The owner still saw partial OCR on p3. Its Auto retry and three later Shift attempts independently located opposite rows. The initial extension rule retained the nine Windows targets and withheld placement. English had resolved on all three pages.

### Complementary rows

On p3 Windows confused the first kana with a similar-looking character. Its upper row failed unique alignment despite the remaining exact run. PP-OCRv5 read the numeral on the lower row as Latin letters. That row failed alignment, leaving 17 upper targets. Windows supplied nine lower targets. The same-frame word positions provided independent evidence for the two long runs.

The [corrected scanner](../../../shizuru/engines/phyre/sen3/sen3_ocr_hybrid.py) normally looks for a compatible extension of the current Windows subset. The additional case requires disjoint provider results that together cover all Japanese indices, complete Japanese suffixes and strong rows. For a Windows-covered row, only a unique exact Japanese suffix after an ASCII token prefix in PP can qualify. For a PP-covered row, Windows must supply a unique exact suffix after one leading substitution with at least five Japanese characters remaining. Cuts occur only between words. The first character in the latter case relies on PP's independent alignment.

Both filtered proposals go through normal alignment again. Require the expected indices, mutual containment of corresponding centers, ordered adjacent rows with horizontal overlap and no label, ambiguity or alignment-budget flags. Select one rechecked PP result. Keep the raw stages and record the derived stage separately. No cross-frame merging, reconstructed character spacing or extra recognition call. Standalone Auto additionally requires a strong Windows anchor, at least five Japanese hits on every row and the existing protected-band check. A failed extension leaves the usable dictionary subset in place.

Replaying the first session's four p3 retries produced 26 cells and a protected band each time. In 48 mutations, duplicating, moving, removing, changing, truncating or replacing a supporting line in either full-client provider withheld the extension and placement. The [synthetic cases](../../../tests/test_sen3_ocr_hybrid.py) also cover grouped words, incomplete reveals and distractors.

### Corrected owner check

Session `0e04249cca454166b0cdf095c2f6c50a` used Japanese Steam 16668702 at 1920 × 1080 borderless. Kagari managed launch, readiness, local diagnostics and shutdown. The owner operated the game and confirmed both rows lined up, English appeared and cleared correctly. Both runs used the normal launcher and a private observation wrapper around existing events, with no extra game hooks or retained images. Boundaries, indices and persistent status stayed on. The collector was off. The equivalent command is

```powershell
npm.cmd --prefix overlay start -- --full-client --indices --yomitan --mouse-lookup --hybrid-ocr --official-english --official-index .local/i42/reading.json.gz --subtitle-position auto --log
```

After `sen3: ready`, open fresh dialogue, allow reveal and Auto, then hold Shift through the retry. Check the second row on p1 and both rows on p3 with mouse and arrows. Verify clearing on advance and close.

- **P1.** Shift cancelled the pending Auto PP exchange. Windows on the first Shift frame supplied 24 targets and clearance. The retry's Windows panel and full client each gave 13. PP independently gave 27. That dictionary retry took 2,346 ms, including 1,096 ms model initialization. The observed subtitle on this run needed Shift. The first #68 run independently placed it before Shift.
- **P2.** Both dictionary frames gave 12 targets. The second produced no revision. The first placement succeeded.
- **P3.** The placement retry supplied a protected band at y = 700–984 before Shift. Windows on the next dictionary frame supplied nine. On the retry frame Windows again gave nine and raw PP gave 17. The rechecked proposal gave 26 in a 1,129 ms job. A further press repeated 26 without replacing the map. No timeout. The two providers used the same acquisition within each job.
- **Interaction.** The 11 visible mouse and 19 keyboard queries all matched the corresponding Japanese at their selected indices. P1 mouse index 11, p2 keyboard index 22 and p3 keyboard index 14 had no visible response on one request each. All three measured top subtitles cleared the Japanese bands. The presenter received conceal commands within 0–1 ms of the two overlay replacements and native close. These timings exclude scanout.
- **Other observations.** P4 matched A p374 by execution identity, with 19 native trailing-color cells and Auto at 1,121 ms. P5 and p6 retired after 37 and 57 ms. P7 matched A p377's captured text, lacked a binding and had conflicting execution identity. Its icon controls remain unsupported. Both sessions exited 0 and left CS3 running. The first shutdown had one unrelated pending page, the second had none.


## Which retained pages still need OCR?

[Session A](../cs3-popup-geometry/README.md) (`a5f71301bcb74cfda0f6db919a238e94`) predates the current observer. The old totals were 252 native, 105 OCR-only and 20 without positions in 377 occurrences. Of 130 saved packets, 128 represent displayed pages. The other two, r172 and r206, were decoder errors studied in [#67](../cs3-item-notices/README.md). There are 124 A images and one further image from B (`9e524a19d77641319a7299df7606bc1d` p2). We verified the retained 1920 × 1080 pixels against their hashes.

- **112 A popups.** Repeating the #63 observer and host comparison admitted 105 for geometry and returned 82 complete maps (2,129 cells). The other 30 comprise 23 without a complete qualifying pass and seven excluded inputs. On the first available pass, 24 could request bound fallback. Six lacked binding (p165, 166, 322, 323, 324, 370). B p2 mapped 26 cells. Initialization, prior owner state, sparse memory and cutoff timing include modeled inputs. These counts describe evidence in the snapshot. A later pass in a real game can change the result.
- **16 A system pages.** Three prior native controls were p58, 200 and 376. With [#66](../cs3-system-notices/README.md), p83, 239, 190 and 374 yielded 22, 22, 15 and 19 cells in replay. P316–321 bound in replay without a complete joint draw. All six had native evidence live in #66. P170, 240 and 377 remain unsupported. These surfaces stay outside the dialogue change.
- **Earlier 720p failures.** In [#62](https://github.com/KventinDorvardJP/project-shizuru/issues/62#issuecomment-7795200329) session `811cdb38f3db484abb5a00483ef2dcc6`, p44 (tentative) and p63 twice stopped at Windows panel subsets of 21 and 20, missing the middle and upper rows respectively. Both lacked Auto placement. P58 independently obtained Windows placement, missed both Windows lookup stages, hit a 2,005 ms PP timeout and lost the next attempt on focus change. [#63](https://github.com/KventinDorvardJP/project-shizuru/issues/63#issuecomment-7825517845) session `0db3e115e26f4bb9ac2ef35cbc78fe9f` p48, 62 and 67 supplied 38, 14 and 33 native cells respectively and submitted English at 1080p. There are no paired OCR frames for those observations. They establish native recovery at the later resolution.

## Paired recognition on retained PC frames

Starting with 125 images, exclude 16 system displays, two unbound attempts (A166 and A324) and two stale attempts (A276 and A296). Of the 105 historically published popup images, 23 still lack a complete native map in replay. The other 82 (81 A and one B) are **forced OCR controls**. The selection favors pages with an earlier usable result. Both versions produced at least one target on every page. Only 103 have independent position references.

Kotarou collected Windows and local CPU PP-OCRv5 results. I separately ran the old and new scanners with persistent workers, alternating order on identical images. The baseline selected the same indices as the stored attempt on all 105. The candidate's first Shift attempt retained that behavior. The comparison below models **attempt two** on the saved pixels. In use, a retry captures a fresh frame. Early reveals can show less than the eventual measured text.

Use [renderer_cells](../../../shizuru/engines/phyre/sen3/sen3_specimen_replay.py) to associate unambiguous terminal glyph rectangles with captured indices. Count projected alphanumeric tokens in `source_rows` with such a rectangle. A hit requires the proposed center inside the corresponding rectangle. A complete reference row has hits for every such token. This measure differs from the Japanese-only live denominator. There were **zero outside centers** among 1,367 then 1,476 comparable proposals. The other 32 proposals on A25 and A371 had no independent reference in either version.

| Group | Proposed cells | Verified / reference cells | Rows with a hit | Complete reference rows | Standalone Auto bands |
| --- | ---: | ---: | ---: | ---: | ---: |
| 23 unresolved | 283 → 287 | 251 → 255 / 287 | 26 → 26 / 29 | 23 → 26 / 29 | 14 → 14 / 23 |
| 82 forced | 1,116 → 1,221 | 1,116 → 1,221 / 1,860 | 130 → 141 / 174 | 72 → 89 / 174 | 39 → 45 / 82 |
| 105 combined | 1,399 → 1,508 | 1,367 → 1,476 / 2,147 | 156 → 167 / 203 | 95 → 115 / 203 | 53 → 59 / 105 |

All 109 additional centers checked out. A40 (2 → 3), A112 (6 → 7) and A125 (12 → 14) accounted for the four unresolved gains. Another 22 forced pages gained targets. All six additional Auto bands were forced (A9, 22, 144, 255, 326, 353). For example, A9 went from 0 + 16 + 15 to 12 + 17 + 15 and A22 from 0 + 14 to 8 + 14. A261 remained partial at 14 + 0 + 0. No missing rows were extrapolated.

### Publication, lookup and unsafe frames

- A166 showed p165 (22 Windows targets for the earlier page). A324 showed p322 (13). Neither supplied positions for the requested page. A296 remained stale even though PP proposed nine targets. None of these count as gains.
- I replayed the proposals through the Python host and the overlay state with synthetic foreground, binding and input events. Mouse at each center and keyboard traversal selected the intended captured index for all 1,399 then 1,508 targets. These are selection checks. Physical popup responses are reported separately above. Empty space and late output after dismissal stayed clear on 105/105 pages in each version.
- Standalone Auto bands enclosed the recorded body in all 51 then 57 cases with renderer evidence. For synthetic 1080p English bounds at y = 60–201 and 838–980, top/bottom choices went from 28/25 to 30/29. Overlap on both sides withheld placement throughout. A separate path sharing dictionary evidence supplied 52 → 59 bands. These tests do not establish the actual English wrapping or presentation latency for the historical pages.

## Lessons from the video trials

[#64](../cs3-video/README.md) and [#65](../cs3-video/live.md) motivated checking individual authored rows and interference near portraits. On PC the captured page supplies the target text and ownership. Reuse these and keep the detector as a crop hint. A detector hit alone cannot qualify a row or a subtitle band.

Across the 113 detected panels in 125 images, adding eight clipped pixels all around changed Windows proposals from 1,075 to 1,050 (three gains, six losses) and direct PP crop proposals from 1,157 to 1,118 (two gains, seven losses). These are raw proposal counts. Crop PP was faster in this diagnostic (median 116.8 ms on 113 crops, 331.7 ms on 125 full frames). Indiscriminate padding and a new production crop stage lacked sufficient evidence.

A70 and A106 kept 16 and 15 targets beside left portraits. On A326 the detector isolated the name near a green portrait. Windows full client returned seven and PP full client returned 12. A340, 345 and 355 had empty Windows crops and full PP yielded nine, eight and ten. Still frames cannot measure moving portrait interference or release instability. PC retains full-client PP with its 960 px long-side limit. PS5 development remains on hold.

## Cost, deadlines and retirement

Both scanners ran on the same Windows PC with the existing Japanese Windows OCR helper and local PP-OCRv5 Mobile CPU worker. Timings are elapsed recognition milliseconds including detector and provider exchange. They exclude screen acquisition, retry scheduling (including the 400 ms dictionary wait), translation and presentation. P95 uses nearest rank. Standalone placement and Shift are separate measurements.

| Second attempt | Median before → after | P95 before → after | PP calls before → after |
| --- | ---: | ---: | ---: |
| Shift, 23 unresolved | 31.9 → 435.3 | 635.5 → 818.5 | 6 → 13 |
| Shift, all 105 | 31.3 → 466.2 | 619.8 → 777.4 | 14 → 83 |
| Auto, all 105 | 94.1 → 108.8 | 171.2 → 768.3 | 0 → 32 |

The first two rows compare the actual baseline scanner from `96fd033` to the corrected scanner. The [reproduction script](replay.py) switches off the new dialogue behavior in the same scanner to reproduce the old first-subset policy. Its separate Shift run gave the same counts, with medians 34.4 → 504.2 and p95 606.1 → 836.2 ms. No timeouts in these comparisons. Heavy use of PP on incomplete frames increases CPU work. The first Shift scan still returns the first usable subset.

On a separate worker run the detector took 330 ms cold. Full PP took 1,136 ms on A9 including 595 ms initialization, then 233 ms on A326 warm. With a forced 25 ms deadline, the worker stopped at 27.9 ms. Simulating an obsolete job at 25 ms cancelled it at 28.3 ms. Restart worked after each. Ordinary hybrid dialogue can now spend the remainder of the original 3.5 s attempt budget on the final PP exchange, replacing a separate 2 s cap. An earlier Windows subset survives a PP timeout on a current job. Loss of binding, native success, viewport change or retirement can invalidate work. Shift can interrupt standalone placement. The original p58 timeout has no paired reproduction. The change gives cold starts more time and does not establish a reduced timeout rate.

## Reproduction and limits

Use the [hybrid OCR setup](../../../README.md#opt-in-hybrid-ocr-trial) and the private #60 snapshot for the paired run. From the repository root on Windows (project Python 3.12.10 and Node 24.22.2 here), run

```powershell
.\.venv\Scripts\python.exe -B docs/investigations/cs3-ocr-reliability/replay.py .local/i60/snapshot
.\.venv\Scripts\python.exe -B docs/investigations/cs3-ocr-reliability/replay.py .local/i60/snapshot --placement
```

The script checks image hashes, disposition, binding, client size and cohort counts. It uses the frozen page classification, including the six unbound A pages. It does not simulate the game or launch the overlay. The original provider results, captures, traces and live diagnostics stay private.

Run the [#63 regression commands](../cs3-popup-geometry/README.md#cost-and-reproduction) for Python, Node and the three offscreen Electron checks. Python passed 286 tests. Node passed 314 with five optional archive skips, two of which passed separately on the Chapter 2 subset. The other three need the full 492-record composition archive, complete named split receipts or the capped P receipt. All three offscreen checks passed, including viewport changes and subtitle retirement.

I also repeated the private hook and host checks. Of 56 earlier controls, 42 had the required joint evidence and mapped 948 cells. The popup run exercised 901 cases, withholding all 345 negatives and invalidating all 18 post-publication substitutions. The [lifecycle checks](../cs3-page-lifecycle/production.md) included 16 scheduling combinations, incomplete prefixes and 26 lifecycle cases. The [system-notice checks](../cs3-system-notices/README.md) passed 400 assertions. These complement the owner-assisted run. The replay harness models event timing and cannot measure in-game frame pacing.

**Recommendation.** The focused PC fallback is ready for owner acceptance. The initial p3 defect (P2) was corrected and retested. The increased retry cost remains a P2 tradeoff. Three unanswered selection requests remain a P3 observation with no demonstrated wrong query. There is no claim of general gameplay coverage or complete native support.

When the next ordinary gameplay batch is authorized, separate native wins, bound fallback and unbound or obsolete pages. Distinguish early reveal from missing targets after reveal. Sample portrait and label interference, incorrect or absent Shift results, Auto before and during Shift, overlap, focus changes and dismissal. Record first usable and final positions, cold and warm latency, timeouts, cancellations and frame pacing. The three native prefixes would need separate qualification before admission. No additional live repeat of this conversation is required for #68.
