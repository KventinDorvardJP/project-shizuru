# Sen3 page entry during popup layout

[Issue #62](https://github.com/KventinDorvardJP/project-shizuru/issues/62) · [Accepted observations from #61](README.md) · [Timing contract](../../specifications/cs3-positioning-contract.md#ordinary-continuation-timing)

**Verified live on the original two-page exchange.** Japanese Steam 16668702 inspected the second page within a millisecond. Shizuru kept the first page current until the player advanced 8.094 seconds later. Shift OCR worked on the first page and the second produced a fresh native map. Auto submitted the correct English for each. The original three-page failure was tested in replay only.

## What changes

The game can walk across a page break to lay out a popup. Shizuru used to retire the first page when that walk reached a later page's body. In the [production hook](../../../shizuru/engines/phyre/sen3/sen3.js), a verified walk holds the future pages without sending them. The current page keeps its identity retries, sampling, lookup and subtitle work while its input stays current. A genuine advance can enter a later page directly, skipping intervening pages. No new text cleanup, geometry forms, sampling windows or delay.

A parser can outlive a preparation. The hook records the applied input and preparation for each tracked invocation before dispatch and removes the frame on return. Entry needs current evidence from the same popup, source, bytes and invocation. A mutable input change during an old walk cannot turn that walk into entry. A later preparation can reuse the exact addresses and text. If any additional site fails signature verification or attachment, the original #41 guard stays available. Fault injection at each of the four sites verified this in both capture-only and positioning modes.

An ownership poll can see a real advance before the next cursor. In that case the old page retires and the adapter watches the same preparation for entry or cancellation. This can leave a gap. A verified synchronous relayout may clear activity temporarily, but a held page cannot open there. If the owner changes, the bytes no longer match, the input goes backwards or the popup closes or resets, the hold is discarded.

## Replay results

Baseline [`4865713`](https://github.com/KventinDorvardJP/project-shizuru/commit/4865713330f99be19fd38878f3f623ef6b6ed67c) and [production revision `13a85cd`](https://github.com/KventinDorvardJP/project-shizuru/commit/13a85cd2acba97d55e81ea3fbe8e33b7d24f11ec). Page numbers refer to the original session. The VM assigns fresh sequential IDs. The [recording timeline](README.md#what-the-player-saw) establishes when the pages appeared. The replay **models** missing callbacks, frame arguments, owner continuity, loader fields, scheduling and draws. It uses the frozen source bytes, recorded cursor offsets and the installed JP and EN resources.

| Sequence | Baseline | Production replay |
| --- | --- | --- |
| p165–166 | Two captures 3.533 ms apart in the log. In replay p166 used 640 visits during p165 and did not restart at entry. | Inspection left p165 current. Update and draw each released p166 once. A complete synthetic pass in window one or five used 2 or 514 visits and gave 28 host cells. An incomplete prefix withheld geometry and retained lookup binding. |
| p322–324 | Three captures in 3.145 ms. All three rejected for native geometry at zero visits. | The same geometry decisions. Inputs 0, 114 and 192 yielded three distinct captures, identities and, with OCR enabled and fresh typed passes, bindings. A direct skip opened only p322 and p324. |
| p113 and p329 | Working continuations at inputs 37 and 69. | Both still published promptly and bound on the retained draw. |
| p369–371 | The owner confirmed a rapid advance. P370 and p371 were 1.169 s apart. | Inputs 86 and 180 preserved distinct captures, identities and bindings without waiting for a complete draw. P369's operand came from the installed script matched to p370. Its native packet was unavailable. |

Kotarou built the baseline and candidate replay. Kagari checked the scripts and reran both revisions, including 16 candidate schedules spanning update or draw, OCR on or off, and the first or fifth sampling window. Two initial skip assertions expected the final page to remain active even when the replay wrote the old input back into the popup. In the corrected replay, writing the earlier input back invalidated the final page. A stale callback with the current input unchanged left the final page intact. Neither emitted the skipped page.

Kagari also ran a separate 16-schedule check covering both groups and routes, OCR on and off and a 75 ms poll before entry or no intervening poll. The VM used complete installed Japanese scripts with modeled execution. The host catalog qualified the hook's evidence and the translation worker resolved the five [expected English spans](README.md#why-late-english-did-not-restore-lookup) using the local v2 index. Only p166 and p324 had logged qualified identities in the original failures. The other three correspondences remain modeled.

With OCR enabled, every entered page received a fresh Shift job and a separate Auto opportunity after binding. One fully revealed recording frame per page gave 22, 22, 13, 12 and 9 matched cells on p165, p166, p322, p323 and p324. Only p165, p166 and p323 had eligible Auto areas. The overlay model selected the first and last available cells and rejected stale popup results. Late dictionary, placement and native results could not revive a retired occurrence. These samples cannot establish live selection accuracy or guarantee a subtitle before a fast advance.

## Owner-assisted check

Kagari tested [`d2b189f`](https://github.com/KventinDorvardJP/project-shizuru/commit/d2b189f068d15cffa1d9121712e04a23a577b185) on 17 December 2026. Session `811cdb38f3db484abb5a00483ef2dcc6` used Japanese Steam 16668702 at 1280 × 720 windowed, 120 DPI. The [owner waived the 1080p check for this issue](https://github.com/KventinDorvardJP/project-shizuru/issues/62#issuecomment-7795044794). Mouse eligibility is unchanged. The owner operated CS3 and reported that lookup and English followed ordinary dialogue apart from the reported misses.

The full-client run used indices, character boundaries, persistent status, Yomitan, mouse enabled, hybrid OCR, official English with `.local/i42/reading.json.gz`, Auto placement and logging. Collection was off. The terminal acknowledged readiness before the fresh dialogue. A private observer recorded changes in parser invocations, popup fields, cursor offsets, writes and polls. It also recorded binding, retirement and overlay events. Native times use the performance counter. Subtitle timings use the overlay clock from receipt of each pending page to submission to the presenter. They do not measure the first visible frame. Shizuru shut down with exit code zero and no unresolved pages. CS3 remained running.

### The original pair

**P68–69 matched the original p165–166.** The captured Japanese matched the two frozen texts exactly. Both pages qualified independently at `t0100.dat` PC `0xb204`. The original log captured both pages within 3.533 ms.

| Time from p68 capture | Observation |
| ---: | --- |
| 0.834 ms | A nested mode-3 layout with traversal set and update clear reached offset 89 through 87 and 88. Applied input and popup input were still zero. The matching typed owner and source remained current. No p69 capture or retirement of p68. |
| 3.624 ms | P68 bound on the guarded draw. Native geometry had declined its controls at zero visits. |
| 8,093.010 ms | The game copied consumed offset 88 to the input at the advance site. |
| 8,094.397 ms | A current update with matching input, output pointer and caller chain reached body offset 89. |
| 8,094.431–8,094.453 ms | P68 retired and p69 published once. No intervening poll. |
| 8,097.604 ms | P69 bound on the guarded draw. |
| 9,780.436 ms | The host received the new native result after 328 visits, yielding 28 cells. The old p166 attempt exhausted 640 visits. |
| 13,772.742 ms | Native close retired p69. Later callbacks and reset did not republish it. |

The local reader returned the two [expected English spans](README.md#why-late-english-did-not-restore-lookup) at `0x9afe`, `[0,58)` and `[59,136)`. Their inferred correspondence uses local context and equal page counts. Auto submitted the matching subtitles at 1,784 and 1,696 ms on their respective pages. Shift OCR supplied 22 cells on p68. Its dictionary response matched captured index 1. The owner confirmed using Shift on p68 after native mapping failed, seeing the native map on p69 and deliberately skipping the second Yomitan check. No selection request reached the overlay on p69.

### Other observations

Across the 18 multi-page popups through p69, all 47 pages were captured once, bound and qualified. Each of 29 successors followed a measured input write. Twelve advances reached a current update first. The other 17 walked from the **already advanced** separator while activity was temporarily clear. Activity returned before the first guarded draw, which preceded the next update. These cases had no outstanding hold. Only p68–69 exercised deferral across a future boundary. At p23 → p24 the 75 ms poll retired p23 0.701 ms after the write. P24 captured 2.240 ms after retirement.

Kagari checked the 47 Japanese spans against the prepared boundaries and compared logged English sources and overlay text digests with a fresh lookup against installed resources. All matched. The presenter received 45 matching subtitles. Of the 47 pages, 38 had native cells, six had OCR cells and three had no cells. Six OCR pages produced matching dictionary responses. A response on one cell does not establish full row coverage.

| Page | Observation and limit |
| --- | --- |
| 44 | Likely match for the owner's missing middle row. Windows OCR returned 21 cells twice on three captured lines. The selected first cell worked. Both Auto attempts found no reliable area. The page stayed current for 32.15 s. |
| 47 | The owner's screenshot confirmed the quest-start notification. Japanese captured. Unsupported controls, zero visits, no dismissal binding or OCR publication, and script identity conflict. The separate quest list later supplied native cells and a lookup result. This notification is outside the 18 ChrTalk groups. |
| 58 | The owner reported no OCR map. The page bound and stayed current for 25.15 s. Windows found no reliable match. PP-OCRv5 timed out at 2.005 s. The retry was cancelled as CS3 lost focus. |
| 63 | The owner reported an unmapped top line. Both Windows attempts returned 20 cells. The dictionary opened at index 12 on the second line. Auto found no reliable area on either attempt. |

The logs record cell counts and selected indices. The row observations come from the owner. None of these misses showed premature retirement. OCR coverage, placement thresholds and notification support remain separate from this change. Earlier-input inspection across **three** pages, draw-first release of a **held** page and skips remain replay evidence.

## Reproduction and limits

Windows x64, CPython 3.12.10, Node 24.22.2. From the repository root, the portable synthetic cases need no game data. The remaining commands use locally available Chapter 2 and system receipts. The five optional tests for the older [492-record archive](../cs3-native-mapping-family.md#what-survives) are skipped without it.

```powershell
node --test --test-reporter=spec --test-name-pattern='^#62 ' tests/sen3-k4.test.cjs
$env:SHIZURU_TEST_PYTHON = (Resolve-Path '.venv/Scripts/python.exe').Path
$env:SHIZURU_K_PREFIX_SPECIMENS = '.local/i21-chapter2-evidence/specimens'
$env:SHIZURU_SYSTEM_RECEIPT = '.local/i37/6fd140ab76f342fa8e7e796e8d4bf7f7.jsonl'
$files = (Get-ChildItem -LiteralPath tests -Filter '*.test.cjs' -File).FullName
node --test --test-reporter=spec $files
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p 'test_*.py'
```

The focused selection passed all 17 tests. The wider run passed 295 Node tests and 260 Python tests. The [read-only evidence check](README.md#reproduction) covers 14 frozen packets. It does not simulate new parser calls. The private VM, recordings, OCR frames and live diagnostics remain local. Substituting the newer #60 snapshot for the historical archive gave 44 published terminal draws for `#4K` on both revisions, but failed the archive test's required `#3K` control because that subset is missing.

To repeat the [owner-assisted check](../../../README.md#agent-assisted-live-validation), use the two-page ChrTalk at `t0100.dat` PC `0xb204` in quest scene `QS_0200_02` when accessible. Hold Shift on each fully revealed page, check lookup and English, release Shift before advancing, then dismiss. Compare the applied parser input with the cursor, input write, update, draw, binding and close. A popup without a walk from an earlier input can verify ordinary entry only.
