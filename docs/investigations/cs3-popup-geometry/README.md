# Sen3 popup recovery

[Issue #63](https://github.com/KventinDorvardJP/project-shizuru/issues/63) · [Positioning contract](../../specifications/cs3-positioning-contract.md#measured-popup-continuations-and-additional-commands) · [Exact forms](../../../shizuru/engines/phyre/sen3/sen3_prefix_compositions.json) · [Owner-assisted check](https://github.com/KventinDorvardJP/project-shizuru/issues/63#issuecomment-7825326617)

**Result on 18 December 2026.** A single draw could account for **82 of 112** retained popup displays, including **40 of the 54** nominated occurrences. On the same isolated passes the previous runtime produced zero complete maps. In a separate owner-operated run, all ten newly admitted dialogue occurrences produced native positions, including all three [#62 misses](../cs3-page-lifecycle/production.md#other-observations). The evidence supports the guarded implementation on Japanese Steam 16668702. It does not estimate everyday coverage.

The baseline was `c96971cbffad41f7be8221fc12f16088a7b689f7`. The [accepted #62 revision](https://github.com/KventinDorvardJP/project-shizuru/issues/62#issuecomment-7795574859) had the same Sen3 runtime. Only status and separate video research had changed. Runtime and live build were `5ccef6fe22fd4dac34de81861b7dcad8e37e4b9a`. Tests and the optional [frozen replay](replay.cjs) were integrated at `5b7f94acc21491c631553b55ff49068b9ac72e24`. Windows, Node 24.22.2 and project CPython 3.12.10 were used throughout.

## Paired offline results

[Session A](https://github.com/KventinDorvardJP/project-shizuru/issues/60#issuecomment-7773362635) (`a5f71301bcb74cfda0f6db919a238e94`, `3c19c65`, before #59) logged **252 native, 105 OCR-only and 20 without positions** across 377 displays. The last group comprises 19 failures and one interruption. The original log, 130 session packets and 124 sidecars matched the frozen SHA-256 manifest. Join by session, page and capture time. A file's record number can differ from the page number. Two packets were decoder errors. Of the 128 retained displays, 112 were popups and 16 were system pages. All 249 displays lacking packets already had native output. This is a failure-biased sample.

Each arrow compares current main at the start of #63 with the candidate. **Source** means an admissible geometry plan, including an ordinary plan. **Mapped** requires a complete isolated invocation yielding dismissal-bound cells through the hook and Python host. **Shift** counts pages where the fallback scheduler can offer a job after sampling, using the first retained terminal or partial pass, or no draw when absent. **Open** counts every page still without a complete native map. The recorded column counts pages with OCR in the original A log. Count each display once, across repeats and retries.

| A popup group | Pages | Recorded OCR | Source | Mapped | Verified cells | Modeled Shift | Open |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Plain separator | 9 | 9 | 9 → 9 | 0 → 7 | 0 → 203 | 9 → 2 | 2 |
| Short numeric E/M/B | 19 | 19 | 0 → 19 | 0 → 14 | 0 → 350 | 19 → 5 | 5 |
| `#M_A` cleanup | 16 | 16 | 0 → 16 | 0 → 12 | 0 → 321 | 16 → 4 | 4 |
| Voiced `#K#2C#2P` | 10 | 10 | 0 → 10 | 0 → 7 | 0 → 135 | 10 → 3 | 3 |
| **Nominated subtotal** | **54** | **54** | **9 → 54** | **0 → 40** | **0 → 1,009** | **54 → 14** | **14** |
| Related forms | 49 | 47 | 0 → 49 | 0 → 42 | 0 → 1,120 | 49 → 7 | 7 |
| Other retained popups | 9 | 3 | 2 → 2 | 0 → 0 | 0 → 0 | 3 → 3 | 9 |
| **All retained popups** | **112** | **104** | **11 → 105** | **0 → 82** | **0 → 2,129** | **106 → 24** | **30** |

Of the 82 recovered pages, 81 previously had OCR and p276 lacked positions. No native rate for all 377 can be reconstructed from these packets. Full installed source operands gave 253 → 347 admissible plans on 351 identified A dialogue occurrences, preserving all 242 prior native plans. Source admission alone cannot establish draw success on the others.

A separate occurrence, session B `9e524a19d77641319a7299df7606bc1d` p2, had an unvoiced `#E_8#M_2#B_0` separator, previously OCR. Source and complete mapping both went 0 → 1, cells 0 → 26 and modeled Shift 1 → 0. Invocation 1175 qualified. Invocation 1597 supplied only the initial dispatch and correctly withheld.

## Why positions were missing

- **Plain separator.** All nine preparations already passed source admission. Display started at the first body byte while the measured parser and popup input started one byte earlier on `03`. The ordinary binding missed that entry. Seven original decisions reached 640 visits. P22 and p29 retired without a final native decision. Seven of the 20 retained terminal passes showed `03` and a fresh body dispatch together. P11 and p20 had terminal rows without the required transition. A separate direct-body model preserved the same seven maps and 203 cells on both revisions. None of A's 242 previously native dialogue pages was a plain continuation.
- **Numeric E/M/B.** The previous source rules rejected all 19. Eight unvoiced and three voiced spellings qualified for source plans. After the separator, unvoiced body offsets are 13 or 14 bytes. A valid five-byte voice instruction adds five. P16, p106, p138, p155 and p261 lacked the joint pass. The [table](../../../shizuru/engines/phyre/sen3/sen3_prefix_compositions.json) preserves exact spelling and voice state.
- **Motion cleanup.** The earlier mapper withheld the entire group at source. Nine captures drop the full leading composition. P285 and p359 retain five scalars from `#B[3]` or `#B[7]`, p332, p333, p346 and p350 retain three from `#2C`, and p338 retains eight from `#B[0]#2C`. Only the ordinary body supplies targets. The source cursor advances over all authored commands, including removed ones. The long numeric spelling at p283 is a single literal case. P125, p169 and p350 lacked the joint pass. P25 revealed 10 + 6 of 10 + 8 characters.
- **Voiced K.** All ten failed the earlier source policy. Require byte offsets `0 → 5 → 7 → 10 → 13` with the qualified voice, K, color, P and body dispatches. Cleanup retains six command scalars. Captured index 6 projects to dictionary offset 0. P340, p345 and p355 lacked complete dispatch detail in a terminal pass.
- **Related forms.** P40, p70, p108, p112, p127, p133 and p296 had terminal rows without a complete matching prefix in that invocation. The remaining 42 met the same standard as the nominated groups.
- **Outside the recovered set.** P122 needs ruby-specific evidence. P165 and p322 stopped during earlier layout inspection. P323 and p324 lack an invocation. P329 lacks detailed command transitions even in its no-draw records. P371 shows only a partial reveal for a different form. These seven stay excluded. The two previously admitted pages p166 and p370 supplied no complete draw in the isolated replay.

The 67 additional ordered combinations have 60 joint examples by spelling, entry and voice in A. For seven combinations (p40, p70, p106, p108, p127, p133 and p155), the detailed typed parser steps and terminal body rows survived separately. This supports testing those precise source plans. **No split pass earned a map.** Live p8, p38 and p62 later supplied complete draws for the forms at A p40, p70 and p155. The other four await fresh complete evidence.

## Safety and measurement

The [#41 measured sampler](../cs3-native-recovery/README.md) and [#62 page lifecycle](../cs3-page-lifecycle/production.md) still own their respective decisions. A layout visit cannot advance the displayed page. The new geometry plans run only at the verified popup sites. They check the prepared owner, raw external source and page snapshot. A matching effective cursor alone is unsafe because a different base can be offset to the same byte. Plain continuation input can name the separator or the first body byte. The display, input, dispatch and current typed owner must agree on the chosen route.

One enabled mode-3 invocation must account for every required dispatch, empty prefix scratch, wrapper, authored row, glyph key and measured advance. Recheck the owner and bytes through publication and monitor binding afterwards. Withhold for a later conflicting, unfinished or partial pass. A missing preparation-time owner blocks new native geometry. An independent later typed binding may still allow Shift OCR. A known owner conflict cannot bind. No changes to text cleanup, OCR tuning, placement, opt-ins, the five sampling windows (up to 400 ms and 128 visits each), or the 75 ms poll.

### What the replay establishes

1. Decode the prepared slice and use the original display cursor. Replay each terminal or partial invocation independently through the production hooks, once per OCR setting in the paired investigation. There were 252 terminal and three partial invocations in A. Five pages had neither. The first complete success per display also occurred on its first retained terminal pass. A later failed pass can still suppress publication in a real sampling window.
2. Pass the events to the real Python diagnostics. Check the capture suffix, lookup projection, every scalar index, measured rectangle and close. The regression calculates expected widths from recorded glyph metrics, fixed or half-width class, height, font units and stretch. It advances indices over retained commands and authored newlines without making them targets.
3. The recorder omitted preparation RDI. Model it from the first typed binding. Fill a missing operand head with inert `02` delimiters preserving offsets. Model missing caller slots, entry register state, persistent command flags, scratch termination, readable memory, callback scheduling, cutoff and close where the receipt lacks them. No missing dispatch is supplied for a reported recovery. For the 109 A popups and B p2 with identity, full installed operands and padded replays gave identical case results. The alternative direct-body route is a separate simulation.
4. For Shift, use the real fallback scheduler with a modeled current 1080p viewport and Shift held after the wait. No pixels or OCR worker are involved. P165, p166, p322–324 and p370 lack a usable binding in this isolated schedule. Including p370's earlier typed no-draw invocation permits a job. A job indicates eligibility only. Across the 103 selected A pages, modeled fallback went 103 → 21.
5. A second decoder comparison covered 484 slices (112 A, B p2 and 371 older). Captures, spans and OCR snapshots were unchanged. The non-popup comparison was identical and older source admission stayed at 360/371. For A, 363 installed Japanese identities and all 360 published English source locators and methods matched. Three commands remained unmapped. Within the 112 retained popups, 108 had corresponding English, p219 had an unmapped command and p165, p322 and p323 lacked identity. Equal-count results remain inferred.

### Corrections and controls

Review found modeled P1 failures involving a substituted source base, a second typed popup using the same text, and lost Shift eligibility without preparation proof. A P2 case exposed off-screen ordinary cells. The corrections were integrated before the live run. In 901 paired A/B scenarios, all 345 negative cases withheld positions, including 16 split and three no-draw/partial sequences. All 18 substitutions after publication retired at the binding poll. Without preparation ownership, all 104 selected A/B pages withheld new geometry and preserved a job on a later typed binding. Known conflicting owners failed closed.

All 42 available older positive controls (948 cells, from 56 named #35/#41 receipts) matched. The #62 pair p165–166 and triple p322–324 passed 16 update/draw, early/late-window and OCR combinations. Separate checks covered 26 lifecycle cases, ten ordering cases, failed optional hook installation, and 16 installed-script runs through identity and translation with recorded frames and modeled presentation. Fast p369–371 still published immediately in order. P113 now returns 35 native cells in six visits. P329 still rejects at source. Repeated identical adjacent bodies, skips, source changes, close, reset and stale callbacks were included. Three-page deferral remains replay-only.

## Owner-assisted run

Session `0db3e115e26f4bb9ac2ef35cbc78fe9f` ran at 1920 × 1080 borderless. The owner operated CS3 after the terminal reported `sen3: ready`. The full-client viewport reported `fullscreen-window`. Boundaries and the persistent panel were on. Specimen collection was off. The launcher used these options from the repository root.

```powershell
npm.cmd --prefix overlay start -- --full-client --indices --yomitan --mouse-lookup --hybrid-ocr --official-english --official-index .local/i42/reading.json.gz --subtitle-position auto --log
```

Private instrumentation correlated page, projection and lookup request IDs, English text digests and Auto presenter commands. It did not collect native draw specimens. Installed Japanese spans, official English locators, methods and returned text were checked again after the run. A presenter command establishes submission. Physical feedback came from the owner, who reported that the checks looked good. The owner did not provide a separate visual judgment for every page.

### Comparing the same dialogue

The prior [1280 × 720 run](../cs3-page-lifecycle/production.md#owner-assisted-check) was `811cdb38f3db484abb5a00483ef2dcc6`. P44, p58 and p63 were **source rejections with zero visits**. All three had time to bind. Their failures did not show premature retirement. The association of p44 with the owner's earlier missing-row report was tentative. Matching file identity, command, page span, raw bytes and captured Japanese now ties each occurrence to both A and the new run.

| #62 page | Earlier result | Frozen A evidence | #63 page | Native cells by row | Auto submission |
| --- | --- | --- | --- | --- | ---: |
| 44 | 21 OCR cells twice, no reliable Auto area in 32.15 s | p80, joint | 48 | 13 + 15 + 10 | 1,672 ms |
| 58 | No positions in 25.15 s. Windows found no reliable match, PP-OCRv5 timed out at 2.005 s and focus loss cancelled the retry | p155, split | 62 | 14 | 780 ms |
| 63 | 20 OCR cells twice, lookup at index 12, no reliable Auto area | p160, joint | 67 | 11 + 12 + 10 | 1,698 ms |

These are fresh native positions. The earlier A coordinates were never reused. Submission delays start at the new page's pending event. No dictionary selection was recorded on these three pages.

All **68** identified #62 displays had a unique exact match. They went from 57 native, six OCR-only and five without positions to **67 native and one OCR**. All 57 native controls remained native. Nine gains involved new source plans. Earlier p15, now p19, already had an admissible plan. Timing, inputs and resolution differ, so that tenth gain cannot be attributed to #63. Comparing the same 65 identified ChrTalk operands from #62 offline gives 55 → 64 admissible source plans.

### Actual 1080p coverage

The new session had **71 ChrTalk displays**. Their installed operands went from 60 → 70 admissible plans. Live output was **70 native with 1,542 cells**, plus one via Shift OCR. All ten additions below were previously OCR-only in A and yielded **257 native cells** here. The plain separator and voiced `#K#2C#2P` groups were not encountered. They remain replay-only.

| Live p | A p | Entry and commands | First captured index | Cells |
| ---: | ---: | --- | ---: | ---: |
| 8 | 40 | Voiced start `#k` | 0 | 9 |
| 14 | 46 | Separator `#E[9]#M_G#B_0` | 4 | 37 |
| 33 | 65 | Separator `#E_0#M_0#B[4]` | 5 | 25 |
| 38 | 70 | Separator `#E[C]#M_H#B_0` | 9 | 20 |
| 41 | 73 | Separator `#E_8#M_0#B[4]` | 5 | 30 |
| 48 | 80 | Separator `#E[1]#M_A#B_0#0U` | 0 | 38 |
| 58 | 151 | Separator `#E_4#M_2#B_0` | 0 | 28 |
| 62 | 155 | Separator `#E_0#M_4#B_0` | 0 | 14 |
| 67 | 160 | Separator `#E[9]#M_2#B_0` | 0 | 33 |
| 75 | 189 | Start `#8K` | 0 | 23 |

- **Lookup and lifetime.** P14 had seven matching Yomitan popup reports spanning all three rows, including captured indices 4, 17 and 32. P2 included keyboard selection from index 0 and mouse selection. Across the page checks, 33 of 35 distinct selection requests yielded a visible matching query, including 28 of 29 mouse requests. P2 index 5 and p9 index 4 had no matching visible report before the next selection. A missing response alone does not identify a mapping defect. Separate quest-list responses are excluded.
- **Fallback.** On p4 a native result displaced an OCR attempt in progress. P72 (`#3K#1U`, earlier p68) stayed current for 17.286 s, received 22 bound Shift OCR cells and returned five matching lookups. P73 (earlier p69) followed once, with 28 native cells and four matching lookups, then closed. Both pages submitted their own English. This verifies the visible pair in order. Internal traversal and rapid skips were checked separately in replay.
- **Whole session.** Three other system displays mapped natively. P51 matched the earlier quest-start notification by text, with conflicting execution identity, no dismissal binding and no English. P76 was a bound system page without qualified native geometry. English resolved but no Auto submission was observed in the roughly 0.77 s before shutdown. These two remain out of scope. Across 76 displays there were 73 native (1,636 cells), one OCR and two without positions. All 73 native index sequences matched the captured scalars after projection. There were 75 matching English results (51 equal-count inferences and 24 single pages) and 74 matching Auto submissions. The log records one background/fresh-page suppression. Shizuru detached with exit code 0 and zero unresolved pages. CS3 was left running.

## Cost and reproduction

The adapter does more work on newly eligible pages. For an isolated, alternating comparison on the same Windows machine, use two Node VM contexts with the baseline and candidate decoders. Warm up for three rounds and time eleven more, reversing order each round. For each decode round, process the 351 full A dialogue operands six times. For a sampler round, repeat the 82 positive pages twice in a reused hook harness per version. Include preparation, the retained joint pass, modeled cutoff and dismissal. Check that no timers remain after each page. Take elapsed time per page, then the median across rounds.

| Operation | Baseline median (range) | Candidate median (range) |
| --- | ---: | ---: |
| Decode full operand | 23.9 µs (22.4–44.9) | 31.9 µs (29.6–36.3) |
| Hook VM through dismissal | 839 µs (753–1,160) | 1,661 µs (1,155–2,335) |

The VM includes simulated memory and callback overhead. The baseline often rejected immediately. This does not measure game CPU use or frame rate. For a separate live observation, pending-to-native log delays on the 57 previously native matches were 1,533 → 1,599 ms median and 1,867 → 1,864 ms p95 (nearest rank). The ten new maps took 703–1,722 ms with 195–328 visits. These times include reveal, scheduling and sampling. The two sessions differ in resolution and pacing.

Run from the project root. The optional frozen test needs the owner's private #60 snapshot. It checks the page sets in [replay.cjs](replay.cjs), reconstructs rectangles and prints group totals. For public tests alone, omit the three private evidence variables and the final two lines.

```powershell
$env:PYTHONPATH='.'
$env:SHIZURU_TEST_PYTHON=(Resolve-Path '.venv/Scripts/python.exe').Path
$env:SHIZURU_K_PREFIX_SPECIMENS='.local/i21-chapter2-evidence/specimens'
$env:SHIZURU_SYSTEM_RECEIPT='.local/i37/6fd140ab76f342fa8e7e796e8d4bf7f7.jsonl'
$env:SHIZURU_POPUP_SPECIMENS='.local/i60/snapshot'
$files=(Get-ChildItem -LiteralPath tests -Filter '*.test.cjs' -File).FullName
node --test --test-reporter=spec $files
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p 'test_*.py'
node tests/overlay-renderer.cjs
node tests/overlay-subtitle-layers.cjs
node tests/overlay-subtitle-layers.cjs prefix-composition
$env:SHIZURU_K4_SPECIMENS=$env:SHIZURU_K_PREFIX_SPECIMENS
node --test --test-name-pattern='retained exact-start #4K|retained split, missing, capped' tests/sen3-k4.test.cjs
```

Node passed 302 tests and skipped five optional archive cases. Two of those passed separately on the 329-record Chapter 2 subset. The remaining three need the full 492-record composition archive, the complete set of named split receipts or the missing capped P receipt. Python passed 260 tests. The three offscreen Electron checks passed, including scale changes, lookup and Auto retirement. See the [lifecycle reproduction](../cs3-page-lifecycle/production.md) for the earlier paired fixtures. Private packets, game data, index, live traces and developer analysis scripts remain local.
