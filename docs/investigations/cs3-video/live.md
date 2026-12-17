# Live PS5 Sen3 dialogue alongside OBS

**[Issue #65](https://github.com/KventinDorvardJP/project-shizuru/issues/65) · 2026-12-18 JST · Research only**

**A limited local overlay prototype is worth testing, subject to separate approval.** The visible main display supplied usable dialogue while OBS retained the physical input. The probe detected all **12** pages whose last glyph arrived during observation. It returned **9** matching Japanese and installed English pairs with some positions, withheld **3** and produced **0 observed wrong pairs**. Successful checks took **209 ms median, 501 ms p95** from arrival of the complete text. One moving scene yielded only 1.59 seconds of intermittent availability over 7.58 seconds. A fast first result alone is insufficient for reading or selection.

I recommend accepting this investigation within those limits. The next experiment should keep a stable page visible through harmless changes at the portrait edge, retire it on real text or surface changes, and recover missing rows without weakening bounds or ambiguity checks. Verify with new scenes before relying on the result. Physical Yomitan lookup, ordinary daily use and production integration remain unqualified. The owner decides acceptance and further scope.

## Source and controls

The owner operated the PS5. Kagari handled the probes, terminal readiness, monitoring, private evidence and shutdown. OBS 33.0.3 stayed open. The probe never opened the GC551G2 or changed OBS. It started no broadcast or recording and used no game hooks, cloud recognition or specimen collector. Launchers and #63 were untouched.

1. **Streaming Center Virtual Camera.** DirectShow enumerated this software device separately from OBS Virtual Camera and Live Gamer EXTREME 3. Only the exact Streaming Center name was opened. Its advertised 1920 × 1080 / 60 YUY2 and alternate BGR modes gave no game picture. A repeat with FFmpeg signal statistics returned Y min = max = 16, U = V = 128 and zero luma change on all 240 analyzed frames. FFmpeg reported input-buffer drops and about 49 analyzed fps. The first pipe reader stopped its own FFmpeg child after a shutdown timeout. I verified exit. The owner reports a shared default camera. Driver contention and the underlying route were not established. No isolation claim for Akane speech subtitles or OST-detector graphics is possible.
2. **S65A, rejected.** The correct OBS projector window handle, dimensions and near-60 Hz polling concealed a stale window DC. All 5,383 adjacent image subsamples agreed. A back-to-back comparison of the window and the same guarded display rectangle showed different scenes. The visibility guard stopped A at 89.9 s. None of A contributes to recognition or performance results.
3. **S65B and S65C, measured.** I verified the actual main-display game region visually. A four-second check gave 182 arrivals and 178 distinct subsamples. The [projector probe](projector.py) copies only the visible physical rectangle [0, 1920) × [0, 1080) using GDI. No visible bars, offset, crop or scaling. Game-image pixel (x, y) maps to desktop (x, y). The temporary diagnostic occupied a separate left display at (−990, 40), outside the sample. It showed session and generation IDs, persistent status, original crop pixels, numbered center-based outlines and English availability. No English subtitle rendering or dictionary bridge. The owner checked visible boxes. Shift lookup did not apply.
4. **Visibility.** Verify OBS process, projector title, client bounds, main resolution, occlusion and window ownership before and after the copy. B stopped at 60.62 s on guard loss while a page was up. The precise obstruction is unknown. C had fresh state and a 120.03 s interval. A transient loss now clears positions and suspends reads pending the same visible projector, with shutdown on prolonged loss. C had no such pause. A separate 100 ms detector-observation guard reset once during an already withheld reply. A changed scene inside the same projector still needs visual monitoring. Survey stills showed no obvious interfering graphics. Overlay isolation remains unverified.

The display copy uses top-down 8-bit BGRX (BI_RGB), dropping X to BGR. Recognition sees these bytes before any evidence encoding. The DIB has 0–255 code space. We did not measure HDMI or upstream YUV range, OBS conversion, upstream compression, scanout timing or distinct console frame rate. The display data cannot establish an uncompressed camera path. The clock is local monotonic `perf_counter` after BitBlt and GdiFlush, before the second guard, color conversion and handoff. No source PTS or replay prebuffer. Earlier capture and composition delays are unknown.

## What appeared

Terra independently surveyed private stills and white-pixel masks without OCR or script results. I checked the visible bodies, punctuation on adjacent polls, fade onset, transitions and sample cells. I used the first poll showing the final glyph and first visible loss, fade or replacement. Fades can shift an end by several polls. An incomplete last reveal in C never reached a complete sample. C opened on another complete page, with unknown onset. B's last page has a measured completion and no observed end. A short event between polls could be missed.

| Observed interval | Complete reveals | Detected / submitted | JP correct / wrong / withheld | EN correct / wrong / withheld | Single / inferred returns | Sample hits / outside / absent |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| B | 4 | 4 / 4 | 4 / 0 / 0 | 4 / 0 / 0 | 2 / 2 | 21 / 0 / 3 |
| C, excluding initial page | 8 | 8 / 8 | 5 / 0 / 3 | 5 / 0 / 3 | 4 / 1 | 27 / 0 / 12 |
| Combined | **12** | **12 / 12** | **9 / 0 / 3** | **9 / 0 / 3** | **6 / 3** | **48 / 0 / 15** |

No eligible boxes on 2,022 detector observations outside complete dialogue, including reveals, map, loading and field views. No false, premature, stale or late release observed. The 12 pages generated 37 jobs, 25 beyond the first submission per page, and 21 releases including 12 repeats on one page. Separately, the already-visible C page produced 14 jobs, 7 releases of one verified inferred pair and 7 expired jobs. Across all 51 jobs, 19 completions expired including 16 matches. No provider conflicts. Nine PP retries followed Windows OCR. Retiring work on a changed generation prevented delayed publication.

### Trace by display

Poll IDs are local to each session. P numbers identify detector generations, including withheld attempts. Times below use the first correct checked pair. A negative final retirement means the result disappeared before the observed end.

| Session and visual order | Complete to exclusive end, polls | Generation(s) | Result | First ms | Final retirement minus end, ms |
| --- | --- | --- | --- | ---: | ---: |
| B1 | 1034–1446 | P1 | Single | 208 | +7 |
| B2 | 1475–1670 | P3 | Single | 266 | +7 |
| B3 | 1800–1948 | P5 | Inferred | 202 | +7 |
| B4 | 1978–cutoff | P7 | Inferred, first row targets only | 339 | Unknown |
| C initial | Already visible–198 | P4–46 | Inferred, 7 bursts | Unknown | −600 |
| C2 | 226–540 | P48–111 | Inferred, 13 bursts | 501 | −188 |
| C3 | 559–1036 | P114, P116 | Ambiguous reply | — | — |
| C4 | 1077–1241 | P118 | Single | 217 | +27 |
| C5 | 1293–1410 | P120 | Single | 192 | +6 |
| C6 | 1446–1538 | P123, P129, P133, P135 | Incomplete OCR | — | — |
| C7 | 1556–1747 | P137 | Single | 209 | +32 |
| C8 | 1790–1936 | P139 | Single | 177 | +8 |
| C9 | 4481–4729 | P141 | Competing fragments | — | — |

The two shortest observed holds after full reveal were 2.26 s (C6, withheld) and 2.95 s (C5, returned). No subsecond advance was established. C8 cleared on scene dismissal, before the map. A transition directly from dialogue into the menu and controller-to-pixel timing remain unverified.

### Correspondence and targeting

The [frozen search](retrieval.md) builds 72,266 searchable Japanese pages from Steam build 16668702 and calls the [local official reader](../../specifications/cs3-local-official-english.md) only after a unique match. The [scorer](live_score.py) uses visual transcription and the earlier [#17 census](../cs3-correspondence/README.md) via [#64 reference checks](score.py). One indented row used the installed two spaces for the visible gap. Pixels do not prove its encoding.

I separately read both installed resources for every release, checked their SHA-256 digests and decoded the paired instructions from the census. I skipped voice payloads, checked ordered voice lists, split on page separators, projected line breaks, checked Japanese text and span, and compared the paired English position, span and text digest. All 28 releases including repeats agreed, 6 from single pages and 22 by ordinal within two-page commands. The latter 22 cover only four visible pages including C initial. Equal counts can conceal repagination. There is no independent PS5 script identity or console English footage. Official rewrites and omissions stand.

- **C3.** Correct raw reading, 24 exact projected sources in the earlier census and 23 English text digests. No tie-break.
- **C6.** PP lost both final ellipses and substituted an interior character. The manually complete query resolves. One checked abstention and three expired trials. A separate still at poll 1470 produced a checked installed match with 4 px padding, but neither 0 nor 8 px worked. The 4 px OCR punctuation itself differed. This is sensitivity to cropping, with no general repair established.
- **C9.** Both engines read the short body. Eleven fragment candidates met the edit budget. The #64 reference prefix list leaves a leading `#F` after `#1K`. A supplemental exact check including that control found one census source. Other plausible fragments still vetoed release.

Positions count original projected scalars including spaces and line breaks. On first verified releases, 173 of 215 letters and numbers were located. We sampled first, middle and last alphanumeric glyphs across 21 rows using visual cells about 32 × 34 px, 32.5 px pitch and 46 px row spacing. The 48 returned centers landed inside their intended cells. Twelve samples belonged to withheld pages. Three more were absent on B4. This checks estimated centers, without establishing exact borders or physical lookup.

**B4 / S65B P7.** The owner reported the missing second line. The live log contains both rows and only indices 0–8. On [offline rescans](live_padding.py) of the submission JPEG and two nearby survey stills, PP estimated row-two bottoms at 87 px in an 86 px crop. The existing bounds check correctly rejected them. The original crop gave 9/23 targets and 3/6 sample hits on each still. Both 4 and 8 px extra on each side gave 23/23 and 6/6 with the same verified pair. These are lossy stills, with some raw OCR differences. The live path and score retain the original crop.

## Latency, continuity and load

The [consumer](live_engine.py) applies the unchanged [console tracker](console_panel.md) to every other arrival with one latest-frame slot, a three-observation stability gate, one in-flight Windows/PP job and a subsequent current-generation check. Timing includes detection, queueing, OCR, matching, English lookup, localization and that check. No worker backlog, skipped detector inputs or 33.33 ms observation deadline drops. Missed 60 Hz capture slots are separate.

| Warm interval | n | Median ms | Nearest-rank p95 ms |
| --- | ---: | ---: | ---: |
| Arrival to detector start | 3,658 | 3.62 | 5.30 |
| Detector | 3,658 | 3.29 | 5.23 |
| Full to first submission | 12 | 164.01 | 230.51 |
| Submission to worker start | 51 | 0.60 | 1.01 |
| Worker including retries | 51 | 8.60 | 169.66 |
| Completion to check | 32 | 35.72 | 50.80 |
| Full to first current check including abstentions | 12 | 214.26 | 501.44 |
| Full to first JP, EN and positions in B | 4 | 236.86 | 339.26 |
| Same in C | 5 | 209.08 | 501.44 |
| Same combined | 9 | 209.08 | 501.44 |
| Check to return from diagnostic UI update | 28 | 3.34 | 7.73 |
| Full to first successful diagnostic update | 9 | 221.57 | 504.26 |
| Final retirement minus observed end | 8 | 7.23 | 31.78 |
| Diagnostic clear minus observed end | 8 | 8.30 | 32.70 |

Rows overlap. The small-sample p95 values are maxima for n ≤ 19. The UI endpoint is return from a Tk update, before any unobserved monitor delay. The eight final clear times include one early retirement. The other seven cleared 6–32 ms after the estimated end. Poll spacing and uncertainty at fades can exceed those delays.

**P1 for interactive use.** On C2 the checked result was available for 1,586 of 7,577 ms. The 13 bursts lasted 43–236 ms, median 90 ms. The initial page showed a similar pattern. C2 submissions switched between heights of 96 and 110–118 px near the left portrait edge. The white-stroke mask in the fixed text region changed by less than 0.7% of reference ink while complete (XOR against poll 330 in [586, 1084) × [210, 292) at half resolution). The varying crop retired valid generations. The precise cause of the varying contour is unproven. Test body stability separately from portrait pixels, with actual glyph changes and prompt loss still invalidating the results. Never keep stale targets merely to hide flicker.

**P2 for positioning and capture.** The missing row and abstentions on short replies leave gaps in targeting. The display path also missed the requested 60 Hz rate. Keep abstention, test padding on different content and verify continuity before enabling interaction.

| Session | Arrivals / elapsed | Polls/s | Missed slots | Interval median / p95 / max ms | Adjacent repeated subsamples |
| --- | --- | ---: | ---: | --- | ---: |
| B | 2,549 / 60.62 s | 42.08 | 1,085 | 22.81 / 33.36 / 54.63 | 43 |
| C | 4,765 / 120.03 s | 39.70 | 2,435 | 23.95 / 35.37 / 61.00 | 133 |

Rates use first to last arrival. The repeated-picture check hashes pixels on a 12 px grid. The longest runs aligned with black loading transitions (0.89 and 2.14 s). No sustained freeze was evident in observed moving gameplay after A. Polling cannot distinguish all duplicate source frames, upstream drops or OBS rendering losses. No independent OBS render/encode drop counter was available.

Median load percentages below use five 1 s samples before startup, 59 or 116 samples during observation, and five after release. OBS and probe CPU use shares of 20 logical processors. GPU is device-wide NVIDIA utilization. Other desktop work and scene changes were uncontrolled. These are descriptive samples with OBS running, without causal attribution.

| Session | System CPU before / during / after | OBS CPU before / during / after | Probe CPU during | GPU before / during / after |
| --- | --- | --- | ---: | --- |
| B | 17.4 / 23.9 / 28.1 | 1.17 / 1.44 / 1.10 | 2.61 | 37 / 22 / 35 |
| C | 14.8 / 23.1 / 15.5 | 1.33 / 1.37 / 1.33 | 2.71 | 27 / 37.5 / 30 |

The same OBS process remained responsive and the projector was visible after both releases. The diagnostic, local OCR helper and FFmpeg were gone. No independent owner confirmation of OBS frame health was recorded.

**Comparison.** Eleven of 12 timed bodies repeated [#64](README.md) content. The only new timed body was C9. The nine jointly successful pages had a recorded median of 169 ms versus 209 ms live. The full replay gave 16/19 at 156 ms median. Different observation rates, scene movement, load and timing origins prevent attributing any difference to compression. This trial establishes a live route with limitations, with little evidence of new-scene coverage.

## Reproduction and verification

Baseline [`38075c71`](https://github.com/KventinDorvardJP/project-shizuru/commit/38075c71fca9c6c089896f3b969baba3084ea698) plus the research files. [`7051f66`](https://github.com/KventinDorvardJP/project-shizuru/commit/7051f66abb5185d1ac5dc3deb4ba7dcf445a4b32) preserves the exact S65C probe. B used the same display and recognition code with immediate stop on loss (trial file Git blob `9be93a14104b1f3b2e0707c67cc662bac7d3c37f`). The final version adds offline availability reporting, padding checks, a safer handoff on obstruction and explicit logging of gap and stop clears. These last adjustments have synthetic checks and offline rescoring only. No recognition policy changed. See the [issue record](https://github.com/KventinDorvardJP/project-shizuru/issues/65) for settings, evidence provenance and final revision.

Windows 11 build 26300.9711, Core i7-13700H, RTX 4050 Laptop, x64 Python 3.12.10, OpenCV 5.1.0 with one thread, Pillow 13.0.0, Tk 8.6. Use the [earlier installation and helper setup](README.md#reproduction) and local 960-cap PP-OCRv5 mobile models, RapidOCR 3.8.4 and ONNX Runtime 1.32.0 CPU. The two index builds took 2.57 and 2.59 s. Provider initialization and synthetic warmup preceded capture. End-of-run probe RSS was 332 and 336 MiB.

For an authorized repeat, preserve OBS routing. The following commands enumerate names, check only the exact virtual device and summarize blank luma. Never substitute a numeric camera index or a physical device name. This display probe is specific to the measured fallback layout.

~~~powershell
ffmpeg -hide_banner -list_devices true -f dshow -i dummy
ffmpeg -hide_banner -list_options true -f dshow -i 'video=Streaming Center Virtual Camera'
ffmpeg -nostdin -hide_banner -nostats -f dshow -video_size 1920x1080 -framerate 60 -pixel_format yuyv422 -i 'video=Streaming Center Virtual Camera' -an -vf 'signalstats,metadata=print' -frames:v 240 -f null -
~~~

Run from the repository root. Verify visually that the owner's full-screen main projector shows PS5 Sen3 with no bars or other windows. The OBS main handle happened to be the projector here. If it points elsewhere, use the verified projector HWND. Use fresh private paths. Confirm the still against the actual display and check for motion before timing. Wait for terminal `READY`, give the owner the session name, and monitor the source. The separate diagnostic has a Stop button. Stop on disruption or loss of game content.

~~~powershell
$env:PYTHONPATH = (Get-Location).Path
$env:PYTHONUTF8 = '1'
$probe = 'docs/investigations/cs3-video'
$py = '.\.local\ocr-env\Scripts\python.exe'
$game = 'C:/Program Files (x86)/Steam/steamapps/common/The Legend of Heroes Trails of Cold Steel III'
$index = '.local/i42/reading.json.gz'
$base = '.local/i17-index-complete.json.gz'
$hwnd = (Get-Process -Name obs64).MainWindowHandle
New-Item -ItemType Directory -Force -Path .local/i65 | Out-Null
& $py -B "$probe/projector.py" $hwnd .local/i65/confirm.jpg
& $py -u -B "$probe/live_trial.py" $game $index $hwnd .local/i65/new-session --seconds 120
~~~

Keep all evidence private. Numeric JPEGs are 1920 × 1080 survey stills every 15 arrivals. The binary mask file contains 64,800 bytes per arrival. Unpack most-significant bit first to 540 × 960. Each bit means all BGR channels were at least 151 after area reduction. Annotate the entire interval independently of OCR, using the [earlier label format](README.md#reproduction) with zero-based poll IDs, exclusive ends and original display coordinates. Check neighboring masks for final punctuation and first fade. Mark an initial complete display with `full=0` and a right-censored end with the arrival count. Document a partial final reveal separately. Only after labeling, compare returned targets with the generation stills. Generation JPEGs use the submitted image, without outlines. `load.json` rows contain phase, monotonic ms, system CPU, normalized OBS CPU, probe CPU and device GPU percent.

~~~powershell
foreach ($s in 'B','C') {
    & $py -B "$probe/live_score.py" $game $base ".local/i65/truth$s.json" ".local/i65/S65$s/run.json"
}
& $py -B "$probe/live_padding.py" $game $index $base .local/i65/truthB.json .local/i65/S65B 7 p7.jpg 1980.jpg 1995.jpg
& $py -B "$probe/live_padding.py" $game $index $base .local/i65/truthC.json .local/i65/S65C 123 1470.jpg
$env:CS3_VIDEO_GAME = $game
& $py -B -m unittest discover -s $probe -p 'test_*.py'
.\.venv\Scripts\python.exe -B -m unittest discover -s $probe -p test_live_score.py
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_sen3_localization.py
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p 'test_sen3_ocr*.py'
~~~

For pooled statistics, concatenate the underlying timing lists from `live_score.score` for B and C before taking quantiles. Check the initial C releases separately. For panel times join `display` entries to released generations and subtract the checked timestamp or the first complete arrival. For the two portrait pages, sum checked-to-retired intervals clipped to the visible page. The first-result statistics count each page once.
