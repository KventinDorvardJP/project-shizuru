# Following a source character through the CS3 renderer

The 2026-12-06 run used the [qualified Japanese build](README.md), CPython 3.12.10 and Frida 17.30.1 with QuickJS. The game was already running. The observation used the existing parser-entry, source-dispatch and unshifted draw sites. No gameplay input, scene selection or preparation callback was needed.

## What survives in one native invocation

| Stage | Evidence on this executable | What the observation can establish |
| --- | --- | --- |
| Source entry and dispatch | Parser `0x301b20`. RSI at `0x301e76` points to the byte about to be processed. RBP identifies the parser frame. | A source offset relative to that invocation's first dispatched byte. Dialogue preparation and the textbox object need a separate occurrence check. |
| Ordinary body append | In mode 3 the branch at `0x30482a` copies one ordinary character's bytes to RBP + `0x180`. The call at `0x3048fa` appends them to the buffer at RBP + `0x190`. | Observe the exact prior body prefix, the source bytes, and the changed prefix at the next dispatch or draw. Bytes consumed by a command can be absent from the body. |
| Body and auxiliary runs | 21 direct calls from this parser to the flush helper `0x304ef0`. On the observed untransformed path the helper forwards the body pointer to `0x305970`. The known ruby branch instead passes RBP + `0x290` to its direct call at `0x303c6b`. | Compare the draw's text pointer with the two addresses in the *current* parser frame. Several operations reuse the auxiliary buffer. Identifying ruby still requires the actual ruby call path. |
| Font conversion | `0x29e890` passes the run to `0x29d580`. Its loop calls `0x29d410` to get a character key and byte width, looks up the key and emits one 32-bit index. It appends `-1` at `0x29d6b7`. | In the ordinary valid UTF-8 case there is one index per decoded scalar. The array contains font indices. It carries no original page byte offsets on this path. |
| Draw and position | Existing site `0x29d8b6`, inner return `0x29e9e3`, outer return `0x305ddd`. RDI and EBX identify the run, R10 its indices, R15 its font. | Combine the run's native origin and ordered advances with source offsets. The scratch address also distinguishes two equal strings held in different buffers. [Existing geometry reader](../../../shizuru/engines/phyre/sen3/sen3_sample.js) |

The diagnostic treats a source span as observed only when a pending ordinary scalar accounts for the exact growth in scratch bytes. It clears the mapping on an unexplained change, starts afresh at an empty buffer, and checks the original bytes again at draw time. For a reported span it requires forward, nonoverlapping offsets and an equal number of source scalars and decoded run characters. It separately reports glyph-key equality and the sentinel. This is a bounded observer of ordinary copies. It does not infer the origin of a replacement string written by a command.

## A glyph ID can be checked in reverse

On a successful lookup the converter reads a 32-bit key from an eight-byte entry at `[font+0x58]`, compares it with the decoded scalar, and returns the entry's zero-based index at `0x29d67e`. The entry count comes from `[[font+0x50]+8]`. Reading the key at `[font+0x58] + 8 * id` therefore gives an independent check on the drawn character. The missing-key branch searches for U+3000 IDEOGRAPHIC SPACE. If that key also misses, the helper returns zero. An equal array length and valid metrics can conceal a substitution. The converter also skips an initial UTF-8 BOM.

The installed `data/fonts/font_48.itf` has SHA-256 `7f9d03f9d93b385fbf4085d6d062b9786b0280a2819add4250277c7d5b4ae881`. Starting at file offset `0x40`, 7,868 slots hold key/metric-offset pairs. All 7,545 entries with nonzero metric offsets round-tripped to their own index through the converter's binary-tree search and pointed inside the file. The remaining 323 slots have zero metric offsets. U+3000 resolves to index 4316. An independent scan of the 220 logged failures found all 636 distinct code points among 4,539 non-newline positions in this font, including punctuation and retained ASCII control text. This makes missing repertoire a poor explanation for these gate rejections. File membership is independent of which font the game selected for a historical draw. [Reproduction](audit.cjs)

