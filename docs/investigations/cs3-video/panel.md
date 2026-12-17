# CS3 video panel detection

This offline [#64 probe](https://github.com/KventinDorvardJP/project-shizuru/issues/64)
was developed against repository baseline `a8918feb3f613248496a4ab3a44d8a576d5c6ee8`.
The owner-provided development input was the 226–265 s interval of a private
1920×1080, 60 fps AV1 PC recording. See the separate [PS5 transfer check](README.md#recognition-and-recovery).

[`Tracker.step`](panel.py) takes one BGR image per 30 Hz sample and returns a
generation and, when eligible, a body rectangle in input pixels. It uses the
existing [teal palette](../../../shizuru/engines/phyre/sen3/sen3_ocr_panel.py),
locates the broad part of the panel below the name tab, and looks for the green
in-game advance prompt near the lower-right corner. The crop is restricted to
the bright body strokes with padding up to the name and prompt boundaries.
The eligible result requires three agreeing observations. Loss of the panel or
prompt, changed strokes, and displacement of the crop beyond two detector
pixels invalidate the current generation on the first affected sample.

The ordered development pass read every second source frame starting at
226.000 s. It returned an eligible crop for 1,137 of 1,170 sampled frames. The
first page was already fully visible at the start, and the first crop became
eligible at 226.067 s. The tracker withdrew it at 247.733 s. The next page's
last visible glyph, advance prompt and eligible crop first appeared in sampled
frames at 248.633, 248.700 and 248.767 s, respectively. That transition cost
about 133 ms from the first fully visible sampled frame to crop eligibility.
The pass contained two eligible generations and one partial reveal. It covered
one real advance with a change of box size. Disappearance, same-box changes and
panel movement were exercised with synthetic images.

Processing-only timing included detector resize and excluded decode and
recognition. On an Intel Core i7-13700H, using Python 3.12.10 and OpenCV 5.1.0
with one OpenCV thread, `Tracker.step` took 5.54 ms at the median, 7.66 ms at the
95th percentile and 11.05 ms maximum over 1,170 calls. To reproduce with the
private recording, seek to 226,000 ms in OpenCV, grab 2,340 consecutive frames,
and retrieve and time `step` on every second frame, beginning with the first.
Record `CAP_PROP_POS_MSEC` and start with a fresh tracker.

```powershell
.\.local\ocr-env\Scripts\python.exe -B -m unittest discover -s docs/investigations/cs3-video -p test_panel.py
```

Causal body extraction was feasible for this development transition. The green
prompt gate limits coverage to styles that match its color and estimated
location. Translucency, overlay occlusion, narrow panels, names spanning the
panel width, and text near the prompt may affect crop coverage. Very small
changes in the stroke mask may fall within the one-pixel comparison tolerance.
Panels moving more than four capture pixels at 1080p can retire existing
recognition and delay new eligibility until their location settles. General
dialogue coverage and console parity need separate evidence.
