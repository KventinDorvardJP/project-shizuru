# Sen3 gameplay assessment, 27 December 2026

[Issue #83](https://github.com/KventinDorvardJP/project-shizuru/issues/83) · [Assessment workflow](../specifications/cs3-native-specimens.md#assessment-workflow) · [Code reviewed at `28c0778ad9e4f5f7709dee31e40de0374061744b`](https://github.com/KventinDorvardJP/project-shizuru/commit/28c0778ad9e4f5f7709dee31e40de0374061744b)

**The best next investigation is the existing measured popup mapper.** A restricted table of 34 additional command combinations produced complete native maps on 42 of 83 native flags in isolated replay. Compared with the last positions actually published, it added 87 Japanese lookup targets across 21 pages. Nine of the 12 Auto failures acquired a candidate subtitle edge. Seven of those nine also gained targets, so the two benefits overlap on **23 distinct pages in total**. The sample supports offline feasibility. It cannot predict live recovery.

I recommend a separately authorized qualification of the recurring exact starts first, with the 34 combinations as the wider test set. Keep current source, ownership, placement and fallback guards. No production change, new recording, processing or acceptance occurred.

## What was assessed

I verified the ordinary launcher root, marker, SQLite integrity and foreign keys, then used `status --inventory`, one `freeze` and two `preview` calls on that same private batch. Both previews and both inventories were byte-identical. All **87** members retained their original record IDs, reasons, revision 1 and pending state. Both previews returned `would_process = 87`. No later arrivals, accepted batches or processed records. The [#72 ordinary launch](https://github.com/KventinDorvardJP/project-shizuru/issues/72#issuecomment-7932186247) contributes the first nine. Isolated qualification stores and migrated records are outside Pending.

| Capture HEAD reported by the logs | Attachments | Displayed pages | Final packets | Pending | Native | English | Auto |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [77d9e88](https://github.com/KventinDorvardJP/project-shizuru/commit/77d9e88c3bc2396baafeaea64a6f5d513370cb8c) | 1 | 38 | 37 | 9 | 8 | 1 | 0 |
| [b11d30a](https://github.com/KventinDorvardJP/project-shizuru/commit/b11d30a2e2e1c33584ae2a141eaea8834f28eb12) | 1 | 276 | 276 | 62 | 60 | 9 | 12 |
| [126a729](https://github.com/KventinDorvardJP/project-shizuru/commit/126a729ce983af9f84c0545210a8cd3bc9fd0906) | 3 | 139 | 140 | 16 | 15 | 1 | 0 |
| **Total** | **5** | **453** | **453** | **87** | **83** | **12** | **12** |

The totals coincide for different reasons. The earliest attachment ended with a missing final and an unavailable drain. Its last displayed page has only a checkpoint. A later attachment includes a final decoder error with no displayed page. There were **454 latest records** in four attachments. The fifth had no dialogue. All five archives verified with these two gap signals. Capture-time local edits remain unknown.

The ledger and archived decisions agreed for all 454. I checked 971 manifest files, including 777 packets, 174 lossless frames, and the closed logs against their originals. Only the manifest's latest packet per record entered replay. The other 323 packet files are earlier versions. I matched captured Japanese, 429 native decisions, 1,890 retained host observations and 5,532 accounting events to packets or log streams, comparing their common fields. Seven native successes carried recorder failure labels. One pending English miss was a native control.

| Exclusive flag set | Occurrences | Bound native | Bound OCR only | Neither | English available | Subtitle submitted |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Native only | 63 | 0 | 60 | 3 | 62 | 59 |
| Native and English | 9 | 0 | 0 | 9 | 0 | 0 |
| Native and Auto | 11 | 0 | 9 | 2 | 11 | 0 |
| English only | 3 | 1 | 0 | 2 | 0 | 0 |
| Auto only | 1 | 0 | 0 | 1 | 1 | 0 |
| **Frozen batch** | **87** | **1** | **69** | **17** | **74** | **59** |

The 17 without positions include the decoder error. On the 86 displayed pending pages, 16 lacked bound positions. Of 74 English results, 59 had a bitmap submission or reuse, 12 had a placement rejection and three ended awaiting an area. Among the 367 other records, 349 had native positions, English and submission. Another 17 had undecided native positioning and pending placement, and one was the checkpoint. A coverage flag reflects the collector's final decision. Neither the failure sample nor the controls establish a gameplay failure rate.

## P2 · Native coverage and timing

The 83 native flags comprise 71 source rejections before sampling, five exhausted samplers, three conflicting layouts, three OCR-only results without a final native decision, and the decoder error. Seven source rejections and two exhausted samplers were system messages. All nine lacked qualified English identity. Across their 17 unbound OCR attempts, 12 proposed 323 cells on eight pages. None qualified for publication.

Of the **64 source-rejected popups**, six involved ruby and 58 had leading commands with otherwise ordinary bodies. All 145 retained terminal passes on those 58 had anchored, measured bodies. Only 45 pages also had complete prefix dispatch evidence in the **same** invocation. Of the remaining 13, twelve had the prefix in a separate no-draw pass. Joining those observations would bypass the [positioning contract](../specifications/cs3-positioning-contract.md#measured-popup-continuations-and-additional-commands).

### Paired trials

Astra replayed the [sampler fixture](../../tests/sen3-k4.test.cjs) and [host](../../shizuru/engines/phyre/sen3/sen3_active.py) against identical retained passes. I repeated both sides, checked the positions against recomputed glyph advances and captured indices, and tested two further subsets. Only the popup groups in the [composition table](../../shizuru/engines/phyre/sen3/sen3_prefix_compositions.json) changed in memory. Entry type, voice framing, token order, unchanged bytes, typed current owner, empty scratch, enabled command, ordered rows, font keys, cursor, viewport and retirement checks stayed in place.

| Additional combinations | New native pages | Japanese targets, last published → candidate on those pages | Pages gaining targets | Auto flags with a modeled edge | Newly admitted without a map |
| --- | ---: | ---: | ---: | ---: | ---: |
| 39 with joint evidence | 49 | 883 → 994 | 25 | 9 | 5 |
| 37 preserving prior rejections | 47 | 850 → 945 | 24 | 9 | 5 |
| **34 excluding three more forms with incomplete examples** | **42** | **745 → 832** | **21** | **9** | **0** |
| Three recurring unvoiced exact starts only | 10 | 122 → 153 | 8 | 4 | 0 |

Each row uses the same 83 flags. The target totals concern that row's changed pages. The baseline and 34-form candidate returned maps on 9 and 52 of 195 isolated terminal passes from native flags. The nine baseline maps are the three conflict pages in isolation. Replaying differing passes together reproduced all three conflicts. Repeating one identical pass mapped. Reusing earlier boxes on two moving layouts could select adjacent indices near their edges despite agreement at the centers. Keep those cases withheld.

- **39 → 37.** The widest table admitted two [explicitly rejected examples](../../tests/sen3.test.cjs#L904-L921), separator `#E_6#M_0#B_0` and exact-start `#3K#1U`. It also broke the [#63 frozen popup regression](cs3-popup-geometry/replay.cjs) by admitting a previously excluded source. No wrong published cell was established there. Both forms remain excluded from the recommendation.
- **37 → 34.** I also withheld the unvoiced separator forms `#E_4#M_4#B_0`, `#E[1]#M_4#B_0` and `#E[A]#M_0#B_0`. They mapped five pages but admitted five others with only capped terminal dispatch evidence. Those five originally received bound OCR in 779–812 ms. If native stays pending, [scheduler replay](../../shizuru/engines/phyre/sen3/sen3_ocr.py) moves automatic recorder eligibility from 400 to 1,800 ms and standalone Auto from 450 to 2,000 ms. Bound Shift eligibility stays at 120 ms. These are modeled eligibility times. Real scheduling and latency remain unknown.
- **First qualification targets.** The recurring exact starts `#K#1C#2P`, `#3K#F` and `#K#2F` account for 10 maps, 31 added targets and four Auto gaps. In the 34-form set, 30 forms have only one positive page each. The choice of subsets used these observations, so the results are exploratory.

### How much the maps establish

The 34-form trial produced **996 cells across 42 pages**, including 38 source rejections, two exhausted popup samplers and two OCR-only pages. It left 41 native flags without additional maps. The three pages with no prior bound lookup gained five Japanese indices. Another 18 partial pages gained 82. The remaining 21 already covered their Japanese targets. All 1,168 published OCR centers on those 42 pages fell in their corresponding candidate boxes across revisions. All 31 logged mouse selections on seven of the pages retained their capture indices. Simulated mouse and keyboard targeting each selected all 996 intended indices, including nonzero capture offsets on 34 pages. All 42 retired on simulated close and lost binding on a separate owner change. All 1,231 negative trials withheld geometry.

Across 350 recorded native successes, the two sides agreed. Of 323 popup controls, 281 reproduced maps and 42 lacked complete dispatch proof. Of those 281, 238 had recorded line metrics for comparison and 43 had counts only. The 27 system controls required modeled ownership and missing dispatch evidence. Full installed operands reproduced the candidate cells and projections. The fixture still models memory, some entry state, sequencing, cutoff and close. It cannot restore evicted callbacks.

I separately ran both sides on 572 final displayed records from the 575-packet migrated archive. Five additional maps came from [#69](https://github.com/KventinDorvardJP/project-shizuru/issues/69#issuecomment-7914482072), adding two Japanese positions on one page. Two of the five share an exact source and span with the current archives. The historical sample is only partly independent.

**Timing prevents a live yield estimate.** The first retained complete pass on each of the 42 pages ended 452–3,106 ms after capture, median 1,364 ms. On 31 pages OCR had already published. A model with five uninterrupted 400 ms windows and the [actual retry delays](../../shizuru/engines/phyre/sen3/sen3_active.js#L583) caught none of those passes. It also caught none of the 281 replayable successful popup controls. On 72 controls all matching retained passes postdated the actual successful decision. The recorder samples on a different schedule. Visit caps, timer jitter and unrecorded passes defeat that timing model.

### OCR and saved frames

All 87 pending packets were final. Of them, 83 held verified 1920 × 1080 first-attempt frames. On 48 of the 69 OCR-only pages the frame preceded the first retained terminal pass. Later recognition metadata does not supply later pixels. Across the five archives 267 logged position jobs yielded 266 saved attempts. One exceeded the per-page retention cap and two saved stale attempts dropped frames after retirement. [Replaying recorded recognition](../../shizuru/engines/phyre/sen3/sen3_specimen_replay.py) reproduced all 264 comparable cell lists, including 171 pending. No new recognition or capture was needed.

Using the production Japanese token filter, the 69 OCR-only pages went from 895 to 1,235 covered targets out of 1,402 between first and last publication. Complete pages went from 18 to 41 and complete rows from 49 to 89 of 124. All 1,166 comparable final centers were inside the anchored renderer boxes. Another 80 of 1,246 final cells lacked a unique reference. Reveal, timing and user retries differ across frames. These counts do not measure physical accuracy or isolate the effect of retries.

## P2 · Auto placement

Terra matched **20 negative area reports on 12 pages** to 23 eligible rejection events. All 12 had English and a first-attempt frame. Nine had bound OCR, including three with complete Japanese target coverage. No page in this group reached a renderer edge or bitmap submission. No `no-safe-edge` failure occurred. The placement-only case had one Japanese target, an undecided native outcome, no OCR match and a second frame discarded after retirement. A negative area report arrived about 107 ms before invalidation. One other page later lost foreground eligibility.

I used the actual [offscreen surface](../../overlay/surface.cjs), [subtitle renderer](../../overlay/surface.js) and [edge picker](../../overlay/subtitle-placement.js) with the installed official English and a 1080p client. The measured top and bottom bounds and original edge matched the first logged submission on all **408** controls. For the failures, the wrapped bounds were measured offline.

| Trial on the same 12 failures | Result | Limitation |
| --- | --- | --- |
| Reapply the current area function to published OCR cells alone | 2 candidate bands | Both use neural OCR. This bypasses provider eligibility and serves only as a diagnostic. |
| Project the 34-form trial's maps through the existing native Auto path | 9 candidate edges, six top and three bottom | No observed overlap with retained runs. Two of 32 previously submitted trial pages changed edge. One more trial page had ended pending. |
| [#22 full-width first-dispatch origin band](cs3-placement-anchor/README.md) | 12 candidate edges, seven top and five bottom | Observation gaps and a control escaping the band preclude a safety guarantee. |
| Protect only the first glyph | 2 of 12 choices intersected retained text | Also intersected text on 52 of 378 testable controls. Reject this shortcut. |

For the origin trial, the first retained typed dispatch supplied the vertical origin. The existing hypothesis pads by 96 native units above and below, allows 48 for the first row and 52 per additional authored row, and clips to the client. Its decision inputs exclude later draws. After English, eligibility, origin and the first refusal, all 12 had some time before the first recorded suppression or close. The shortest interval was 107 ms. One origin arrived after the first refusal. These are opportunities in the event history, with no measured delivery budget.

The band contained all 53 subsequent measured body runs and three auxiliary runs on the 12. It was testable on 378 of the 408 submission controls, containing 1,832 body and ten auxiliary runs. On 39 controls it changed the edge from top to bottom. Of 59 controls with later published OCR, one had 12 cells beginning at y = 113, above the modeled top of 113.924. The selected bottom edge cleared them. The owner state, label clearance and movement between observations remain unproven. A submission is a pipe write. The original overlay's visibility and readability remain unknown.

## P2 · English identity and decoding

All five attachment-time hashes and configured paths matched the active [v5 reader](../specifications/cs3-local-official-english.md) index (SHA-256 prefix `ff8e7ca1518accee`). I verified the 460 installed pairs with Kotarou's offline checks. Capture-time replacement between observations cannot be ruled out.

The decoder reproduced all 453 displayed Japanese projections and spans from the saved slices with a synthetic terminator. All 442 qualified installed operands also matched the inspected extent and page count. The reader reproduced all 440 recorded English sources and methods, including the 74 frozen positives (22 single, two anchored and 50 inferred by equal count). The nonfinal checkpoint resolved offline. Word choice does not test [official correspondence](../../VISION.md#62-cold-steel-iii-official-localization-retrieval). Equal counts can hide redistribution.

| English flags | Evidence and offline result |
| --- | --- |
| 7 execution conflicts | Three pages from one preparation have indexed candidates under hypothetical identities. Three other pages have no mapped command, including one with five possible Japanese sites. One more has no mapped page. Exact bytes cannot resolve an execution conflict. |
| 2 unverified displays and 2 unsupported sites | Each has a qualified opener and an available inferred continuation span if fresh execution and display evidence can be obtained. The two unverified displays invalidated about 13 and 36 ms after the initial host event. |
| 1 qualified unmapped command | A localized menu block interrupts structural pairing. A private, fingerprint-checked singleton trial supplied one candidate. |

**Continuation model.** Of 300 displayed preparations, 115 were multi-page. With continuation identities masked, the model reconstructed all 147 known continuations in 111 fully qualified preparations. I repeated this using only the prefix through the requested display. The four misses above came from three more preparations. The last group lacked a qualified opener. All 906 mutated pairings failed. A fresh rebind was a modeled precondition, unavailable on the four misses. Do not infer identity from the previous page or install those four results.

**Singleton model.** Kotarou compared a unique 20-instruction block, ignoring only two localized menu labels while preserving selectors, trailing values, ordered edges, outside-entry constraints and all seven noncrossing talk slots in the paired function. I reran the in-memory reader trial. Only the intended single-page row was added. All 50,587 existing commands and 72,970 results were unchanged. Eight invalid requests and ten structural or framing mutations were withheld. A changed resource invalidates the evidence. No index was written.

**Decoder failure.** One record stopped at an unsupported inline item substitution at byte 23. The 24-byte prefix ends before the operand. Three different installed commands match it with different item operands. The remaining bytes, intended item, displayed text and correspondence are inconclusive. It counted only as a native failure.

**Historical comparison.** I matched 61 qualified displays to #69 by executable, resource, opcode, PC and exact page span. Of the 35 pages addressed by [#71](cs3-correspondence/function-150.md), 34 had fresh qualified matches. All 34 resolved to the expected source. There were 21 submissions and 13 awaiting an area at close, including 11 invalidated within 100 ms. One hypothetical continuation corresponds to the remaining span. The hash-checked #69 replay still showed 163 unchanged successes, 35 recovered by v5, two unresolved commands and all 245 altered #71 requests rejected.

## Verification and next check

Kagari verified the ledger, archives, replay, controls, timing and integration of the experiments. Astra supplied the native replay and guard tests, Kotarou the decoder and correspondence checks, and Terra the placement analysis. [Assignments](https://github.com/KventinDorvardJP/project-shizuru/issues/83#issuecomment-8118976356) · [Verified settings](https://github.com/KventinDorvardJP/project-shizuru/issues/83#issuecomment-8119006435)

Windows x64, Japanese Steam CS3 build 16668702, CPython 3.12.10, Node 24.22.2, Electron 44.10.1. Use the reviewed checkout, unchanged installed resources and saved batch. The private helpers remain outside Git under `.local/issue83/`. From the repository root, run Python helpers with `.\.venv\Scripts\python.exe -B -X utf8` and JavaScript helpers with Node except the offscreen Electron measurement.

1. Use the saved preview, [archive verification](../specifications/cs3-native-specimens.md#archives-and-recovery) and private `audit.py`. Join by attachment and page, falling back to record ID for the decoder error. Replay the manifest's latest filenames using [the offline reader](../../shizuru/engines/phyre/sen3/sen3_specimen_replay.py).
2. Use `balanced34/vm.cjs controls`, `balanced34/whole.cjs controls`, `balanced34/projection.cjs`, `balanced-check.py` and `sensitivity.py` with the retained paired inputs. The 34 additions comprise 12 unvoiced exact starts, 20 unvoiced separator entries and two voiced separator entries. Compare baseline and candidate in separate fixture runs. For `balanced34/regression.cjs` use the [#63 regression inputs](cs3-popup-geometry/README.md#cost-and-reproduction). Only the fixed table-size expectation changes in the tests, in memory.
3. Use `kotarou/review.py`, `kotarou/continuations.py`, `kotarou/regress.py` and `repeat83.py` for the active and historical readers. Use `wrapinput.py`, the isolated `edges.cjs` Electron surface and `combined.cjs` for wrapped placement. No helper needs the running game.
4. Focused Python tests passed 151. Node passed 186 with five optional skips. Two skipped cases passed separately on the Chapter 2 subset. The remaining three require the historical capped P, combined composition and split popup receipts. In the paired source and hook suites, the baseline, 37-, 34- and three-form trials each passed 134 with five optional skips. The 39-form trial failed two tests. The paired suites overlap the baseline tests.

**Owner decision.** I recommend accepting the offline assessment and considering a separate popup qualification. If authorized later, use the [agent-assisted setup](../../README.md#agent-assisted-live-validation) with the same v5 index, `--indices`, boundaries, status, hybrid OCR, Yomitan, mouse lookup and Auto. Leave collection off. Wait for terminal readiness. On a naturally encountered target and a nearby control, compare native timing, early Shift fallback, first and last visible character targeting, English clearance and retirement on advance. Record the displayed session and page locally. A missing target leaves live qualification open. No live or physical checks were performed for #83.
