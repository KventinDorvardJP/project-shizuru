# Sen3 dialogue from PS5 video

**[Issue #64](https://github.com/KventinDorvardJP/project-shizuru/issues/64) · Offline feasibility · 2026-12-17**

A short live experiment is justified. From the owner's recorded PS5 pixels, the probe recovered the Japanese page, corresponding installed English and some character positions on **16 of 19** ordinary dialogue displays. It returned all three on **11 of 14** displays outside detector development. The median wait after the final glyph was 156 ms. One moving page took 1.14 s. The shortest remaining reading time after a successful result was about 1.43 s.

The primary uncertainty is correspondence. Seven returns have single-page evidence and nine depend on matching page order. One common reply has no unique source. The experiment supports reading at this recorded pace. Live capture delay, physical lookup and general console compatibility remain open.

These are research probes on baseline `a8918feb3f613248496a4ab3a44d8a576d5c6ee8`. The [issue thread](https://github.com/KventinDorvardJP/project-shizuru/issues/64) records assignments, verification and the published revision. No production path, hooks, launcher, fallback or priority changed. Only installed resources and local OCR supplied content in this replay. No game process, remote queries, machine translation or live capture participated.

The owner subsequently authorized a separate [cloud OCR comparison](cloud.md) on the 19 first-submission crops. It measures request latency, raw transcription, database resolution and cost. It leaves the offline results below unchanged.

The [live PS5 trial in #65](live.md) measures the main-display path alongside OBS, including repeated results, targeting gaps and time to clear.

## Sample and reference

- **Input.** FFprobe reported a 183.402 s AV1 container, 1920 × 1080, square pixels, 60/1 fps, limited-range BT.709 YUV 4:2:0. Sequential decoding confirmed 11,003 frames, matching the packet count. PTS ran from 0 to 183,367 ms in 16 or 17 ms increments, within 0.34 ms of the nominal clock. The owner identified the source as PS5. File metadata does not independently establish the console build, input hardware or OBS settings.
- **Selection.** We surveyed the entire clip. Three consecutive ordinary pages and 16 scene pages included one to three rows, fast advances, portraits on both sides, camera movement and fades. Field, menu, Teacher Notebook, quest and book views challenged false detection only. The [PC comparison](pc.md) has its own denominators and a visible existing overlay.
- **Visual labels.** Terra annotated the video independently of recognition and scripts. Kagari checked adjacent frames for the last glyph including punctuation on every page. All 19 first-complete frame numbers agreed. The clock starts there, before waiting for the advance cue. End is the first observed fade, clear or replacement, with roughly one to two frames of uncertainty at soft edges. Wider interval checks used sparse samples with closer inspection near dialogue and transitions. Very short unseen events remain possible.
- **Split.** The [PC detector](panel.md) and [search](retrieval.md) were frozen before console testing. Kotarou developed the separate [console detector](console_panel.md) using only [84, 94), [149, 152) and [159, 161) seconds. Four complete crops and part of another reveal overlapped. Excluding displays 1, 2, 3, 10 and 13 leaves 14. This is separation within one recording. The lead saw survey images and reviewed annotations. There was no second blind session.

### What counts as correct

[Scoring](score.py) looks up the independently transcribed Japanese body, including physical rows, in the earlier [#17 command census](../cs3-correspondence/README.md). It strips only observed leading presentation controls and checks installed resource hashes. One visible indentation was represented with the two spaces used in the installed text. Pixels alone cannot establish the encoding of that gap. All 19 visible bodies had a matching Steam projection. Eighteen identified one source each, nine with conservative English and nine with inferred English. The remaining display had 24 matches and no resolved source.

For each return we required the exact Japanese resource, command and operand span while still visible. English additionally had to match the paired resource and digest, command, page boundaries, method and projected text hash. The census predates the v2 reader but the scorer shares its narrow page parser and equal-count policy. Kagari also checked the 16 returns directly in the paired command bytes, skipping voice payloads, splitting on page boundaries, projecting line breaks and comparing English text hashes by ordinal. The seven single-page pairs and all pages of three two-page and one three-page commands agreed. The latter nine lack individual voice anchors. Equal counts can conceal redistributed wording. There is no console instruction trace or English console recording to settle those cases.

Correct here means agreement with the corresponding installed page under that evidence. Official rewrites and omissions stand. The [installed checks](retrieval.md) recover an earlier reviewed omission and withhold English for both sides of a two-Japanese-pages-to-one-English-page case. Synthetic tests distinguish a rewritten continuation and exercise ruby bases. We identified no clear real ruby example in these dialogue samples.

## Recognition and recovery

The green PC advance prompt was a real portability failure. The unchanged detector yielded **zero eligible crops in 5,502 PS5 samples**, including frame zero. The PS5 prompt is a pulsing cross. The console probe searches a half-resolution teal panel for that shape, limits the body near portraits and waits for three agreeing observations. A changed stroke pattern, lost cue, missing panel or movement beyond the tolerance immediately retires the generation. The [synthetic checks](test_console_panel.py) include changed text in the same rectangle. A tiny edit or a completely identical replacement without a visible transition could evade this test.

The timed [replay](replay.py) uses Windows first. If it gets no aligned cells, including failure to identify a page, capped PP-OCRv5 retries the same crop. Conflicting accepted keys veto the result. This policy was chosen on the PC material before the console replay. It can miss improvements to sparse maps and cannot catch a confident wrong first result.

The private [search probe](retrieval.py) builds 72,266 eligible Japanese pages in memory from the verified Steam installation. It uses normalized letter and number trigrams for candidate retrieval, then checks edit distance, complete rows, lexical ends, partial prefixes and terminal punctuation. Plausible competing fragments veto a hit, even in unqualified byte shapes. The original projected glyphs and row breaks supply the recovered Japanese. Only then does the [official reader](../../specifications/cs3-local-official-english.md) resolve the selected span. Nothing predicts or emits the next box. Unsupported forms and absent console variants can still hide ambiguity.

### Timed PS5 replay

Raw means the selected OCR attempt on the first submitted crop, before normalization, including punctuation and line breaks. Edits are summed Levenshtein distances over the manually transcribed code points. Recovered columns count displays once, as correct / wrong / withheld against the reference above.

| Material | Raw exact | Raw edits | Japanese | Official English | Conservative / inferred returns |
| --- | ---: | ---: | ---: | ---: | ---: |
| Outside detector development | 10/14 | 17/301 | 11 / 0 / 3 | 11 / 0 / 3 | 7 / 4 |
| Development overlap | 3/5 | 3/150 | 5 / 0 / 0 | 5 / 0 / 0 | 0 / 5 |
| All | 13/19 | 20/451 | 16 / 0 / 3 | 16 / 0 / 3 | 7 / 9 |

All 19 displays reached an eligible crop after full reveal. There were no missed displays at detection, no eligible crops on the 4,164 sampled ticks outside complete pages, and no spurious, partial, duplicate or late releases. Those negatives include transitions and reveals. The abstained duplicate has no independent English answer. The sample is too small to infer a population error rate.

### Same-crop comparison

[Paired rescans](paired.py) used each display's first actual submitted crop. Both providers ran independently on all 19 crops, including those that would later become stale. Each correct source also supplied the verified English and at least one cell. Both passes yielded the same counts. Times below are warm adapter measurements from the repeat with final boundaries, excluding pacing, detection, matching and presentation.

| Provider | Raw exact | Raw edits | JP and EN correct / wrong / withheld | Median / p95 ms, n = 19 each |
| --- | ---: | ---: | ---: | ---: |
| Windows Japanese OCR | 9/19 | 49/451 | 13 / 0 / 6 | 5.41 / 8.95 |
| PP-OCRv5 mobile, 960 cap | 15/19 | 12/451 | 14 / 0 / 5 | 98.38 / 265.05 |

The first processing pass measured 6.60 / 10.68 ms and 143.57 / 397.27 ms respectively. Load matters. Raw accuracy alone does not predict successful retrieval. The faster Windows path and the slower PP path recovered different pages.

## Character locations

The probe [aligns](../../../shizuru/engines/phyre/sen3/sen3_ocr_alignment.py) recognized rows to the recovered body and maps the resulting centers back into capture coordinates. Indices count original projected Unicode scalars, including LF and spaces. Multi-character Windows rectangles cannot establish individual cells. PP boxes are inferred from recognition geometry. No attempt was made to locate every punctuation mark.

We sampled the first, middle and last letter or number on each of 36 rows, using visible glyphs and nearby advances to place roughly 32 × 34 px cells at about 32.5 px pitch and 46 px line spacing. Kagari reviewed the cells against actual submitted frames, including the final successful crop during motion. A center had to land inside the intended cell at that index. The cell edges are estimates. This tests initial targeting, leaving border accuracy, continued tracking and actual Shift-hover, keyboard and Yomitan behavior open.

| Material | Displays with positions | Letter/number indices located | Inside / outside / absent sampled cells |
| --- | ---: | ---: | ---: |
| Outside detector development | 11/14 | 211/257 | 60 / 0 / 15 |
| Development overlap | 5/5 | 130/132 | 33 / 0 / 0 |
| All | 16/19 | 341/389 | 93 / 0 / 15 |

Twelve sampled cells were on withheld pages. Three more were on display 7, where only 9 of 23 indices survived. I reproduced the second row's PP box bottoms at 87 px in an 86 px crop. The existing bounds check rejected those boxes.

In a post hoc test I reran PP on the same submitted frames for displays 7 and 17. I expanded each side of the actual crop by 0, 4 and 8 source pixels, adjusting the origin for alignment. On display 7 both larger crops preserved the Japanese and English, restored all 23 indices and put all six sampled centers inside their cells. Display 17 still lost the final two marks at every size. No guard was relaxed. The timed score retains the original 9 indices for display 7.

## Timing and freshness

Windows 11 build 26300.9711, Core i7-13700H, 31.7 GiB RAM, x64 CPython 3.12.10, OpenCV 5.1.0 with one detector thread and four FFmpeg decode threads. Windows OCR used the persistent local #15 Japanese word helper. PP used the existing hash-checked mobile models with RapidOCR 3.8.4, ONNX Runtime 1.32.0 CPU, two intra-op and one inter-op threads. Startup took 2,357 ms for the search index, 754 ms for provider initialization and 959 ms for one warm pass through both providers on frame zero. Timings exclude startup.

We replayed source frames [2, 11003) in order, observing every other frame at its recorded timestamp. A sequential decode thread could prefill 240 samples, about 1.39 GiB of raw BGR pixels. This research buffer isolates decoding from timing. It adds no future information to recognition. The replay clock releases a frame only when due. Detector and OCR see no annotations. There is one recognition worker and at most one outstanding job. One job per stable generation suffices. A busy worker skips new submissions until a current crop is eligible. Retired jobs cannot publish.

**Endpoint.** Start at the PTS of the first fully legible frame. End at the first subsequent on-time detector observation that checks the completed job against the still-current panel. English requires a successful reader result, with its source and text digest recorded. Positions require at least one aligned center. They are computed separately and released together when both are available. These are in-memory availability times. No HDMI, capture-card, OBS, decoder prefill, UI transport, display, input or dictionary response delay is included.

| Warm replay, milliseconds | n | Median | Nearest-rank p95 |
| --- | ---: | ---: | ---: |
| First checked English | 16 | 156.18 | 1,141.18 |
| First checked positions | 16 | 156.18 | 1,141.18 |
| English outside development | 11 | 170.36 | 1,141.18 |
| Positions outside development | 11 | 170.36 | 1,141.18 |
| Full page to first submission | 19 | 123.18 | 243.40 |
| Clock release lag | 5,501 | 0.39 | 0.66 |
| Panel detector | 5,501 | 4.15 | 7.99 |
| Submission to worker start | 26 | 0.51 | 1.21 |
| Worker including retries | 26 | 24.24 | 244.66 |
| OCR adapter, both providers pooled | 39 | 10.50 | 228.98 |
| Japanese match | 39 | 0.74 | 1.78 |
| English lookup | 19 | 0.39 | 1.61 |
| Alignment | 19 | 0.29 | 0.84 |
| Completion to freshness check, including abstentions | 18 | 22.61 | 30.28 |
| Retirement after annotated end | 16 | 5.62 | 23.46 |

These rows overlap. Tail readings on 19 or fewer samples are maxima. Withheld pages contribute no success latency. Fifteen returns took under 394 ms. Remaining visible time had a median of 2.07 s. End-frame uncertainty can exceed the measured retirement delay.

- All 5,501 observations reached the detector. Two missed the 33.33 ms deadline after detection, skipping publication and submission on those ticks. Two other submission opportunities encountered a busy worker. There was no backlog.
- Motion caused seven extra jobs. Across 26 Windows calls and 13 PP retries, 13 releases came from Windows and three from PP. There were zero provider conflicts. Eight completions expired, including three valid matches. None was released after expiry. The [PC stress check](pc.md#failure-modes) also suppressed a delayed result across an advance.
- During camera movement, display 9 needed four submissions. Three valid matches expired as the crop moved. Only the fourth was current at release, explaining the 1,141 ms tail. Match time itself was small. Keeping the old geometry would have been unsafe.

## Why three displays were withheld

- **8, moving panel.** The correct body was available even in raw OCR. A one-edit fragment search still found six plausible installed pages. All five jobs also expired as the panel moved. A cleaner image alone would resolve neither ambiguity nor freshness.
- **14, common short reply.** Exact pixels correspond to 24 projected bodies in the earlier census, with 23 distinct English projection hashes. Formatting may contribute to those differences. Multiple matches remain in the preceding page's script. There is no reliable video-only tie-break here.
- **17, final punctuation.** Windows split two rows into four. PP recovered both rows but lost the clearly visible final pair of ellipses. The complete manual query succeeds. The prefix guard withheld the shortened version even with extra padding.

### Comparison with kiseki-texthooker

I inspected the pinned [matching rules](https://github.com/KventinDorvardJP/kiseki-texthooker/blob/7c44ddbef8318fa68909c3804267dd7bbbf3b6ea/README.md#matching-and-checks), [matcher](https://github.com/KventinDorvardJP/kiseki-texthooker/blob/7c44ddbef8318fa68909c3804267dd7bbbf3b6ea/titdb.js) and [fixture suite](https://github.com/KventinDorvardJP/kiseki-texthooker/blob/7c44ddbef8318fa68909c3804267dd7bbbf3b6ea/test/prototype.test.js). The local matcher and test file matched the pinned GitHub blobs. All 43 local tests passed with mocked data. No request to TITDB was made.

- Intact clauses or phrases from either end can survive broken lines. Width folding, known look-alikes with bounded substitutions, and verified ruby removal can improve candidate retrieval. Preserve the original for reading. Require the **whole displayed box** before returning English. The prototype's selected punctuation omissions are risky during progressive reveals like a truncated final pause.
- The reference rejects incomplete boxes, conflicting results and saturated searches. It can accept different records with equivalent results. We require one installed Japanese source even if English agrees. The local search avoids a remote result cap and keeps command and span evidence, at the cost of installation dependence and incomplete coverage.
- The reference uses previous context under narrow Agent conditions and treats OCR captures independently. We scored every display independently. In a retrospective check, restricting the six candidates on display 8 to the preceding file would leave one, but the preceding file still leaves competitors on display 14. File membership alone proves neither scene continuity nor execution. Use context only as corroboration if separately validated. Never choose a next page from order alone.
- A failed match should leave English absent. A later standalone OCR lookup could retain uncertain readings separately. No external fallback, application modification or change to existing reading modes was tested.

## Recommendation

**Recommend acceptance of the preliminary investigation.** The evidence justifies a separate, owner-authorized live diagnostic. It does not qualify everyday use.

| Priority | Evidence and consequence | Response |
| --- | --- | --- |
| P1 for general use | One clip, nine ordinal returns, no independent console English or script identity. Duplicates can produce a plausible wrong page. | Keep ambiguity rejection and source provenance. Separate inferred results in any later trial. |
| P2 | Camera movement can delay a page by over a second. A single recognition crop can omit an entire row of targets or the final punctuation. | Measure freshness and missing cells under motion. Test whether the padding result generalizes without relaxing bounds or prefix checks. |
| P2 | The PC detector transferred to zero PS5 pages. Live capture format, scale, latency and lookup remain unknown. | Verify the actual input format and coordinates before interpreting timing or physical targeting. |

The smallest useful next step is a **two to three minute uncompressed PS5 trial** on the owner's usual capture path, if separately authorized. Verify actual resolution, cadence, color range and timestamp source. Reuse the frozen console probe on roughly 10–15 fresh dialogue displays, including a portrait, a short reply, moving text, two quick advances and a dismissal into a menu. Measure arrival to checked result, drops and clearing without a replay buffer. Time presentation separately if available. Check a few visible character targets with the owner if an interactive diagnostic is authorized. No additional recording is needed for this investigation.

## Reproduction

Use the repository root and local files only. The [v2 reader setup](../../specifications/cs3-local-official-english.md#prepare-and-check-an-installation) covers Japanese Steam build 16668702. Prepare the separate [#17 metadata](../cs3-correspondence/README.md#reproduction) from the same installation. The commands below use the local name `.local/i17-index-complete.json.gz` for that output. Use the [OCR environment and models](../../../README.md#opt-in-hybrid-ocr-trial), [Windows Japanese helper](../cs3-local-ocr-comparison.md) and a private directory under ignored `.local/`. The helper build command, if needed in a developer shell, is

~~~powershell
cl /nologo /std:c++20 /EHsc /O2 /Fo.local\i15-bench-words.obj /Fe.local\i15-bench-words.exe docs\investigations\cs3-renderer-research\read-image-words.cpp windowsapp.lib
~~~

Set `$ps5` and optionally `$pc` to the respective private recordings. Choose fresh output names. Keep recordings, derived images, OCR, logs, annotations and indexes private. Replaying needs no labels. For scoring, separately annotate a UTF-8 JSON array of displays with zero-based source frame numbers `start` (first reveal), `full` (last glyph first present) and `end` (exclusive), `text` (Japanese rows joined with LF), and `cells` (arrays of scalar index including LF, left, top, exclusive right, exclusive bottom in source pixels). Check adjacent frames at each boundary and mark cells visually without consulting OCR. The split option applies only to this recording.

~~~powershell
$env:PYTHONPATH = (Get-Location).Path
$env:PYTHONUTF8 = '1'
$probe = 'docs/investigations/cs3-video'
$py = '.\.local\ocr-env\Scripts\python.exe'
$game = 'C:/Program Files (x86)/Steam/steamapps/common/The Legend of Heroes Trails of Cold Steel III'
$index = '.local/i42/reading.json.gz'
$baseline = '.local/i17-index-complete.json.gz'
$truth = '.local/i64/console/truth.json'
$out = '.local/i64/console-replay.json'
New-Item -ItemType Directory -Force -Path .local/i64/console | Out-Null

ffprobe -v error -select_streams v:0 -count_packets -show_entries stream=codec_name,width,height,sample_aspect_ratio,pix_fmt,color_range,color_space,r_frame_rate,avg_frame_rate,time_base,start_time,nb_read_packets:format=duration -of json $ps5
& $py "$probe/replay.py" $ps5 $game $index $out --provider cascade --console --buffer 240 --warm-frame 0 --frames 2 11003
& $py "$probe/score.py" $game $baseline $truth $out --console-split
& $py "$probe/paired.py" $ps5 $game $index $baseline $truth $out
~~~

For the unchanged PC transfer check, use `frames(Path(video), 0, 11003)` from `replay.py` and feed each yielded image to a single `panel.Tracker`. Count nonempty rectangles. See [PC reproduction](pc.md) for separate provider and delayed-worker passes. Wall times and generation scheduling vary with system load.

~~~powershell
$env:CS3_VIDEO_GAME = $game
& $py -B -m unittest discover -s $probe -p 'test_*.py'
.\.venv\Scripts\python.exe -B -m unittest discover -s $probe -p test_retrieval.py
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_sen3_localization.py
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p 'test_sen3_ocr*.py'
node --test ../kiseki-texthooker/test/prototype.test.js
~~~

Unset `CS3_VIDEO_GAME` to skip the installed self-query. The last command uses the separate reference checkout at the pinned revision above. The probes deliberately depend on internal reader and OCR APIs at this revision.
