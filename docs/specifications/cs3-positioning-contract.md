# Cold Steel III positioning and lookup

Issue #11 introduces a position result that can change while the captured dialogue remains active. The adapter and runtime still target the fingerprinted Japanese Steam build 16668702. [Assignment](https://github.com/KventinDorvardJP/project-shizuru/issues/11) · [Build and usage](../../README.md#building-and-running)

## Occurrence and viewport

- `session_id` and `page_id` identify the attachment and prepared dialogue occurrence. The first display emits the authoritative captured text. Later geometry describes that capture. Identical text on successive pages has distinct occurrence IDs.
- `pending` opens an occurrence. The display hook supplies `captured_ns` from Windows QueryPerformanceCounter, in the same time domain as the presenter's `epoch_ns`. This keeps a delayed capture from reviving geometry after a viewport change. A missing clock measurement on a new capture suppresses presentation.
- A `sampled` or `unavailable` event carries a positive, increasing `position_revision` and a `position_source`. Both can replace an earlier result for the active occurrence. A valid newer result can recover from `unavailable`. A new `unavailable` result retires the prior cells. The current qualified producer orders results in the capture backend and inherits the viewport at capture.
- Work tied to a particular viewport carries `viewport_epoch`. The OCR producer reserves its revision in the capture backend and retains its occurrence and viewport when it starts work. The presenter rejects an older revision, a retired occurrence, a different session or a mismatched viewport. It continues to require a fresh capture after focus, client layout or DPI changes.
- `invalidated` retires the occurrence. Close and reset use the qualified textbox lifecycle sites. Preparation or displayed replacement and session end also retire the applicable state. Movement within the same supported physical viewport uses the presenter's existing desktop-origin tracking.

Qualified cells use native 1920 × 1080 coordinates and captured scalar indices. The presenter projects them into the supported client viewport. Dismissal binding and the existing viewport gates still govern presentation eligibility. Positive visibility remains unverified.

Supported physical clients are framed 1280 × 720 and 1920 × 1080 inside one monitor, plus an unframed 1920 × 1080 client exactly covering a monitor in CS3's native borderless mode. `fullscreen-window` describes measured geometry. The game setting and live desktop presentation establish whether the mode is borderless. An HWND, size and style alone cannot establish a swap chain's mode. The monitor, physical size, DPI, foreground state, HWND and framed/fullscreen classification participate in viewport retirement.

## Lookup projection

`lookup_text` contains the captured text with confirmed invisible command spans removed. An optional `lookup_indices` array maps each projected scalar index back to its captured scalar index. An absent array means the identity mapping. Authored newlines remain in both index spaces and are flattened in the Yomitan DOM adapter for scanning across rows. The adapter converts the selected projected scalar to UTF-16 at the DOM boundary, so supplementary characters retain their correct offsets.

Cells and indices displayed by the overlay retain the captured scalar index. Keyboard selection traverses eligible cells in capture order and supplies a projected index to the DOM when required. On a revision change, the main process clears the current selection, advances the input gate, and invalidates popup request IDs. The native presenter checks the gate on incoming lookup frames, and the Electron renderer uses its scene marker to exclude older bitmaps.

Electron matches its CSS viewport and 1× offscreen bitmap to the admitted client before drawing a scene. Yomitan's popup placement therefore uses the same client bounds as the native presenter. In gameplay mode a current native failure can add one 2.5-second notice to that same scene independently of the active positioning revision. OCR can publish or keep cells through a native failure. Occurrence retirement or a viewport transition clears the notice as well as lookup.

If a resize yields an unsuitable bitmap or the current scene has no matching bitmap within four seconds, Shizuru conceals the overlay and disarms lookup for that positioning result. Dialogue capture continues. A fresh eligible result can resume presentation.

## OCR fallback

With `--ocr`, the adapter can publish dismissal binding independently of native geometry. It checks the known parser caller chain, typed active textbox, exact effective source entry and unchanged preparation snapshot, then watches close/reset, source replacement and binding loss. The host requires a verified binding at request and completion for OCR cells. It can retain an unbound frame for private investigation with that disposition recorded.

The worker captures the physical client crop of the foreground game HWND in packed BGRA8 via Windows Graphics Capture. The host requires a compositor timestamp for the request and a current viewport on receipt. It rotates Windows OCR rectangles clockwise about the input center and maps the crop's client-local pixels to the native 1920 × 1080 reference. Windows OCR text is used in alignment. The Yomitan payload always comes from the native lookup projection.

The host can publish an OCR subset while native sampling is pending. Two automatic attempts are available per occurrence. After that budget, release and press Shift again to request one additional scan of the current bound page if OCR geometry is still incomplete. The presenter forwards a press counter so coalescing viewport updates can preserve the latest gesture. Work remains serialized and observes the retry delay. Bound, in-range native cells supersede OCR.

A compatible strict superset can extend an OCR result. For a shared index, the two rectangles agree when each contains the other's center. If a later result disagrees, its independently localized cells replace the old set at the reserved revision. A smaller result can therefore retire cells the newer frame could not confirm. An ordinary recognition miss preserves eligible cells. A native diagnostic failure during OCR work also preserves an eligible result. Page retirement, viewport changes and position revisions clear obsolete lookup state through the existing gates. [Focused validation](../investigations/cs3-ocr-fallback-validation.md)

With `--hybrid-ocr`, one fresh frame supplies up to three serial recognition stages. Windows OCR tries the detected panel if present, then the full client if the crop supplies no cells. On a request-time bound occurrence, the optional PP-OCRv5 Mobile worker may then try the full client. The first accepted subset wins for that frame. Geometry stays partial until the full projection has usable cells, and retries acquire a fresh frame. The host checks freshness between stages and keeps the existing publication gates. Neural character boxes estimate positions from CTC recognition columns. All hybrid stages withhold a short recognized row near the left edge of a longer row directly below it when it could be a speaker label. Color is independent of this check. Other lookalike layouts remain a limitation.

## Shadow results and specimen evidence

`--shadow-native` runs a separate bounded observer. Its `position-shadow` diagnostics use the same occurrence identity and native cell coordinates. The direct diagnostic can include the projected text, indices and cells. The overlay and its log receive counts and decisions. This event type has no presentation or lookup route. Previously qualified paths continue to use `active-page` results.

The observer keeps each candidate provisional through the current observation window. A newer matching invocation that fails draw accounting or source, font, command or geometry checks clears the candidate. Recovery requires a fresh complete invocation. Conflicting complete layouts for one occurrence, changed preparation, or lost ownership stop that occurrence's shadow observation. The observer also withholds a candidate while a matching invocation is still in flight at the end of the window. Leading, interior and trailing empty or whitespace-only rows remain outside the shadow plan.

`--specimens` records a separate bounded trace before the decoder and geometry gates. It associates native observations, the existing qualified and optional shadow decisions, and available presenter snapshots with the same attachment and occurrence. The collector retains raw operands and explicit observation gaps for private offline replay. [Specimen format and validation](cs3-native-specimens.md)

The optional OCR recorder retains compositor timing, original recognition coordinates and a lossless crop for offline alignment and renderer comparisons. [Pixel timing research](../investigations/cs3-renderer-research/pixel-results.md)
