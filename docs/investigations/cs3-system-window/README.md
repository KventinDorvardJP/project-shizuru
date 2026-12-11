# CS3 system-window live qualification (#37)

**Withhold system-window mapping.** The focused check captured 21 pages. All 21 had a qualified character-Talk identity (`0x24`). None supplied the system preparation and exact-start body required for this investigation. The owner confirmed normal game input during play and after detachment. Runtime ownership, complete body correspondence and dismissal of this system surface remain **inconclusive**. [Assignment](https://github.com/KventinDorvardJP/project-shizuru/issues/37) · [Accepted #36 research](../cs3-system-window-recovery.md) · [Owner acceptance](https://github.com/KventinDorvardJP/project-shizuru/issues/36#issuecomment-7627765980)

## Live observations

Windows x64, Japanese Steam build 16668702, 1920 × 1080 borderless, Python 3.12.10, Frida 17.30.1, Node 24.22.2 and Electron 44.10.1. The installed executable matched SHA-256 `d9016f20dc5b7edee40c1e8128d8badc0103491296b343984d687e2317411f53`. The production checkout and remote main were `5cb1f9e16593a816cbaf7198932c004ab2bf94b4`. The live process used this directory’s investigation launcher, backend and observer on that checkout. [Starting revision](https://github.com/KventinDorvardJP/project-shizuru/commit/5cb1f9e16593a816cbaf7198932c004ab2bf94b4)

Session **`5ef7551da68c4627bb37c76873ff4023`**, 12 December 2026 JST. The terminal acknowledged `sen3: ready` at 01:57:24.864. The owner advanced the current scene. Displayed capture ran from 01:59:07 to 02:00:24. The test used indices, default borders and persistent status, Yomitan, mouse lookup, hybrid OCR and local official English with the prepared `.local/i20-index.json.gz` index. The production presenter reported a full-client fullscreen window and qualified the 1080p mouse adapter.

| Receipt | Observation |
| --- | --- |
| p1–20 | Each published dismissal-bound native cells through the existing popup checks. Ten retired on native close and ten on page replacement. |
| p7 | 24 native cells, then `native-close`. The ordinary-owner path provides a live negative control for interpreting system dismissal. |
| p21 | Zero native cells, `unsupported-controls`. Its independently qualified `0x24` identity excludes system Talk. |
| System candidate | Zero displayed candidates, bound parser passes, reconstructed system cells or system close/reset receipts. There is no current system page, generation or pass ID to cite. All 21 pages have a qualified `0x24` receipt in the same private log. |
| Shutdown | Agent requested the normal launcher shutdown. The log closed with exit code 0, 21 observed and zero unresolved, without a child-drain timeout. The launcher exited and the same CS3 process was still running immediately afterward. |

Official English returned an available result for all 21 pages. No physical dictionary lookup was requested. The agent stopped the check after 77 seconds of displayed pages in the current scene. The full log and terminal output remain private.

## What the observer measures

The host checks the installed image before attaching. On that image, RTTI identifies `MsgWindow` at vtable RVA `7f7e90` and `PopupMsgWindow` at `814de8`. The constructor installs the system vtable at manager + `42870`. At `3d95d1/d8`, RCX is the address of that slot when the source setter is called. At `3d96d3/e1`, the engine loads the source into R8 for system preparation with the manager in RDI. The parser saves its command owner from RCX in R14 and copies its manager at `+1ce8` to RBP−`20`. The installed close store at `489280` writes EAX to the **32-bit** field at RCX+`b0` after setting bit 2. The reset store at `48a348` writes RDI to the **64-bit** field at RBX+`b0`. The method zeroes EDI at `48a2cd`. These instructions identify where to observe the two transitions on a future system occurrence. [#36 static trace and ordinary comparison](../cs3-system-window-recovery.md#highest-value-mechanism-the-system-message-window)

The opt-in observer uses the existing preparation and display callbacks. It selects at most one system-route page per attachment, after comparing the capture to a leading `0b`, distinct nonempty literal rows separated by `01`, and final `02` with exact display entry. Only then does it install its bounded parser, wrapper, draw and lifetime listeners. The sampler retains the first two relevant passes and terminal receipts, and ends sampling after two terminal draws, 160 relevant entries or 3.2 seconds. A 50 ms binding poll and the two store pairs can continue for the selected occurrence. Research events go only to a private JSONL file. [Observer](observe.js) · [Backend](observe.py)

For an admitted occurrence, the offline comparison checks the manager, saved and entry owner, actual vtable, active/nonclosing flags, source and cursor through exit. It requires the first two dispatches at offsets 0 and 1 with the same enabled command owner and empty body scratch. Each wrapper must pair with its own source-anchored draw and matching delimiter. Font keys, metrics and authored rows feed the existing measured mapper. Identity projection gives one captured scalar index per visible cell and skips authored newlines. The close/reset comparator requires a bound object, same-thread pre-store and next-instruction readback, matching operand width and value, and loss of the active/nonclosing state. A mismatching owner, a lost binding, replacement or an interrupted receipt leaves that proof open. [Live receipt comparator](compare.py) · [#36 row and prefix comparator](../cs3-renderer-research/system_window_evidence.py)

## Implementation boundary

**Defer a Sol production assignment for this surface.** The inherited evidence supports body reconstruction on retained system rows. This run supplies a control for the ordinary path and no evidence to change the system ownership or lifetime decision. The report makes no estimate of system-message frequency.

Before enabling publication, require one naturally encountered occurrence linking preparation generation, displayed page, exact bytes, typed current system slot and command state to the two prefix dispatches and all complete measured rows **in one exited invocation**. Require the same bound system owner on a real close/reset transition. If observed retirement is replacement, focus/viewport loss, source/slot loss or detach, record that outcome and keep native dismissal unqualified.

Given that evidence, Sol could reuse occurrence IDs, exact prepared bytes, the measured body mapper, scalar projection, viewport checks and stale-result retirement. System admission must have its own preparation/type/slot/source/flag binding and its own verified close/reset operands. Keep the popup checks intact. Withhold conflicting, partial or in-flight results and retire pending work on the first binding loss. Physical first/later-character lookup remains a separate implementation acceptance check.

The accepted Chapter 2 controls remain p153/pass 104665 for body and slot only, p22 for the ordinary popup, p161 for separator entry, p163 for a retained prefix, p336 for an inline flush and p340 for a trailing control. Incomplete reveal also stays outside the boundary. The controls are cited from #36. The fresh checks below use invented operands, including a positive with two rows, stale or wrong owners, missing dispatch, nonempty scratch, incomplete rows, wrong glyph keys, late exit, wrong store width/value and page replacement. Modeled successes supply no runtime receipt. [Pinned #36 controls](../cs3-renderer-research/system_window_checks.py) · [Source fixtures](source-checks.cjs) · [Receipt fixtures](checks.py)

## Reproduction

Run from the repository root on the fingerprinted Japanese build. For an explicitly assigned live check, have the owner operate CS3 and use a fresh stop-file name. The launch below writes terminal output privately and leaves the ordinary log under `.local/logs/`. Wait for the terminal ready line before advancing the game.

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
# When a target was observed, use its .local/i37/<session-id>.jsonl with compare.py --receipt.
node "$study/source-checks.cjs"
.venv/Scripts/python.exe "$study/checks.py"
node --test tests/sen3.test.cjs tests/sen3-specimens.test.cjs
.venv/Scripts/python.exe -m unittest tests.test_sen3_active tests.test_sen3_positioning tests.test_capture
```

Both focused fixture programs passed, along with 46 Node and 22 Python regression tests. The log comparison reproduced the 21 qualified ordinary identities. For the installed store widths and owner registers, run x64 Visual Studio `dumpbin /disasm` on `bin/x64/ed8_3_PC_JP.exe` with `/range:0x140489270,0x14048928e` and `/range:0x14048a348,0x14048a354`. The focused investigation is complete. Positive system qualification was not achieved, and #37 remains open for Kagari review and owner acceptance.
