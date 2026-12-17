# PC comparison and measurement checks

This [#64](https://github.com/KventinDorvardJP/project-shizuru/issues/64) recording was initially offered as a substitute. It has the game, a visible subtitle/status overlay and some mouse lookup activity. Its results stay separate from the [PS5 recording](README.md). No overlay text, engine state, receipts or memory data provided a query, label or tie-break. Existing graphics can still occlude the body or perturb a pixel detector.

## Sampling

FFprobe reported 4,571.647 s, AV1, 1920×1080 square pixels, limited-range BT.709 4:2:0 and 60/1 fps. A sparse visual survey identified ordinary dialogue. [Development](panel.md) used 226–265 s. Evaluation used two disjoint ranges selected visually before scoring, 8,116 source frames or 135.27 s in total.

| Source frames, stop excluded | Displays | Reason for selection |
| --- | ---: | --- |
| 29460–34500 | 9 | Movement, map, ordinary dialogue, dismissal, a second conversation, repeated interactions with a held page. Last page still visible at the boundary. |
| 69540–72616 | 5 | Same speaker advances, portrait, a brief repeated reply, and a three-line page. Begins during a blank transition and ends during closing. |

Terra independently annotated the first range. Kagari checked each full-frame pair and transcribed the second range separately. We compared preceding and complete frames through final punctuation. The gap review included quarter-second sampling, so a very brief missed event remains possible. Kagari corrected preliminary scalar labels and cell bounds against the pixels and checked three letter/number cells on each of 26 rows. The sample contains 270 letter or number indices.

In the #17 reference, 13 transcriptions identify a single command and span. Two have conservative English and 11 rely on guarded ordinal correspondence. The short reply occurs eight times, including three in the same script. Script context alone cannot select one. That display has no independently resolved EN source. All three policies withheld it.

## Recorded results

The 240-sample decoder buffer released 4,058 tracker observations per run. Counts below use the first successful output per display. All returned source keys and English spans, methods and projected text hashes agreed with the reference. Wrong JP and wrong EN were both zero among verified returns. No partial-reveal or non-dialogue jobs occurred. No job was stale or queued behind another in normal replay.

| Policy | First raw body exact / 14 | Edits / 322 | JP and EN correct / withheld | Pages with positions | Indices / 270 | Sample centers inside / checked |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Windows | 2 | 47 | 11 / 3 | 10 | 194 | 53 / 53 |
| PP 960 | 7 | 12 | 10 / 4 | 10 | 201 | 57 / 57 |
| Windows then PP if needed | 5 | 32 | 13 / 1 | 13 | 256 | 71 / 71 |

The third policy was chosen **after** reviewing the individual providers on this material. It made 19 Windows calls and five PP retries, with no conflicting accepted keys. Raw means the selected attempt of the first job, before folding, including punctuation and LF. A matched page can still lack usable word boxes. In particular, one Windows result supplied English without cells. PP recovered its geometry. Windows introduced width, small-kana and voicing errors. PP lost terminal dots and confused a prolonged sound mark with a kanji. These errors affected the whole-page guards differently.

| Buffered replay, median / nearest-rank p95 ms | Windows | PP 960 | Two stages |
| --- | ---: | ---: | ---: |
| Detector, n = 4,058 | 3.33 / 8.85 | 3.37 / 5.59 | 6.20 / 11.26 |
| First submission, n = 14 | 130 / 156 | 128 / 153 | 133 / 153 |
| OCR adapter, n = 19, 19, 24 | 5 / 28 | 132 / 325 | 10 / 358 |
| Job queue, n = 19 | 0.31 / 0.96 | 0.56 / 0.87 | 0.55 / 1.16 |
| First checked English | 155 / 173 (11) | 312 / 16,737 (10) | 172 / 808 (13) |
| First checked positions | 163 / 173 (10) | 312 / 16,737 (10) | 172 / 808 (13) |

Index build, provider initialization and first full-frame warm-up in milliseconds were 2,677 / 28 / 104 for Windows, 2,299 / 581 / 612 for PP and 4,485 / 1,414 / 1,150 for the two-stage run. Local machine load varied and console inspection overlapped part of the last run. The first two runs had zero late ticks. One combined detector tick exceeded its 33 ms publication interval and was skipped after detection. Without buffering, direct AV1 decode missed 104 Windows and 284 PP tick deadlines, concentrated during motion in the PP pass. The same page totals survived. Decode capacity is a separate question from inference cost.

### Failure modes

- There were 19 jobs for 14 pages. Five extra jobs came from changes within held pages. The capture shows a cursor, highlight and dictionary popup on two affected pages. Another change is less clear. Interruption and reacquisition produced four redundant English deliveries with Windows, three with PP and four with the two-stage policy. These are counted separately from wrong pages. A real presenter could flicker.
- The 16.7 s PP tail is real. The first scan dropped punctuation, the next crop included a dictionary popup and a later generation finally succeeded. PP succeeded on nine first submissions. Its tenth page depended on an incidental rescan. Windows already had the latter page on the first crop.
- In a separate stress run, a 2,000 ms injected delay caused the correct result for a fast advance to finish after its generation expired. It was discarded. The second job reached the interval boundary without another eligible publication tick. Both were suppressed. This is an induced scheduling check, separate from normal replay latency.

Use the [replay commands](README.md#reproduction) with the PC file, the same qualified installation, and these options. Choose fresh private output names. Omit the buffer option to repeat the direct-decode comparison.

```powershell
foreach ($provider in 'windows','pp','cascade') {
    & $py "$probe/replay.py" $pc $game $index ".local/i64/pc-$provider.json" `
        --provider $provider --buffer 240 --warm-frame 14400 `
        --frames 29460 34500 --frames 69540 72616
}
& $py "$probe/replay.py" $pc $game $index .local/i64/pc-stress.json `
    --provider pp --buffer 60 --warm-frame 14400 --frames 34190 34500 --delay-ms 2000
```
