# Rewrite+ Memory · Friend card identification and source pixels

[Issue #55](https://github.com/KventinDorvardJP/project-shizuru/issues/55) · [Diagnostic revision](https://github.com/KventinDorvardJP/project-shizuru/commit/e0e88b5c5fba60f846de900d656edab089b9f2e4) · 2026-12-15

**The game names the exact Friend card it requests.** We observed the game's successful `CreateFileW` calls independently of screen capture. For the owner's Friend #1, we saw `mn_mmb_info_text_f0011.g00`, then `mn_mmb_info_text_f0020.g00` for #2, then the same #1 file again. The game draws the name and Japanese body from that one file. A separate layer draws the entry number.

**Use the requested G00 as the source for a future OCR image.** We decoded the installed file while the game ran and verified lossless conversion of the complete card to PNG. No screen crop is needed to produce it. The PNG also avoids including the surrounding game UI. Cloud OCR is an owner proposal. No external service received any data.

**Confirm visibility separately.** Moving over entries can request several files in quick succession. The last name can remain after the card disappears. This diagnostic uses the physical client to check which requested image is actually visible. A reliable screen-independent signal for visibility, closure and cache-only reuse remains open. Avoid sending an OCR request on every file open. A crop remains an option if a visible card cannot be resolved to a source. At native 720p the tested body pixels were identical either way.

## Evidence and scope

Kagari managed instrumentation, physical measurements, captures, verification and local OCR. The owner navigated the game. Astra traced the Japanese menu and built the bounded [reader and matcher](memory_source.py). Kagari independently inspected the script, identified the aligned regions, recomputed pixel differences, checked the digit composition and replayed the observations. Both were requested and confirmed as `gpt-6.3-astra` / `max` from local Codex turn contexts. [Assignment](https://github.com/KventinDorvardJP/project-shizuru/issues/55#issuecomment-7720203396) · [Confirmation](https://github.com/KventinDorvardJP/project-shizuru/issues/55#issuecomment-7720237940)

- Started at [accepted #54](https://github.com/KventinDorvardJP/project-shizuru/issues/54#issuecomment-7719936588), `156eb36939fb2242e61d719d8057e1693305790c`. The corrected live sources and tests are in `e0e88b5c5fba60f846de900d656edab089b9f2e4`. The first run used an earlier exploratory version.
- Windows 11 x64 build 26300, CPython 3.12.10 x64, Frida 17.30.1 with IA-32 QJS, `siglus-ssu` 0.5.10. Japanese PC `SiglusEngine.exe` 1.1.101.0, 6,003,200 bytes, SHA-256 `739153681fbb0bc1d98f8a41f4e4ee94b35b01c4f61f47b99ba9bbd97ccc5570`. The [host](live.py) verifies the executable and rechecks the single target after attachment.
- Per-monitor-aware measurement initially gave 1600 × 900 at 120 monitor DPI despite the game's 1280 × 720 at 96 DPI. After the owner changed to 100%, both contexts gave 1280 × 720 and both DPI readings were 96. The existing [Windows Graphics Capture helper](../../../shizuru/engines/phyre/sen3/native/cs3-ocr.cpp) sampled only the foreground game window, excluded the cursor and stripped the frame. The physical client began at (1,26) in a 1282 × 747 window.

## From selection to a visible image

The installed resources are loose type-2 files under `g00/`. Each tested card contains one unshifted, full-canvas cut. The owner's PNG stems correspond to these files.

| Resource suffix | Source pixels | Lossless PNG bytes here | Physical observation |
| --- | ---: | ---: | --- |
| `f0010.g00` | 504 × 162 | 44,999 | Decoded only |
| `f0011.g00` | 504 × 262 | 85,710 | Friend #1 at (358,122) |
| `f0012.g00` | 504 × 282 | 91,338 | Decoded only |
| `f0020.g00` | 504 × 182 | 52,101 | Friend #2 at (643,122) |

The Japanese `Scene.pck` matched the [verified package](../../specifications/rewrite-official-english.md#supported-files). Its menu scene 99 (`sys10_mm01`) disassembled completely. The 19,281 trace operations contained no `CD_TEXT`, and all 74 strings were ASCII. We found no Japanese body literal in this menu. Other possible sources were outside the trace.

1. On the Friend tab, the script checks the active slot and capture state at scene-relative offsets `0xff26–0xff65`. At `0x10035–0x101df` it computes `ID = 40 × z[190] + active − 30 + 1` and reads the progression value from `z.bit4[480 + ID]`. The base name joins `mn_mmb_info_text_f`, three padded ID digits and the variant digit. The formula comes from the script. We did not read saves or change progression.
2. List frames and thumbnails use `mn_mmb_body00` and `mn_mmb_item_f…` on other children (lines 378 and 383). The detail checks the current filename and opacity on `front.object[14].child[497]` at `0x106eb–0x1076d`. A changed name or opacity below full can trigger creation at `0x1131d`, line 640. The [observer](observe.js) recorded successful `CreateFileW` calls with the exact detail basename, scene 99 and line 640. No script key, body text or general path log is needed.
3. The script sets X by column to 358, 643, 133 or 418. It clamps the row-derived Y between 122 and `604 − height` for these cards. Child 498 draws a three-digit number from `mn_mmb_info_id_num00.g00` at card offset (20,20). Three 12 × 16 cuts advance 11 pixels each. On first-pass frames 17, 42 and 57, those cuts predicted exactly the 252, 269 and 252 altered opaque pixels. Blending each channel as `(digit × alpha + base × (255 − alpha) + 127) // 255` reproduced all changed channels.
4. Opacity and scale animate over 150 script units. The hide path at `0x13508–0x142ba` can fade an object while it still has a name. Line 701 sets a per-entry bit on display. Its persistence is unknown. Reuse already visited entries for checks.
5. For each full-size candidate, search the client for a contiguous opaque span, then require exact RGB at **every** opaque source pixel outside the separate 34 × 16 digit area. Ignore compositor alpha and partially transparent edges. Require a unique placement and a single matching candidate. The checked counts were 130,668 pixels for #1 and 90,348 for #2. The other two #1 variants share many rows, but differed at no fewer than 6,152 and 15,496 checked pixels respectively at the tested origin. Partial, scaled or obscured images are unqualified.

## Live checks

| Pass | Usable frames | #1 | #2 | No match among four |
| --- | ---: | ---: | ---: | ---: |
| Exploratory, replay with corrected matcher | 100 | 38 | 14 | 48 |
| Corrected, automatic during play | 72 | 29 | 10 | 33 |

The first observer decoded #1 on both file opens. Its initial full-opaque comparison rejected the independent digits. [Correction and replay](https://github.com/KventinDorvardJP/project-shizuru/issues/55#issuecomment-7720364188) identified #1 on frames 15–36, #2 on 38–51 and #1 on 54–69. A second run held the comparison pool fixed to the four files above. Frames 39–48, 53–61 and 63–67 repeated that sequence live. Frames 68–72 had no match, including exit from Memory. Two additional capture attempts (51 and 73) aborted with `E_ABORT` and supplied no pixels. The cause was not isolated. Both observers detached cleanly. The owner confirmed the second sequence and reported no lag or scrolling. No frame-time study was performed.

**Request versus display.** The corrected run recorded 27 successful Friend detail opens. Six named `f0011` and three named `f0020`. Replaying just these nine basenames recovered the corresponding reference bytes nine times without reading a client frame. One #2 open preceded a #1 open by only 31 ms. Such activity can reflect passing over other items. The trace cannot separate all preloads from short selections.

As a retrospective check, we paired each compositor timestamp with the latest successful detail open. We compared `compositor_ns + median(time_ns() − perf_counter_ns())` on the same Windows boot with the game-side `at` in milliseconds converted to nanoseconds. All 39 positive frames agreed with the latest name, also when shifting that alignment by ±100 ms. At nominal alignment eight additional samples still pointed to a tested name without a complete pixel match. This is approximate timing. The host can dequeue an open after the corresponding frame. A same-name fully opaque object can skip creation. The matcher rechecks pixels even with no new open. We did not establish the game's cache policy or coverage of other I/O paths.

**On demand.** The four references took 222 ms total to read and decode at startup. On each new unique match the host independently reopened that one resource. All seven reads reproduced the reference bytes, with a median of 48.4 ms for #1 (five) and 33.7 ms for #2 (two). The reader caps input and declared expanded data at 4 MiB each. The separate in-memory PNG check below verified every BGRA channel, including alpha, for all four files. It did not measure network latency.

On the corrected run the median helper call took 314.6 ms including process creation, capture and transfer. Matching four local candidates took 22.3 ms. Median sample spacing was 597 ms including a deliberate 250 ms sleep. The live path still pays for window verification. These timings cannot establish an end-to-end advantage over a persistent capture path. Honor a result only for its observed frame. Drop it on a changed or absent match, failed capture, focus loss or exit. For asynchronous use, recheck identity before displaying any late result. Transitions between samples, alternate scaling, other tabs and other progression states remain unverified.

## Matched local OCR

We privately checked all 14 visible body rows, 226 characters for #1 and 131 for #2. For frames 40 and 56 the manually chosen card-relative crop was `[20,482) × [54,height−26)`. Both complete bodies were visible. Source and screen were byte-identical there after discarding alpha. No resizing, thresholding or line sorting. We removed layout whitespace only for code-point edit distance.

| Local engine | Body errors on either input, per 357 | Exact rows | Warm body time, source / client (#1, #2) |
| --- | --- | ---: | --- |
| Windows Japanese OCR | 3 substitutions, 1 missing, 0 extra | 11/14 | 35 / 35 ms, 21 / 21 ms |
| PP-OCRv5 mobile, CPU | 2 substitutions, 0 missing, 0 extra | 12/14 | 845 / 798 ms, 547 / 505 ms |

Each engine used identical settings on both sides, with one excluded warm-up and three timed repeats per input. Windows ran the existing Japanese stream worker. PP used the [pinned loader](../../../shizuru/engines/phyre/sen3/sen3_ocr_neural.py) with RapidOCR 3.8.4, ONNX Runtime 1.32.0, a 960-pixel cap and no angle classification. Medians include provider calls and local adapter work. Repeats agreed on text. Both engines preserved body order, all 22 punctuation marks and three small kana. Windows lost a voicing mark in one substitution. PP confused a visually similar kanji and katakana twice. Neither had a body accuracy advantage from the source file.

A separate whole-card run included names and used a white backing for source transparency. The client also included six ID digits across the two cards. Windows made 10 edits on each side (365 source characters, 371 client characters), missing name characters on the source and ID digits on the client. PP made two source edits and three client edits, including one additional small-kana error. The different headers limit this comparison. Cloud accuracy remains untested.

At 1:1, add the body crop offset and the current card origin to a body box. On each side all 356 Windows word centers and 357 PP estimates fell in the expected 20-pixel row bands and increased left to right. That checks row placement only. Individual character hit-testing and lookup remain unqualified.

## Reproduce locally

Use the repository root, [project Python and pinned reader](../../../README.md#rewrite-english-subtitles), the existing [Windows capture build](../../../README.md#optional-cs3-ocr-fallback) and, for the optional image and recognition checks, the [isolated OCR environment](../../../README.md#opt-in-hybrid-ocr-trial). Keep all inputs and outputs in ignored local storage. Never publish the private run directory.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s docs/investigations/rewrite-memory -p test_memory_source.py -v
node --check docs/investigations/rewrite-memory/observe.js
.\.venv\Scripts\python.exe docs/investigations/rewrite-memory/live.py verify
```

Use a fresh session label. With only the verified game running in a 1280 × 720 window at 100%, wait for `Memory observer ready`. The owner shows the two visited entries, returns to #1, then leaves Memory. Pause a few seconds at each step. The observer stops at 100 foreground attempts or 180 seconds. For earlier shutdown create `.local/issue55/verify/stop` or press Ctrl+C. The private directory contains up to 100 packed BGRA client files (about 352 MiB total) and `events.jsonl`. Lines of kind `open` identify requests, `frame` records pixel evidence and `read` records fresh source retrieval. A missing match means only that no admitted full card was confirmed.

<details>
<summary>Check the Japanese script and reproduce the lossless source path</summary>

Inspect the disassembly locally at the offsets above. The command prints counts only.

```powershell
@'
from hashlib import sha256
from pathlib import Path
from shizuru.engines.siglus.rewrite.english_format import Package, check_reader
check_reader()
blob = Path(r"C:\Games\Key\Rewrite_PLUS\Scene.pck").read_bytes()
assert sha256(blob).hexdigest() == "39a1d29a48f9d27035e760d5a49c27013d072da9082441589f0a18670334979b"
p = Package(blob)
d = p._decode(p.slots["sys10_mm01"], p._key)
assert p._dat.scn_structure_valid(d)
b = p._dat.dat_disassembly_bundle(d, pack_context=p._context, emit_text=True, validated=True)
assert b["complete"] and all(s.isascii() for s in b["str_list"])
print(len(b["trace"]), len(b["str_list"]), sum(": CD_TEXT" in s for s in b["dis"]))
'@ | .\.venv\Scripts\python.exe -
```

The following commands use only the four named resources. They require neither a running game nor a captured frame. Substitute your installation root. The first command prepares private pixels for replay. The second encodes the PNG in memory and checks that decoding reproduces the input.

```powershell
@'
from pathlib import Path
import sys
sys.path.insert(0, "docs/investigations/rewrite-memory")
from memory_source import read_source
root = Path(".local/issue55")
root.mkdir(parents=True, exist_ok=True)
for code in ("0010", "0011", "0012", "0020"):
    path = Path(r"C:\Games\Key\Rewrite_PLUS\g00") / f"mn_mmb_info_text_f{code}.g00"
    w, h, bgra = read_source(path)
    out = root / f"{code}.bgra"
    if out.exists():
        assert out.read_bytes() == bgra
    else:
        out.write_bytes(bgra)
    print(code, w, h)
'@ | .\.venv\Scripts\python.exe -
@'
from pathlib import Path
import cv2
import numpy as np
for code in ("0010", "0011", "0012", "0020"):
    raw = np.fromfile(Path(".local/issue55") / f"{code}.bgra", np.uint8)
    pixels = raw.reshape(-1, 504, 4)
    ok, image = cv2.imencode(".png", pixels)
    assert ok and np.array_equal(cv2.imdecode(image, cv2.IMREAD_UNCHANGED), pixels)
    print(code, len(image), "PNG bytes, lossless")
'@ | .\.local\ocr-env\Scripts\python.exe -
```

To check request detection independently of the display matcher, replay only the successful opens for the two tested names. This reads the private event log and the installed files. It does not read a single captured frame.

```powershell
@'
from hashlib import sha256
from pathlib import Path
import json, sys
sys.path.insert(0, "docs/investigations/rewrite-memory")
from memory_source import read_source
events = [json.loads(line) for line in Path(".local/issue55/verify/events.jsonl").read_text().splitlines()]
refs = {e["name"]: e["digest"] for e in events if e["kind"] == "reference"}
names = {"mn_mmb_info_text_f0011.g00", "mn_mmb_info_text_f0020.g00"}
for event in events:
    if event["kind"] == "open" and event["success"] and event["name"] in names:
        name = event["name"]
        w, h, pixels = read_source(Path(r"C:\Games\Key\Rewrite_PLUS\g00") / name)
        assert sha256(pixels).hexdigest() == refs[name]
        print(name, w, h)
'@ | .\.venv\Scripts\python.exe -
```

</details>

<details>
<summary>Optional private recognition replay</summary>

For [compare.py](compare.py), privately transcribe each displayed name followed by one line per body row, excluding the separate number. Save UTF-8 `.local/issue55/0011.txt` and `0020.txt` alongside the two decoded BGRA files. Use one uniquely matched frame per card from your own log. The script verifies source hashes and body equality. It prints counts and timings only.

```powershell
.\.local\ocr-env\Scripts\python.exe docs/investigations/rewrite-memory/compare.py verify 40 56 --engine windows
.\.local\ocr-env\Scripts\python.exe docs/investigations/rewrite-memory/compare.py verify 40 56 --engine pp
```

</details>
