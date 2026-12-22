# Cold Steel III native positioning specimens

`--specimens` enables a local recorder in the native-positioning console or Electron overlay. It observes the fingerprinted Japanese Steam CS3 build 16668702 through the existing capture session. The overlay adds failure counts for dialogue, including displayed system messages. The native console archives diagnostic packets independently. [Original recorder (#12)](https://github.com/KventinDorvardJP/project-shizuru/issues/12) · [Collection and archives (#72)](https://github.com/KventinDorvardJP/project-shizuru/issues/72) · [Positioning contract](cs3-positioning-contract.md)

## Collect and inspect

Start Shizuru with the flag, then open fresh dialogue and play normally. Advancing, closing a textbox or detaching finalizes the applicable specimen. The collector checkpoints the first failure and keeps later native and mapper evidence. A process crash or a lost Frida session can leave the last checkpoint with `final: false`. The terminal reports drain and disk failures even when it cannot write a specimen. [Commands](../../README.md#automatic-native-failure-specimens)

The files in `.local/cs3-specimens/` contain private gameplay content, including original source bytes, extracted Japanese and limited game-process memory. Use `--replay` to inspect routes, candidate source spans, active-font key agreement and recomputed run metrics after detaching. Use `--raw` for a complete local dump. Replay may find several literal candidates for one run. A guarded saved cursor and exact bytes can identify an anchored span on an evidenced route. A terminal draw or an anchored run supplies evidence for that run. Overall correspondence, omitted rows, visibility and pixel alignment require separate evidence.

The existing #10 specimens use a separate early research format. Their own reader and decision replay remain usable without the game. [Private #10 reproduction instructions](../investigations/cs3-renderer-research/CONTINUE.md)

## Session and Pending

Build the current [native presenter](../../overlay/native/Program.cs) once with `npm.cmd --prefix overlay run build:native`. Launch `.\tools\shizuru.ps1 -sen3` from the checkout in PowerShell 7. Wait for `sen3: ready`. While CS3 has focus, **hold Left Ctrl** to display the upper-right tracker and release it to hide it. Right Ctrl alone leaves it hidden. This applies to both `--gameplay` and `--indices`, including launches without subtitles. The [owner's visibility change](https://github.com/KventinDorvardJP/project-shizuru/issues/72#issuecomment-7932248793) leaves recording, transient mapping notices and the diagnostic status panel independent of the key.

The presenter observes the left key without intercepting it. The game can still respond to the key. A separate click-through window keeps the tracker independent of Shift, the selected character, and dictionary redraws. A popup or mapping notice can move the tracker out of the way. An invalid viewport, loss of focus or a change of attachment invalidates the old display.

A clean store starts at **0 / 0**. **Session** follows the overlay launch, including reattachments. **Pending** includes all launches in the same store, including this one. The pending total is neutral through 49, green at 50–99, yellow at 100–199 and orange from 200. These colors never stop collection, clear evidence or trigger processing.

The [accounting worker](../../shizuru/engines/phyre/sen3/sen3_collection.py) joins the attachment UUID and displayed page ID, falling back to the record ID for a decoder failure without a displayed page. Separate displays of identical text count independently. One occurrence can increment several rows. Each increments the total at most once. The comparison label on a native packet determines rolling retention only. A successful native comparison can still record an English or placement failure.

| Row | Evidence that counts | What can change the outcome |
| --- | --- | --- |
| Native mapping | Qualified mapper rejection, an unusable sample (unbound, empty or outside the client), final OCR-only lookup, or an explicit decoder failure. | A usable bound native sample wins, including after OCR. A shadow miss, an observer budget stop, a control scan or retirement without a decision alone supplies no failure. |
| English lookup | An enabled, ready local dialogue provider explicitly returns unavailable for the page, including a definitive identity conflict, an unmapped command or a lookup error. | Waiting for textbox identity, a disabled feature, a provider that failed to open, or an unanswered request stays separate. A new identity initiates another decision. Availability supersedes an earlier miss. |
| Subtitle placement | Official English is available and eligible for Auto. The current placement search reports `no-reliable-area` or the renderer measures both edges and reports `no-safe-edge`. | A usable area supersedes an area miss. A safe edge or a successful bitmap submission can resolve a previous rejection. No area observation, a worker error, ineligible focus or epoch, an empty projection or quest priority alone establishes no failure. Fixed top and bottom bypass Auto. |

The [overlay](../../overlay/collection.cjs) records page eligibility, viewport epoch, attempts, area, measured bounds, edge, token, submission, reuse and clearing as observable. A pipe write only establishes submission. Screen visibility, human readability, physical alignment, correspondence fidelity and timing relative to game frames require separate evidence. Active Voice, quests, battle and dictionary-only panels have other identities and stay outside these dialogue counts. Translation, placement, lookup and game capture keep their existing policies.

The writer acknowledges a packet after installing a verified archive copy. Counts change after the **final** receipt and a committed database update, often after advancing or detaching. An early checkpoint, retries, file copies and rewrites add no extra count. Late evidence can correct the same occurrence. A packet lost before durable storage cannot contribute. The panel can show gaps or unavailable counts. Gaps include dropped work, storage errors and missing final receipts at detach. Multiple signals can concern the same page. Check the terminal, session log and archive before drawing conclusions. The counters measure saved evidence, not a failure rate over all dialogue.

## Assessment workflow

Kagari runs these commands from the repository root with the same collection root as play. Keep the JSON local. Use `status --launch <launch-id>` for a particular launch's Session column. Without a launch ID the session column is empty and Pending and gaps span the store. The launch ID appears in the log header and archive manifest. Use the attachment ID from the status panel or `capture-start` for `--session`.

```powershell
.\.venv\Scripts\python.exe -m shizuru.sen3_collection status --inventory
$frozen = .\.venv\Scripts\python.exe -m shizuru.sen3_collection freeze | ConvertFrom-Json
$batch = $frozen.batch_id
.\.venv\Scripts\python.exe -m shizuru.sen3_collection preview $batch
```

Freeze once at the start of the assessment and retain that exact batch ID. To select a subset, use `freeze --session <attachment-id>` or `freeze --occurrence <id> <id>` with the full `:p` page or `:r` record IDs from the private inventory. Preview again after the assessment. Compare the IDs, flags, decision revisions and `would_process` with the accepted scope. If the owner accepts only a subset, freeze and preview just that explicit, unchanged subset.

Only after the owner accepts that assessment, set `$batch` to the saved ID and `$approval` to its acceptance reference. The command records the supplied reference locally. It cannot verify owner authority.

```powershell
.\.venv\Scripts\python.exe -m shizuru.sen3_collection process $batch --owner-accepted $approval
.\.venv\Scripts\python.exe -m shizuru.sen3_collection preview $batch
.\.venv\Scripts\python.exe -m shizuru.sen3_collection status
```

Processing is transactional. It skips changed and previously processed members. New arrivals stay pending. Repeating a processed batch applies zero updates. Session totals and archive bytes remain intact. A new failure reason on an assessed page can make it pending again. Restart, shutdown, recovery, report generation and issue closure never process a batch.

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

Fields named `hex` or ending in `_hex` contain bytes in ascending address order. Integers in native metric records are little-endian. Dispatch samples copy 128 bytes starting at parser RBP − `0x80` and a 48-byte prefix from RBP + `0x190`. Draws copy the same parser locals, and the raw drawer metrics use RBP + `0x190` and + `0x198` for height and stretch, RBP − `0x60` and − `0x68` for x and y, and RBP − `0x38` for the transform pointer. Other offsets and route guards are specified in the observer and research layout. [Renderer layout](../investigations/cs3-renderer-research/native-path.md) · [Observer](../../shizuru/engines/phyre/sen3/sen3_specimens.js)

Native `qpc_ns`, presenter `epoch_ns` and `observed_ns`, and host `received_qpc_ns` are decimal nanosecond strings from the system-wide Windows performance counter. `session.started_unix_ns` is a wall-clock file label. A future OCR producer can associate a lossless client frame or crop with the session, page, viewport epoch and compositor QPC. That producer should preserve the original pixel payload and frame dimensions, crop origin, scaling, rotation, DPI and viewport transforms alongside the frame reference. The compositor evidence will be needed to identify which game pixels were visible during a draw.

### Observation gaps

- A completed matching invocation with `observed-no-draw` recorded no visit to the observed draw site while that invocation was current. A nonzero window-level visit count can include draws outside any matching parser invocation.
- `incomplete-invocation` has an entry and no recorded exit. `unobserved-draw-route` can have wrappers with no corresponding draw at the known site. `partial-reveal` marks observed use of the known partial flush. `terminal-body-draw` records the terminal route with a nonempty terminated glyph list. Mapper decisions separately indicate whether the page qualified.
- `dispatch_skipped`, `invocations_evicted`, `unreadable`, `truncated`, `stop_reason` and transport drops identify deliberate sampling or lost evidence. When a parser enters the next page in the same preparation during an open observer window, the display attaches that invocation by page, thread and parser frame. A null `display.invocation_seq` records a gap at display. An invocation with `observed-no-draw` has its own entry and exit.
- A page can have an early empty reveal, then reach a current terminal draw and qualify for lookup. Its completed specimen can count toward the comparison quota. A later return to an empty or partial reveal or a completed pass with unaccounted or truncated draw evidence keeps it in failure retention. `first_renderer_anomaly` identifies the first such invocation. A changed textbox binding or a mapper failure also keeps it in failure retention. A pass cut short by the observer window remains an observation gap.

## Version 2 with OCR

The overlay's `--ocr --specimens` writes version 2. The occurrence and native records use the same identity and fields as version 1. Both versions are readable with the same replay command. `ocr_frame.attempts` records the request QPC, viewport epoch, binding state at the request, compositor and dequeue QPC, DWM window bounds, physical client origin, crop and DPI. Recognition is in the input crop's original pixel coordinates and includes the nullable clockwise `angle`, original line and word geometry, alignment outcome, capture indices and proposed cells. Window movement within the same supported viewport preserves client-relative coordinates.

An optional `.bgra.gz` sidecar contains the first captured crop for the occurrence, including on an unsuccessful alignment. The sidecar is packed row-major BGRA8 with no padding or resampling. `ocr_frame.image` associates it with its recognition attempt and records a SHA-256 and sizes. Additional attempts retain their metadata. A late result updates the same bounded checkpoint or final packet. If the frame is stamped after native retirement or a known viewport transition, its pixels and alignment are omitted. The reader checks sidecar length and hash, and `--replay` recomputes alignment from recorded recognition. `--raw` prints original private recognition text. `--extract-bgra` writes only to a new file at the specified private path.

The active file count includes one metadata file per occurrence. The byte limit includes each sidecar. The writer compresses pixels off the capture thread and keeps a bounded raw cache while awaiting native packets. It records missed capture, image eviction and write failures. Retention prefers native failures over comparison captures. The direct default with OCR is 64 MiB, based on roughly 2.1 MiB per recorded 720p frame in the first focused run. Short-lived pages or unavailable viewport evidence can leave a specimen without a frame.

Repeated lookup presses use increasing attempt IDs within the occurrence. The recorder keeps at most four attempts, preserving the attempt associated with the original crop and the latest remaining attempts. `attempts_omitted` counts older attempts discarded from the record.

Hybrid attempts in version 2 add `frame.stages` and `selected_stage`. All stages share the parent frame's compositor timestamp and original BGRA sidecar. Stage `crop` is in physical client pixels, and Windows word rectangles use the coordinates of that crop with the stage's angle. PP records detected line quads and CTC-estimated character rectangles in full-client input pixels. `selected_stage` identifies the selected result, or null if no stage supplied one. [Ordinary dialogue retries](cs3-positioning-contract.md#ocr-fallback) can prefer a compatible later result. A stage marked `derived: windows-corroborated-suffix` stores rechecked PP words after the original provider inputs. It shares the same recognition call. Count provider calls using `hybrid_decisions`. The replay reader recomputes stage alignment and the speaker-row abstention without model setup. `--raw` includes private stage recognition text and quads. Earlier version 1 and 2 files remain readable.

## Operational limits

The recorder arms a 240 ms window at applicable preparation or the first display and schedules up to three more about 450 ms, 1.35 s and 3.1 s after display. A callback or measured-work budget can stop a window early. Matching dispatches retain the first cursor, and at most 48 per detailed invocation. Raw draws retain at most 96 scratch bytes, 48 glyph IDs plus a sentinel check, and 12 wrapper or draw observations per invocation. A rolling ledger retains the first two and most recent three invocations, the first failed and terminal invocations, and the first recovery. These roles can share an invocation.

At most one Frida packet awaits acknowledgment, with four pending records in the agent and four pending writes on the host. A later state can supersede a queued checkpoint for the same record. Overload prefers failure evidence and counts drops. Compression and disk operations run on a background writer. Agent JSON transport is scheduled outside the intercepted callback. A file exceeding the uncompressed 2 MiB writer budget can retain its metadata with explicit omission of detailed invocations. During the time-bounded shutdown drain, queued mapping decisions are evaluated privately before the writer classifies final specimens.

| Environment variable | Default | Accepted range |
| --- | ---: | --- |
| `SHIZURU_SPECIMEN_FILES` | 24 | 1–1024 |
| `SHIZURU_SPECIMEN_MIB` | 16, or 64 with OCR | 1–8192 MiB |
| `SHIZURU_SPECIMEN_CONTROLS` | 4, capped by the file limit | 0 through the file limit |

The [everyday CS3 launcher](../../tools/shizuru.ps1) sets **1,024 active records, 8,192 MiB including sidecars and 16 controls**, then restores the caller’s environment. Direct launches retain the options above. A large packet or excess comparison can be skipped in the rolling store while remaining available in the session archive. The packet, raw image cache and OCR work bounds remain independent of the active disk limits. The separate accounting queue holds 256 events and reports overload. Shutdown totals include writer save count, total time and maximum time in nanoseconds.

## Archives and recovery

The [writer](../../shizuru/engines/phyre/sen3/sen3_specimens.py) saves into `.local/cs3-collection/archives/<UTC timestamp>-<attachment UUID>/` throughout play. The SQLite ledger `collection.sqlite3` under the collection root stores launch counts and assessment history. Keep its marker and any SQLite companion files together. Keep the entire root, logs and rolling store private. **Archives grow without automatic deletion**, including comparisons and available images. Allow space for both stores, temporary files and the log copy.

1. `session.json` identifies the attachment and launch. Each metadata packet and available sidecar is written to a temporary file, flushed, checked and installed before rolling retention. A verified counterpart must exist before removing a rolling victim. An interrupted replacement can leave a protected checkpoint. Use the manifest’s `latest` entry for each record when replaying.
2. Press **Ctrl+C** once and let the processes drain. The writer records its inventory and counters in `writer.json`. After the overlay closes the log, the [finalizer](../../shizuru/engines/phyre/sen3/sen3_archive.py) reconciles verified receipts, exports `collection.json`, copies the launch log to `session.log` and records sizes and SHA-256 hashes in `manifest.json`. Reattachments can share a launch log. Filter by attachment and page. The terminal reports bytes stored, free disk, gaps and errors.
3. `collection.json` contains the observations and decision for each occurrence. It records the executable fingerprint, source identity when available, timings, configured index path and an independently sampled attachment-time index hash. Replacing the index during play can invalidate that attribution. The ledger retains subsequent assessment state separately.

If recording fails, keep all originals and partial files. Stop Shizuru, make disk space available outside the evidence store or correct the reported path or permission problem. The next collecting overlay attachment attempts unfinished archives in the background. To retry explicitly after shutdown and check all archived files, use the following commands.

```powershell
.\.venv\Scripts\python.exe -m shizuru.sen3_archive recover
.\.venv\Scripts\python.exe -m shizuru.sen3_archive verify
.\.venv\Scripts\python.exe -m shizuru.sen3_collection status
```

Verification checks the saved files and can succeed **with recording gaps**. A crash can lose queued events, the last frame, log tail or final decision. Recovery can reconcile installed packets. It cannot recreate an unrecorded observation. Preserve a mismatched archive for investigation. Restore a missing or damaged ledger from a consistent stopped backup, including its assessment history. Do not initialize a blank ledger to remove an error.

For an authorized qualification run, set `SHIZURU_COLLECTION_ROOT` to a fresh absolute private directory under `.local` **only in the test process**. Its `active/`, `logs/`, archives and ledger are isolated from ordinary play. Retain `--indices`, boundaries, status and the assigned feature flags and index. [Live procedure](../../README.md#agent-assisted-live-validation)

## Legacy migration and rollback

The [one-time helper](../../tools/migrate_sen3.py) is for an existing pre-#72 rolling store. Stop collection first. Supply a reviewed manifest and its snapshot directory per accepted assessment or verified qualification set. Each `files` row needs a relative `copy`, `bytes` and `sha256`. For the historical flat #69 list, only rows explicitly marked `frozen: true` are batch members. Check any additional logs against the accepted evidence before supplying a supplemental inventory. Never treat every file in an old directory as assessed by age alone.

```powershell
$reviews = @('--review', 'assessed', $manifest, $copies)
.\.venv\Scripts\python.exe -m tools.migrate_sen3 @reviews
.\.venv\Scripts\python.exe -m tools.migrate_sen3 @reviews --apply
.\.venv\Scripts\python.exe -m tools.migrate_sen3
```

Repeat `--review LABEL MANIFEST COPIES` in `$reviews` for each source. Preview checks IDs, names, sizes, compressed hashes and original pixels, including overlap. A conflict, unreviewed active file or unmatched recorder log stops migration. Investigate it separately. Apply copies verified evidence outside retention and publishes `legacy/inventory.json` last. An interrupted copy can be retried. Rerunning after publication verifies that snapshot without adopting later arrivals. No original, assessment state or pending row is changed. Earlier v1 and v2 replay commands still work.

For rollback, detach cleanly, verify the archives and preserve a stopped copy of the complete collection root, rolling directory, logs and configured index. Use the previous [#71 revision](https://github.com/KventinDorvardJP/project-shizuru/commit/6051698eec19b2f32df0523834625ab7ec40c6e2) in a separate checkout with its own local storage. Omit `--specimens` there or keep any new legacy collection separate for review. The older writer has no archive guard. Resume with the reviewed #72 checkout and its intact private root. Never merge rolling folders by filename or replace a newer ledger with a blank one.

## Validation on December 7, 2026

Work began at `e08713a` on Windows x64 with CPython 3.12, Frida 17.30.1, Node 24 and the rebuilt native presenter. The owner advanced naturally available Japanese dialogue while the framed full-client overlay, Yomitan integration and optional shadow mapper were active. The first pass showed a seven-cell qualified layout with an early empty invocation and later terminal draw. It also exposed costly per-callback memory range queries. Removing the repeated range lookups and limiting measured work reduced the cost in the follow-up pass.

After the follow-up overlay exited cleanly, the offline reader opened all 15 final files. They totaled 95,600 bytes compressed with individual files 3,894–8,845 bytes. Seven occurrences published qualified dismissal-bound cells. Several source-gate rejections with zero qualified visits still had raw terminal draws. The offline reader recomputed advances and anchored source spans for 52 retained runs across the 15 specimens. Captured evidence also distinguished empty invocations, unfinished invocations at a draw budget, typed close, page replacement and host detach. The writer performed 37 checkpoint or final writes with zero agent drops, queue drops and disk errors. An offline pass through the initial retention policy kept 11 failures and four controls from those live records. Synthetic cases cover control retention, partial flush, recovery, retirement, queue overflow and disk errors.

Across 56 follow-up windows, QPC measured 335.89 ms of work inside 13,172 recorder callback brackets. The median was 5.87 ms per window and the maximum was 9.66 ms. Twenty-six windows reached the draw callback cap. The measurement excludes Frida dispatch outside the brackets, the early dispatch filter, hook installation and removal, JSON transport, compression and I/O. The separately bracketed preparation snapshot took 0.44 ms median and 0.59 ms maximum. Incremental frame time and frame pacing during longer play remain unmeasured. Pre-gate failures and qualified cells coexisted in the overlay. The Yomitan extension loaded during collection. A live popup result remains unverified in this pass. All 41 Python tests and 74 Node tests passed, along with the native presenter build and the Electron renderer fixture.

Unknown renderer sites, intermittent draws between windows, complete transform coefficients, positive visibility and compositor pixels remain open for later research. The bounded window and draw cap can omit a qualifying late run. The #10 archive and the new records can be replayed independently. [Research evidence inventory](../investigations/cs3-renderer-research/failure-specimens.md)

### Kagari review follow-up

The corrective tests cover a same-preparation display transition using the already-observed parser entry, and a display without a matching parser entry. Shutdown tests verify that queued host mapping decisions reach final specimens and affect retention while presentation receives only its existing invalidation. The retention fixtures cover a clean empty-to-terminal reveal and a later partial or unaccounted draw after recovery. Validation for the corrections used synthetic regressions without a new CS3 session. [Review scope](https://github.com/KventinDorvardJP/project-shizuru/issues/12#issuecomment-7479043980)
