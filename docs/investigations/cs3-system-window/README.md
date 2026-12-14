# CS3 system-window live qualification (#37)

**Recommend a bounded Sol implementation assignment, subject to review and owner approval.** In the targeted continuation, two separate mode-3 invocations each established the typed system owner, consumed the leading color command and reconstructed all 24 body cells. The same owner entered the closing state on normal dismissal. Binding at a qualified parser pass is feasible for this exact-start form. The initial display did not identify the drawing owner, and the strict comparator returned `joint=false`. The proposed boundary below addresses both that gap and extra draw visits. [Assignment](https://github.com/KventinDorvardJP/project-shizuru/issues/37) · [Accepted #36 research](../cs3-system-window-recovery.md) · [Targeted continuation](https://github.com/KventinDorvardJP/project-shizuru/issues/37#issuecomment-7640706771)

## First attempt — inconclusive

Windows x64, Japanese Steam build 16668702, 1920 × 1080 borderless, Python 3.12.10, Frida 17.30.1, Node 24.22.2 and Electron 44.10.1. The installed executable matched SHA-256 `d9016f20dc5b7edee40c1e8128d8badc0103491296b343984d687e2317411f53`. The production checkout and remote main were `5cb1f9e16593a816cbaf7198932c004ab2bf94b4`. The live process used this directory’s investigation launcher, backend and observer on that checkout. [Starting revision](https://github.com/KventinDorvardJP/project-shizuru/commit/5cb1f9e16593a816cbaf7198932c004ab2bf94b4)

Session **`5ef7551da68c4627bb37c76873ff4023`**, 12 December 2026 JST. The terminal acknowledged `sen3: ready` at 01:57:24.864. The owner advanced the current scene. Displayed capture ran from 01:59:07 to 02:00:24. The test used indices, default borders and persistent status, Yomitan, mouse lookup, hybrid OCR and local official English with the prepared `.local/i20-index.json.gz` index. The production presenter reported a full-client fullscreen window and qualified the 1080p mouse adapter.

| Receipt | Observation |
| --- | --- |
| p1–20 | Each published dismissal-bound native cells through the existing popup checks. Ten retired on native close and ten on page replacement. |
| p7 | 24 native cells, then `native-close`. The ordinary-owner path provides a live negative control for interpreting system dismissal. |
| p21 | Zero native cells, `unsupported-controls`. Its independently qualified `0x24` identity excludes system Talk. |
| System candidate | Zero displayed candidates, bound parser passes, reconstructed system cells or system close/reset receipts. There is no current system page, generation or pass ID to cite. All 21 pages have a qualified `0x24` receipt in the same private log. |
| Shutdown | Agent requested the normal launcher shutdown. The log closed with exit code 0, 21 observed and zero unresolved, without a child-drain timeout. The launcher exited and the same CS3 process was still running immediately afterward. |

Official English returned an available result for all 21 pages. The agent stopped the check after 77 seconds of displayed pages in the current scene. The owner confirmed normal input during play and after detachment. The full log and terminal output remain private.

## Targeted continuation — Chapter 2

The owner paused immediately before one accessible example. I launched the committed diagnostic on clean main `37ef98f85ad4cc42fc4f49d13c0e099718a15e8e`, with the same executable hash, build, 1080p borderless setup, index and flags. The terminal acknowledged `sen3: ready` at 10:40:06.947 JST on 12 December 2026. The owner advanced to the message, held it through full reveal and dismissed it on cue. The overlay logged shutdown at 10:40:50.199 and finished with exit code 0, two pages and zero unresolved. CS3 stayed running. The owner confirmed full reveal, normal dismissal and working input after detachment. [Observer revision](https://github.com/KventinDorvardJP/project-shizuru/commit/37ef98f85ad4cc42fc4f49d13c0e099718a15e8e)

**Session `6fd140ab76f342fa8e7e796e8d4bf7f7`, p1, preparation generation 1.** Preparation at `3d96e1` (event 1) and display (2) agreed on the manager and exact cursor at offset zero. The 75-byte snapshot was `0b`, 30 body bytes, `01`, 42 body bytes and `02`. Decoding the rows reproduced the capture exactly. The candidate (3) matched the host page and capture clock. All eight retained events, including retirement, belonged to that host page and full-client 1920 × 1080 epoch 2. The presenter reports viewport changes. Pixel alignment remains unverified.

**First binding.** At display, the saved-owner reader returned `null`. Its three-return guard did not yield a qualified frame and the observer did not log which return failed. The first observed mode-3 parser pass (4) bound at dispatch 5, about 3.2 ms after display, reported in event 6. Passes 4 and 10 exited without draws. Across those two passes and both terminal passes, entry RBX, the saved owner at each dispatch and exit RBX agreed on one `MsgWindow` with vtable RVA `7f7e90`. That object equaled the preparation manager plus `42870`. The command owner's manager and the saved parser manager matched it throughout. The external source matched preparation, the input offset was zero, and the effective cursor and active bytes matched the page. Other flags varied while the active/nonclosing test `flags & 5 == 1` held at the binding checks.

**Complete passes.** Each row below stands alone. IDs are observer sequence numbers. Both passes returned through `3019c5`, observed enabled command state at entry, both dispatches, both guarded draws and exit, and saw the same saved command owner at dispatch and draw. Each saw empty body scratch at offsets 0 and 1, before any wrapper. Neither needed callbacks from a preceding reveal pass.

| Entry → exit | Dispatch 0 → 1 | Row 1 wrapper → guarded draw | Row 2 wrapper → guarded draw | Other visits | Exit after capture |
| --- | --- | --- | --- | --- | --- |
| 466 → 475 | 467 → 468 | 469 → 471 | 472 → 474 | 470, 473 | 1,002.6 ms |
| 477 → 486 | 478 → 479 | 480 → 482 | 483 → 485 | 481, 484 | 1,019.8 ms |

The guarded draws anchored byte spans `[1,31)` and `[32,74)`. Saved cursor offsets 32 and 75 accounted for the newline and final delimiter through returns `3021df` and `301fc2`. Each pass matched 10/10 and 14/14 font keys with terminated glyph lists, valid metric records, finite advances and untransformed geometry. The measured mapper and host projection with zero invisible spans returned identical in-bounds cells for captured indices 0–9 and 11–24. Index 10 is the authored newline. The two layouts were identical. No retained read reported an unreadable operand, drop or callback error. Of 62 relevant invocations only the first two and the two terminal passes were retained. Layout agreement covers the two complete observations.

**Why the existing comparator reports `joint=false`.** Both terminal passes gave `binding=true`, `prefix=true`, `projection=true` and 24 cells. Two stricter checks failed. [Unmodified comparator](compare.py) · [Pinned live checks](live_checks.py)

- The display check requires a saved owner on the initial display. Only the manager and exact page cursor were established then, giving `display=false`. The existing measured sampler already permits a later qualified bind and checks a known display owner for conflicts. [Binding and display handling](../../../shizuru/engines/phyre/sen3/sen3_active.js)
- The body check counts all four low-level visits against two wrappers and expects command locals on every visit, giving `body=false`. Each wrapper contained one visit explicitly rejected by the native caller guard followed by one accepted draw. Each rejected visit shared the recorded registers, scratch address and length of its paired draw. Its return addresses, text and metrics were never retained, so its precise role is unknown. The installed helper has several calls to `29e890`, including a shifted call at `305c5f` before the unshifted call at `305dd8`. The wrapper count equals the **guarded** draw count in each pass. Both the #36 comparator and production sampler use the unshifted caller pair `29e9e3/305ddd`. Only those guarded draws supplied the reconstructed cells. [#36 comparison](../cs3-renderer-research/system_window_evidence.py) · [Production caller filter](../../../shizuru/engines/phyre/sen3/sen3_sample.js)

**Dismissal.** At about 18.038 s after capture, pre-write 488 (reported at 489) observed the bound RCX object still typed, active, nonclosing and on the exact source. At `489280` the 32-bit EAX operand equaled `(old & 0xffffffe5) | 4`. Same-thread readback at `489286` (retirement 490, `post-close`) matched the full operand and changed `flags & 5` from 1 to 5. The manager, vtable, command owner, source and cursor still matched. The closing bit invalidated the binding even with the active bit set. No sampled pass was in flight. The observer stopped at this transition. The separate reset store remains unobserved.

**Production control.** P1 received `unsupported-controls` at zero production visits, zero published cells and `execution-conflict` for script identity. Official English was unavailable for p1. The production log later invalidated p1 without a reason. The private write pair establishes the close independently. P2 had a qualified character-Talk identity (`0x24`) and 19 bound native cells. Physical system lookup and native publication remain untested.

## What the observer measures

The host checks the installed image before attaching. On that image, RTTI identifies `MsgWindow` at vtable RVA `7f7e90` and `PopupMsgWindow` at `814de8`. The constructor installs the system vtable at manager + `42870`. At `3d95d1/d8`, RCX is the address of that slot when the source setter is called. At `3d96d3/e1`, the engine loads the source into R8 for system preparation with the manager in RDI. The parser saves its command owner from RCX in R14 and copies its manager at `+1ce8` to RBP−`20`. The installed close store at `489280` writes EAX to the **32-bit** field at RCX+`b0` after setting bit 2. The reset store at `48a348` writes RDI to the **64-bit** field at RBX+`b0`. The method zeroes EDI at `48a2cd`. These instructions identify where to observe the two transitions on a future system occurrence. [#36 static trace and ordinary comparison](../cs3-system-window-recovery.md#highest-value-mechanism-the-system-message-window)

The opt-in observer uses the existing preparation and display callbacks. It selects at most one system-route page per attachment, after comparing the capture to a leading `0b`, distinct nonempty literal rows separated by `01`, and final `02` with exact display entry. Only then does it install its bounded parser, wrapper, draw and lifetime listeners. The sampler retains the first two relevant passes and terminal receipts, and ends sampling after two terminal draws, 160 relevant entries or 3.2 seconds. A 50 ms binding poll and the two store pairs can continue for the selected occurrence. Research events go only to a private JSONL file. [Observer](observe.js) · [Backend](observe.py)

For an admitted occurrence, the offline comparison checks the manager, saved and entry owner, actual vtable, active/nonclosing flags, source and cursor through exit. It requires the first two dispatches at offsets 0 and 1 with the same enabled command owner and empty body scratch. Each wrapper must pair with its own source-anchored draw and matching delimiter. Font keys, metrics and authored rows feed the existing measured mapper. Identity projection gives one captured scalar index per visible cell and skips authored newlines. The close/reset comparator requires a bound object, same-thread pre-store and next-instruction readback, matching operand width and value, and loss of the active/nonclosing state. A mismatching owner, a lost binding, replacement or an interrupted receipt leaves that proof open. [Live receipt comparator](compare.py) · [#36 row and prefix comparator](../cs3-renderer-research/system_window_evidence.py)

## Implementation boundary

**Proposed scope for Sol.** Review the initial-display and guarded-draw distinctions above before authorizing implementation. The evidence supports this limited policy on the fingerprinted image.

1. Admit only system preparation `3d96e1`, exact displayed `0b` entry, distinct ordinary rows and final `02`. Keep the occurrence pending until a fresh guarded mode-3 pass proves the saved and entry owner, manager slot, type, command state, active flags, exact source, cursor and generation. Reject a conflicting known display owner or manager. Use a separate system predicate and preserve the popup type check.
2. Reuse the measured sampler's enabled dispatch, empty scratch, wrapper and unshifted caller guards, byte anchors, font keys, metrics and identity projection. Require exactly one qualified draw per wrapper in order, complete rows in one exited invocation and no conflicting layout, later failed relevant pass or outstanding work at publication. Recheck owner, prepared bytes, command and viewport through publication. Wrapper-time state, draw scratch termination and publication-time rereads are production requirements beyond this recording.
3. Retire on the bound system close using RCX and the 32-bit closing operand. Treat the statically identified RBX/64-bit reset as a separate conservative invalidation with a modeled fixture. Also retire on binding, generation, focus or viewport loss and shutdown. Revoke pending results immediately. Keep dictionary OCR and official localization independent.
4. Use passes 466 and 477 separately as evidence fixtures. Include the absent initial owner, rejected visits, actual bound close and a late result. Reject a different manager or object, conflicting display owner, missing or extra guarded draw, missing dispatch, changed source, bad metric or incomplete reveal. Require a separately authorized live first/later-character mouse and keyboard Yomitan check, native attribution, and clearing on dismissal before accepting production lookup.

The accepted Chapter 2 controls remain p153/pass 104665 for body and slot only, p22 for the ordinary popup, p161 for separator entry, p163 for a retained prefix, p336 for an inline flush and p340 for a trailing control. Incomplete reveal also stays outside the boundary. The synthetic fixtures cover a two-row positive, stale or wrong owners, missing dispatch, nonempty scratch, incomplete rows, wrong glyph keys, late exit, wrong store width/value and page replacement. [Pinned #36 controls](../cs3-renderer-research/system_window_checks.py) · [Source fixtures](source-checks.cjs) · [Receipt fixtures](checks.py)

## Reproduction

Run from the repository root on the fingerprinted Japanese build. For an explicitly assigned live check, have the owner pause before the target and use a fresh stop-file name. The launch below writes terminal output privately and leaves the ordinary log under `.local/logs/`. Wait for the terminal ready line, then have the owner advance and hold through reveal. Monitor the pass events before requesting normal dismissal and confirm retirement before stopping.

```powershell
$dir = (New-Item -ItemType Directory -Force .local/i37).FullName
$env:SHIZURU_SYSTEM_STOP = Join-Path $dir ("stop-" + [guid]::NewGuid())
$args37 = @('docs/investigations/cs3-system-window/observe.cjs','--full-client','--indices',
    '--yomitan','--mouse-lookup','--hybrid-ocr','--official-english','--official-index',
    '.local/i20-index.json.gz','--log')
$run37 = Start-Process -FilePath (Get-Command node).Source -ArgumentList $args37 -WorkingDirectory (Get-Location).Path -WindowStyle Hidden -PassThru -RedirectStandardOutput "$dir/out.log" -RedirectStandardError "$dir/err.log"
Select-String -LiteralPath "$dir/err.log" -Pattern 'sen3: ready|system-window:'
# After the brief observation, signal only this launcher and let its children drain.
New-Item -ItemType File -Path $env:SHIZURU_SYSTEM_STOP
$run37.WaitForExit()
```

```powershell
$study = 'docs/investigations/cs3-system-window'
.venv/Scripts/python.exe "$study/compare.py" --log .local/logs/2026-12-12_01-57-20_full.log
$log37 = '.local/logs/2026-12-12_10-39-50_full.log'
$receipt37 = '.local/i37/6fd140ab76f342fa8e7e796e8d4bf7f7.jsonl'
.venv/Scripts/python.exe "$study/compare.py" --log $log37
.venv/Scripts/python.exe "$study/compare.py" --receipt $receipt37
.venv/Scripts/python.exe "$study/live_checks.py" $receipt37 $log37
node "$study/source-checks.cjs"
.venv/Scripts/python.exe "$study/checks.py"
node --test tests/sen3.test.cjs tests/sen3-specimens.test.cjs
.venv/Scripts/python.exe -m unittest tests.test_sen3_active tests.test_sen3_positioning tests.test_capture
```

The pinned live checks, both synthetic fixture programs, 46 Node tests and 22 Python tests passed. The live checks explicitly require the strict negative verdict and compare the underlying guarded layouts and close separately. For the installed store widths and owner registers, run x64 Visual Studio `dumpbin /disasm` on `bin/x64/ed8_3_PC_JP.exe` with `/range:0x140489270,0x14048928e` and `/range:0x14048a348,0x14048a354`. Inspect the draw calls with `/range:0x140305aa0,0x140305def`. #37 remains open for Kagari review and owner acceptance.
