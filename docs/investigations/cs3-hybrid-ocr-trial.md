# CS3 opt-in hybrid OCR trial

The owner authorized this implementation under issue #14 from `81f4eb2`. The trial keeps the original `--ocr` configuration and uses the same native capture projection for dictionary text. `--hybrid-ocr` uses the first eligible nonempty result from Windows on the detected panel, Windows on the full client, and capped PP-OCRv5 Mobile on the full client. The optional CPU worker is persistent within an attachment. All three stages use the same verified Windows Graphics Capture image. [Authorization](https://github.com/KventinDorvardJP/project-shizuru/issues/14#issuecomment-7522544866) · [Launch and model setup](../../README.md#opt-in-hybrid-ocr-trial) · [Astra’s research](cs3-local-ocr-comparison.md)

Foreground, binding, viewport, position revision and occurrence retirement still govern publication. The host rechecks the applicable state between stages and during a pending provider exchange. It preserves time to try full-client Windows OCR if the optional panel stage stalls. A missing or rejected neural model leaves Windows available. Expired I/O terminates the worker, and each persistent child watches the lifetime of its host or launcher. The optional stages keep at most one image exchange in flight per worker. Retry and reveal scheduling still reserve a new frame. [Positioning contract](../specifications/cs3-positioning-contract.md)

## Speaker-label challenge

The three known PP wrong-target examples had a short upper row just before a longer, nearby row at roughly the same left edge. The hybrid scorer withholds the short row when that combination leaves its role ambiguous. It evaluates placement in the provider’s coordinate system, including inverse rotation for Windows output. It applies after the usual alignment and cannot create new cells. Checking all hybrid stages matters because the same preceding-page challenge found a speaker false match in Windows panel OCR on one record and in full-client Windows OCR on another. The Windows-only configuration retains its original behavior.

All three known cases returned zero cells when the final pipeline was rerun against the preceding page’s target. The check uses layout and does not discard colored body text. A short line on its own remains eligible under the existing alignment rules. A genuinely short first row above a longer one can be withheld, and an undetected body row may leave the label unrecognized as such. The repeatable negative cases establish the tested discrimination, not general visual identity. Binding still does not identify the currently visible pixels independently.

## Offline implementation checks

The integrated probe uses actual persistent recognizers, production crop selection and the production scorer on verified private frames. It excludes live WGC acquisition and the runtime publication gates. It recovered **8/8** bound failures in the primary cohort and **100/105** in the available holdout. The table distinguishes returned candidate cells from actual popup visibility.

| Cohort | Retained images | Bound failures recovered | Candidate indices | Comparable centers inside |
| --- | ---: | ---: | ---: | ---: |
| December 8 ordinary-play cohort | 12 | 8/8 | 147 | 147/147 |
| Earlier holdout available for this run | 115 | 100/105 | 1,372 | 1,193/1,193 |

The holdout included three framed 720p images, with cells on all three. The genuine wrong-text image in the primary cohort still abstained and could not invoke PP because it was unbound. A real missing-model run reported `models-missing` after Windows exhausted two failures and still produced all 33 Windows indices on a control. The fixtures also cover physical crop projection, early stop on a partial result, a stalled subprocess, cancellation, and a native takeover between stages.

Recognition-stage wall time on available pixels was 29 ms median and 1,722 ms nearest-rank p95 for the 12-image primary cohort, which included the first model initialization. It was 110 ms median and 614 ms p95 on the 115-image holdout. These times include real subprocess transport and the serial fallback stages. They are separate from Astra's modeled order costs and from live WGC acquisition.

The focused live specimen run used the normal 512-file and 16-control retention profile. The writer pruned 12 entries from the shared directory, and six comparison controls from the 121-image research holdout were absent for this rerun. All 105 bound failure images remained available. Compare the bound-failure counts directly and use the changed denominator for aggregate indices and center counts.

## Focused live test and performance

The owner used naturally available dialogue in a 1920 × 1080 borderless CS3 session on December 9, 2026. The log recorded 26 bound occurrences, 50 jobs, 10 fresh lookup retries and 24 first-popup observations. Twelve pages had qualified native geometry and 15 had Windows OCR geometry, with one page using both over successive revisions. Windows panel lookup and native keyboard lookup produced real dictionary entries and the owner confirmed aligned selection. Two native controls reached PP after both Windows stages returned zero cells. Their 16 estimated centers were inside the corresponding renderer cells. Both controls kept native geometry. The session did not show a PP-sourced dictionary popup. Page replacement, native close, loss of textbox binding and shutdown were observed. Shizuru exited with code 0, with no capture or model workers left. The live run preceded the extension of the speaker-row check to the two Windows stages and the tighter stage and teardown handling. The final code reproduced all 50 recorded candidate decisions and passed the offline and fixture checks.

The live median job was **391 ms**, including **341 ms** median from WGC helper launch through receipt of pixels. The 15 Windows first-popup observations had a 30 ms median from the Shift observation in Electron to the dictionary result, with a 40 ms maximum. These gestures generally reused eligible cells that had already been computed. The nine native observations had a 119 ms median and a 549 ms maximum. These timers end at popup readiness and do not measure scanout. The cold PP control spent 1,134 ms initializing the model and 407 ms recognizing the image. The warm control spent 378 ms recognizing it in an 847 ms total job. The optional process reported about 132 MiB resident memory after both jobs and 828 ms of CPU time across threads for the warm PP stage.

An isolated OBS Studio 33.0.3 local preview ran at 1920 × 1080 and 60 fps with Display Capture and a CS3 Window Capture source. The owner kept CS3 foreground. Two eight-second samples compared idle with seven warm PP calls on a retained image, spaced 1.25 seconds apart. This applies controlled provider load while sampling the real game window. It does not simulate page replacement or run stream or recording encoders.

| Foreground WGC observations | Idle preview | Preview and PP load |
| --- | ---: | ---: |
| Captured frame timestamps | 424 | 393 |
| Median interval | 20.83 ms | 20.83 ms |
| p95 interval | 20.83 ms | 27.78 ms |
| Intervals over 25 ms | 0 | 40 |
| OBS rendered / skipped frames | 496 / 0 | 499 / 0 |

The seven calls took 355 ms median recognition time and 656 ms median CPU time with about 136 MiB resident memory. The single pair shows less regular game-window capture arrivals under this load, while the preview maintained 60 fps. A separate PresentMon attempt yielded no sample file. WGC arrival is a compositor/capture measure. Game presentation timestamps, streaming encoder load and a live PP-only popup still need qualification.

## Reproduction

Use the optional setup from the README, build the Windows helper, and run the probe from the repository root. Get the session identifiers from the ordinary-play baseline and Astra’s retained comparison result. Use a fresh private output path.

```powershell
$env:PYTHONPATH = (Get-Location).Path
$primary = (Get-Content .local/i14-ocr-windows-baseline-final.jsonl -TotalCount 1 | ConvertFrom-Json).session
$holdout = (Get-Content .local/i15-hold-paddle-960.jsonl -TotalCount 1 | ConvertFrom-Json).sessions
.\.venv\Scripts\python.exe docs/investigations/probes/cs3_hybrid_trial.py --sessions $primary @holdout --challenge-records 6 23 26 --output .local/i14-hybrid-rerun.jsonl
```

The private rerun results are in `.local/i14-hybrid-reviewed.jsonl`. The preceding-target challenges exercise the whole pass order on the same retained image. The reader also verifies original lossless pixels and reproduces recorded stage geometry from a live collection without starting either OCR provider.
