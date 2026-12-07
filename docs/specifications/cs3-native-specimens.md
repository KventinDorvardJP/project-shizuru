# Cold Steel III native positioning specimens

`--specimens` enables a local diagnostic recorder in the native-positioning console or Electron overlay. It observes the fingerprinted Japanese Steam CS3 build 16668702 through the existing capture session. The qualified presenter and Yomitan consume the usual positioning contract. [Issue #12](https://github.com/KventinDorvardJP/project-shizuru/issues/12) · [Positioning contract](cs3-positioning-contract.md)

## Collect and inspect

Start Shizuru with the flag, then open fresh dialogue and play normally. Advancing, closing a textbox or detaching finalizes the applicable specimen. The collector checkpoints the first failure and keeps later native and mapper evidence. A process crash or a lost Frida session can leave the last checkpoint with `final: false`. The terminal reports drain and disk failures even when it cannot write a specimen. [Commands](../../README.md#automatic-native-failure-specimens)

The files in `.local/cs3-specimens/` contain private gameplay content, including original source bytes, extracted Japanese and limited game-process memory. Use `--replay` to inspect routes, candidate source spans, active-font key agreement and recomputed run metrics after detaching. Use `--raw` for a complete local dump. Replay may find several literal candidates for one run. A guarded saved cursor and exact bytes can identify an anchored span on an evidenced route. A terminal draw or an anchored run supplies evidence for that run. Overall correspondence, omitted rows, visibility and pixel alignment require separate evidence.

The existing #10 specimens use a separate early research format. Their own reader and decision replay remain usable without the game. [Private #10 reproduction instructions](../investigations/cs3-renderer-research/CONTINUE.md)

## Version 1

Each file is one gzip-compressed UTF-8 JSON object with `schema: shizuru.cs3-native-specimen` and `version: 1`. The stable identity is `session.session_id` plus `native.record_id`. `native.page_id` matches the capture occurrence when a display emitted dialogue. A decoder failure can have a record ID and a null page ID. Preparation generations and event sequences increase within the attachment. Checkpoints and final updates share the same record ID. The writer atomically installs a complete gzip snapshot before retiring a previous checkpoint file.

| Part | Evidence |
| --- | --- |
| `session`, `native.image`, `native.preparation` | Process ID, verified executable fingerprint, agent bundle SHA-256, game image base and size, preparation generation, source address, preparation site, thread, timing, decoder result and inspected extent. |
| `native.prepared`, `capture_text`, `display` | Exact observed prepared slice, byte offsets and boundary, preceding separator and decoder control classification, original emitted text and first display cursor. A decoder failure retains the inspected prefix and error. The initial copy is made before decoding and the persisted slice is limited to its inspected extent. |
| `native.invocations` | Ordered parser entry/exit, mode, thread and nesting identity, stack and source operands, active bytes or an exact reference into prepared bytes, typed owner and source comparison, and dispatch, wrapper and draw observations. The subset of dispatches with local-memory evidence includes the first two matching invocations of a window. |
| `native.invocations[].draws` | Draw site registers, body/auxiliary/other buffer relationship, bounded scratch bytes, known call-chain operands and saved source cursor when readable, raw float words, font pointers and counts, ordered glyph IDs through the sentinel or cap, reverse keys and 11-byte metric records. The transform operand is the observed pointer. |
| `native.first_failure`, `decisions`, `host_positions`, `retirement` | First observed failure or incomplete result, retained early and recent invocations, first matching typed terminal draw, first subsequent recovery, qualified and optional shadow decisions, and retirement. Recorded native milestones and host receipts carry their own timing. |
| `viewport`, `ocr_frame` | Native reference size of 1920 × 1080, optional presenter client rectangle, DPI, epoch, foreground state and operator full-client selection. Presenter observations are correlated by PID and QPC. The frame field has state `not-collected` in this version. |
| `native.windows`, `native.transport`, `writer`, `retention` | Window bounds, callback counts, callback-body times, gaps, drops, queue and storage counters, and configured retention limits. |

Fields named `hex` or ending in `_hex` contain bytes in ascending address order. Integers in native metric records are little-endian. Dispatch samples copy 128 bytes starting at parser RBP − `0x80` and a 48-byte prefix from RBP + `0x190`. Draws copy the same parser locals, and the raw drawer metrics use RBP + `0x190` and + `0x198` for height and stretch, RBP − `0x60` and − `0x68` for x and y, and RBP − `0x38` for the transform pointer. Other offsets and route guards are specified in the observer and research layout. [Renderer layout](../investigations/cs3-renderer-research/native-path.md) · [Observer](../../shizuru/sen3_specimens.js)

Native `qpc_ns`, presenter `epoch_ns` and `observed_ns`, and host `received_qpc_ns` are decimal nanosecond strings from the system-wide Windows performance counter. `session.started_unix_ns` is a wall-clock file label. A future OCR producer can associate a lossless client frame or crop with the session, page, viewport epoch and compositor QPC. That producer should preserve the original pixel payload and frame dimensions, crop origin, scaling, rotation, DPI and viewport transforms alongside the frame reference. The compositor evidence will be needed to identify which game pixels were visible during a draw.

### Observation gaps

- A completed matching invocation with `observed-no-draw` recorded no visit to the observed draw site while that invocation was current. A nonzero window-level visit count can include draws outside any matching parser invocation.
- `incomplete-invocation` has an entry and no recorded exit. `unobserved-draw-route` can have wrappers with no corresponding draw at the known site. `partial-reveal` marks observed use of the known partial flush. `terminal-body-draw` records the terminal route with a nonempty terminated glyph list. Mapper decisions separately indicate whether the page qualified.
- `dispatch_skipped`, `invocations_evicted`, `unreadable`, `truncated`, `stop_reason` and transport drops identify deliberate sampling or lost evidence. When a parser enters the next page in the same preparation during an open observer window, the display attaches that invocation by page, thread and parser frame. A null `display.invocation_seq` records a gap at display. An invocation with `observed-no-draw` has its own entry and exit.
- A page can have an early empty reveal, then reach a current terminal draw and qualify for lookup. Its completed specimen can count toward the comparison quota. A later return to an empty or partial reveal or a completed pass with unaccounted or truncated draw evidence keeps it in failure retention. `first_renderer_anomaly` identifies the first such invocation. A changed textbox binding or a mapper failure also keeps it in failure retention. A pass cut short by the observer window remains an observation gap.

## Operational limits

The recorder arms a 240 ms window at applicable preparation or the first display and schedules up to three more about 450 ms, 1.35 s and 3.1 s after display. A callback or measured-work budget can stop a window early. Matching dispatches retain the first cursor, and at most 48 per detailed invocation. Raw draws retain at most 96 scratch bytes, 48 glyph IDs plus a sentinel check, and 12 wrapper or draw observations per invocation. A rolling ledger retains the first two and most recent three invocations, the first failed and terminal invocations, and the first recovery. These roles can share an invocation.

At most one Frida packet awaits acknowledgment, with four pending records in the agent and four pending writes on the host. A later state can supersede a queued checkpoint for the same record. Overload prefers failure evidence and counts drops. Compression and disk operations run on a background writer. Agent JSON transport is scheduled outside the intercepted callback. A file exceeding the uncompressed 2 MiB writer budget can retain its metadata with explicit omission of detailed invocations. During the time-bounded shutdown drain, queued mapping decisions are evaluated privately before the writer classifies final specimens.

| Environment variable | Default | Accepted range |
| --- | ---: | --- |
| `SHIZURU_SPECIMEN_FILES` | 24 | 1–256 |
| `SHIZURU_SPECIMEN_MIB` | 16 | 1–256 MiB |
| `SHIZURU_SPECIMEN_CONTROLS` | 4, capped by the file limit | 0 through the file limit |

The writer applies the limits to its completed gzip files when saving. It prefers pruning older successful comparisons before failures. A new comparison can be skipped to preserve failures. Atomic updates require temporary space up to the size of one new packet in addition to the installed files. A subsequent write removes any owned temporary file left by an interrupted writer. Keep private specimens outside version control.

## Validation on December 7, 2026

Work began at `e08713a` on Windows x64 with CPython 3.12, Frida 17.30.1, Node 24 and the rebuilt native presenter. The owner advanced naturally available Japanese dialogue while the framed full-client overlay, Yomitan integration and optional shadow mapper were active. The first pass showed a seven-cell qualified layout with an early empty invocation and later terminal draw. It also exposed costly per-callback memory range queries. Removing the repeated range lookups and limiting measured work reduced the cost in the follow-up pass.

After the follow-up overlay exited cleanly, the offline reader opened all 15 final files. They totaled 95,600 bytes compressed with individual files 3,894–8,845 bytes. Seven occurrences published qualified dismissal-bound cells. Several source-gate rejections with zero qualified visits still had raw terminal draws. The offline reader recomputed advances and anchored source spans for 52 retained runs across the 15 specimens. Captured evidence also distinguished empty invocations, unfinished invocations at a draw budget, typed close, page replacement and host detach. The writer performed 37 checkpoint or final writes with zero agent drops, queue drops and disk errors. An offline pass through the initial retention policy kept 11 failures and four controls from those live records. Synthetic cases cover control retention, partial flush, recovery, retirement, queue overflow and disk errors.

Across 56 follow-up windows, QPC measured 335.89 ms of work inside 13,172 recorder callback brackets. The median was 5.87 ms per window and the maximum was 9.66 ms. Twenty-six windows reached the draw callback cap. The measurement excludes Frida dispatch outside the brackets, the early dispatch filter, hook installation and removal, JSON transport, compression and I/O. The separately bracketed preparation snapshot took 0.44 ms median and 0.59 ms maximum. Incremental frame time and frame pacing during longer play remain unmeasured. Pre-gate failures and qualified cells coexisted in the overlay. The Yomitan extension loaded during collection. A live popup result remains unverified in this pass. All 41 Python tests and 74 Node tests passed, along with the native presenter build and the Electron renderer fixture.

Unknown renderer sites, intermittent draws between windows, complete transform coefficients, positive visibility and compositor pixels remain open for later research. The bounded window and draw cap can omit a qualifying late run. The #10 archive and the new records can be replayed independently. [Research evidence inventory](../investigations/cs3-renderer-research/failure-specimens.md)

### Kagari review follow-up

The corrective tests cover a same-preparation display transition using the already-observed parser entry, and a display without a matching parser entry. Shutdown tests verify that queued host mapping decisions reach final specimens and affect retention while presentation receives only its existing invalidation. The retention fixtures cover a clean empty-to-terminal reveal and a later partial or unaccounted draw after recovery. Validation for the corrections used synthetic regressions without a new CS3 session. [Review scope](https://github.com/KventinDorvardJP/project-shizuru/issues/12#issuecomment-7479043980)
