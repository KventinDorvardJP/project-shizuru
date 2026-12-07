# Comparing native cells with actual game-window pixels

**Result.** On one naturally displayed ten-glyph CS3 row, nine consecutive Japanese characters could be identified independently in the captured image. Their nine OCR word centers fell inside the corresponding native cells in each of three frames. Two different image crops gave the same 27/27 result. This is evidence of physical alignment on that row. The tenth glyph, exact ink edges, mouse hit testing and correct retirement through scene changes were not established by this experiment.

The experiment used the issue's qualified Japanese Steam build on 2026-12-07. A bounded Frida observation recorded parser invocations and raw glyph metrics. A separate Windows Graphics Capture process obtained only the verified game's window. Both used the Windows performance counter, expressed in 100 ns units. The game remained foreground during the three frame samples. No input, focus change, settings change or save/load was requested. The analysis used the saved evidence after detaching. [Window capture and timing fixture](frame-clock.cpp) · [Pairing host](pixel-pair.py) · [Native observation](observe.js)

## Correlation and physical coordinates

An initial acquisition produced three identical 1282 × 752 frames, with no visits to the qualified native sites. A bounded wait subsequently observed a natural 25-byte preparation. By the time the next synchronized observation started, a **different** 39-byte source was active. The earlier preparation cannot supply occurrence ownership for the later pixels. The new source contained a voice instruction and `#1P`. Its decoded 13-scalar text retained three command characters. Three draws at the unshifted site carried ten matching active-font keys and the same body bytes [8, 38), belonging to captured indices [3, 13). The typed textbox check held on the first two draws and failed on the third despite identical geometry and the same parser caller. This reinforces the need to recheck binding at publication and retirement.

Relative to the common scheduled time, the first two typed invocations ran at +4.88 to +5.62 ms and +22.52 to +23.29 ms. A third invocation with the same body ran at +38.53 to +39.25 ms. The compositor stamped the saved frames at −10.69, +24.03 and +79.58 ms. Only the middle image lies between the first and last recorded draws. All three independently contained the same nine-character visual match. These data associate a stable visible row with the native layout. They cannot assign each image to a numbered game render frame, nor prove continuing native binding beyond the sample.

Windows reported a 1280 × 720 client with an offset of (1, 31) physical pixels inside the 1282 × 752 captured window. Native origin (660, 906), height 42 and total advance 323.75 project to image origin (441, 635), height 28 and total width 215.83. We used the entire vector of active-font advances to generate individual cells. Selecting the OCR line by a unique longest exact substring of the draw text used **no native position information**. Only OCR words consisting of one exactly matched scalar contributed word centers.

| OCR input | Angle returned on the three images | Exact text | Centers inside their own native cells | Largest absolute center difference (x, y) |
| --- | --- | --- | --- | --- |
| Whole window, raw OCR rectangles | 6.4°, 6.6°, 6.7° | First 9 of 10 on each | 0/27 | Before angle correction |
| Whole window, OCR rectangles rotated to image coordinates | Same | First 9 of 10 on each | 27/27 | (1.85, 1.87) physical px, rounded up |
| Fixed lower third of the client, selected independently of native origin | 0° on all three | First 9 of 10 on each | 27/27 | (1.46, 1.00) physical px, rounded up |

An initial analysis compared the raw whole-window rectangles to image coordinates and falsely implicated native geometry. Windows OCR gives a clockwise angle about the center of the **input image**. Apply that angle before translating crop coordinates into window/client coordinates. The second recognition on an independently chosen crop checked that correction. This is one OCR engine on the same underlying images, not a second independent ground truth for all glyphs. Save the actual OCR input, preprocessing transforms and engine-specific geometry metadata, including nullable angle. With word-level boxes, multi-character words need additional evidence before assigning per-character hit targets. [Microsoft angle contract](https://learn.microsoft.com/en-us/uwp/api/windows.media.ocr.ocrresult.textangle?view=winrt-28000) · [Microsoft OCR overlay example](https://github.com/microsoft/Windows-universal-samples/blob/main/Samples/OCR/cs/OcrFileImage.xaml.cs) · [Offline comparison](check-image-cells.py)

## Practical image cost

The comparison compressed private packed BGRA buffers with Python zlib on this host and verified exact decompression. For each group below the time is the median of three repetitions per image over three images, excluding readback, cropping, disk I/O and OCR.

| Three-frame group | Raw bytes per frame | Level 1 compressed bytes per frame / median time | Level 6 compressed bytes per frame / median time |
| --- | ---: | --- | --- |
| First observation, full window | 3,856,256 | 31,113 / 4.46 ms | 12,668 / 11.55 ms |
| Dialogue observation, full window | 3,856,256 | 1,790,684–1,795,645 / 54.57 ms | 1,630,106–1,635,554 / 160.21 ms |
| Dialogue observation, lower client third | 1,228,800 | 582,391–585,696 / 18.64 ms | 527,943–531,699 / 42.77 ms |

The first observation's three frames were byte-identical. All three dialogue frames differed, including their lower-third crops, despite stable native metrics. Deduplicate identical content while preserving timestamps. Copy a reference to the OCR input on the failure path, then encode and write on a background worker. Record queue overruns and disk pressure. When the surface location is uncertain, retain one full game-window frame plus the crop transform. Re-encoding the same pixels as an additional crop is optional if the exact OCR input can be reconstructed. The two scenes provide no universal storage or throughput estimate.

## Reproduce from the private specimen

From an x64 MSVC developer prompt with the Windows SDK (tested with 10.0.26100.0), build the two research helpers. The image reader sends Japanese OCR output to the analysis program over an in-memory pipe. The comparison prints numerical results only.

```bat
cl /nologo /std:c++20 /EHsc /O2 /Fo.local\i10-frame-clock.obj /Fe.local\i10-frame-clock.exe docs\investigations\cs3-renderer-research\frame-clock.cpp windowsapp.lib d3d11.lib user32.lib gdi32.lib
cl /nologo /std:c++20 /EHsc /O2 /Fo.local\i10-image-words.obj /Fe.local\i10-image-words.exe docs\investigations\cs3-renderer-research\read-image-words.cpp windowsapp.lib
.venv\Scripts\python.exe docs\investigations\cs3-renderer-research\check-image-cells.py .local\i10-pair-4213391495734.json
```

The [pair manifest](CONTINUE.md) lists raw-file hashes, geometry, frame timestamps and the native specimen filename. The check requires the local Japanese Windows OCR language component. To reproduce the synthetic timing experiment without game access, run `.local\i10-frame-clock.exe` with no arguments. Each `paint` row carries an epoch and QPC offset. Each `frame` row carries the pixel-decoded epoch (−1 for unknown), compositor offset, dequeue offset and dimensions. For each known pixel epoch compare to the latest paint at or before each offset. The bounded CS3 pairing command is `pixel-pair.py <game-window-handle>`. The host verifies the executable hash, and the image helper checks process and window ownership. Raw images and gameplay specimens remain local.
