# Local OCR for CS3 character positioning

**Recommendation for Kagari.** Keep Windows OCR as the first provider and trial a persistent, CPU-only PP-OCRv5 mobile worker when Windows finds no selectable characters. Use a detected textbox crop when available and retain full-client input for other layouts. The 960-pixel PP configuration is feasible offline. By itself it recovered 8/8 bound native failures in the ordinary-play benchmark and 98/105 in other retained scenes. Its character centers were accurate wherever the holdout supplied an independent renderer reference. Three wrong-page matches and the absence of live latency measurements make an unconditional provider switch premature. [Issue #15](https://github.com/KventinDorvardJP/project-shizuru/issues/15) · [Sol’s Windows reference](cs3-windows-ocr-benchmark.md)

## Evidence and scoring

Research started at `1191a4206d83a88d0f40f07329bb03d62740693e`. Sol’s December 8 attachment contains 13 occurrences and 12 verified first images at 1920 × 1080. Eight show complete dialogue, three show progressive reveal, record 4 shows the preceding textbox without binding, and record 3 has no pixels. The test used the same full clients, three fixed crops and hand-marked body rectangles as Sol. SHA-256 matched on all 60 image/crop pairs. The persistent Windows worker reproduced Sol’s words, angles and selectable cells on all 60.

The holdout used **all 121 retained images** from three December 7 attachments, including 118 at 1080p and three at framed 720p. There were 105 bound native failures, seven bound controls and nine unbound frames. The holdout had 121 distinct pixel hashes and 118 distinct captured texts. Neither the pixels nor the captured texts overlapped the ordinary-play cohort. Scenes included a classroom, an interior conversation, an outdoor scene, translucent lower dialogue bars, colored text and moving portrait panels. The detector and two PP configurations were fixed before scoring this holdout. The later color check was retrospective.

A **recovery** means the offline aligner returned at least one candidate cell for the intended native projection. Exact rows count normalized authored rows found contiguously within a provider row. Token coverage counts original captured scalar indices admitted by the aligner. Its denominator includes unrevealed authored letters and digits. For position accuracy, the probe compares each candidate center with the independently anchored native renderer cell for the same index. Distances are in 1920 × 1080 reference units. This comparison tests centers only. The single-frame experiments do not exercise Yomitan, binding at completion, compositor timing, revision arbitration or page retirement. [Positioning contract](../specifications/cs3-positioning-contract.md) · [Specimen format](../specifications/cs3-native-specimens.md)

## Paired engine comparison

Each entry gives **exact rows / bound failures recovered / selectable indices**. The denominators are **19 / 8 / 210**. The final row uses an automatic detector that searches the entire image for bright text adjoining a dark teal panel, groups nearby rows and crops the strongest group. It uses neither the native reference cells nor the hand-marked coordinates.

| Input | Windows words | Tesseract symbols | PP mobile, CTC estimates | PP mobile 960, CTC estimates |
| --- | ---: | ---: | ---: | ---: |
| Full client | 2 / 0 / 33 | 5 / 4 / 55 | 14 / 8 / 160 | 13 / 8 / 158 |
| Top 95% | 4 / 0 / 47 | 5 / 3 / 42 | 14 / 8 / 160 | 13 / 8 / 158 |
| Upper 55% | 2 / 2 / 23 | 6 / 2 / 45 | 10 / 7 / 113 | 8 / 7 / 110 |
| Lower 55% | 3 / 0 / 14 | 2 / 1 / 21 | 4 / 1 / 47 | 4 / 1 / 47 |
| Hand-marked body | 11 / 7 / 120 | 6 / 4 / 25 | 7 / 6 / 115 | 12 / 8 / 156 |
| Automatically located panel | 10 / 6 / 115 | 9 / 4 / 19 | 5 / 3 / 82 | 11 / 7 / 154 |

On full clients, Windows produced cells on 1/12 images, Tesseract on 6/12 and both PP configurations on 11/12. All four abstained on the real wrong-text frame. Capped PP returned 116/118 authored tokens across all eight fully revealed images and 42/80 across all three progressive images. Default PP returned 118 and 42 respectively. Automatic crops with Windows returned 85 and 30. Two informative cases were record 5, a short row where a Windows small-kana error prevented alignment, and control 12, where a Windows terminal substitution made the alignment ambiguous. Capped full-frame PP recovered all five and all 15 indices respectively.

**Geometry changes the ranking.** The same production text aligner scored every adapter. Passing PP’s detected lines as grouped extents gave 13 exact full-client rows with the capped configuration and **zero selectable indices**. The adapted representation used RapidOCR’s CTC (connectionist temporal classification) time columns, estimated average character widths and the line transform to propose individual boxes. Those boxes are estimates. The independent center check passed for 158/158 capped full-frame candidates, including 89/89 on the native controls. Median and p95 center distances were 3.0 and 6.0 px. Windows automatic crops passed 115/115 at 1.0 and 3.5 px. Tesseract’s symbol iterator supplied actual provider symbol boxes, yet only 37/55 full-client centers landed inside. On record 1 one center was 47 px too far right. This configuration is unsuitable for fallback selection. [RapidOCR’s box calculation](https://github.com/RapidAI/RapidOCR/blob/v3.8.4/python/rapidocr/cal_rec_boxes/main.py) · [Tesseract iterator API](https://tesseract-ocr.github.io/tessdoc/APIExample.html)

## Holdout and false associations

All-frame counts below include the nine unbound frames. Only the **bound failures** column measures recovery on occurrences that had request-time binding and lacked native positions. A cell without an independent renderer reference contributes only to coverage.

| Input and representation | Exact rows / 224 | Frames with cells / 121 | Bound failures / 105 | Indices / 2,559 | Centers inside / compared | Wrong-target matches / 118 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Windows full | 46 | 67 | 56 | 832 | 709 / 712 | 1 |
| Windows automatic panel | 21 | 23 | 22 | 355 | 341 / 341 | 1 |
| PP mobile full, CTC | 83 | 116 | 100 | 1,566 | 1,357 / 1,357 | 5 |
| PP mobile 960 full, CTC | 79 | 114 | 98 | 1,516 | 1,308 / 1,308 | 3 |
| PP mobile 960 full, ink extents | 44¹ | 71 | 67 | 875 | 830 / 833 | 3 |

¹ Rows surviving ink segmentation. The underlying capped recognizer still transcribed 79 exact rows. The ink probe searched for empty pixel columns between adjacent CTC seeds, measured bright-pixel extents and abstained on rows without a complete separation. It reduced median center distance to 1.0 px and lost 641 candidate indices. A measured patch of ink can still be associated with the wrong scalar.

- **Layout dependence.** The panel detector proposed a crop on 32/121 frames. It abstained on the other 89, including scenes with translucent lower dialogue. Full-client capped PP recovered 86/93, 9/9 and 3/3 bound failures in the three attachments. Of its seven abstentions, one had conflicting rows and one had zero authored lookup tokens.
- **Independent position evidence.** Of 1,516 capped PP candidates, 1,384 came from bound frames. All 1,308 with renderer references landed inside, including 126 on controls. Median and p95 distances were 3.5 and 6.9 px. A visual check of the remaining 76 bound centers on six images showed the expected native character at each sampled location, including green dialogue. These 76 have no independent cell bounds. The remaining 132 candidates came from nine unbound frames and would be ineligible.
- **Wrong-page challenge.** Each image was also scored against the preceding retained image’s different native target in the same attachment. In three capped PP cases, a three-character speaker label above the body matched the wrong target. None of those strings appeared in the current captured body. This challenge measures susceptibility to misassociation, separate from the real unbound negative in Sol’s cohort. The retrospective neutral-color filter removed all three wrong-target matches but reduced standalone bound recovery from 98/105 to 83/105. It also discarded valid colored dialogue. Speaker/body discrimination remains the material safety question for a trial.

## Measured runtime

Measurements used Windows 11 26H2 build 26300.9711, an i7-13700H, 31.7 GiB of system memory and an RTX 4050 Laptop GPU (6 GiB). OCR ran locally. The neural worker used ONNX Runtime CPU with two intra-op threads and one inter-op thread, OpenCV used one thread, and Tesseract used a two-thread OpenMP limit. One full-client inference warmed each worker before the timed comparison. Primary results use three repeats per image/variant, with full clients first and shuffled remaining variants within each repeat. All 576 repeat comparisons agreed on geometry and recognized rows. Each holdout input ran once.

Each timing pair is median / nearest-rank p95 in milliseconds over 36 primary jobs. Recognition covers the provider call (including detection and decoding for PP). Adapter wall time also covers crop selection, copying, transport where applicable and geometry conversion. CPU is process CPU time summed across threads, and for Windows across the runner and worker. RSS includes the benchmark harness. The peak column includes earlier jobs in the same process and sums the two process high-water marks for Windows.

| Provider and input | Recognition ms | Adapter ms | CPU ms | Median RSS / peak MiB |
| --- | ---: | ---: | ---: | ---: |
| Windows full | 66 / 72 | 72 / 78 | 78 / 94 | 69 / 111 |
| Windows automatic panel | 3.5 / 9 | 16 / 23 | 16 / 31 | 71 / 128 |
| Tesseract full | 242 / 271 | 245 / 275 | 250 / 281 | 97 / 116 |
| PP mobile full | 849 / 1,049 | 851 / 1,051 | 2,211 / 2,734 | 139 / 509 |
| PP mobile 960 full | 199 / 336 | 201 / 338 | 609 / 1,016 | 139 / 239 |
| PP mobile 960 automatic panel | 54 / 191 | 66 / 204 | 188 / 594 | 140 / 239 |

Cold provider initialization / first full inference took 93 / 94 ms for Windows, 67 / 200 ms for Tesseract, 565 / 1,153 ms for default PP and 565 / 239 ms for capped PP (one fresh process each, model files already on disk, interpreter startup excluded). The automatic panel search took about 11 ms median at 1080p. Default PP’s minimum-side upscaling made small crops costly, with a process peak of 884 MiB during the primary sweep. The 960 configuration caps the input long side and turns off minimum-side enlargement. Its full-frame holdout median / p95 adapter time was 219 / 292 ms.

A persistent CPU worker avoids allocating a CUDA model alongside CS3 and OBS. Its CPU demand still matters for frame pacing. Game frame times, OBS rendering/encoding drops, VRAM contention and live capture-to-popup time were unmeasured here. Sol observed a 405 ms median live Windows job, including capture and scheduling beyond recognition. [Live timing breakdown](cs3-windows-ocr-benchmark.md#latency)

## Simulated policies and production direction

The following policies reuse each verified image. They stop at the first nonempty aligned result. Modeled time sums the measured first-repeat adapter and alignment times of the chosen stages for each frame. Both providers are assumed warm. The simulation includes controls and unbound images to expose potential mistakes. A live scheduler must enforce eligibility before requesting work.

| Holdout pass order | Bound failures / 105 | Indices / 2,559 | Wrong targets / 118 | Modeled median / p95 ms |
| --- | ---: | ---: | ---: | ---: |
| Windows panel → Windows full | 68 | 1,058 | 2 | 71 / 128 |
| Windows panel → capped PP full | 99 | 1,527 | 3 | 216 / 293 |
| Windows panel → Windows full → capped PP full | 100 | 1,482 | 3 | 79 / 349 |

**Trial the third policy.** It invoked full Windows on 98/121 holdout images and PP on 41/121. It retained all full-Windows indices in this corpus and added 650. On Sol’s cohort, PP ran on 4/12, the sequence recovered 8/8 bound failures and produced 147/210 indices. The middle policy offered more selectable indices on the holdout at a higher modeled median cost. The staged timings describe serial work on an already available image. They establish neither a live speedup nor popup availability.

Keep the provider, geometry origin (Windows word, detected line, CTC estimate or ink extent), line quad, crop-to-client transform and capture identity explicit in any future adapter. Preserve original scalar indices and native dictionary text through alignment. Keep native geometry priority, foreground/viewport checks, binding at request and completion, and current revision/retirement rules. An opt-in trial should compare speaker labels with body rows, inspect color and partial reveals, and measure time from Shift to the first correctly placed popup with CS3 and OBS running. Until that trial, Windows remains the production reference and an available fallback when the model is absent. [Existing lookup contract](../specifications/cs3-positioning-contract.md)

<details>
<summary>Reproduce the comparisons</summary>

Use a Visual Studio x64 Developer PowerShell in the repository root with CPython 3.12 and the Japanese Windows OCR capability. Keep downloads and outputs in the ignored `.local` directory. The scripts create output JSONL files exclusively, so choose a fresh output directory for each run.

The Japanese-capable PP-OCRv5 mobile detector and mixed Chinese/English/Japanese recognizer are PaddleOCR models exported to ONNX. RapidOCR 3.8.4 supplies preprocessing, decoding and box reconstruction. Both PP configurations use the same models, a 0.5 text threshold, and disabled angle classification for horizontal CS3. Default PP uses the package’s standard scaling. A second Paddle runtime would duplicate the model family. RapidOCR and the upstream models specify Apache-2.0, ONNX Runtime uses MIT, and the research environment also needs OpenCV and NumPy. Tesserocr 2.13.0 (MIT) bundles Tesseract 5.5.4 and Leptonica 1.87.0 on this machine. Its `jpn` fast integer LSTM model and Tesseract use Apache-2.0. The adapter used grayscale, sparse-text segmentation, 96 dpi and `RIL.SYMBOL`. Packaging a worker would require carrying applicable dependency notices. [Release model registry](https://github.com/RapidAI/RapidOCR/blob/v3.8.4/python/rapidocr/default_models.yaml) · [Supported recognition languages](https://rapidai.github.io/RapidOCRDocs/main/en/model_list/) · [Detector license](https://huggingface.co/PaddlePaddle/PP-OCRv5_mobile_det) · [Recognizer license](https://huggingface.co/PaddlePaddle/PP-OCRv5_mobile_rec) · [Tesserocr](https://github.com/sirfz/tesserocr) · [Tessdata fast](https://github.com/tesseract-ocr/tessdata_fast)

```powershell
.\.venv\Scripts\python.exe -m venv .local/i15-env
$py = '.local/i15-env/Scripts/python.exe'
& $py -m pip install rapidocr==3.8.4 onnxruntime==1.32.0 tesserocr==2.13.0 opencv-python==5.1.0.95 numpy==2.5.5 psutil==7.2.2
$registry = 'https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.8.0/onnx/PP-OCRv5'
foreach ($task in 'det','rec') {
    $model = "ch_PP-OCRv5_" + $task + "_mobile.onnx"
    curl.exe -fL "$registry/$task/$model" -o ".local/$model"
}
curl.exe -fL https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/jpn.traineddata -o .local/jpn.traineddata
Get-FileHash .local/ch_PP-OCRv5_det_mobile.onnx,.local/ch_PP-OCRv5_rec_mobile.onnx,.local/jpn.traineddata
cl /nologo /std:c++20 /EHsc /O2 /Fo.local\i15-bench-words.obj /Fe.local\i15-bench-words.exe docs\investigations\cs3-renderer-research\read-image-words.cpp windowsapp.lib
```

| File | Verified SHA-256 |
| --- | --- |
| `ch_PP-OCRv5_det_mobile.onnx` | `4d97c44a20d30a81aad087d6a396b08f786c4635742afc391f6621f5c6ae78ae` |
| `ch_PP-OCRv5_rec_mobile.onnx` | `5825fc7ebf84ae7a412be049820b4d86d77620f204a041697b0494669b1742c5` |
| `jpn.traineddata` | `1f5de9236d2e85f5fdf4b3c500f2d4926f8d9449f28f5394472d9e8d83b91b4d` |

The runner verifies original BGRA sidecars and uses the attempt attached to each retained image. It scores the exact lookup projection and uses Sol’s rotation, crop translation and client-to-native mapping. RapidOCR maps its quads back to input pixels before the adapter takes axis-aligned extents. [Paired runner](probes/cs3_ocr_compare.py) · [Adapters and panel detector](probes/cs3_ocr_providers.py) · [Aggregate and policy scorer](probes/cs3_ocr_compare_summary.py) · [Retrospective color check](probes/cs3_ocr_appearance.py)

```powershell
$env:PYTHONPATH = (Get-Location).Path
$probe = 'docs/investigations/probes'
$out = (New-Item -ItemType Directory -Path ".local/i15-rerun-$(Get-Date -Format yyyyMMdd-HHmmss)").FullName
$baseline = '.local/i14-ocr-windows-baseline-final.jsonl'
$ordinary = (Get-Content $baseline -TotalCount 1 | ConvertFrom-Json).session
$rois = '.local/i14-ocr-bench-rois.json'
foreach ($provider in 'windows','tesseract','paddle','paddle-960') {
    & $py "$probe/cs3_ocr_compare.py" --sessions $ordinary --provider $provider --repeats 3 --paired $baseline --body-rois $rois --variants full without-footer upper lower body-oracle panel --output "$out/paired-$provider.jsonl"
    if ($LASTEXITCODE) { throw "Paired run failed for $provider" }
}
$hold = foreach ($time in '23-25-09','23-38-15','19-59-49') {
    (Get-Content ".local/logs/2026-12-07_$($time)_full.log" | ConvertFrom-Json |
        Where-Object type -eq 'capture-start' | Select-Object -First 1).session_id
}
foreach ($provider in 'windows','paddle-960','paddle') {
    $variants = if ($provider -eq 'paddle') { 'full' } else { 'full','panel' }
    & $py "$probe/cs3_ocr_compare.py" --sessions $hold --provider $provider --variants $variants --output "$out/hold-$provider.jsonl"
    if ($LASTEXITCODE) { throw "Holdout run failed for $provider" }
}
foreach ($cohort in 'paired','hold') {
    $flags = @()
    if ($cohort -eq 'paired') { $flags = @('--ordinary') }
    & $py "$probe/cs3_ocr_appearance.py" "$out/$cohort-paddle-960.jsonl" @flags --output "$out/$cohort-neutral.jsonl"
    $files = (Get-ChildItem "$out/$cohort-*.jsonl").FullName
    & $py "$probe/cs3_ocr_compare_summary.py" @flags $files > "$out/$cohort-summary.json"
}
```

</details>
