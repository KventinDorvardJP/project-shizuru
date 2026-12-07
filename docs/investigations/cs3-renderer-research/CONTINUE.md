# Resume issue #10

**Consolidated research state.** Read the [implementation recommendation](implementation-recommendation.md) and [game-window pixel experiment](pixel-results.md). All six earlier handoff hashes were verified. The final round found 56/59 modeled missing-run cases would pass exact suffix and bracket checks on every surviving draw. A full-source coverage check rejected all 59. Actual game pixels supported nine of ten glyphs on one row (27/27 center checks with OCR rotation corrected). The next meaningful work is a separately authorized pilot with a versioned native/OCR presenter, private recorder and performance measurements. Routine gameplay can supply the remaining difficult surfaces. No historical scene replay is pending.

Local pair manifests `.local/i10-pair-4212655758081.json` (no native visits) and `.local/i10-pair-4213391495734.json` (ten-glyph row) have SHA-256 `fe88b982128258ced87a5094f788443e31cfedc092284e7e628871bd8d5f5db8` and `db17070e25b156cba5f7c9bec0ea29a1f822feac662d6d9a0ced2f56804f503e`. They identify the native JSON and original BGRA files with checksums. The preceding fresh preparation is `.local/i10-render-1796615358198246600.json.gz`, uncompressed SHA-256 `9f4c25a83c02c39465ee999a8b0ddfad4a7d96ac19c5acfe59e8f417afa72658`. Its source differs from the paired row. The three synthetic timestamp traces are `.local/i10-clock-unique1.csv` through `i10-clock-unique3.csv`. [Build and replay commands](pixel-results.md#reproduce-from-the-private-specimen)

To reproduce the 61-invocation decision experiment, pass the four nonempty original gameplay files in the table below to `node docs/investigations/cs3-renderer-research/decision-replay.cjs` (the files ending in `3049174146600`, `3120312102400`, `3263515012500` and `3482656577000`, before `.json.gz`). Later pair files extend the corpus and change the counts. The existing aggregate audit also reports the whole-run omission experiment.

**Current state, 2026-12-07.** Start with [the two-window specimen of a newly rejected page](failure-specimens.md#a-fresh-failure-reproduced-offline). It preserves a consumed `#5S` still present in the captured text, early 1/2/2-glyph reveals and the later three-glyph body at indices 3–5. The saved parser counter and flag explain the partial exits. Two held textboxes and another fresh preparation supply stable partial, complete and zero-draw comparisons. No gameplay input or scene replay was needed. The [ruby exclusion experiment](round-two.md#removing-one-ruby-token-from-the-source-origin-search) independently validated 35 newly determined scalar origins. Production integration and OCR implementation require a separate assignment.

The local directory `.local/` contains the private inputs below. SHA-256 values cover the uncompressed JSON bytes.

| Filename | Contents | SHA-256 |
| --- | --- | --- |
| `i10-render-1796573049174146600.json.gz` | Held partial textbox, before the raw parser-local window was added | `73a107af553893fe62c7060feb89d3e68fcbc9860e58333f25ec1a167d63b786` |
| `i10-render-1796573120312102400.json.gz` | Complete textbox and same-source second caller, including local bytes | `02bcc24022ed7c16c1718e60e422a6156a02274c6eab1b37764f97218d858ff4` |
| `i10-render-1796573206411982000.json.gz` | Rejection-filter wait, four preparations, no selected occurrence | `42ff63cc4fdc0f9de4d5b31910183b379aa6baf180bdf385aa6ba0d7db2dfa27` |
| `i10-render-1796573263515012500.json.gz` | Fresh 122-byte preparation and early passes; window stopped during dispatch | `96f64370048c1264b3891fa1bc54aa72ff91559ad7900ce468571cf72f19e58a` |
| `i10-render-1796573482656577000.json.gz` | Fresh 18-byte rejected preparation, early dispatch and delayed draw-only windows | `6af5ec300eb6ab9a00b9d8e74729bd445e1130dff9c0f391ce1290ff1213ebcb` |
| `i10-c1-replay.json.gz` | Two reconstructions from the earlier ruby observations | `9c5d254b9e93897909e19ddcdd5168b5965c7278bed86499bc1628932fb8a548` |

From the repository root:

```powershell
$research = 'docs/investigations/cs3-renderer-research'
node "$research/replay-specimen.cjs" .local/i10-render-1796573049174146600.json.gz
node "$research/replay-specimen.cjs" .local/i10-render-1796573120312102400.json.gz
node "$research/replay-specimen.cjs" .local/i10-render-1796573263515012500.json.gz
node "$research/replay-specimen.cjs" .local/i10-render-1796573482656577000.json.gz
.venv/Scripts/python.exe "$research/replay-joins.py" replay .local/i10-c1-replay.json.gz
```

Set `$cs3Data` to the Japanese game's data directory to run the [aggregate audit](README.md#conditional-comparison-with-captured-indices), or add `--page 387` before the data directory and supply only the third full log for the example timing. To reassemble the ruby reconstruction, run `replay-joins.py assemble` with the data directory and a **new private local** output path. On another running surface, `observe.py --specimen` records without focusing the game. `--next-page --specimen` adds fresh preparation binding and can see a pre-draw pass. With `--compare`, this fresh-specimen mode samples again 750 ms after the first window with the cheaper draw observer. The held matched-comparison mode still uses 100 ms. The host prints the filename and sizes only. A held forced-advance line can remain unfocused.

**Future corpus targets.** Seek a retained command with body glyphs on both sides or identical base/ruby text with actual dispatch and draw evidence. For an unmatched row, preserve the saved-cursor guard operands and check which guard rejected it. A sustained frame-pacing measurement still requires a controlled comparison.

**Recovered on 2026-12-07.** The [matched live comparison](round-two.md#recovered-live-comparison-on-a-forced-advance-textbox) recovered all 21 characters on the owner's unfocused voice-plus-`#4S` page. Draw-only required 57 callbacks against the reference's 132. The last fresh-markup wait has no recoverable outcome. The corpus experiments in the same report found two interior-gap occurrences and five equal-base/equal-payload ruby tokens. The new assignment extends this work to local failure specimens and offline algorithm replay. [Owner's issue update](https://github.com/KventinDorvardJP/project-shizuru/issues/10#issuecomment-7459746032)

The original [research record](README.md) identifies the build, historical log hashes and baseline. The [native path report](native-path.md) documents the earlier 28/28-glyph mapping, six-line surface and decoder mismatch on `0x0a`. The [assignment](https://github.com/KventinDorvardJP/project-shizuru/issues/10) defines publication and unattended boundaries.