## Live result on the held surface

The first, dialogue-caller-only window reached its cursor budget with no entry through the expected dialogue return `0x3019c5`. Static inspection found six direct parser returns. Checking those same calls in the loaded image exposed an active caller returning to **`0x30182a`**. A bounded sample and a repeat each produced six mode-3 invocations, 174 cursor visits and 15 drawer visits. Three invocations had no accepted draw. The other three drew a short run, a six-line block and the short run again. The game continued responding after detachment. The probe did not identify the UI surface by name.

| Body run | Source bytes, half-open | Glyphs with exact font keys | Native origin | Height | Sum of advances |
| --- | --- | ---: | --- | ---: | ---: |
| Short, observed twice | [0, 30) | 10/10 | (808, 637) | 36 | 277.5 |
| Multiline 1 | [0, 34) | 12/12 | (1179, 387) | 24 | 216.5 |
| Multiline 2 | [35, 61) | 10/10 | (1179, 415) | 24 | 174 |
| Multiline 3 | [62, 88) | 16/16 | (1179, 443) | 24 | 235.5 |
| Multiline 4 | [89, 114) | 15/15 | (1179, 471) | 24 | 231 |
| Multiline 5 | [115, 127) | 4/4 | (1179, 499) | 24 | 74 |
| Multiline 6 | [128, 152) | 12/12 | (1179, 527) | 24 | 189 |

All eight run instances used the current parser's body buffer. All 89 glyph instances had exact source spans, equal font keys, a sentinel in the expected slot and measurable advances. The six-line block has 69 glyphs. Five **`0x0a`** bytes occupy the five source gaps. The binary dispatch table at RVA `0x304e58` routes both `01` and `0a` to `0x302115`. Here, each `0a` produced a separate row, spaced 28 native units apart. This is direct evidence of explicit line feeds, distinct from automatic wrapping.

The repeat also ran the unchanged Shizuru decoder over a bounded copy of each native source. The short source decoded to the exact drawn text. The six-line source failed on `0x0a` even though every body glyph could be located. Neither surface was established as a Shizuru-captured dialogue occurrence. The 220 historical failures had already emitted text, so this decoder rejection cannot explain them. No screenshots or physical hit testing were performed.

## A cheaper source anchor on a dialogue textbox

