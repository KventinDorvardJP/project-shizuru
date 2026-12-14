# CS3 dialogue control-family coverage

Checkpoint B of [issue #8](https://github.com/KventinDorvardJP/project-shizuru/issues/8#issuecomment-7416886659) started on 2026-12-05 at `e95e9bef04378c010d60c508aebcb1102f425ffe`. The installed Japanese Steam executable is app 991270, build 16668702, v1.0.7, SHA-256 `d9016f20dc5b7edee40c1e8128d8badc0103491296b343984d687e2317411f53`. The probes used Windows x64, CPython 3.12.10, Frida 17.30.1 with QuickJS, and the existing Shizuru decoder and sampler. The regression fixtures used Node 24.22.2.

## Coverage and source matches

The original camp log has 54 occurrences, including 22 sampled, 12 fixed-advance rejections, 19 control rejections and one empty-line rejection. The story log has 65 occurrences, all control rejections at zero geometry visits. The 84 reports identify the eligibility check that stopped geometry sampling. A zero-visit report can coexist with a bounded attempt to bind the textbox for dismissal. Checkpoint A recovered the 12 fixed-advance cases across the owner-assisted first replay and the owner's `scene1_1.txt` replay. The camp baseline and retest together support 34/54, with 19 control rejections and one empty-line rejection still outside that result.

All 84 control-rejected occurrences have an exact decoded-text match to a bounded compiled page after source and sequence checks. Search only for text from the supplied logs in Japanese `data/scripts/{talk,scena}/dat`. Use a contiguous body fragment as an anchor, then parse the preceding bounded source start through its binary boundary with the existing cleanup semantics. A second authored line located the Lecter ruby page because the annotation interrupts the longest cleaned fragment in the source. The first story page is the system narration record in `t2200.dat` at `0xc33a`. The preceding compiled header ends in `22 ff ff`, then the page begins with `0b`. The match is to the entire two-line body through its `02`, including the leading control.

The rejected pages have distinct, nonempty authored lines. The largest cleaned line is 54 UTF-8 bytes in camp and 51 in the story, within the existing 96-byte per-run read limit. That removes those static preconditions as explanations for this sample.

| Sample | Unique exact body matches | Resolved from source context | Unresolved |
| --- | ---: | ---: | ---: |
| Camp rejections | 15 | 4 | 0 |
| Story rejections | 59 | 6 | 0 |

Camp pages 23–24 and 46–47 have alternate records with the same cleaned text. Use the Fredy chain starting with page 22 and the Lecter chain starting with page 44. The chosen pages continue those chains through adjacent `02 03` boundaries and agree with the observed gate. Some alternate records begin a new speech and some replicate a continuation with identical controls. Story pages 9 and 10 are two occurrences of the same body, advancing through two distinct `t2200.dat` records at `0x46eb` and `0x4758` with consecutive voice keys. Their alternate asset matches are mostly unrelated short dialogue. The source order and neighboring keyed records also resolve story pages 17, 43, 48 and 56. This is source identification. Live textbox identity requires the separate checks below.

- `scene1.txt` SHA-256 `f40a58f899f680bf7700b9f1803d00f814406d851497429958b86a648ea2d06b`
- `scene2.txt` SHA-256 `84604f902846786aabd4be35e22b07f8f5ecdc0df7dae6c8fc43760e46a85d8e`
- `scene1_1.txt` SHA-256 `a796b90f2089aabceaad11f63d5c179cede4623fe0282e1fdfe3f20b10f8c894`. Eleven exact bodies from original pages 5, 7, 8, 11, 20, 22, 25, 35, 49, 50 and 52 appear as sampled with bound, nonuniform vectors and retirement. Original page 1 is corroborated by the [checkpoint A implementation comment](https://github.com/KventinDorvardJP/project-shizuru/issues/8#issuecomment-7403572920).

### Camp inventory

All 19 records below start after `02 03`. Their shown ranges start immediately after `03` and end at the terminating `02`, inclusive. The only other binary opcode is `01`, an authored newline with zero argument bytes. There are 21 newline opcodes. Prefix tokens start at byte 0, in the order shown. The one ruby command is inline. There were no trailing or nested commands in these matches.

| Page | File under `talk/dat` | Hex range | Textual controls |
| --- | --- | --- | --- |
| 9 | `tk_sandy.dat` | `37fa–384e` | `#E[5]` |
| 12 | `tk_randolph.dat` | `8088–80ec` | `#E_2#M_0#B_0` |
| 16 | `tk_maya.dat` | `3ac5–3b3d` | `#E[3]#M_0#B_0` |
| 18 | `tk_leonora.dat` | `363b–368a` | `#E[1]#M_2` |
| 19 | `tk_leonora.dat` | `368c–36d1` | `#E_2#M_2` |
| 21 | `tk_gustaf.dat` | `284b–28a9` | `#E_6#M_2#B_0` |
| 23 | `tk_fredy.dat` | `6a76–6af7` | `#E[7]#M_2#B_0` |
| 24 | `tk_fredy.dat` | `6af9–6b5d` | `#E_6#M_2#B_0` |
| 26 | `tk_mint.dat` | `327d–32d0` | `#E_6` |
| 30 | `tk_ash.dat` | `5851–58a7` | `#E[I]#M_0#B_0` |
| 32 | `tk_vivi.dat` | `2745–2798` | `#E[5]#M_4#B_0` |
| 34 | `tk_pablo.dat` | `4a8d–4af7` | `#E_2#M_0#B_0` |
| 36 | `tk_towa.dat` | `6e99–6f0b` | `#E[1]#M_2#B_0` |
| 45 | `tk_lecter.dat` | `0fa2–0feb` | `#E_4#M_0#B_0` |
| 46 | `tk_lecter.dat` | `0fed–1039` | `#E[1]#M_0` |
| 47 | `tk_lecter.dat` | `103b–10a1` | `#E_0`, then `#4R…#` at byte 62 on line 2 |
| 51 | `tk_tatiana.dat` | `532d–5369` | `#E_2#M_2#B_0` |
| 53 | `tk_stark.dat` | `7ec1–7f23` | `#E[1]#M_2#B_0` |
| 54 | `tk_stark.dat` | `7f25–7f8a` | `#E_2` |

Camp totals by family are 10 `E_`, nine `E[]`, 15 `M_`, 12 `B_` and one ruby. Each underscore tag occupies four bytes with one ASCII argument. The observed values are `E_0/2/4/6`, `M_0/2/4`, and `B_0`. Each camp bracket form occupies five bytes with a one-byte payload, observed as `1`, `3`, `5`, `7` or uppercase ASCII `I`. The ruby command has a one-digit width-class argument, a 12-byte UTF-8 annotation and a closing hash, 16 bytes total. The decoder currently strips numeric `E[]`, numeric underscore and ruby forms. It leaks `#E[I]` in page 30 because its bracket rule requires decimal digits. Page 32's `㈱` is literal U+3231, UTF-8 `e3 88 b1` at file offset `0x2795`. The logged code point and installed bytes agree. Preserve it without Unicode normalization or replacement. Its glyph metrics were outside the replay.

### Story inventory

All 65 pages end at `02` and have a total of 38 zero-argument `01` newlines. The only other binary controls in these matches are one leading zero-argument `0b` and 57 leading `11` instructions with four argument bytes each. Pages 21, 27, 37, 55 and 59 follow `02 03`. Each of the other 60 belongs to a separate compiled record. The file locations below refer to `scena/dat`.

| Pages | Count | Source and controls |
| --- | ---: | --- |
| 1 | 1 | `t2200.dat:0xc33a`, leading `0b` |
| 2–5, 7–8 | 6 | `t2200.dat:0xc3bf, 0xc417, 0xc495, 0xc505, 0x3c3c, 0x3c8c`, leading `#3K, #4K, #K, #8K, #3K, #3K` respectively |
| 6 | 1 | `t2200.dat:0xc573`, leading `#4K#1U` in that order |
| 9–26, 28–36, 38–54, 56–58, 62–63 | 49 | Leading `11` only beyond structural controls. In `t2200.dat` through page 35, then in `r1410.dat`. Of these, page 21 is the sole separator entry. |
| 27 | 1 | `t2200.dat:0x5d95`, `11` then `#E_0#M_2#B_0` |
| 37, 55, 59 | 3 | `r1410.dat:0x2f26, 0x45df, 0x491b`, `11` then `E[]`, `M_`, `B_0` |
| 60, 61, 65 | 3 | `r1410.dat:0x4bb0, 0x4c5b, 0x5110`, `11` then leading `#4S` |
| 64 | 1 | `r1410.dat:0x508c`, `11` then body, `#18W` at byte 17, another body character, `#1000W` at byte 24, `01` at byte 30 and `#4S` at byte 31 starting line 2 |

For pages 9–65 the `11` bytes encode little-endian keys `0x7d3b` through `0x7d73`, following occurrence order. Page 17 (`t2200.dat:0x541b`) instead has four zeros. The final two argument bytes are zero throughout. The first two bytes of each of the 56 nonzero values match installed `data/text/dat/t_voice.tbl` records. For example, `3d 7d 00 00` on page 11 maps to `v24_e0040`. The behavior of the all-zero source value and nonzero final argument bytes remains open. The long expression patterns have 25 ASCII payload bytes on page 37 (24 sevens followed by 6), and 26 on pages 55 and 59 (25 threes followed by 2, and 25 twos followed by 6, respectively). With delimiters they occupy 29 or 30 bytes. The observed `K` forms use zero or one decimal byte, `#1U` and `#4S` one each, and `W` two or four. There were no nested textual controls in the sample. The four size tags and two wait tags survive current text cleanup. The brackets and underscore tags on the four voiced expression pages are already removed.

## Classification on the qualified build

The display loop at RVA `0x301e76` dispatches bytes below `0x20` through the table at `0x304e58`. Printable controls dispatch through the hash scanner at `0x302e36`. The table below describes observed operands and branches. Agent provides an independent record of text cleanup and control lengths. Its broad substitutions also match literal-looking text, so they supply limited evidence about engine grammar or rendering. [Pinned Agent parser and cleanup](https://github.com/KventinDorvardJP/agent-scripts/blob/e65473c7b616749924aa0a9af0bcaeb244f35361/PC_Steam_Sen_no_Kiseki_III.js#L661-L762)

| Family | Native evidence and classification | Consequence for geometry |
| --- | --- | --- |
| `01`, `02`, `03`, `00` | Zero-argument structure. `01` flushes an authored line at `0x302115`. The delimiters and terminator update the native page state through distinct branches. | Keep authored newline gaps. A preceding `03` belongs to geometry entry only when decoded within the same preparation. |
| `11` | Voice metadata with timing and lifecycle effects. The branch at `0x302b8b` reads the little-endian word at `0x302bdb`, calls `0x311780` conditionally and updates state and timing. It unconditionally consumes four bytes at `0x302c4c` without emitting a glyph or explicitly flushing buffered body text. The installed voice table corroborates the key interpretation. | For a single leading instruction, test the ordinary draw contract after complete reveal. The parser-side shape is compatible in principle even if voice scheduling changes when a sample can complete. |
| `#K`, `#nK`, `#k` | `K` and `k` share the branch at `0x304644`. It skips the command and returns to parser bookkeeping without using the numeric prefix to alter draw size, color or buffered body text. Qualification is limited to this parser. Earlier processing and the full purpose of uppercase `K` are open. | Keep the existing sole leading lowercase case. Treat uppercase and observed numeric forms as candidate leading presentation controls, subject to the live entry and binding result. |
| `#E_v`, `#M_v`, `#B_v`; `#E[…]` | Leading presentation on the tested textbox path. The underscore branch at `0x30466f` consumes one ASCII value and passes the token family with it to `0x254c50`. The bracket branch tracks nested brackets at `0x3046cd–0x30471c` and dispatches the payload to the same presentation subsystem via `0x25b140` for the observed families. Neither branch explicitly draws text or flushes a body run. The specific expression denoted by `I` and the long payloads is unverified. | Camp probes qualify one numeric expression/formatted prefix and one single-digit bracket expression. #7 supplies the previously qualified separator cases. Other values and placements still require the source and draw gates. Conditional effects on the textbox and side effects of unusual values remain open. |
| `#nU` | The branch at `0x303399` parses the argument, looks up another object, writes a state selector and calls its state handlers. High confidence it is a presentation or lifecycle command. The visible effect of `1` and impact on binding are unverified. | Keep the co-occurring `#4K#1U` page out of the ordinary admission set. |
| `0b` | Color/presentation with a potential body split. At `0x3027d5` the branch measures and can flush already buffered text through `0x304ef0` before changing style. The leading form has no preceding body to split. [Prior system narration evidence](../../STATUS.md#green-narration-investigation) | Evaluate leading color only under the verified system/ordinary entry and binding contract. Inline color would require a separate ordered segment plan. |
| `#nS` | Geometry-affecting font size. At `0x304174` the parser can flush pending body. At `0x3042be–0x3042ff` it parses the argument, computes a font-size value with 4.0 as the neutral input to the adjustment term and stores the resulting size. The branch can change native size or force a segment boundary. | Exclude from ordinary admission, including the observed `#4S` until leading size, line geometry and any mixed-size run plans are checked independently. |
| `#nW` | Timing/reveal. At `0x304304` the parser reads the decimal value and, when timing is active, divides it by the build constant 1000.0 and stores it in timing state. The branch neither emits a glyph nor explicitly flushes a run. | Decoder cleanup and geometry admission are separate. Inline waits can outlast normal windows or expose partial frames. Keep waits excluded until the complete/reveal boundary is verified for this form. |
| `#nR…#` | Geometry and structure. Body flush, annotation with its own draw, and a body continuation. The native width-class units and the two exact existing supported source forms were qualified in #7. [Ruby investigation](cs3-ruby-segmented-body.md) | Lecter page 47 has a different prefix and placement from C2. Keep existing C2 admission and exact roles. Keep this form excluded pending its own segment evidence. |

The current decoder marks binary `11` and `0b` non-ordinary before cleanup. Printable prefixes other than a sole `#k` fail the raw/body equality comparison unless the page matches an existing exact separator or ruby predicate. Current emitted text includes the bytes for `#4S`, `#18W`, `#1000W` and `#E[I]`. The native scanner consumes those bytes as commands, leaving a separate text-correspondence obstacle even if those pages reach sampling. [Decoder](../../shizuru/engines/phyre/sen3/sen3.js) · [Active sampler](../../shizuru/engines/phyre/sen3/sen3_active.js)

## Isolated replay

The target was fingerprint-verified before attachment. The probe loaded an in-memory copy of the three existing diagnostic scripts. It selected only roster entries whose entire prepared page and boundary matched the compiled bytes, including the immediately preceding, in-buffer `03` where the record required it. The current live bytes were rechecked at binding and result publication. Each sampled frame required parser `0x301b20`, return `0x3019c5`, the first cursor on that same thread and invocation, and the existing textbox type, draw state, caller chain, effective source and object checks. The draw hook remained `0x29d8b6` with the established caller filters. Only the selected pages could schedule draw windows. There were at most five, each capped at 128 draw visits or 400 ms, with the existing retry delays of 0, 300, 700, 1,400 and 2,300 ms. The isolated host used the existing measured `map_page` and never sent cells to the normal overlay.

| Camp replay | Entry relative to page | Visits | Qualifying complete frames in successful window | Measured body geometry | Retirement |
| --- | ---: | ---: | ---: | --- | --- |
| Randolph 1 (p11), positive `#k` | 0 | 384 | 14 | 29 cells, origins `(914,75)`, `(914,121)`, 14 and 15 advances. First of each line 33.25, the rest 32.375. | Advance |
| Randolph 2 (p12), `#E_2#M_0#B_0` | −1 | 384 | 14 | 29 cells, origins `(929,75)`, `(929,121)`, 14 and 15 advances. Fourth and sixth respectively 33.25, the rest 32.375. | Native close |
| Sandy 1 (p8), positive `#k` | 0 | 384 | 14 | 22 cells, origins `(504,75)`, `(504,121)`, 13 and 9 advances. Eleventh of first line 33.25, the rest 32.375. | Advance |
| Sandy 2 (p9), `#E[5]` | −1 | 384 | 14 | 26 cells, origins `(488,75)`, `(488,121)`, 14 and 12 advances at 32.375. | Native close |

All four camp samples had native height 42, identical complete vectors within their successful window and matching entry and object identity for every measured frame. Earlier windows contained empty draws, partial text and, on Sandy's first page, some qualified invocations with a different entry. These supplied no geometry. The numerically valid cells leave authored newline gaps. The replay collected no experimental outlines or screen captures, so physical glyph alignment remains unverified for the new forms.

| Story replay | Entry | Visits | Complete bound frames in successful window | Result and retirement |
| --- | ---: | ---: | ---: | --- |
| p1, green narration | 0 | 408 | 0 | All 120 qualifying parser invocations across the five windows reached the exact prepared cursor. None passed current textbox binding. Retired on replacement preparation. |
| p2, `#3K` | 0 | 256 | 6 | 19 cells. Origins `(778.9688110351562,459)` and `(778.9688110351562,505)`, height 42, 7 and 12 advances of 32.375. Earlier empty and partial frames supplied no cells. Retired on native close. |
| p9, voice `0x7d3b` | 0 | 256 | 11 | 10 cells, origin `(660,906)`, height 42, 10 advances at 32.375. Retired on native close. |
| p10, voice `0x7d3c` | 0 | 256 | 11 | 10 cells, origin `(660,906)`, height 42, 10 advances at 32.375. Retired on native close. |
| p11, voice `0x7d3d` | 0 | 256 | 11 | 11 cells, origin `(660,906)`, height 42, two advances at 34.125 then nine at 32.375. Retired on native close. |
| p20, voice `0x7d46` | 0 | 384 | 7 | 26 cells, origins `(660,906)` and `(660,952)`, height 42, 13 advances per line. Fifth of the first line 33.25, the rest 32.375. Retired on advance. |
| p21, voice `0x7d47` | −1 | 256 | 11 | 11 cells, origin `(660,906)`, height 42. Third advance 33.25, the rest 32.375. Retired on native close. |

The narration failed binding before run correspondence could be tested. Identifying which textbox state or caller condition differs requires a separate narrow binding investigation. The observed `#3K` page shows that the current ordinary measured mapper can handle its native position and advances once the exact-start control passes the source and object gates. The voice probe distinguished two consecutive, text-identical occurrences by exact prepared bytes, different keys and individual lifecycle events. All five voiced pages reproduced complete stable geometry after early empty and partial draws. Pages 11, 20 and 21 had nonuniform vectors. Page 21 independently establishes the separator entry for a voice-only page. These results support reuse of the ordinary measured mapper for the tested voice-only, leading `#3K` and camp presentation forms. Eight original rejects produced isolated bound cells, alongside two ordinary controls. Physical glyph alignment remains unverified for the experimental pages.

## Proposed implementation contract for Sol

This contract is a proposal for review. Checkpoint B is a documentation and diagnostic result.

1. Tokenize one bounded prepared buffer into source spans for literals, binary controls and arguments, authored breaks, page boundaries and textual commands. Store byte intervals and clean code-point intervals separately. Consume binary operands before inspecting delimiters. Retain the source token order and the boundary byte. Preserve literal UTF-8 exactly, including visible brackets, hashes, underscores, punctuation, `㈱` and authored line breaks. Refuse geometry on ambiguous or malformed spans. Keep the existing decoder's fail-closed behavior for unknown binary control and invalid UTF-8 or terminator.
2. Attach explicit lexical and geometry policies to individual families. Apply a rule only in its qualified position and source context, and reject an unsupported value, repetition, order, inline placement or co-occurring effect. Add a body projection for the evidenced `#E[I]` token shape, `#4S`, `#18W` and `#1000W` when their exact command grammar and operand boundaries are established in prepared dialogue. Keep isolated cleanup regressions independent of geometry admission. In particular an embedded wait or size tag can be correctly hidden from capture while the page still lacks a valid geometry plan. Do not generalize the Agent cleanup patterns to arbitrary hash words or bracket text.
3. Prioritize a single leading `11` with a nonzero little-endian voice key and two zero trailing argument bytes, followed by ordinary body through the observed `02` boundary. The voice key stays in the prepared byte proof and outside body indices. Support both observed entry kinds under the corresponding checks below. Exclude the all-zero argument and other argument layouts until qualified. Consider leading `#3K` at exact start under its own rule. The camp contract should admit the replayed expression and presentation forms through a verified separator, using #7 plus the new samples as evidence. Permit further composition only when each token, placement and the actual compound run and entry qualify. Retain existing ordinary and C2 behavior. Unsupported `U`, size/wait combinations, new ruby plans, uncertain `E[]` payloads and color remain out of the geometry path.
4. Resolve source entry independently of token classification. Capture the exact decoded page start or the immediately preceding `03` verified in the same preparation. Require the first effective parser cursor and the bound textbox's effective source to agree on that entry, require the current prepared bytes to remain identical, and require the same qualified object through sampling. Govern separate system-message and main-dialogue preparation paths by the same proof. A compiled file match, an in-range pointer, repeated body text or a nearby `03` alone supplies insufficient identity.
5. For an ordinary body plan, require a complete ordered run per distinct authored line within one parser invocation, exact UTF-8 body and decoded code-point correspondence and native cardinality, correct caller chain, sentinel, finite positive measured advances and compatible line origins and heights. Require repeated complete draws within the successful window to agree. Preserve measured glyph advances, unchanged run origins, decoded index order and half-open nonoverlapping cells. No cells for partial reveal, unclassified runs, wrap, size or color segmentation, or unexplained seams. Keep the existing #7 role provenance and exact seam rules for its supported ruby path. Retire on replacement, native close/reset, or detach and discard delayed reports from the retired occurrence. Keep the existing viewport and focus rules.
6. Regress truncated binary arguments containing `00/02/03`, absent terminator, invalid UTF-8, unknown family and value, overlong or unbalanced brackets, unknown numeric suffix, ASCII literal token lookalikes, `㈱`, valid adjacent supported tokens and unsupported combinations. Include exact and separator entries with byte mutation or stale reuse, repeated identical occurrences, apparent text matches on the wrong caller/thread/object, partial reveal after a wait, line reorder, extra or mixed-size runs, role/payload coincidence, inconsistent complete vectors and delayed reports after advance/close/reset/detach. Authored empty lines remain checkpoint D.

The first coverage target is 49/65 story pages with voice as their only nonstructural control. Of those, 47 are nonzero-key separate records, one is a nonzero-key separator record and one is the all-zero argument case. Another eight have voice combined with four expression prefixes or four size pages, one of the latter also containing waits. The six bare `K` pages form a distinct candidate set, including three `#3K` occurrences. The `K+U` and green narration pages each add one distinct case. Camp has 18 presentation-only rejects plus one new ruby plan. These source-filtered ceilings are conditional on native entry, binding, complete draw and layout. The two successful camp forms represent two replayed rejected occurrences. Extending the exact same prefix shapes to additional occurrences includes one further `#E_2#M_0#B_0` page in camp, pending its draw and lifecycle checks.

## Reproduction and scope

1. Read the three owner-local logs as UTF-8. Associate each printed page with its pending and final active-page event. Search each rejected body in the 1,253 installed Japanese compiled assets, using only the logged body fragments as search keys. Decode one bounded record with the current binary and textual rules, compare the exact body, retain its byte boundaries, and resolve duplicate hits by the scene and adjacent source records above. Inspect the matching token branch in the fingerprinted executable. Cross-reference the low word of each voiced page with the Japanese voice table.
2. With the regular overlay and Agent closed, use the isolated roster check above on the hash-qualified build. At camp, replay Randolph's and Sandy's two pages, fully reveal and hold each, and dismiss the second. For the cutscene, inspect the green narration, its immediate follow-up, the two ellipsis pages and the next voiced line, then the two-page spoken exchange at 20–21. The host deadlines were 180 seconds for camp, 240 seconds for the first story pass and 150 seconds for the targeted voice pass. Report source cursor agreement separately from binding and run correspondence. Unload at the deadline and confirm an application-requested detach.
3. Run `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`, `node --test tests/sen3.test.cjs tests/overlay.test.cjs` and `node tests/overlay-renderer.cjs`. The baseline passed all 26 Python tests, 34 Node tests and the hidden renderer fixture. The renderer fixture required a run outside the restricted command sandbox because the Electron AppContainer could not read its installed distribution. No ACL change was made.

All three sessions detached on request without a reported crash. The game remained responsive and no diagnostic Python or overlay process remained. The temporary probes, inventory and traces were removed after recording the findings.

## Production replay (checkpoint C1)

## Production replay (checkpoint C1)

The C1 implementation started from `09efff3b9ba9162c4f26ea4bf3d8a43bd655fdad` and used the normal production overlay with indices on the same fingerprinted Japanese build. The owner switched from a borderless 1920 × 1080 client, which the presenter suppressed, to a framed 1280 × 720 client at DPI 96. On restart, capture attached to the new game process and the presenter acquired the framed viewport. See the [production overlay commands](../../README.md#live-diagnostic-character-boundaries) and [replay authorization](https://github.com/KventinDorvardJP/project-shizuru/issues/8#issuecomment-7417526331).

| Original story page | Runtime page | Entry | Visits | Bound cells | Measured advances and retirement |
| --- | ---: | --- | ---: | ---: | --- |
| 9 | 3 | Exact start | 256 | 10 | 32.375 throughout. Native close. |
| 10 | 4 | Exact start | 256 | 10 | 32.375 throughout. Native close. |
| 11 | 5 | Exact start | 256 | 11 | First two 34.125, then nine at 32.375. Native close. |
| 20 | 14 | Exact start | 384 | 26 | Two lines of 13 advances. Fifth advance on the first line 33.25, all others 32.375. Advance. |
| 21 | 15 | Verified separator | 256 | 11 | Third advance 33.25, all others 32.375. Native close. |

All five results had native height 42 and line origin `(660,906)`. The second line on p20 started at `(660,952)`. The identical p9 and p10 bodies sampled as separate occurrences, consistent with the distinct prepared voice keys established in B. The owner confirmed outline alignment, the authored newline gap on p20, and clearance on advance and native close. The five sampled occurrences retired with zero cells and no later sample for the same runtime ID.

The framed replay published bound results for 13 of p9–22. The zero-key p17 still emitted its body with no cells and zero geometry visits. The two preceding uppercase `K` pages also had zero visits and no cells. The 48/65 source-filtered ceiling refers to the original story inventory. The framed replay covered a subset of those candidates, and visual confirmation covered the five target pages above. Positive native visibility remains unverified.

Ctrl+C invalidated the last page and stopped the overlay, presenter and capture processes while the game remained running. The interactive command returned 1 on Ctrl+C. A separate check invoked the production launcher's shutdown handler while waiting for the game and returned 0.

## Production replay (checkpoint C2)

C2 started from `a9d1ce00989fb53cf74b66940d23c43586e13acf`. The decoder reads leading ASCII tokens as family, argument and byte span. Admission composes those tokens in the observed order and checks the authored boundary, the independently decoded entry and the exact text against the same raw byte snapshot used for binding. The existing text projection still handles capture. The newly admitted forms use the ordinary bound measured mapper through `02`. The two existing `#7` ordinary presentation policies keep their original boundaries, and the existing ruby role and seam checks still apply. [C2 authorization](https://github.com/KventinDorvardJP/project-shizuru/issues/8#issuecomment-7426576108)

The production overlay ran with indices on the fingerprinted Japanese build with a framed 1280 × 720 client at DPI 96. At camp, fully reveal the preceding and target pages of Randolph and Sandy, and optionally Pablo. At Hamel, hold the first spoken page after the green narration. Give each target about seven seconds and check clearance on dismissal. Use the [normal overlay commands](../../README.md#live-diagnostic-character-boundaries).

| Original page | Runtime page | Form and entry | Visits | Bound cells | Measured advances and retirement |
| --- | ---: | --- | ---: | ---: | --- |
| Camp p12, Randolph | 2 | `#E_2#M_0#B_0`, separator | 384 | 29 | 14 and 15 advances. Fourth on line one and sixth on line two at 33.25. Native close. |
| Camp p9, Sandy | 9 | `#E[5]`, separator | 384 | 26 | 14 and 12 advances, all 32.375. Native close. |
| Camp p34, Pablo | 12 | `#E_2#M_0#B_0`, separator | 384 | 31 | 15 and 16 advances. Last two on line one at 34.125, seventh and ninth on line two at 33.25. Native close. |
| Story p2 | 14 | `#3K`, exact start | 256 | 19 | 7 and 12 advances, all 32.375. Native close. |

All four results had native height 42. Unspecified advances in the table were 32.375. The owner confirmed alignment, authored newline gaps and clearance on advance or native close for Randolph, Sandy and story p2. Pablo's bound result confirms policy reuse on different source and body text. The preceding ordinary camp pages and other ordinary camp controls also yielded bound geometry and retired normally. The green narration remained unavailable at zero geometry visits. These results cover the replayed occurrences. Other E/M/B values or orders, voice combined with presentation, and the C3 cleanup forms remain outside this checkpoint.

The 720p replay ended after story p3. The console returned 1 on Ctrl+C after invalidating the current page. The owned Electron, presenter and Python processes exited, and the game process remained running. All 27 Python tests, 42 Node tests, the hidden Electron renderer fixture and the staged diff check passed.

## Verified text projection (checkpoint C3)

C3 started at `79944fc7e7dac25d3d24b64d6bbf9c8504754be4`. Geometry admission treats every page changed by these capture rules as ineligible before sampling. The source ranges, binary operand consumption and prepared byte checks for supported geometry are preserved. [C3 authorization](https://github.com/KventinDorvardJP/project-shizuru/issues/8#issuecomment-7426816552)

| Command | Qualified placement for capture |
| --- | --- |
| `#E[I]` | Exact uppercase `I` at the start of the decoded source page, including adjacency to the existing `#M_0` and `#B_0` tags. |
| `#4S` | At the first byte of an authored line, including the body start immediately after a leading voice instruction. |
| `#18W`, `#1000W` | Immediately after a non-ASCII, non-whitespace body character in the same printable source run. A wait may end the authored line. |

The command spelling must be contiguous in source. ASCII letters, digits, underscores and square brackets immediately after a spelling block these cleanup rules. The remaining characters and authored `01` breaks are copied without Unicode normalization. Unknown values and lookalikes stay subject to the existing capture rules. `I`'s presentation effect and size or wait geometry remain unverified.

The decoder fixtures use the Ash opening, leading voiced size, and the p64 wait and size structure. The p64 fixture yields `上等だ……` and `かかって来いや小娘ども！` separated by one authored newline. Additional cases verify literal `㈱` and supplementary code points, page boundaries and raw bytes, and geometry rejection even when the cleaned text resembles a qualified presentation or ruby page. Live replay was deferred for this text-only checkpoint.
