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