There is a second source pointer at the existing draw site. The body flush helper saves its caller's RSI at its entry stack pointer + `0x18` (RVA `0x304ef5`). On the verified unshifted helper chain its return is at drawer R11 + `0x860`, so the saved **parser cursor** is at drawer R11 + **`0x878`**. The probe verifies the intervening returns and saved frame pointers before reading that slot. The Windows x64 ABI makes RSI nonvolatile. The offsets and meaning of its value come from this executable's instructions. [Microsoft x64 calling convention](https://learn.microsoft.com/en-us/cpp/build/x64-calling-convention?view=msvc-170#callercallee-saved-registers)

On the binary-newline return `0x3021df` and end-of-text/page return `0x301fc2`, the parser has already stepped past the delimiter. For a candidate contiguous run, subtract one from the saved cursor to obtain the exclusive body end, then subtract the drawer's byte length to obtain the start. Check the delimiter, bounds and *all* source bytes against the actual draw string. This computation uses no per-character observations. A separate comparison with the per-character trace tests the proposed interval.

A first window saw no renderer activity. In the repeat, the normal dialogue parser return `0x3019c5` was active. The probe verified the body and draw callers, textbox type and active flags, and equality between its effective source and the parser entry. It measured the same two rows in three completed frames (180 cursor visits, 51 draw visits):

| Row | Per-character source range | Independent cursor-derived range | Delimiter | Exact keys | Origin, height | Total advance |
| --- | --- | --- | --- | ---: | --- | ---: |
| 1 | [5, 56) | [5, 56) | `01` | 17/17 | (660, 906), 42 | 550.375 |
| 2 | [57, 87) | [57, 87) | `02` | 10/10 | (660, 952), 42 | 323.75 |

The re-decoded page matched the two drawn rows exactly. Both methods located the first body character after five source bytes. The probe did not classify that prefix or see the original preparation event in this window. The repeat count is three redraws of one observed layout. The cursor arithmetic is feasible for these contiguous delimiter flushes. Commands embedded inside a run may create discontiguous source spans, and ruby can flush the body at a different cursor position. Both require their own evidence.

In a later window the other caller (`0x30182a`) drew three runs of 3, 3 and 5 glyphs at different horizontal origins. The saved-cursor and per-character routes agreed on every range and font key. All three source snapshots passed the decoder's ordinary classification, yet each emitted string differed from the observed body run. The three-glyph runs even had the same relative range and advance at different locations. Their text equality was not tested. This illustrates why the drawing surface and its complete projection matter even when the geometry and glyph keys look valid. The origin of the five-byte prefix and other possible draw passes remain open.

## Fresh dialogue that failed the source gate

The final experiment waited for a naturally prepared page at the existing dialogue and system preparation sites. It used the unchanged decoder and selected pages that would report a source qualification failure. At the first display cursor in a selected page, it scheduled one 400 ms observation window after 1.5 seconds. Another preparation invalidated the target. At parser entry the source bytes through the delimiter had to match the preparation snapshot. The typed, active textbox's effective source had to equal the same entry. The probe checked the snapshot and preparation generation again at the end of each accepted invocation.

One freshly prepared page classified `outside-ordinary` at preparation and again when decoded from the active source. The probe saw three completed dialogue invocations, 192 dispatch visits across the sampling window and 51 draw visits. All three invocations reached the original boundary, matched the prepared bytes, and produced the following identical result. The other caller's frames were excluded.

| Row | Captured code-point indices | Source byte range | Equal font keys | Native origin, height | Sum of advances | Once-per-run anchor |
| --- | --- | --- | ---: | --- | ---: | --- |
| 1 | [0, 13) | [5, 44) | 13/13 | (660, 906), 42 | 426.125 | [5, 44), before `01` |
| 2 | [14, 29) | [45, 90) | 15/15 | (660, 952), 42 | 485.625 | No verified range |

Captured index 13 was the authored newline at source byte 44. Concatenating the drawn rows with that newline reproduced the output of the original preparation exactly. Each body scalar had one observed source span, one reverse-verified glyph ID and a measured advance. Together they determine 28 native cells on a page the ordinary gate would discard before sampling. The total advance of row 1 also differs from 13 times the common 32.375-unit advance. This shows both why the gate masks valid geometry and why a single nominal width would lose accuracy.

The second row supplied a complete source-to-scratch trace while the cheaper delimiter check returned no match. This probe did not distinguish which guard in that check rejected the row. The prefix's control family and membership in the historical 220 were not established. No screen alignment or positive-visibility check was made. The observation qualifies this occurrence and these redraws. It does not measure a recovery rate or establish the object's lifetime through dismissal or reuse.

## Reproduce

Run either command from the repository root with the fingerprinted executable running and the capturing frontends closed. The first samples a held surface. The second passively waits up to 45 seconds for a naturally displayed source-rejected page.

```powershell
.\.venv\Scripts\python.exe docs/investigations/cs3-renderer-research/observe.py
.\.venv\Scripts\python.exe docs/investigations/cs3-renderer-research/observe.py --next-rejected
```

The host verifies the image and unloads on exit. The sampling window ends at 128 drawer visits, 400 ms, three completed parser invocations with accepted draws, or the cursor budget of 512 serviced visits. Hold mode has a four-second host deadline. Fresh-page mode uses the two qualified preparation calls to `0x345ff0` and the existing display hook during the wait, with a 50-second host deadline. A window can return zero samples. Source strings stay in the probe. [Host](observe.py) · [Observer](observe.js)
