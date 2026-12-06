# Source offsets, incomplete draws and observation cost

Round two began from published main `9060b94a0b475caa64530b346a1fde9f95419056`. The local Japanese executable again matched Steam app 991270, build 16668702, v1.0.7 and the [recorded SHA-256](README.md). The three original logs, script corpus and font reproduced the previous counts and fingerprints. All offsets below are specific to this image.

## How much does a unique text match prove?

Only **two** of the 52 previously predicted gapped occurrences had visible body text on both sides of a gap on the *same authored line*. For the other 50, the gaps were at page or line edges. A replay that only exercises a leading token cannot validate indexing after an interior command.

We compared three independent pieces of information on the 114 modeled occurrences. The native branch model supplies the original source offset of each predicted visible scalar. The capture string supplies the character at each public index. To test the correspondence, the audit replaces one source scalar in a private copy of the compiled record with an unused marker, runs Shizuru's real decoder, and checks that exactly one public scalar changes. The game receives no altered bytes. Separately, a linear scan finds the earliest and latest possible source origin of each captured scalar, treating known binary operands as indivisible. Equal endpoints fix a scalar's origin under this order-preserving projection.

The 114 logged occurrences yielded 224 occurrence/candidate pairs, including alternative records for some short texts. Across **2,598 non-newline glyph checks**, the copy experiment returned the expected public index in every case. The linear scan returned the same source spans on all 2,598. These results test the decoded index of each *predicted* glyph. The historical logs contain no draw observation for these failed pages.

As a negative control, we deleted each predicted visible glyph in turn while keeping the complete captured page. A unique ordered embedding still existed in **1,586 of 1,781** incomplete samples. Requiring every uncovered substring to consist entirely of modeled command spellings or newlines rejected all 1,781 deletions. That second check is specific to this dataset. A literal string that looks like a command can pass a spelling check; the actual command dispatch and the native hash-command enable flag distinguish that case. Completion, glyph identity and public index are three separate claims.

## Recovering a run whose source contains a gap

We modeled flushes on the verified simple subset. Newlines, page end, `C` and `S` can end a run. In the model `K/k`, `P`, `W`, `T` and the four-byte voice operand contribute no body bytes. We recorded contributing source intervals before comparing three proposed recovery methods. All methods received the same modeled run text. The suffix and bounded-search methods received the modeled flush boundary. The unique-substring search received the entire page.

| Method | Correct source intervals, out of 283 modeled runs |
| --- | ---: |
| Subtract run byte length from the flush boundary | 280 |
| Require one exact contiguous occurrence at scalar boundaries in the page | 280 |
| Look for a unique ordered placement of every run scalar between the last resolved body end and this flush boundary | 283 |

Three runs contained internal source gaps. Only the third method could represent them. It compares earliest and latest source positions for each glyph and reports ambiguity if any differ. It returns multiple byte intervals when a command falls inside a run. This avoids deriving one inverse rule per formatting command *after a trustworthy upper bound is known*. The 283 are candidate runs from the restricted static model, including alternatives. No success rate on arbitrary in-game runs follows.

## Body and ruby can be byte-for-byte identical

The same 460 files yielded 2,353 distinct ruby token locations within candidate records accepted by the existing decoder. We counted each file/token offset once. Forty-two annotation payloads also occurred in the public capture of the first matching candidate. At **five locations** the payload was byte-identical to the immediately preceding text, and its font width-class sum equaled the token's base-width operand. The corpus search was bounded to decimal operands and printable payloads up to 90 bytes. Runtime font selection and scene reachability are open.

Those five cases contained 17 character pairs. Replacing a preceding body character in a private copy changed exactly one captured scalar. Replacing its equal annotation character left the capture identical in **17/17** cases. Earliest/latest placement in the raw source was ambiguous for all 17. A whole-page text search can thus fail even when the complete public string is correct and both glyph sequences have the same font keys. Use the parser's body/auxiliary buffer identity and the ruby-specific return before associating an annotation. The single-scalar copy test is a useful offline reference for this case.

