# CS3 ruby and segmented body geometry

Checkpoint C1 started at `28e3e4e34b571b2267811f46b03660e5e692717e` on 2026-12-04. The owner accepted checkpoint B at that revision for the tested diagnostic scope. In one owner-assisted replay, the existing native draw site supplied all main-text glyph advances for both ruby pages. Source structure and the renderer’s ruby branch identify which runs to exclude. Reconstructing cells from the measured advances and original segment origins yielded 20 and 21 body cells, with one small overlap on each page. Both pages therefore fail strict unique-cell geometry as measured. Physical alignment was not tested. [C1 authorization](https://github.com/KventinDorvardJP/project-shizuru/issues/7#issuecomment-7399569518) · [Earlier control inventory](cs3-dialogue-control-compatibility.md)

## Source and annotation spans

The qualified Windows x64 Japanese Steam build is 16668702, file version 1.0.7. The host verified SHA-256 `d9016f20dc5b7edee40c1e8128d8badc0103491296b343984d687e2317411f53` before loading Frida 17.30.1 with QuickJS from CPython 3.12.10. The reference file was the installed Japanese `data/scripts/talk/dat/tk_michael.dat`. Each replayed page matched the exact asset interval through its `0x02` delimiter. Michael 5 also matched the preceding `0x03` consumed in the same prepared buffer. The offsets below are zero-based and relative to the first page byte. Ranges are half-open.

| Page | File start | Body byte ranges in draw order | Ruby token and payload bytes | Annotated body range |
| --- | --- | --- | --- | --- |
| Michael 3 | `0x7470` | `[2,20)`, `[48,63)`, `[64,91)` | `#6Rオリヴァルト殿下#` at `[20,48)`, payload `[23,47)` | `あの方`, bytes `[11,20)`, decoded indices `[3,6)` |
| Michael 5 | `0x7524` | `[12,33)`, `[49,55)`, `[56,92)` | `#4Rオーダー#` at `[33,49)`, payload `[36,48)` | `要請`, bytes `[27,33)`, decoded indices `[5,7)` |

The on-disk `R` branch of the existing parser explains the numeric unit. The dispatch at RVA `0x302f0f` enters `0x303890`, flushes the accumulated body, and converts the decimal argument at `0x303a66`. The backward helper at `0x3977d0` skips the opening hash and digits, then decrements the remaining count by one for an ASCII byte or by the width class returned by `0x29ceb0` at a multibyte character lead. It traverses continuation bytes without decrementing that count. The forward helper at `0x397840` identifies the end with the same width-class rule. For found glyphs the class calculation at `0x29d0db–0x29d0e5` returns one or two from bit 0 at glyph record offset `+0x0a`. Thus `6` and `4` are font width-class units on this path, corresponding here to three and two full-width characters, respectively. They do not count source bytes, code points or glyphs one-for-one. Mixed-width strings, missing glyphs and other ruby forms were outside the replay.

The renderer measures the selected body span, copies the annotation payload from after `R` to the closing `#` at `0x303b1f–0x303b64`, and draws it from a separate scratch buffer. The direct call at `0x303c6b` to `0x305970` is distinct from the body flush through `0x304ef0`. The annotation origin uses the end of the preceding body segment, the integer width of the base span, and half the signed difference of the integer base and annotation widths (`0x303bfa–0x303c5b`). The measured x origins verify that behavior on both pages:

| Page | Start of following body segment | Integer base width | Integer annotation width | Predicted and measured annotation x |
| --- | ---: | ---: | ---: | ---: |
| Michael 3 | 757 | 97 | 129 | `757 - 97 + ((97 - 129) >> 1) = 644` |
| Michael 5 | 771 | 64 | 64 | `771 - 64 + ((64 - 64) >> 1) = 707` |

The fractional advance center of the annotation was within `0.28125` and `0.25` native units of those bases. On Michael 3, taking 6 bytes instead would select `の方` and miss its observed center by `15.90625` units. Taking six code points or six glyphs would select the entire preceding run and miss by `48.84375`. On Michael 5, four source bytes would split a UTF-8 character, and taking four code points or glyphs would select `らの要請` and miss by `32.625`. The span assignments come from the parser arithmetic and the independent measured placements.

## Live runs and body-cell check

The temporary probe used the existing preparation and display hooks and the qualified parser at `0x301b20`, caller `0x3019c5`, and same-thread invocation tracking. It required the first display cursor and verified textbox effective source to agree on the exact prepared entry, with the original type, flags, caller and object binding checks. It rechecked the exact bytes at sampling and before recording a window. The draw hook stayed at `0x29d8b6`, with returns `0x29e9e3` and `0x305ddd`. No new hot-loop hooks or game-data writes were used. The window cap was the existing 128 visits or 400 ms, with at most five windows and the same retry delays. The host had a 180-second deadline.

From the exact source bytes, the probe constructed an ordered plan of body spans, the annotation payload between its delimiters, then the remaining body spans on each authored line. It checked exact run text, cardinality and sequence in one bound invocation. Only the designated source payload slot could be an annotation, and neither annotation text coincided with or occurred inside an expected body run. Empty and partially revealed sequences supplied no candidate. The existing `readNativeRun(..., true)` supplied the origin, height and full advances with the glyph sentinel, valid indices, null transform and finite positive width checks. The sampled text pointers all lay outside the prepared page, so the probe did not have direct prepared-byte pointers for individual runs. The matched source plan and the distinct parser branches establish the role on these two forms. The annotation callsite was identified on disk, with live caller discrimination left for a future probe.

| Page | Ordered run and role | Origin | Height | Glyphs and full advance vector, expressed as repetitions |
| --- | --- | --- | ---: | --- |
| Michael 3 | `フッ、あの方` body | `(563, 85)` | 42 | 6 × `32.375` |
| | `オリヴァルト殿下` ruby | `(644, 70)` | 21 | 8 glyphs, 6 × `16.1875`, `16.625`, `16.1875` |
| | `もタダでは` body | `(757, 85)` | 42 | 5 × `32.375` |
| | `転ばんというか……` body | `(563, 131)` | 42 | 9 glyphs, `33.25`, 8 × `32.375` |
| Michael 5 | `政府からの要請` body | `(544, 85)` | 42 | 7 glyphs, `33.25`, 6 × `32.375` |
| | `オーダー` ruby | `(707, 70)` | 21 | 4 × `16.1875` |
| | `──` body | `(771, 85)` | 42 | 2 × `34.125` |
| | `見事に果たしてもらうぞ。` body | `(544, 131)` | 42 | 12 × `32.375` |

| Occurrence | Entry relative to decoded start | Draw visits and elapsed time | Bound parser frames (empty / partial / complete) | Body candidate |
| --- | ---: | --- | --- | --- |
| Michael 3 | 0 | 640, 5.72 s | 58 (22 / 9 / 27) | 20 cells, newline index 11 skipped, indices 5 and 6 overlap by `0.25` |
| Michael 4, measured-advance comparison | −1 | 640, 6.02 s | 75 (20 / 13 / 42) | 24 cells, newline index 11 skipped, no overlap |
| Michael 5 | −1 | 640, 5.70 s | 56 (19 / 9 / 28) | 21 cells, newline index 9 skipped, indices 6 and 7 overlap by `0.50` |
| Jessica 1, ordinary control | 0 | 640, 5.91 s | 68 (22 / 13 / 33) | 33 cells, newline indices 11 and 23 skipped, no overlap |

All complete frames repeated the same geometry for their respective occurrence. There were zero divergent or unbound frames in the observed windows. Michael 4’s two origins were `(526, 75)` and `(526, 121)`, height 42, with the first advance `33.25` and the other 23 at `32.375`. Jessica’s three origins were `(544, 75)`, `(544, 121)`, and `(544, 167)`, with height 42 and 33 advances of `32.375`. Michael 5 emitted `native-close` for its bound occurrence without a replacement page.

The host concatenated only body spans in source order, compared both authored lines exactly to the decoded page, and called the existing `character_cells` separately for each body segment. All cells had finite bounds and positive widths, and each body code point had exactly one cell. The annotation glyphs and the authored newline received none. The body segment for Michael 3 ends at x `757.25`, while the next starts at `757`. On Michael 5 the corresponding values are `771.50` and `771`. The existing parser explains why: the body measurement at `0x29ee30` stores a truncated integer width and the ruby branch advances the next origin with that value at `0x3039a5`. The measured continuation advances of `194` and `227` native units match truncation of `194.25` and `227.50`. The current half-open hit test requires a unique cell, and those shared x intervals remain ambiguous. The probe preserved both measured origins and width vectors, without trimming, shifting, averaging, or bridging. No experimental cells entered the normal overlay. The procedure did not draw outlines or capture screens, so physical alignment and actual ink overlap remain unverified.

## Narrow follow-up for C2 review

Body identity and measured segment reconstruction are feasible on both observed pages. The measured cells fail the strict nonoverlap contract. Before a C2 implementation is authorized, the smallest useful check is a replay of either exact page at the same existing draw hook, with caller provenance to verify the annotation-specific route and an isolated comparison of the two cells bordering the split against the visible glyphs. The static distinction is the direct ruby return `0x303c70` and the body helper path through `0x304ef0`. That check can support a narrowly justified boundary rule for the known integer truncation or continued rejection if the boundary remains ambiguous. A blanket overlap tolerance would also admit unexplained metrics.

A proposed contract should require the exact source-derived ordered run plan, explicit role provenance, complete draw with no extra runs, one decoded index per body glyph, stable metrics, and bound occurrence retirement. Keep the annotation out of the cell index space. Repeated body substrings must stay associated by ordered source range. If annotation and body text coincide, require affirmative role provenance or reject when the slot is ambiguous. Regression cases should include an absent or mismatched source span or separator, missing, reordered, extra and partially revealed runs, repeated substrings, annotation/body text coincidences, invalid metrics, gaps and overlaps at segment joins, and delayed results after replace, close, reset or detach. Other ruby forms, arbitrary wrapping and visibility are outside the evidence.

## Reproduction and validation

1. On the hash-qualified game, replay the three Michael pages and Jessica’s first page at the 4/23 camp with Agent and the normal overlay closed. Fully reveal and hold each page for at least seven seconds. Dismiss Michael’s last page without opening another. The unchanged `--native-positioning` command provides the baseline gate and still rejects both ruby pages.
2. In a temporary host, concatenate the scripts used by `positioning_source()`. Reuse the exact-byte and same-object binding checks above. Build the source run plan from the reported byte offsets and delimiters, then record complete matching frames with `readNativeRun(..., true)` at the same bounded draw site. Map body runs independently using `character_cells`, check all indices except authored newlines, and test pairwise half-open overlap. Inspect only the qualified `R` branch and its width helpers on disk to reproduce the span arithmetic.
3. Stop the host and unload the probe. This replay detached without a crash, the temporary probe was removed and the game remained responsive. The production code passed 23 Python and 29 Node regression tests. Only this report, its link and the status update are part of C1.
