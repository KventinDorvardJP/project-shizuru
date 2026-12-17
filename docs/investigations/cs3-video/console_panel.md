# PS5 dialogue panel probe

The [console tracker](console_panel.py) implements the 30 Hz BGR frame, generation
and body rectangle contract from the [PC probe](panel.md). It searches for a
contrast-normalized cross near the lower right of a wide teal panel. A compact
cross template derived from diagonal lines handles the bright and dim phases
of the PS5 advance cue. The contour and the width of the lower panel constrain
the crop near portraits. The speaker tab and prompt sit outside the eligible
body when the rectangle can fit all glyphs between them. Three agreeing samples
are required. Loss of the prompt or panel, significant motion, and body stroke
changes retire the old generation immediately.

Development used only [84, 94), [149, 152) and [159, 161) seconds of the private
PS5 capture at 1920×1080 and 60 fps. Fresh trackers processed every second
decoded frame in each interval. The first interval offered 203 of 300 samples
over two ordinary pages. Their first eligible crops arrived at 85.067 and
89.867 s and cleared at 88.467 and 93.233 s, respectively. The right-portrait
interval offered 42 of 90 samples from 150.600 s. The left-portrait interval
offered 58 of 60 samples from 159.067 s, with the page already visible at the
start. Visual inspection of the four first crops found complete body text,
including trailing punctuation, with the names and portraits outside the
crops. Observed body crops tightened near the prompt when padding could reach
it. These are development results.

Processing-only median, 95th percentile and maximum were 5.69, 8.73 and 18.17 ms
over 450 calls on an Intel Core i7-13700H with OpenCV 5.1.0 and one detector
thread. Decoding and OCR were outside the timing boundary. To reproduce with
the private input, seek to the start of each interval and run `step` on every
second decoded frame, beginning with the first. Log frame timestamps, crop
eligibility edges and the time spent inside `step`.

```powershell
.\.local\ocr-env\Scripts\python.exe -B -m unittest discover -s docs/investigations/cs3-video -p test_console_panel.py
```

Cross placement, size, panel shape and brightness are calibrated heuristics.
Other layouts, a hidden or occluded prompt, and overlapping text or artwork may
withhold crops or leave artifacts inside the crop. Very small text mutations
may fall within the stroke comparison tolerance. Synthetic tests exercise
pulse variation, both portrait sides, punctuation, HUD distractors, a same-box
change, motion and disappearance.
