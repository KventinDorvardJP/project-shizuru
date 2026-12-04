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

## C1 follow-up — live role and join verification

The follow-up started from `779a73f0fba3ac80a1ea92e93c4b5571625b969e` on the same fingerprinted Japanese executable. The temporary host replayed the exact source plans above, kept the same drawer and parser hooks, and required the first display cursor and the bound textbox source to agree on the current prepared entry. It checked the original source bytes again before accepting a window. This used the five existing windows, each capped at 128 draw visits or 400 ms, and a 150-second host deadline. [Follow-up authorization](https://github.com/KventinDorvardJP/project-shizuru/issues/7#issuecomment-7399853431)

The caller probe kept the existing return checks at `[r11]` and `[r11+0x4c0]`, then decoded the enclosing frames from the verified executable’s x64 prologues. `0x305aa0` saves five registers and allocates `0x1b0` bytes, so its return is at `r11+0x6a0` after the call to `0x29e890`. For a return of `0x305a94`, `0x305970` adds an enclosing `0x78`-byte frame, putting its caller return at `r11+0x720`. The probe verified the relative call destinations in the loaded image. The saved RBP in `0x305aa0` had to equal the qualified parser frame for a direct ruby call. For the body path, it had to equal the frame derived from the `0x304ef0` prologue, and that helper had to save the same parser RBP. Role came from the native chain and frame identity before comparing run text with the source plan.

Both pages produced 27 identical complete frames in windows three through five, with 640 visits each (5.73 s and 5.70 s from display). Michael 3 bound at the exact page start and retired on advance. Michael 5 bound at the verified preceding separator and retired with `native-close` before a replacement page. The live return chain from the draw outward began `0x29e9e3 → 0x305ddd → 0x305a94` in every complete run. The next return classified the roles below. The observed body callsites were also checked against the executable on disk.

| Role in the exact ordered source plan | Remaining live return RVAs |
| --- | --- |
| Body before the ruby token | `0x304fc5 → 0x3039a5` |
| Ruby payload | `0x303c70` |
| Body after the ruby token | `0x304fc5 → 0x3021df` |
| Final body line | `0x304fc5 → 0x301fc2` |

Before complete reveal, Michael 3 had 14 empty frames and 17 frames rejected by the role check. Michael 5 had 8 empty frames and 21 rejected frames. The unsupported return `0x304aa4` appeared in those early windows and was absent from complete frames. It supplied no cells. The complete frames matched the source roles, exact texts, glyph counts and full advance vectors above. The shared inner caller chain, annotation text and font size are insufficient by themselves to classify the role.

### Boundary check

The replay reproduced both integer joins at different absolute positions from the first C1 replay. The native measurement writes the truncated width at `0x29ee30–0x29ee34`, and the ruby flush adds it to the integer accumulator at `0x3039a5`. The original measured advances and origins were retained. Only the right edge of the last preceding interaction cell was changed in the experimental copy.

| Page | First and next body origins | First body advances and sum | Predicted and actual next x | Original → corrected last cell x interval |
| --- | --- | --- | --- | --- |
| Michael 3 | `(1001, 85)`, `(1195, 85)` | 6 × `32.375` = `194.25` | `1001 + 194 = 1195` | `[1162.875, 1195.25)` → `[1162.875, 1195)` |
| Michael 5 | `(987, 85)`, `(1214, 85)` | `33.25` followed by 6 × `32.375` = `227.50` | `987 + 227 = 1214` | `[1182.125, 1214.50)` → `[1182.125, 1214)` |

The following widths stayed at 5 × `32.375` for Michael 3 and 2 × `34.125` for Michael 5. Every corrected frame had positive finite cells and no pairwise overlap. Michael 3 retained 20 body cells with newline index 11 omitted. Michael 5 retained 21 with newline index 9 omitted. Neither included annotation glyphs. At the nearest representable positions just left of the join, at the join, and just right, the existing half-open hit test returned `[5, 6, 6]` and `[6, 7, 7]`, respectively. Offline 1280 × 720 projection through the existing transform repeated those decisions. Offsetting either observed next x by `±0.125` failed the exact truncation check. The corrections are approximately `0.167` and `0.333` physical pixels at 720p. No experimental outlines were shown, and physical glyph alignment remains pending. The numerical check supports the interaction boundary without making a claim about ink bounds.

### Contract for C2 review

The evidence supports a narrowly scoped C2 implementation for the two qualified source forms, subject to authorization and an isolated visual check. Use the following acceptance rules.

1. Build the run plan from the exact prepared source structure, including authored lines, ruby token and payload, verified base span and ordered body ranges. Require the qualified parser entry, exact-start or verified in-buffer separator as applicable, matching textbox effective source, same bound object and current source bytes. Preserve occurrence identity through reporting.
2. Classify each run by the validated caller chain and saved frame identity. Use only the observed role paths above. Match the resulting roles and exact run texts to the source plan in draw order within one parser invocation. Use the source ranges and slot position for repeated substrings and annotation/body text coincidences. An unclassified caller, mismatch, missing or extra run, partial reveal, ambiguous role, invalid span or invalid source entry rejects the frame. Count only body glyphs, require one measured advance per decoded code point, and retain the existing sentinel, transform, metric and cross-frame consistency checks.
3. Accumulate from each segment’s actual native origin with its unmodified measured advances. Only at the verified ruby split on the same authored line, require the matching body routes, equal y and height, and `next.x == previous.x + trunc(sum(previous.advances))` on the qualified accumulation path. If the raw last right edge exceeds `next.x`, require the overlap to equal the fractional remainder of the measured segment width and `last.left < next.x`. Set only `last.right = next.x`. Exact abutments need no clipping. Reject unexplained overlaps, inconsistent joins and invalid widths. Preserve gaps outside the qualified join and retain raw metrics independently of the corrected interaction cells. Require finite positive, pairwise nonoverlapping cells and exact decoded index order with newline gaps.
4. Regress both measured fractional joins, exact abutment, gap preservation, off-by-subpixel origin, nonpositive clipped width, and the three hit-test positions around each seam. Cover conflicting complete draws, missing, extra and reordered runs, the unsupported early return, text coincidences with swapped roles, repeated substrings, mismatched source or separator, and stale results after advance, close, reset or detach. Require visual checks on the two qualified pages before claiming physical alignment.

Reproduce with the same exact-byte, bounded replay above and the extra frame checks in this section. Hold Michael 3 and 5 fully revealed for seven seconds each and dismiss the last page. Record complete runs only after role qualification, compare the measured joins with the integer accumulator, and apply the boundary rule to a separate interaction-cell copy for numerical hit tests. The probe detached without a crash, the temporary files were removed and the game remained responsive. All 23 Python and 29 Node regression tests passed. This checkpoint changes documentation only.
