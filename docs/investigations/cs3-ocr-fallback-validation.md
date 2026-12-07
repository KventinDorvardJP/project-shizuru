# CS3 targeted OCR fallback validation

Issue #13 started at `b6130da55ea3f5f940c5bb9a15af713476beb32b`. The owner advanced naturally available dialogue in the Japanese Steam CS3 build 16668702 on December 7, 2026. The setup used a framed, full-client 1280 × 720 window, Windows x64, CPython 3.12, Frida 17.30.1, Node 24.22.2, Electron 44.10.1, the Windows 10.0.26100.0 SDK and the local Yomitan for GSM Overlay 26.10.12.0 with JMdict. The reference applications stayed available. [Assignment](https://github.com/KventinDorvardJP/project-shizuru/issues/13) · [Usage](../../README.md#optional-cs3-ocr-fallback)

## Live results

The first pass confirmed native JMdict lookup and exposed a clock admission error. The #10 fixture had already measured compositor timestamps several milliseconds ahead of frame dequeue. The corrected host accepts a bounded positive skew while still requiring a frame stamped after the request and checking any known viewport or page retirement.

The corrected run captured seven fresh occurrences. Four ended with qualified native geometry. The other three failed native positioning at the source gate with zero geometry visits. All three produced real JMdict popups from OCR-localized native text. Their OCR subsets grew from 4 to 25, 0 to 16 and 7 to 29 cells. The owner moved over authored line breaks on two of these pages. Both sides of the breaks produced dictionary results. Shift release and replacement or native close cleared the applicable lookup. Two pages briefly produced an OCR subset before qualified native geometry replaced it. Another late OCR result had 15 candidate cells and stayed out of presentation after native geometry qualified. Native JMdict popup and authored line navigation also worked.

All seven final private specimens had a verified original BGRA crop. The offline reader recomputed all 13 alignment outcomes from the stored recognition. An independent rerun of Windows OCR on the seven saved crops produced the same published or proposed indices as their recorded attempts, including crops with zero admitted cells. The native observer recorded enough typed terminal draws, exact source spans, font reverse keys and advances for independent spatial comparisons. All 81 proposed OCR centers on the three native failures and all 41 comparable centers on three controls landed inside their corresponding native cells. These comparisons use stable recorded terminal layouts, including for earlier partial images. They establish index and center agreement for the compared characters. They do not establish exact ink edges or general accuracy.

The private launcher closed the control pipe with the game still running. The overlay exited with code 0, all seven files were final, and the writer reported zero transport drops, queue drops, image omissions or disk errors. Electron, the presenter and the OCR helper exited. Synthetic tests exercised in-flight invalidation, focus/viewport changes, provider timeout, rejected timestamps, invalid bounds and retirement discovered at finalization. The live presenter also reported foreground transitions. Combined 1080p collection, process exit during OCR, general visibility and long-play frame pacing remain unmeasured.

## Work and storage costs

| Measurement | Samples | Minimum | Median | Maximum |
| --- | ---: | ---: | ---: | ---: |
| Request to positioning decision | 13 | 343 ms | 384 ms | 448 ms |
| Windows OCR recognition | 13 | 39 ms | 52 ms | 73 ms |
| GPU readback bracket | 13 | 2.88 ms | 3.10 ms | 12.33 ms |
| Alignment on returned word boxes | 13 | 0.13 ms | 0.24 ms | 2.67 ms |
| Level-1 compression offline | 7 | 55 ms | 70 ms | 77 ms |

Elapsed request time includes worker process startup, capture setup, frame acquisition, recognition, transfer and host receipt. Three native failure occurrences produced their first eligible positions roughly 0.50, 1.35 and 0.50 seconds after dialogue capture. The delayed one required the retry. One hardware capture and recognition job can run at a time. Lookup can start on Shift before final native retries. The recorder also scans known failures, gives pending native geometry time to qualify when Shift is released, and samples a small set of qualified controls. A single delayed retry can improve a partial or empty result. Recorder-only scheduling was tightened after the live measurements to reduce speculative OCR on otherwise qualified pages. The measured timing table describes the earlier live scheduling; regression tests cover the final request and eligibility rules. The measurements exclude incremental game frame time.

The seven BGRA files totaled 14,751,347 bytes compressed. Each 1280 × 720 crop was 3,686,400 bytes raw and 1.74–2.22 MB compressed. Metadata totaled 66,227 bytes compressed. These measurements informed the 64 MiB default when pixel collection is enabled. The first eligible image per occurrence is retained with all recorded attempt decisions and original recognition metadata. A later attempt can therefore have recognition geometry without a second image. Fast replacements, worker failures and storage pressure can also leave gaps.

## Alignment limits

Matching folds single-scalar compatibility forms for comparison and keeps the original capture indices and dictionary text. Authored rows can match separate recognized rows or successive visual wraps. Exact anchors take precedence. A small edit budget allows recognition substitutions, insertions or omissions. Only unambiguous exact scalar pairs receive eligible cells. Punctuation and spacing do not anchor matches. Repeated text, conflicting physical row order, unsupported rotation and weak alignments can leave no cells.

The live OCR results contained 105 grouped word boxes, all without Japanese characters. Each of the 122 compared Japanese cells came from a single-scalar word box. The fallback can use grouped text to anchor a row and withholds per-character extents inside the group. A local raster test sent a synthetic 32-pixel Japanese body line with 14-pixel furigana through real Windows OCR. The provider returned six ruby words and ten body words as separate lines. Alignment returned all ten body cells and no ruby cells. A synthetic same-row fixture exercises small words above the main baseline and preserves small kana on the baseline. Live ruby folding and reliable subdivision of Japanese grouped rectangles remain open.

## Reproduce

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
node --test tests/*.test.cjs
npm.cmd --prefix overlay run build:native
npm.cmd --prefix overlay run build:ocr
node tests/overlay-renderer.cjs
$specimens = Get-ChildItem .local/cs3-specimens -Filter '*.json.gz'
.\.venv\Scripts\python.exe -m shizuru.sen3_specimen_replay --replay @($specimens.FullName)
```

The version 2 reader checks each sidecar and reports `matches_stored`, `renderer_centers_compared` and `renderer_centers_inside` per attempt. On the private #10 paired reference, the original checker reproduced 27/27 centers with compositor rectangle rotation and with the independent lower-client crop. The production alignment and offline reader retain full-client search so dynamically positioned dialogue can be found. Original pixels, captured content and raw logs remain in ignored local storage. [Specimen workflow](../specifications/cs3-native-specimens.md#version-2-with-ocr) · [Issue #10 pixel replay](cs3-renderer-research/pixel-results.md#reproduce-from-the-private-specimen)

## Kagari review follow-up

The corrective fixtures cover a fresh Shift press after automatic or recorder exhaustion, repeated presses without recognition while the same press is held, binding and native priority, and bounded attempt retention with the original crop. Geometry fixtures cover contradictory equal, smaller and larger sets, plus ordinary misses and small rectangle changes. The newer frame replaces disputed geometry through the same position revision gate used by native takeover. The focused CS3 results above are from the original implementation. The corrective pass used automated tests and private offline replay. [Review and authorization](https://github.com/KventinDorvardJP/project-shizuru/issues/13#issuecomment-7480333610)
