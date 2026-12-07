# CS3 native positioning — implementation reference (#10)

Research completed 2026-12-07; production integration and acceptance remain separate. Start here for implementation; consult the detailed reports for the relevant subsystem rather than rereading the entire investigation.

**Scope:** Japanese Steam CS3, app 991270, build 16668702, x64 v1.0.7, fingerprint in [README](README.md). Research baseline `80857e5`; final experimental revision `8d7e514`. Preserve existing qualified capture and positioning paths.

## Evidence at a glance

| Evidence | Meaning and limits |
| --- | --- |
| 306/526 historical occurrences sampled and dismissal-bound; all 220 failures had zero geometry visits (188 ordinary-path gate, 28 capture-only controls, 4 #M_A). | Pre-sampling rejections, not proven renderer failures. No new production coverage estimate. |
| Fresh source-rejected page: 28/28 body glyphs traced to source and native metrics. Held voice + #4S page: 21/21 using per-run mapping; 57 callbacks vs 132 with dispatch tracing. | Native recovery is feasible on tested paths. Callback count is not frame-time impact. |
| Fresh voice + #5S specimen: early partial reveals, later all three body glyphs mapped to captured indices 3–5. Another held layout repeatedly drew only 13/26 body glyphs. | Retained markup and stable partial draws must not be mistaken for complete geometry. |
| Static model: 280/283 contiguous vs 283/283 bounded ordered mappings; 56/59 omitted-run cases passed local matching, full-source accounting rejected 59/59. | Algorithm evidence, not live coverage. Identical ruby/base and unknown command semantics can still be ambiguous. |
| Nine of ten glyphs on one row matched OCR centers in three frames (27/27), after rotation correction. | Physical alignment evidence for one row, not general visibility, mouse hit testing or fallback accuracy. |
| Four native specimens replayed after detachment (1.7–7.7 KiB gzip each, excluding images). | Offline algorithm diagnosis is feasible; not arbitrary execution replay. |

## Native mapper: recommended design

Bind each invocation to its current prepared bytes, effective source, typed textbox, generation and viewport. The parser (`0x301b20`) retains source and body scratch (`RBP+0x190`); the unshifted draw site (`0x29d8b6`) exposes glyph indices, active font and advances. The qualified helper chain provides a saved source cursor at drawer `R11+0x878`. Check stack/route guards before using it; these offsets are executable-specific.

Prefer exact contiguous source spans at qualified delimiter flushes, then unique bounded ordered mapping for evidenced gaps. Map back to captured Unicode scalar indices, excluding proven consumed commands/newlines from cells and distinguishing ruby by actual buffer/route. Reverse-check active-font keys, metrics, transforms and joins. Require current ownership, contemporaneous control state, complete expected body accounting and invocation/route completion. Never combine runs across invocations or infer completion from a delimiter in memory, repeated draws or string equality. Abstain on unknown or incomplete evidence; use short per-character tracing as a diagnostic reference, not the default hot path.

Run the extension in shadow mode before enabling new routes; measure occurrence-level coverage, false acceptance and overhead independently. Positive visibility remains unresolved. [Native paths and offsets](native-path.md) · [Source mapping experiments](round-two.md) · [Acceptance recommendation](implementation-recommendation.md)

## Failure collection and OCR interface

Record evidence before source/geometry gates; pin first failure and preserve later reveal/recovery/retirement. Retain exact source and capture, occurrence/binding and timing, ordered invocation/draw envelopes, raw cursor/scratch/font/metric operands and bounded relevant register/local-memory windows, unknown/drop counts and decisions. Keep a few success controls. Retain original lossless OCR input, compositor timestamp and crop/rotation/DPI/viewport transforms. Use bounded asynchronous writing, explicit retention limits and private local storage. Escalate to deep tracing only for concrete questions. [Specimen field inventory and replay](failure-specimens.md)

Native text stays authoritative; OCR localizes it, not replaces it. Current presenter accepts geometry only from pending state and same-key lookup caches stale boxes: introduce occurrence/viewport-scoped geometry revisions and invalidate outdated results. Preserve original capture and use a separately indexed lookup projection for proven invisible commands (scalar-to-UTF-16 conversion at DOM boundary). [Contract and replay](implementation-recommendation.md#ocr-handoff-and-lookup)

OCR localization of actual failed pages, multi-character word boxes, ruby and partial reveals remain unproven. The pixel experiment validated native cells, not a production OCR fallback. Measure accuracy and latency separately; full-window lossless compression alone took 54.57 ms median on one dialogue specimen (1.79 MB), versus 18.64 ms and 0.58 MB for its lower-third crop. [Pixel and timing results](pixel-results.md)

## Next development work

Proposed sequence for separate assignments: positioning contract and shadow native mapper; bounded diagnostic collector before ordinary failure-producing gameplay; targeted OCR feasibility/integration; combined live pilot measuring coverage, hit accuracy, liveness, frame pacing, fallback latency and evidence loss. Exact task boundaries remain subject to owner authorization. Collect difficult controls, wrapping, ruby, font fallback and unidentified surfaces from ordinary play; books/green narration and future games remain unqualified for the new mapper. No historical scene replay is outstanding.

Astra reported 31 Python and 56 Node tests passing, responsive game and detached probes. Sonnet's review confirmed the current contract blocker and highlighted the limited OCR/coverage evidence; neither reviewer independently replayed the private live inputs. [Original research record](README.md) · [Private reproduction inventory](CONTINUE.md) · [Final issue report](https://github.com/KventinDorvardJP/project-shizuru/issues/10#issuecomment-7471278036)