Reproduce all corpus and deletion results by running the [original audit command](README.md#conditional-comparison-with-captured-indices) with Node 24.22.2. The output includes `origins` and `ruby`. Source strings, script filenames associated with the new examples and raw logs stay local. [Corpus experiment](audit-origins.cjs) · [Mapping algorithms](projection.js)

## Recovered live comparison on a forced-advance textbox

The owner held the page by unfocusing CS3. The held-page diagnostic completed three pairs of short windows. Windows reported that the game was outside the foreground at both ends of the final pair. The source had a five-byte voice instruction followed by `#4S`. Shizuru decoded the two rows correctly from the active bytes and classified them as capture-only formatting with unverified renderer correspondence. The observers attached after preparation, so emission in the owner's earlier capture session remains unknown.

| Row | Source bytes | Captured indices | Exact glyph keys | Native origin | Height | Sum of advances |
| --- | --- | --- | ---: | --- | ---: | ---: |
| First | [8, 32) | [0, 8) | 8/8 | (660, 906) | 48 | 296 |
| Second | [33, 72) | [9, 22) | 13/13 | (660, 958) | 48 | 481 |

In each pair the same typed textbox, source, run text, origins and advance vectors appeared on three redraws per method. The second window omitted the per-character dispatch hook. It derived the parser frame from entry RSP minus `0x488` and obtained the source from the fifth argument plus the optional offset. In the final probe the input source and offset pointer were read at entry RSP + `0x28` and + `0x88`. The first reference dispatch independently agreed with the effective source. The saved-cursor ranges at the two delimiter flushes (`0x3021df` and `0x301fc2`), unique run matches and bracketed mapping agreed with the per-character trace on all 21 characters. The authored newline occupied index 8.

The reference counted 3 parser entries, 3 exits, 51 drawer visits and 75 dispatch visits, or **132 callbacks**. Draw-only counted **57**. Each paired window produced the same three layouts. Elapsed milliseconds were 51/48, 49/47 and 42/49 (reference/draw-only). These intervals include waiting for redraws. The measurements do not isolate CPU time or establish a frame-rate gain. Draw-only still reads the source, run bytes, glyph keys and metrics. Frida documents the cost of entering callbacks on hot functions. [Frida JavaScript API](https://frida.re/docs/javascript-api/#interceptor)

The parser epilogue has a conditional write of the consumed byte offset at `0x304cc7–0x304cca`. It uses an optional output pointer distinct from the input cursor. The required pointer/flags combination was absent in the held sample. A page delimiter present in a memory snapshot cannot by itself establish that a particular redraw reached it. This remains a limitation for a drawer-only completion check.

Two 45-second waits for a fresh captured page retaining markup saw zero preparations. An idle window saw parser/drawer traffic with zero eligible runs. The final wait launched at the interruption has no recoverable result. The positive held-page numbers above were recovered from the completed diagnostic outputs in the session record; only the idle pair was also present as a local JSON file. To repeat a comparison, use `observe.py --compare` on a held surface, or `observe.py --next-markup --compare` to wait for preparation. The observers never advance the game.

## Removing one ruby token from the source-origin search

The earlier equal-base examples suggested a cheaper alternative to perturbing every character. On 2026-12-07 the audit tested all 2,353 distinct candidate ruby tokens in the same 460-file corpus. For each one, exclude only the byte interval of that token from the source units, leave the captured text unchanged, and recompute earliest and latest embeddings. Every previously projectable context retained an embedding. Across these token contexts, 640 captured scalar positions were ambiguous before masking. Removing one interval resolved 35 of those positions in 20 token contexts. Substituting a unique marker at each newly assigned byte interval in a private copy of the source and running the real capture decoder confirmed **35/35**. The remaining 605 positions stayed ambiguous under this particular single-token experiment. These are token-context counts and can include the same scalar when a page contains several tokens. [Corpus experiment](audit-origins.cjs)

This result extends beyond the five equal-base examples. Byte provenance for already captured text can improve when a *known excluded span* is retained as metadata. It is still possible for the native drawer to render that text as an annotation, for an unrelated occurrence to have the same spelling, or for a different token grammar to defeat the inferred span. Offline substitution establishes decoder behavior here. Native role and on-screen placement need independent drawn-glyph evidence. Three later live specimens tested the distinction between full source, executed source and drawn glyphs. [Live observations and offline replay](failure-specimens.md)
