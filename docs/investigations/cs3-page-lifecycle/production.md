# Sen3 page entry during popup layout

[Issue #62](https://github.com/KventinDorvardJP/project-shizuru/issues/62) · [Accepted observations from #61](README.md) · [Timing contract](../../specifications/cs3-positioning-contract.md#ordinary-continuation-timing)

**Offline validation.** On the Japanese Steam 16668702 build, replay of both affected operands now gives each entered page a fresh opportunity for lookup and its own official English span. Live verification of the callback sequence, physical Shift lookup and subtitle timing remains open.

## What changes

The game can walk across a page break to lay out a popup. Shizuru used to retire the first page when that walk reached a later page's body. In the [production hook](../../../shizuru/engines/phyre/sen3/sen3.js), a verified walk holds the future pages without sending them. The current page keeps its identity retries, sampling, lookup and subtitle work while its input stays current. A genuine advance can enter a later page directly, skipping intervening pages. No new text cleanup, geometry forms, sampling windows or delay.

A parser can outlive a preparation. The hook records the applied input and preparation for each tracked invocation before dispatch and removes the frame on return. Entry needs current evidence from the same popup, source, bytes and invocation. A mutable input change during an old walk cannot turn that walk into entry. A later preparation can reuse the exact addresses and text. If any additional site fails signature verification or attachment, the original #41 guard stays available. Fault injection at each of the four sites verified this in both capture-only and positioning modes.

An ownership poll can see a real advance before the next cursor. In that case the old page retires and the adapter watches the same preparation for entry or cancellation. This can leave a gap. A verified synchronous relayout may clear activity temporarily, but a held page cannot open there. If the owner changes, the bytes no longer match, the input goes backwards or the popup closes or resets, the hold is discarded.

## Replay results

Baseline [`4865713`](https://github.com/KventinDorvardJP/project-shizuru/commit/4865713330f99be19fd38878f3f623ef6b6ed67c) and [production revision `13a85cd`](https://github.com/KventinDorvardJP/project-shizuru/commit/13a85cd2acba97d55e81ea3fbe8e33b7d24f11ec). Page numbers refer to the original session. The VM assigns fresh sequential IDs. The [recording timeline](README.md#what-the-player-saw) establishes when the pages appeared. The replay **models** missing callbacks, frame arguments, owner continuity, loader fields, scheduling and draws. It uses the frozen source bytes, recorded cursor offsets and the installed JP and EN resources.

| Sequence | Baseline | Production replay |
| --- | --- | --- |
| p165–166 | Two captures 3.533 ms apart in the log. In replay p166 used 640 visits during p165 and did not restart at entry. | Inspection left p165 current. Update and draw each released p166 once. A complete synthetic pass in window one or five used 2 or 514 visits and gave 28 host cells. An incomplete prefix withheld geometry and retained lookup binding. |
| p322–324 | Three captures in 3.145 ms. All three rejected for native geometry at zero visits. | The same geometry decisions. Inputs 0, 114 and 192 yielded three distinct captures, identities and, with OCR enabled and fresh typed passes, bindings. A direct skip opened only p322 and p324. |
| p113 and p329 | Working continuations at inputs 37 and 69. | Both still published promptly and bound on the retained draw. |
| p369–371 | The owner confirmed a rapid advance. P370 and p371 were 1.169 s apart. | Inputs 86 and 180 preserved distinct captures, identities and bindings without waiting for a complete draw. P369's operand came from the installed script matched to p370. Its native packet was unavailable. |

Kotarou built the baseline and candidate replay. Kagari checked the scripts and reran both revisions, including 16 candidate schedules spanning update or draw, OCR on or off, and the first or fifth sampling window. Two initial skip assertions expected the final page to remain active even when the replay wrote the old input back into the popup. In the corrected replay, writing the earlier input back invalidated the final page. A stale callback with the current input unchanged left the final page intact. Neither emitted the skipped page.

Kagari also ran a separate 16-schedule check covering both groups and routes, OCR on and off and a 75 ms poll before entry or no intervening poll. The VM used complete installed Japanese scripts with modeled execution. The host catalog qualified the hook's evidence and the translation worker resolved the five [expected English spans](README.md#why-late-english-did-not-restore-lookup) using the local v2 index. Only p166 and p324 had logged qualified identities in the original failures. The other three correspondences remain modeled.

With OCR enabled, every entered page received a fresh Shift job and a separate Auto opportunity after binding. One fully revealed recording frame per page gave 22, 22, 13, 12 and 9 matched cells on p165, p166, p322, p323 and p324. Only p165, p166 and p323 had eligible Auto areas. The overlay model selected the first and last available cells and rejected stale popup results. Late dictionary, placement and native results could not revive a retired occurrence. These samples cannot establish live selection accuracy or guarantee a subtitle before a fast advance.

## Reproduction and limits

Windows x64, CPython 3.12.10, Node 24.22.2. From the repository root, the portable synthetic cases need no game data. The remaining commands use locally available Chapter 2 and system receipts. The five optional tests for the older [492-record archive](../cs3-native-mapping-family.md#what-survives) are skipped without it.

```powershell
node --test --test-reporter=spec --test-name-pattern='^#62 ' tests/sen3-k4.test.cjs
$env:SHIZURU_TEST_PYTHON = (Resolve-Path '.venv/Scripts/python.exe').Path
$env:SHIZURU_K_PREFIX_SPECIMENS = '.local/i21-chapter2-evidence/specimens'
$env:SHIZURU_SYSTEM_RECEIPT = '.local/i37/6fd140ab76f342fa8e7e796e8d4bf7f7.jsonl'
$files = (Get-ChildItem -LiteralPath tests -Filter '*.test.cjs' -File).FullName
node --test --test-reporter=spec $files
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p 'test_*.py'
```

The focused selection passed all 17 tests. The wider run passed 295 Node tests and 260 Python tests. The [read-only evidence check](README.md#reproduction) covers 14 frozen packets. It does not simulate new parser calls. The private VM, recordings, OCR frames and live diagnostics remain local. Substituting the newer #60 snapshot for the historical archive gave 44 published terminal draws for `#4K` on both revisions, but failed the archive test's required `#3K` control because that subset is missing.

For the [owner-assisted check](../../../README.md#agent-assisted-live-validation), use one accessible multi-page popup in 1920 × 1080 borderless, full client, indices, borders and status, Yomitan, mouse, hybrid OCR, Auto, logging and `.local/i42/reading.json.gz` with collection off. Correlate the input write, layout flags, owner checks, first qualifying update or guarded draw, binding, physical Shift selection, subtitle presentation and dismissal. A popup with no walk across a future boundary can verify ordinary entry but cannot verify the deferral itself.
