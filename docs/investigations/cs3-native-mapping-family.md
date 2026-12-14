# Choosing the next CS3 native mapping family (#27)

**Recommend the sole leading `#4K` on an unvoiced, exact-start page ending in `02`.** All 18 retained occurrences failed native admission at zero visits. Each had at least two complete draws from which the existing measured mapper reconstructed the same indexed layout. Five qualified `#3K` pages supplied the closest control. Of the 15 Chapter 2 candidates, 13 received OCR lookup cells during play. This makes a bounded extension worth qualifying. Its effect on general gameplay coverage and physical targeting is unmeasured. [Assignment](https://github.com/KventinDorvardJP/project-shizuru/issues/27) · [Current source policy](../../shizuru/engines/phyre/sen3/sen3.js) · [Earlier control-family evidence](cs3-control-family-coverage.md)

## What survives

Offline audit on Windows x64, CPython 3.12.10 and Node 24.22.2, with source and mapping rules at `34920725863e21cf620a0d8a39be21f4bad55da2`. The specimen headers from all nine attachments identify the same Japanese Steam executable fingerprint, build 16668702. Session and bundle columns below use unique prefixes. The checkout is the matching log's HEAD. The bundle hash identifies the observer actually recorded, including work between commits.

| Session | Schema | Log HEAD / bundle SHA-256 | Observed pages | Retained metadata | Verified images |
| --- | --- | --- | ---: | ---: | ---: |
| `d2c2a7c4` | v1 | `e08713a / b9ced306f0e7` | 3 | 3 | 0 |
| `fed2ed38` | v1 | `e08713a / b40f2047ff45` | 15 | 15 | 0 |
| `7a509ce7` | v2 | `b6130da / a07c4252ee58` | 3 | 2 | 0 |
| `735dc264` | v2 | `b6130da / a07c4252ee58` | 7 | 3 | 3 |
| `aa8c0e77` | v2 | `139317e / a07c4252ee58` | 130 | 98 | 93 |
| `1164cce1` | v2 | `139317e / a07c4252ee58` | 24 | 18 | 18 |
| `dc5e3e63` | v2 | `ee95e4a / a07c4252ee58` | 13 | 10 | 9 |
| `d04c2b9d` | v2 | `81f4eb2 / a07c4252ee58` | 26 | 14 | 14 |
| `b9b6c976` (Chapter 2) | v2 | `d05b07e / 9cd814231901` | 384 | 329 | 304 |
| **Total for these attachments** | | | **605** | **492** | **441** |

- **Occurrences and copies.** The rolling store has 492 readable packets keyed by full `session.session_id + native.record_id`. Join a displayed page using the session and `native.page_id`. All 492 page IDs happened to be non-null and equal to their record IDs within the session. A decoder failure can lack a page ID. There are 491 final packets and one checkpoint (`7a509ce7`, record/page 3) with no retained retirement. Repeated text across sessions remains separate. The 441 referenced BGRA sidecars passed decompressed length and SHA-256 checks. The other 51 packets still contribute native evidence.
- **Chapter 2 snapshot.** All 634 receipts in the manifest (SHA-256 prefix `d42f3151cee3`) matched size and digest in both locations, including the full log, 329 packets and 304 sidecars. The snapshot adds zero occurrences. The log records 1,453 writes and 71 prunes, with no agent or queue drops. Of 384 displayed pages, the 329 retained include all 233 explicit native failures, all 78 without a terminal native result and 18 of 73 native successes. All 55 missing packets belong to sampled pages. Only 16 of the 18 retained successes carry the control label. Images belong to particular OCR attempts and compositor times. No pixel-to-draw timing assumption enters the reconstruction. [Chapter 2 log and manifest details](cs3-live-official-subtitles.md#chapter-2-opening-evidence)
- **Recording limits.** Across the rolling store, 44,110 observed parser invocations left 3,032 retained invocation records containing 7,348 draw visits. The ledger retained early, recent and milestone passes. Thirteen packets pin a first renderer anomaly, all truncated invocations, with no first terminal milestone in those packets. No writer-stripped invocation arrays were found. The retained transport and writer counters show zero queue/agent drops and disk errors. Per-invocation caps, eviction, replacement and intervals between windows still limit what can be inferred. The two v1 logs use failed-only logging with session summaries. The later seven have full logs. The two #26 physical-check sessions at 20:21 and 20:54 have log outcomes only, with collection off. [Recorder limits](../specifications/cs3-native-specimens.md#operational-limits)
- **Legacy evidence.** All eight `cs3-render-observation/1` packets opened. The six original published uncompressed hashes (five renderer packets and the separate ruby reconstruction) matched. Both later pair manifests and their native payloads and six BGRA frames verified, as did the intervening fresh-preparation hash. The earlier held summary `i10-r2-held.json` has no retained frame rows. The three December 5 full logs match the research hashes. Their 220 pre-gate failures have no corresponding per-failure geometry in those logs. The #12 checkpoint of 15 files and 52 anchored, metric-replayable runs reproduces in `fed2ed38` alone. [Private-input inventory](cs3-renderer-research/CONTINUE.md) · [Historical log receipts](cs3-renderer-research/README.md#what-the-gameplay-logs-measured)

## What failed

The last retained `native-qualified` decision across 492 packets was a zero-visit rejection on 363 (324 ordinary-path, 33 `#M_A`, six capture-only), exhausted sampling on nine, and success on 28. Another 92 had no such terminal decision. Twelve of the 28 successes carry a failure label. A collector recovery marker on 446 packets describes a later typed terminal draw. Publication requires its own native decision and host receipt. For example, the first failure on `d2c2a7c4` record 2 came from shadow source planning. Its qualified sampler then rejected the page at zero visits. Two later typed draws reconstructed 24 cells, with no native sample published.

Re-decoding all 492 saved slices at the current revision reproduced every captured string. The decoder supplied neither ordinary eligibility nor a prepared geometry entry on exactly the 363 pre-gate rejections. It supplied a source path on the other 129, including all 92 without a terminal decision. This comparison stops at source admission. Binding, renderer correspondence and lifetime require independent evidence.

Among Chapter 2's 226 pre-gate exclusions, the first source command after an optional voice operand started with `#E` on 106 pages (50 voiced), or uppercase numeric/bare `K` on 71 (20 voiced). Fifteen started with binary color `0b`. The remaining 34 had other starts. These are prefix counts. Additional inline controls, entry differences and binding failures can occur within each group. Of the 78 pages without a terminal decision, 75 contain a single printable `#1P` or `#2P` command. That alone cannot establish how sampling would have ended.

The following IDs are Chapter 2 display pages. Recorded outcomes come from the packet and matching log. Reconstructions use only retained operands within one invocation.

| Page(s) | Recorded observation | Replay or limit |
| --- | --- | --- |
| 26, 73, 183 | Sole `#4K`, zero qualified visits. Page 26 first failed admission, then the collector recorded a current terminal body. | Current decoder reproduces the capture but supplies no eligible entry. Page 26 reconstructs 24 cells over 25 captured scalars, skipping newline index 13. Page 73 has eight cells on one row. Page 183 has 33 over three rows with gaps at 9 and 24. Its final retained invocation ended mid-pass. |
| 351, 343 | Page 351, sole `#3K`, published 21 bound native cells in 256 visits after an early empty draw. Page 343, unvoiced E/M/B, published 30 in 384 visits. | Current rules select measured `K` at exact start on 351 and the same-preparation separator policy on 343. Three completed 351 passes independently reconstruct 21 cells. Capture starts one byte beyond the saved separator on 343. |
| 42, 90, 93 | Voiced E/M/B on 42 and voiced bare `#K` on 90 failed before sampling despite current typed terminal draws. Page 93 has the voiced bare `#K` shape too. | Current decoder declines all three. Page 90 has two wrappers and two qualified draws among 12 visits in a completed pass. On 93, three wrappers and 18 visits exceed the 12-draw retention cap. Only two qualified draws survive in that pass. Five anchored runs across the packet cannot complete it. |
| 227 | Unvoiced `#1P` passed ordinary source admission. Sampling exhausted 640 visits with a dismissal binding. | The parser dispatch skips offsets 0–2. Two anchored rows begin at captured indices 3 and 9, with newline at 8. The capture retains the three printable command characters. Full literal-row correspondence fails even with a terminal draw. |
| 151, 153, 371 | Page 151 has voice, waits, size control and a partial flush. Page 153 starts with color. Page 371 was replaced with two retained invocations and no body draw. | On 151 there is no retained terminal pass. On 153 the bytes match, but entry and exit identify an untyped, non-current owner even on the terminal route. On 371 the short observation cannot distinguish a later draw from one missed by the observer. |

The #10 decision replay classified 61 original invocations as six partial/nonterminal, 21 without a draw, 28 other, three held shape comparisons and three fresh conditional command cases. The fresh voice-plus-`#5S` page had early 1/2/2-glyph draws. None of the later three complete passes mapped in `recorded-state`. With command state supplied, each maps three body cells at captured indices 3–5. **Both replay scenarios infer wrapper count from draws.** Two other fresh preparations had no eligible complete pass. The held 13-of-26 partial layout failed, while held 13- and 10-cell layouts reconstructed without fresh preparation proof. The ruby reader reproduced the two historical 20/21-cell reconstructions. These are modeled decisions or layout comparisons. None supplies a recorded production success. [Shadow validation](cs3-shadow-mapper-validation.md)

## Qualification proposed for review

The sole `#4K` target extends one value of the existing exact-start `#3K` family. It avoids combining voice scheduling, separator entries and expression policies in the same experiment. In 13 of the 18 occurrences, a completed pass also retained consecutive enabled dispatches at offsets 0 and 3. In the remaining five, consumption follows from exact prepared bytes, the first anchored scratch span starting at 3, and complete body correspondence. The current decoder reproduced the captured text on all 18 candidates and five controls.

The Python comparison found **52 matching complete passes across 18 candidates** and **15 across five controls**. Each occurrence produced one distinct reconstructed layout. After the first matching candidate pass, the ledger retained 34 further matching passes, 18 empty passes from another caller and two unfinished typed passes. The nine native closes and nine replacements establish lifecycle endpoints. The archive cannot exclude contradictory redraws between windows. Broader voiced families have plausible examples, but the nearest qualified comparison and smallest source change favor sole `#4K`.

For a separately assigned extension, require the exact preparation, sole prefix at the first cursor, no voice or other command, ordinary nonempty authored rows and the `02` boundary. Check the same current typed textbox, effective source bytes, enabled command state and current generation through the complete mode-3 invocation. Account for every wrapper and corresponding guarded body draw in order. Verify the anchored newline/terminal spans, glyph keys, sentinel, transform and measured advances against every captured body scalar. Skip authored newline indices. Withhold partial, conflicting or unaccounted geometry and retire on close, replacement, binding loss or viewport change. Mixed `#4K` plus size (page 22), voiced bare `#K`, and stale owners remain counterexamples to broader admission. [Positioning and lookup contract](../specifications/cs3-positioning-contract.md)

**Feasibility.** The archived operands support offline qualification work for this family. The remaining observation for production acceptance is a naturally occurring current `#4K` page where the proposed path publishes bound native cells, the player targets the corresponding Japanese characters, and those targets retire on close or replacement. That requires separate authorization. Shadow geometry remains diagnostic. Early subtitle placement remains deferred. Official-English retrieval and subtitle visibility provide no character-target evidence.

## Reproduce offline

From the repository root, read the existing private files with the rules at the revision above and the two helpers accompanying this report. The session prefix and record ID locate the original filename. The full session ID and displayed page in its contents are the log join. Keep reader output local.

```powershell
$research = 'docs/investigations/cs3-renderer-research'
$store = '.local/cs3-specimens'
$chapter = '.local/i21-chapter2-evidence/specimens'
$env:PYTHONPATH = '.'
.venv/Scripts/python.exe "$research/replay-k-pages.py" $store
$cases = @(22,26,42,73,90,93,151,153,183,227,343,351,368,371) | ForEach-Object {
    (Get-ChildItem $chapter -Filter ('*-{0:D6}-*.json.gz' -f $_)).FullName
}
node "$research/replay-source.cjs" @cases
.venv/Scripts/python.exe -m shizuru.sen3_specimen_replay --replay @cases
$old = @(Get-ChildItem .local/i10-render-*.json.gz | Sort-Object Name | ForEach-Object FullName)
node "$research/replay-shadow.cjs" @old
node "$research/decision-replay.cjs" $old[0] $old[1] $old[3] $old[4]
.venv/Scripts/python.exe "$research/replay-joins.py" replay .local/i10-c1-replay.json.gz
```

For the inventory, read each metadata gzip with `read_specimen` and count the distinct session/record keys before calling `verify_image` independently. Compare both paths in each snapshot manifest row against its SHA-256. For the Chapter 2 log, unwrap backend JSON inside console messages, join pending pages by full session/page, and select `active-page` or `position-native` with source `native-qualified` and state `sampled` or `unavailable`. OCR samples use their own source. The JS helper appends a zero terminator solely to stop the offline slice decoder. The Python helper reuses anchored-span, metric and measured-page functions. It compares completed passes without simulating runtime scheduling. Eight in-memory negative checks on page 26 withheld cells after independently changing exit ownership, command state, wrapper count, an entire row, a glyph key, the saved cursor, captured text or invocation completion. Original files and filenames were preserved.

All 18 focused Python tests in `test_sen3_specimens` and `test_sen3_positioning` passed. All 59 Node tests in `sen3.test.cjs`, `sen3-specimens.test.cjs` and `sen3-shadow.test.cjs` also passed.
