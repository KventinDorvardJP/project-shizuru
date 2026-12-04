# Cold Steel III native dialogue positioning

**Feasible for one complete ordinary textbox at two 16:9 sizes.** Native line origins and font advances placed **33 of 33** visible characters in the expected horizontal cells at 1920 × 1080. At 1280 × 720 windowed, scaling both native axes by **2/3** and adding the physical client origin placed all **nine sampled characters** in their expected desktop cells on both axes. [Issue #3](https://github.com/KventinDorvardJP/project-shizuru/issues/3)

## Test conditions

Tested on 2026-12-03 on Windows x64, from Shizuru `main` at [b14ee56bdccff31df049a23c7cc8033bb9d6c59f](https://github.com/KventinDorvardJP/project-shizuru/commit/b14ee56bdccff31df049a23c7cc8033bb9d6c59f). Steam app 991270’s local manifest reported build 16668702. The running image was the Japanese x64 `ed8_3_PC_JP.exe`, file version 1.0.7, with SHA-256 `d9016f20dc5b7edee40c1e8128d8badc0103491296b343984d687e2317411f53`. Tools were MSVC 14.44 DUMPBIN, x64 CPython 3.12.10, Frida 17.30.1, and a window-only screenshot. The target was Jessica (ゼシカ) at the 4/23 field exercise camp, first textbox, fully revealed and held on screen. The same conversation was previously used to qualify text capture. [Phase 0 report](phase-0-frida-feasibility.md)

## Reproducing the native observations

All addresses below are relative virtual addresses (RVAs) in the qualified executable. For offline disassembly, add the file’s preferred image base, `0x140000000`. For a live observation, add the loaded module base. Verify the file hash first.

1. **Trace the existing display hook on disk.** Search the executable section for the adapter’s `DISPLAY` signature. Its single match at `0x301e76` reads one byte at `rsi`. The containing parser starts at `0x301b20`. On the observed caller path, the call at `0x3019c0` passes the source buffer as the fifth argument. The parser loads the effective text cursor before `0x301d8e`. In the printable branch, `0x302e36` tests for an inline `#` command. The ordinary mode-3 branch at `0x30482a` handles multibyte characters and accumulates a run of text. The adapted Shizuru hook itself uses the cursor only to decide which prepared page to emit. [Baseline adapter](https://github.com/KventinDorvardJP/project-shizuru/blob/b14ee56bdccff31df049a23c7cc8033bb9d6c59f/shizuru/sen3.js)
2. **Follow one text-run path.** The parser’s flush helper at `0x304ef0` has a branch that adds integer offsets to two float origins and passes them alongside the run to `0x305970`. Downstream, the call at `0x305dd8` forwards the run without the position offsets used by neighboring passes. Its callee `0x29e890` converts the UTF-8 run into a terminated array of 32-bit font indices and passes it with the position pair to `0x29d830`. This gives a sampling point once per run, outside the display byte loop.
3. **Sample the fully revealed page.** Transcribe the three visible lines locally. At `0x29d8b6`, accept only the caller returning to `0x29e9e3` and the outer call returning to `0x305ddd`. At this instruction, `r11` is the entry stack pointer and the two return addresses are at `[r11]` and `[r11+0x4c0]`. Match `rdi` and the preserved byte length in `ebx` to an entire transcribed line, capped at 96 bytes. Sample each line once. The two spilled float arguments are at `[rbp-0x60]` and `[rbp-0x68]`. All three lines took the path with a null transform pointer at `[rbp-0x38]`. The probe matched all three in 11 visits, four of which passed the caller filters, and detached cleanly. Its limits were 400 ms and 128 visits. The initial sandbox attach was denied before sampling.
4. **Recover advances for each matched run.** The converted array at `r10` had 11 valid font indices followed by `0xffffffff` on each line. Match entries to characters in UTF-8 decoding order. At `0x29d9ef–0x29da39`, the game looks up each index in the active font’s metric table and accumulates its width. For this build the table is at `[r15+0x48]`, the entry count at table offset 8, and the metric record at `table + u32(table + 0x44 + 8 * index)`. On the observed positive fixed-width branch, the advance is the greater of the signed 16-bit record width and the selected full- or half-width metric. The probe evaluated the same branch for all 33 entries. Each yielded **37 font units**. The horizontal multiplier at `0x29dcfd–0x29dd23` uses size × horizontal stretch / font height, observed as **42 × 1 / 48**. The resulting advance was **32.375** native position units per character.
5. **Check the link to Shizuru’s decoded text.** In a separate parser-entry observation at `0x301d8e`, the first prefix check timed out after 25 visits. Allowing leading ASCII formatting matched the target on the first visit. We passed its bounded first-page view to the baseline `decodePages`, presenting the observed page boundary as the end of input. A repeat confirmed the only difference from the visual transcription was a leading lowercase `#k` retained by Shizuru. The remaining body matched all three render runs joined by newlines. The caller returned to `0x3019c5`. The probes detached without a reported crash, and the same page was visible afterward.

## Character indices and screen check

The page contained 103 bytes before its `0x02` boundary. Two `0x01` controls accounted for the displayed line breaks. Each visible character on this page occupied three UTF-8 bytes and one Unicode code point. The leading `#k` occupied two bytes and two decoded positions, with no corresponding visible glyph.

| Visible line | First visible byte offset in page | First visible code-point index in decoded body | Native origin (x, y) | Measured white-ink rows in window |
| --- | ---: | ---: | --- | --- |
| 1 | 2 | 2 | (540, 75) | 81–109 |
| 2 | 36 | 14 | (540, 121) | 126–156 |
| 3 | 70 | 26 | (540, 167) | 172–201 |

For zero-based column `c = 0…10`, the source byte offset is the line’s first visible byte plus `3c`, and the decoded index is the line’s first visible index plus `c`. Its predicted horizontal cell is `[540 + 32.375c, 540 + 32.375(c+1))`. The three native y origins are 46 units apart. There was no fitted scale or offset in the comparison with window pixels.

| Column | Predicted x interval | Line 1 character and ink x range | Line 2 character and ink x range | Line 3 character and ink x range |
| ---: | --- | --- | --- | --- |
| 0 | [540, 572.375) | し · 544–567 | ラ · 543–568 | 同 · 543–569 |
| 5 | [701.875, 734.25) | ル · 703–732 | リ · 709–727 | た · 704–730 |
| 10 | [863.75, 896.125) | の · 865–894 | の · 865–894 | … · 866–892 |

The independent reference was a 1920 × 1080 game-window image with top-left origin, x increasing rightward and y downward. To repeat the comparison, examine the white body text in `530 ≤ x < 900, 69 ≤ y < 206` for the same framing. Count pixels with each RGB channel at least 195 and a channel spread of at most 40. Rows with at least five qualifying pixels form the three bands above. Within each band, group consecutive occupied x columns. By inspection of the characters, join the two disconnected groups of ル and the three dots belonging to each … on the third line. This gives 11 ink spans per line independently of the predicted cell edges. Each span’s horizontal midpoint fell inside the corresponding predicted cell. All three ink bands fell between their native y origin and that origin plus the sampled size of 42. These are checks of visible placement. The precise interaction boundary in the empty space between lines is still a design choice.

## Windowed repeat at 1280 × 720

On 2026-12-03, from [3ca620f](https://github.com/KventinDorvardJP/project-shizuru/commit/3ca620f2d22f81d1619f210db7a6cb9b23fbd311), we reused the same fingerprint check, run probe, exact line matches and first Jessica textbox. The owner kept desktop resolution and DPI scaling unchanged. The probe matched all three lines in 11 visits, four after caller filtering. Each line contained 11 font indices and had a null transform pointer.

| Measurement | 1920 × 1080 native | 1280 × 720 native | 1280 × 720 client pixels after scaling |
| --- | ---: | ---: | ---: |
| Line start x, all three lines | 540 | 569 | 379.33 |
| Line start y, top to bottom | 75, 121, 167 | 75, 121, 167 | 50, 80.67, 111.33 |
| Line spacing | 46 | 46 | 30.67 |
| Font size | 42 | 42 | 28 |
| Character advance | 32.375 | 32.375 | 21.5833 |

The advance inputs were identical in both runs for all 33 characters (37 font units × size 42 × stretch 1 / font height 48). The native x origin moved **+29** between presentations. Use the origin reported for the current textbox. This replay does not isolate the cause of the horizontal movement.

**Viewport and desktop geometry.** A per-monitor-DPI-aware thread measured a 1920 × 1080 primary desktop, window DPI of 96, and a 1280 × 720 client with physical desktop origin **(8, 31)** using `GetClientRect` and `ClientToScreen`. In a single desktop pixel copy of that visible client, scene content reached all four outermost edges. The measured visible viewport filled the client, with desktop bounds **[8, 1288) × [31, 751)**. This measures visible content extent independently of the game’s internal graphics API viewport state.

For this configuration, use **desktop x = 8 + native x × 2/3** and **desktop y = 31 + native y × 2/3**. The factor comes from 1280/1920 and 720/1080, independently of the ink measurements. For columns 0, 5 and 10, add `column × 32.375` to the current native x before scaling. Their predicted desktop x intervals were **[387.33, 408.92)**, **[495.25, 516.83)** and **[603.17, 624.75)** respectively, rounded for display.

| Line | Predicted desktop y interval | First character, ink midpoint (x, y) | Middle character, ink midpoint (x, y) | Last character, ink midpoint (x, y) |
| --- | --- | --- | --- | --- |
| 1 | [81, 109) | し (397.5, 94) | ル (505.5, 95) | の (613.5, 94.5) |
| 2 | [111.67, 139.67) | ラ (397, 125) | リ (506, 125) | の (613.5, 125) |
| 3 | [142.33, 170.33) | 同 (398, 155.5) | た (505, 154.5) | … (613.5, 155) |

**Pixel check.** With the unobscured game at that origin, copy the client-sized rectangle from the physical desktop. In client coordinates inspect `375 ≤ x < 619, 45 ≤ y < 139`. Apply the earlier RGB threshold and count rows containing at least three qualifying pixels at this resolution. The resulting desktop ink bands were 85–104, 115–134 and 146–165 inclusive. Group occupied x columns as in the first experiment, then take the midpoint of each selected character’s min/max ink coordinates on each axis. All nine midpoints fell within the predicted cells. Even the first character of every line falls outside its predicted horizontal cell if native coordinates are used unscaled.

**Cleanup.** The one-frame reader used GDI `CopyFromScreen` in a short-lived process. It disposed the graphics context and bitmap, restored thread DPI awareness, and exited. Pixel analysis used the local frame offline, which was then deleted. The Frida host unloaded its script, reported an application-requested detach without a crash, and exited. A host process check found zero matching diagnostic or Frida helper processes and CS3 still responding.

## Limits and next task

- The live source provides a **run origin and font metrics**. Individual cell positions above are reconstructed and screen-checked. The full decoded string, a UTF-8 byte offset, a font index and a position in a rendered run each have different meanings. In particular, ignoring the hidden prefix would shift every lookup on the first line by two decoded characters.
- Only this fully revealed, authored three-line page was tested. Automatic wrapping, ruby, variable advances, glyph substitutions, supplementary characters and progressive reveal could change alignment. The same text can recur on screen. This experiment used full-line equality on one paused page and does not establish a general run-to-page identity rule.
- The two tested sizes support a 1920 × 1080 reference coordinate space for this page at 16:9. Only the windowed run verified physical desktop coordinates. Other aspect ratios, letterboxing, non-null transforms, changed DPI and overlay-local coordinates remain unmeasured.

**Follow-up from issue #3.** Issue #4 handled the observed lowercase `#k` command and confirmed one-shot sampling. Automatic visual wrapping remains open. [Positioning requirements](../../ARCHITECTURE.md)

## Automatic association (issue #5)

**Feasible for the tested ordinary page.** On 2026-12-03, the automatic diagnostic matched the first Jessica textbox twice in one managed Frida session. Starting revision was `66b4b3a0e5a4416454587cabb22561314e33d6db`. The installed executable matched the hash above. Validation used Windows x64, CPython 3.12.10, Frida 17.30.1, Node.js 24.22.2 and MSVC DUMPBIN 14.51. [Issue #5](https://github.com/KventinDorvardJP/project-shizuru/issues/5)

### Evidence of correspondence

DUMPBIN on the fingerprinted image shows that the call at `0x3019c0` enters the parser at `0x301b20`. The parser loads the source at `0x301d63`, applies an optional offset at `0x301d8a` and enters the existing display hook at `0x301e76` with the effective source cursor in RSI. The diagnostic requires that first display cursor to equal the decoded page’s native start address. It accepts body runs only inside that parser invocation, on its thread, with return address `0x3019c5` and the two body-draw caller checks from issue #3. Equal text from another source cursor or another invocation cannot fill missing lines. A newly prepared occurrence at the same address is still a different page ID.

An invocation must return with exactly one eligible full run for each distinct authored line in order. The existing native checks verify the glyph-count sentinel, untransformed path and positive fixed advances. The host also verifies line geometry before mapping to decoded code points. Extra, incomplete and conflicting draws are exercised in fixtures. There are up to five windows per page, each capped at 128 draw visits or 400 ms, with delays between windows to allow ordinary text reveal to finish. Pages outside the initial formatting and line limits still enter the normal dialogue stream.

### Live check

Run `.\.venv\Scripts\python.exe -m shizuru --native-positioning` from the repository root. After readiness, the owner opened Jessica’s conversation, advanced, and repeated it. The page data came from capture with no external text file.

| Observation | Result |
| --- | --- |
| First fully revealed textbox | Page 1 produced 33 cells after 384 draw visits. The three origins were (562, 75), (562, 121) and (562, 167), with advance 32.375 and height 42. Code-point indices 11 and 23 were newlines and had no cells. |
| Advance to the second textbox | Page 1 was invalidated before the page 2 snapshot. Page 2 remained text-only because its formatting was outside the diagnostic’s supported case. Its decoded `#M_A` prefix remained in stdout. |
| Repeat the conversation | Page 3 emitted the same first-page text once and produced its own 33 cells, with the same measured metrics and visit count. Advancing again invalidated page 3 before page 4. |

Ctrl+C invalidated the final page and detached. The default text-only command reattached to the same game process and detached cleanly with a timed interrupt. The game remained responsive. Game exit and restart were tested with host fixtures.

The live sample compared native results with the earlier measurements. The origin was from the current draw. Desktop placement comes from the earlier screen checks.

### Visibility and limits

The evidence establishes a corresponding draw during a bounded sample. The preparation and display hooks report new captured pages and the parser scope ends after each draw. None of those observations establishes when the textbox disappears. A new preparation conservatively invalidates the current snapshot even if the old page remains visible briefly. The diagnostic sets visibility to `unverified` and can retain the last sample after dismissal until another preparation, captured page or session end. It is suitable for diagnostics only. Automatic wrapping, ruby, variable advances, general progressive reveal, viewport changes and lookup-input handling remain outside this checkpoint.

## Native textbox visibility (issue #5 follow-up)

**A native dismissal signal is feasible for the tested final close. Positive lookup eligibility remains inconclusive.** The bound speech bubble entered a closing state and then a cleanup path while the player returned to free movement. Neither event required another page capture or a timeout. Its draw-enable bit remained set during early closing and while the game lacked focus. A positive bit alone would admit stale or ineligible cells.

The owner accepted Sol’s automatic association checkpoint for its diagnostic scope. This follow-up started from `2b726b3fd8478a0e726c4bc7f52b6d507d597a5f` on 2026-12-03. It used the same SHA-256-qualified Japanese Steam executable (build 16668702, version 1.0.7), Windows x64, CPython 3.12.10 and Frida 17.30.1. The game reported a 1920 × 1080 client. The owner supplied the visual observations. [Follow-up authorization](https://github.com/KventinDorvardJP/project-shizuru/issues/5#issuecomment-7381136864)

### Candidate and reproduction

1. Pause on Jessica’s fully revealed first page at the 4/23 camp. Start with the established effective source cursor at RVA `0x301d8e` and parser caller returning to `0x3019c5`. A 400 ms probe matched the 103-byte page and baseline decoder output. The enclosing textbox body call returned to `0x48ca09` and its caller to `0x48a7ac`. The textbox object had vtable RVA `0x814de8`.
2. In the fingerprinted executable, inspect the branch at `0x48a746`. It tests bit 0 of the flags at textbox offset `+0xb0`. When clear, control skips both virtual calls, including the body draw at vtable slot `+0x68`. At `0x48c853` the body renderer loads its source from the same object’s `+0x7b8` (inline fallback at `+0x178`). It passes the offset at `+0x7c8` to the parser. On the fully revealed first page, source plus offset equalled the observed parser cursor. Bit 0 gates this object’s draw path. The bit carries no page or occurrence identity.
3. For this object type, the open method at `0x48d630` sets the draw bit. The method containing `0x489239` changes the flags to `(old & 0xffffffe5) | 4`, preserving bit 0. The cleanup path at `0x48a2a0` stores zero. Observe those transitions only for the bound textbox and treat destruction as the end of its lifetime. Compare the current source plus offset with the known decoded page starts. On fresh ordinary preparation at `0x3e0408`, bind a new generation even when the object and text repeat.
4. Keep lifecycle callbacks event-driven. In this experiment, the initial parser observer detached after matching, with a 400 ms / 96-visit cap. The diagnostic sampled the verified object’s fields at 100 ms intervals, reported changes only, and used a 150-second host deadline. Independently sample foreground process and minimized status. Hold each manual state for several seconds. Distinguish the owner’s visible-page observations from the native samples.

### Live observations

The owner paused the first Jessica page, switched focus, advanced to the second page, dismissed it, waited in free movement, then reopened the conversation. Times below are relative to binding the first page in the successful observation. The observer reused Shizuru’s decoder and checked the known body caller and effective cursor. Its generation numbers are local to this experiment. Sol’s production-side diagnostic page IDs were not recorded simultaneously.

| Action | Evidence and interpretation |
| --- | --- |
| Fully revealed first page held open | The first parser cursor equalled the first decoded page start. The draw gate was 1 and the flags were `0x20119`. The same state persisted through the initial 47 seconds of the pause. No new dialogue event was needed to retain the binding. |
| Lose and restore focus | Windows recorded the game out of the foreground from 47.0 to 56.5 s with `IsIconic=false`. The bound state showed no change at the sampling cadence, and neither close nor reset fired. Focus loss should suspend lookup independently. Whether another window physically covered the bubble was unverified. |
| Advance to page 2 | At 57.94 s, the effective cursor computed from the object stopped matching either saved page start. The gate stayed 1. By 58.14 s the flags were again `0x20119`, identical to the paused first page. The cursor mismatch invalidates the first association. This field comparison did not establish the second page’s identity. Sol’s earlier capture independently observed that page replacement. |
| Dismiss the final page | At 65.197 s the bound instance hit the close-state store with flags `0x20139`. At 65.273 s it still had bit 0 set (`0x20125`). At 65.401 s the cleanup store was reached with flags `0x20120`, already draw-disabled, immediately before the zero write. The object was retired at that site. A close notification would have preceded cleanup by **204 ms** on this trial. Exact alignment to the last visible fade frame was not measured. |
| Reopen identical conversation | After about 9.16 s between cleanup and reopen, the open method saw flags zero. Fresh ordinary preparation reused the **same object** and decoded the same two pages. The new generation matched page 1 with flags `0x2001b`, then `0x2011b`, then `0x20119` within 271 ms. The gate was already 1 during opening. Full reveal still requires the existing complete-run check. |
| Temporary hide and minimize | The owner knew no control that hides and restores the same speech bubble in place. Windows never reported the game window iconic in the sampled sequence. Temporary in-game hiding and a confirmed minimize/restore remain untested. |

One setup attempt stopped on a diagnostic timer callback error. Other short attempts timed out without binding, and the owner confirmed the second page was on screen before reopening. Only the positively matched run supplied the lifecycle observations above. Each attempt detached normally. The final host check found zero matching diagnostic or Frida helper processes and a responsive game. Temporary probes were removed. No screenshot session was opened.

### Proposed minimal contract and remaining validation

- **Retire on negative evidence.** For the bound instance and occurrence, invalidate cells on close initiation, cleanup, destruction, cleared draw bit, source mismatch, page replacement or session end. Ignore subsequent sampler results for the retired generation. Early retirement can suppress lookup during a still-visible fade. The single observed close supports this conservative behavior.
- **Qualify each positive result.** A set draw bit is an object property shared across pages and reopening. Require the current captured occurrence, its matching first parser cursor, and complete corresponding body runs before publishing geometry. After reopen or replacement, reacquire cells. Suspend interaction while unfocused or minimized and revalidate the occurrence and geometry on restoration. A render stall, stopped callbacks, or elapsed time alone cannot identify native dismissal. The 100 ms interval was an observation cadence.
- **Validation before interactive use.** Repeat the final close with capture and lifecycle events in the same session and verify their ordering against each occurrence ID. Repeat on a second ordinary conversation. Test focus restoration and a confirmed minimize while paused, plus in-place hide/show if a control becomes available. Check for a still-set gate with a hidden bubble, early invalidation during fading, and any missed close that leaves old cells eligible. The narrowest next experiment is a second final dismissal with an owner-marked close and an ID-correlated lifecycle event. The current adapter continues to report visibility as `unverified`.

### Dismissal implementation checkpoint

The opt-in adapter verifies the two flag-store instructions before installing event-driven close and reset hooks. Binding uses the parser and body return chain, the saved textbox pointer, the verified vtable and the textbox source cursor within the captured page range. Binding can occur at capture or during an existing bounded parser window. The close and reset callbacks compare the incoming native instance to the active occurrence before reading its vtable. They retire the occurrence and cancel its sampling. A new preparation or session clears the old association.

Sampled JSON includes `dismissal_bound`. An unbound result retains the earlier diagnostic geometry contract. Both bound and unbound results report visibility as `unverified`. A native invalidation identifies the page ID and carries reason `native-close` or `native-reset`.

Reproduce with `.\.venv\Scripts\python.exe -m shizuru --native-positioning`. Fully reveal Jessica’s first page at the 4/23 camp, hold for seven seconds, advance, dismiss the final page, wait, then reopen. Check the sampled page ID, whether it bound, the final page’s dismissal reason, and the new ID and fresh result on reopening. The final page’s formatting makes it a dismissal check for an occurrence without cells. Direct dismissal of a page with cells is a separate live check.

The setup runs reproduced capture, page advance and repeat while refining the binding. Fixtures cover unrelated close events, a stale sampler callback, reset, reopened object reuse, unbound fallback and session teardown.

On `cea2fc3`, the owner subsequently observed 33 bound cells on page 10, invalidation on advance, and continued text capture with unavailable geometry on page 11 with its `#M_A` prefix. Final page 48 returned 13 cells at native origin (1129, 801), with advance 32.375, height 42 and `dismissal_bound: true`. The same page invalidated with `reason: native-close` and an empty cell list without replacement dialogue. The owner accepted #5 for automatic native positioning and observed dismissal. Positive visibility and temporary hide/show remain unresolved. [Owner validation](https://github.com/KventinDorvardJP/project-shizuru/issues/5#issuecomment-7394550206)
