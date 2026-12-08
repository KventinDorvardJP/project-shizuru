# Windows OCR baseline for CS3 gameplay

The December 8, 2026 session in `2026-12-08_00-07-09_full.log` produced lookup on five of 13 dialogue occurrences. Three qualified for native positioning. OCR recovered two of the other ten. Six occurrences logged a lookup retry and never produced a popup. This investigation reuses the original private specimens from that attachment. It adds no gameplay evidence and leaves the live positioning code and its acceptance rules intact. [Issue #14](https://github.com/KventinDorvardJP/project-shizuru/issues/14)

## Corpus and method

The attachment at `ee95e4a` retained 12 verified 1920 × 1080 BGRA images for 13 records. Record 3 has no pixels. Record 4's first image, captured without verified binding, visibly contains the preceding textbox. Records 1, 6 and 11 visibly show progressive reveal. All three native controls had matching and fully revealed text. Eight images show the entire intended dialogue. The corpus is one location and conversation sequence, with an early retained frame per occurrence. Later recognition records remain useful, but their exact pixels generally are unavailable.

Each recognition run used packed BGRA8 without rescaling or filtering, Japanese Windows OCR via the existing offline C++/WinRT probe, and the current production alignment function. Each crop is cut from the same verified image. Its result is rotated around the crop center using the returned angle, then translated back to client coordinates for comparison. The body rectangle was selected visually before inspecting recognition results. It measures recognition with known textbox location and requires a detector or another verified location source for live use. Windows reports an image-level angle and word bounding rectangles in the rotated coordinate system. [Microsoft TextAngle](https://learn.microsoft.com/en-us/uwp/api/windows.media.ocr.ocrresult.textangle?view=winrt-28000) · [Microsoft BoundingRect](https://learn.microsoft.com/en-us/uwp/api/windows.media.ocr.ocrword.boundingrect?view=winrt-28000)

The scorer uses the recorded native lookup projection as the target. Raw exact rows count an entire authored row appearing contiguously within a provider row after the existing letter/digit normalization. This text-only check can miss a correctly split row and can count a coincidental match. Selectable coverage counts code-point indices admitted by the unchanged aligner against 210 complete authored letter/digit tokens. That denominator includes text hidden by progressive reveal and the unavailable intended text in record 4. It measures potential lookup of the authored dialogue from that single frame. Coverage on the eight fully visible images provides a separate check. Center accuracy compares indices admitted by offline alignment with unambiguously anchored native renderer cells from the same occurrence. The center distance is measured to the center of that native cell. It does not measure glyph edges.

## Paired results

| Input | Raw exact rows | Images with cells | Selectable tokens | Bound native failures with cells | Native controls, centers inside |
| --- | ---: | ---: | ---: | ---: | ---: |
| Full client | 2/19 | 1/12 | 33/210 | 0/8 | 33/33 |
| Top 95%, excluding footer | 4/19 | 2/12 | 47/210 | 0/8 | 47/47 |
| Upper 55% | 2/19 | 2/12 | 23/210 | 2/8 | 0 compared |
| Lower 55% | 3/19 | 1/12 | 14/210 | 0/8 | 14/14 |
| Hand-marked body rectangle | 11/19 | 9/12 | 120/210 | 7/8 | 63/63 |

The three controls offer 94 independent native references, including punctuation without OCR targets. The full-frame and body-crop control comparisons each had a 1.00 px median center offset. Their 95th percentiles were 3.51 px and 2.21 px, respectively. Body crops also placed all 57 comparable failure-page centers inside their renderer cells. On the eight fully visible images, the full client yielded 33/118 authored tokens on one image, versus 85/118 on six images with the body rectangle. Across the six retry failures, the body crop recovered cells on five identical images. Those five include two partially revealed pages, so the improved coverage still contains gaps.

### What failed

- **Windows OCR angle and scene sensitivity.** All 12 full-client reruns matched the recorded word texts, boxes, angles, alignment states and cells. Windows returned roughly −16.6° to −16.9° on eight frames with horizontal dialogue. Shizuru withheld them at its ±12° gate. The body crops returned no over-limit angles and recovered cells on six of those eight images. The other two were the wrong textbox in record 4 and a transcription error in control 12. Removing only the footer still recovered zero bound native failures. The experiment establishes sensitivity to framing. It does not identify a single background element as the angle trigger.
- **Windows OCR text detection and recognition.** All three retained full-client `no-reliable-match` frames contained zero provider rows. Cropping recovered text on all three and usable cells on two. Record 5 still confused small kana and returned a one-token substitution in a five-token row. Control 12 returned a terminal kana substitution even in the body crop. These provider errors remained after the crop removed much of the scene.
- **Shizuru alignment.** Record 5's five-token row has a zero-edit budget. In control 12, a single terminal substitution led to two equally cheap end positions, and the unique-match rule abstained. In the body crop of control 9, Windows transcribed all three rows exactly. Shizuru's body filter discarded both long-vowel marks in the middle row, and that row exceeded the residual edit budget. In record 1, the first row transcribed exactly in the body crop, but a word rectangle failed the baseline check. The second, partially revealed row yielded the five cells. These cases distinguish correct raw text from usable geometry. No angle, matching or baseline safeguard was relaxed in the benchmark.
- **Capture timing and scheduling.** The 31 live OCR jobs included 28 fallback attempts and three native controls. Fallback decisions comprised 18 angle failures, eight `no-reliable-match` results and two publications. Two of the angle failures also lacked binding. Eight of the bound fallback first images were acquired 647–719 ms after the native dialogue event. Three were still revealing text. The two recovered pages gained cells from later frames after 1.679 s and 2.381 s, with first logged popups after 1.798 s and 2.515 s. The two automatic attempts, 400 ms retry delay, and fresh Shift gesture for more work affect availability. Record 3's quick replacement and record 4's mismatched pixels illustrate why a different engine still needs binding, viewport and retirement checks. The log lacks raw Shift timing, so these elapsed times start at dialogue capture.

### Latency

Windows 11 26H2 build 26300.9711, Intel Core i7-13700H, Python 3.12.10, x64 optimized C++/WinRT probe. One untimed full-client warmup preceded five subprocess runs per image and variant. The crop order was deterministically shuffled per repeat. All 240 repeat comparisons agreed with the first recognized output and selectable indices of their pair. Each table entry is median / nearest-rank 95th percentile in milliseconds across 60 jobs.

| Input | OCR recognition | Offline adapter wall time | Crop | Alignment and translation |
| --- | ---: | ---: | ---: | ---: |
| Full client | 81.7 / 86.8 | 104.9 / 113.0 | 0.1 / 0.3 | <0.01 / 0.31 |
| Without footer | 76.3 / 83.3 | 99.1 / 105.1 | 5.6 / 6.2 | 0.02 / 0.32 |
| Upper | 52.0 / 56.3 | 72.7 / 77.9 | 3.2 / 3.6 | 0.04 / 0.30 |
| Lower | 41.1 / 50.9 | 61.7 / 72.5 | 3.2 / 3.6 | 0.02 / 0.38 |
| Hand-marked body | 17.7 / 23.7 | 35.9 / 43.4 | 0.4 / 0.6 | 0.13 / 0.40 |

Adapter wall time includes process start, stdin transfer, bitmap preparation, recognition, result serialization and process exit. It excludes decompression, crop and alignment. Live median job time was 405 ms, with a 369–501 ms range. Windows recognition took 95 ms median and GPU readback 8.7 ms median. The median per-job residual after those two brackets was 298 ms. The residual spans capture setup and frame arrival, process and transfer costs, alignment and scheduling around completion. The log does not isolate those costs. Changing the engine can improve recognition time and coverage while leaving much of the observed live latency to be addressed independently.

## Astra comparison protocol

Benchmark alternative engines on the same checksummed full-client pixels first, then on the identical crop coordinates. Keep the fixed crops to measure a location-free input change and the hand-marked rectangle to measure recognition with known location. Compare raw text separately from safe selectable geometry and prefer gains on bound failures that retain center accuracy. Preserve the wrong-text frame as a negative control and report coverage on fully visible images separately from early reveal. Validate a promising engine or textbox detector on other retained scenes before proposing replacement. Favor an adapter with reliable per-character geometry or documented word extents. Grouped word rectangles can support text matching, while the current aligner withholds their per-character cells.

Windows OCR is a reproducible reference. The fixed crops tested here leave most bound failures unresolved, and the body-crop improvement shows why a crop-assisted baseline should accompany a replacement-engine test. Track capture, reveal, retry and binding behavior separately from provider selection. The current evidence supports comparison work. It does not yet establish an engine or crop strategy for production.

## Reproduce

From a Visual Studio x64 Developer PowerShell in the repository root, build the offline worker and use the `session_id` from `capture-start` in the named log. Keep all private results in `.local`.

```powershell
cl /nologo /std:c++20 /EHsc /O2 /Fo.local\i14-bench-words.obj /Fe.local\i14-bench-words.exe docs\investigations\cs3-renderer-research\read-image-words.cpp windowsapp.lib
$log = Get-Content .local/logs/2026-12-08_00-07-09_full.log | ForEach-Object { $_ | ConvertFrom-Json }
$session = ($log | Where-Object type -eq 'capture-start' | Select-Object -First 1).session_id
$env:PYTHONPATH = (Get-Location).Path
.\.venv\Scripts\python.exe docs/investigations/probes/cs3_ocr_benchmark.py --session $session --engine .local/i14-bench-words.exe --body-rois .local/i14-ocr-bench-rois.json --repeats 5 --output .local/i14-ocr-windows-rerun.jsonl
.\.venv\Scripts\python.exe docs/investigations/probes/cs3_ocr_benchmark_summary.py .local/i14-ocr-windows-rerun.jsonl
```

The body crop file associates native record IDs with physical `[x, y, width, height]` coordinates.

```json
{
  "1": [400, 196, 505, 128], "2": [1010, 195, 505, 110], "4": [735, 780, 710, 145],
  "5": [310, 145, 675, 170], "6": [330, 156, 690, 160], "7": [330, 150, 690, 160],
  "8": [750, 797, 700, 200], "9": [805, 802, 675, 202], "10": [425, 193, 450, 113],
  "11": [300, 193, 690, 144], "12": [330, 193, 660, 127], "13": [975, 199, 485, 115]
}
```

The baseline is in `.local/i14-ocr-windows-baseline-final.jsonl` and its aggregate summary is in `.local/i14-ocr-windows-baseline-summary.json`. Each private JSONL crop result contains the full-frame and crop hashes, the matching attempt, native references and all OCR runs. The adapter receives width and height as final arguments and row-major BGRA8 on stdin. It returns one JSON object with `lines` containing rows of `[text, x, y, width, height]` word entries, `angle` in clockwise degrees for rotated-image boxes or null for boxes in input coordinates, and optional `recognition_ms` timed around recognition. Adapters should preserve actual geometry and state any preprocessing or model warmup. This schema and the renderer comparison allow Astra to repeat the same scoring without loading the game.
