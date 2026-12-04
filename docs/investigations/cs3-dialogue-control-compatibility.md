# CS3 dialogue controls and native geometry

On 2026-12-04, [issue #7](https://github.com/KventinDorvardJP/project-shizuru/issues/7) investigated Jessica’s second page and Michael’s three rejected pages from the owner’s 720p, DPI 120 replay. Jessica’s ordinary first page is the comparison. The starting revision was [`f3bcd673714a16a59c1922f49ec4ff9f3b702334`](https://github.com/KventinDorvardJP/project-shizuru/commit/f3bcd673714a16a59c1922f49ec4ff9f3b702334). The Japanese Steam executable was build 16668702, version 1.0.7, with verified SHA-256 `d9016f20dc5b7edee40c1e8128d8badc0103491296b343984d687e2317411f53`. The diagnostic used Windows x64, CPython 3.12.10, Frida 17.30.1 and QuickJS. Production eligibility is unchanged.

**Result.** Jessica’s exact `#E_2#M_A#B_0` page produced 18 native cells after confirming the parser and textbox started at its preceding `0x03` separator. Michael’s visually plain page passed that identity check and provided two complete body lines, with a single different character advance that the current sampler rejects. The two ruby pages split their body lines and drew annotations separately. They failed the existing full-line correspondence check. The probe verified native metrics and dismissal but did not draw or independently validate on-screen outlines for these pages.

Checkpoint B later added measured advances for Michael’s verified plain page. The [C1 ruby follow-up](cs3-ruby-segmented-body.md) used that support to identify both ruby base spans and reconstruct body-only candidates, with a measured overlap at each ruby split.

## Exact controls and rejection

The four exact decoded bodies locate records in the installed Japanese `data/scripts/talk/dat` files. The table gives hexadecimal file offsets and decimal byte offsets within each page. Page bodies exclude the `0x02` boundary. The compiled sequence between these adjacent pages is `02 03`. Both are zero-argument page delimiters to Shizuru, and the second delimiter separates the prior page from the next start. `0x01` is the zero-argument authored newline. The inspected page ranges contain no other binary opcodes or binary parameters. In particular, the text before each visually plain Japanese body is printable ASCII command syntax.

| Page in owner replay | Local file and start | Inline tokens and byte offsets | Binary newline and end | First production rejection |
| --- | --- | --- | --- | --- |
| Jessica 1, ordinary control | `tk_zessica.dat`, `0x3f7b` | `0: #k` (2 bytes) | `35, 69: 01`, `103: 02` | None. The sole leading `#k` matches the decoder’s special case. |
| Jessica 2 | `tk_zessica.dat`, `0x3fe4` | `0: #E_2`, `4: #M_A`, `8: #B_0` (4 bytes each) | `42: 01`, `67: 02` | Removing `#M_A` after ordinary cleanup sets `removedMaPrefix` and the explicit `geometryDetail`. That detail takes precedence over the generic ordinary check. |
| Michael 3, ruby | `tk_michael.dat`, `0x7470` | `0: #k` (2 bytes), `20: #6Rオリヴァルト殿下#` (28 bytes) | `63: 01`, `91: 02` | Removing the ruby token makes raw text differ even from `"#k" + body`. |
| Michael 4, visually plain | `tk_michael.dat`, `0x74cd` | `0: #E_0`, `4: #M_0`, `8: #B_0` (4 bytes each) | `45: 01`, `85: 02` | Removing the three leading tags makes raw text differ from both `body` and `"#k" + body`. |
| Michael 5, ruby | `tk_michael.dat`, `0x7524` | `0: #E_6`, `4: #M_0`, `8: #B_0` (4 bytes each), `33: #4Rオーダー#` (16 bytes) | `55: 01`, `92: 02` | Both cleanup of the leading tags and cleanup of the ruby token make raw text differ from the ordinary forms. |

The lowercase `#k` takes no inline parameter. The `_` tags carry a one-byte ASCII value (`2`, `A`, `0` on Jessica 2, `0`, `0`, `0` on Michael 4, and `6`, `0`, `0` on Michael 5). The ruby tokens carry the one-byte decimal values `6` and `4` and UTF-8 payloads of 24 and 12 bytes, respectively. The source counts and byte lengths alone do not establish the indexing unit or the base-span rule.

The binary scan’s `ordinary` flag stays true on all four records. `decodePages` combines it with `!removedMaPrefix && (text === body || text === "#k" + body)`. Jessica also fails the raw/cleaned equality test because of the other two tags. The three Michael pages have no special detail, so `createActiveSampler.showPage` reports `page uses controls outside the ordinary geometry path`. Jessica reports `renderer correspondence for #M_A pages is unverified`. These decisions precede geometry collection. A zero in the immediate report describes that report. The non-geometry branch can still schedule a bounded attempt to bind the textbox for dismissal. [Decoder](https://github.com/KventinDorvardJP/project-shizuru/blob/f3bcd673714a16a59c1922f49ec4ff9f3b702334/shizuru/sen3.js#L12-L78) · [Active sampler](https://github.com/KventinDorvardJP/project-shizuru/blob/f3bcd673714a16a59c1922f49ec4ff9f3b702334/shizuru/sen3_active.js#L144-L215)

The pinned Agent parser also maps `0x01` to a newline and separates pages at `0x02` or `0x03`. Its cleanup explicitly calls the `#[0-9]+R…#` pattern furigana. It removes the other observed tokens via broad hash-word and underscore patterns. This demonstrates that Agent omits them from captured text. It supplies no independent semantics for the three prefix families or their particular values. [Pinned Agent parser and cleanup](https://github.com/KventinDorvardJP/agent-scripts/blob/e65473c7b616749924aa0a9af0bcaeb244f35361/PC_Steam_Sen_no_Kiseki_III.js#L663-L762)

## Live method

The temporary Frida host read the installed script records locally to build five exact byte expectations. It retained the production decoder, preparation and display hooks, captured occurrence IDs and dismissal binding. Only after a known page was displayed did it compare that captured page’s byte interval and boundary with the local expectation, at most 129 bytes. It let the exact recorded form into the isolated test of the existing sampler and kept the existing per-page line constraints. Other pages could retire a sample and supplied no diagnostic text or geometry. The initial sandbox attach failed before instrumentation. The three live attachments succeeded through the approved host invocation.

The probe used the existing body parser at RVA `0x301b20` and caller return `0x3019c5`. It required the effective cursor to equal the captured page start on the same parser thread and invocation. The existing textbox object checks used the vtable, draw flags and source range. Body draws used `0x29d8b6` and the two existing return-address filters (`0x29e9e3`, `0x305ddd`). The unchanged acceptance checks required each decoded line exactly once, in order, in one parser invocation. They checked the glyph-count sentinel, null transform, fixed positive advances, consistency across complete draws inside each sampling window, and cross-line origins and metrics before the existing `map_page` produced cells. The probe never emitted experimental cells to the normal overlay. [Prior native evidence](cs3-native-character-positioning.md#automatic-association-issue-5)

The host logged the original decoder verdict and the isolated test result by occurrence. On a rejected frame, it recorded the order of qualifying draw segments and took a bounded metric sample where a segment could be linked to the expected text or annotation. Those observations did not enter the correspondence decision. Sampling kept the existing five-window limit, at most 128 draw visits or 400 ms per window, with inter-window delays of 0, 300, 700, 1,400 and 2,300 ms. Each attachment had a 180-second host deadline. Only occurrences of the five named pages could schedule draw windows. The game data was read-only.

## First live pass with the existing source check

The replay reproduced all four exact compiled byte sequences, including their terminating `0x02`, in the prepared process buffers. All four original geometry rejections agreed with the inventory. The probe then admitted each exact form for sampling and retained the sampler’s exact `RSI === page.start` test and existing dismissal checks.

| Page | Draw visits | Qualified parser frames | Native result |
| --- | ---: | ---: | --- |
| Jessica 1 | 384 | 47 | 11 complete matching frames in the third window, 33 cells, dismissal bound. Line origins `(569, 75)`, `(569, 121)`, `(569, 167)`. Height `42` and advance `32.375` on each line. |
| Jessica 2 | 640 | 0 | 76 body parser frames reached the first display callback and failed association. No runs and no dismissal binding. |
| Michael 3 | 640 | 58 | Dismissal bound. Separate main-text and ruby runs failed the ordered full-line check. No cells. |
| Michael 4 | 640 | 0 | 77 body parser frames reached the first display callback and failed association. No runs and no dismissal binding. |
| Michael 5 | 640 | 0 | 61 body parser frames reached the first display callback and failed association. No runs and no dismissal binding. |

Each rejected page exhausted five 128-visit windows in about 5.7–6.0 seconds. The ordinary result took about 1.8 seconds and rejected partially revealed frames. A repeat ordinary occurrence also returned 33 bound cells in 384 visits. Its x origin was `560` and the other metrics were identical. The first attachment unloaded on its deadline and reported an application-requested detach with no crash.

Michael 3’s fully revealed draw had four qualifying runs in order. The first main-text segment (`フッ、あの方`) started at `(1001, 85)`, then the separate `オリヴァルト殿下` annotation drew, then the continuation `もタダでは` started at `(1195, 85)`. Both main-text segments had height `42` and advance `32.375`. The exact line differs from its first segment, so the unchanged checker rejected the frame at that segment. Independently, `readFixedRun` rejected the ruby run and the complete second body line `転ばんというか……` for lacking a uniform positive advance. The latter failure belongs to this observed line and cannot be attributed to ruby in isolation. The probe produced no cells for either the annotation or the main text of this page.

## Second live pass with verified separator identity

The three unassociated pages all had a preceding `0x03` inside the same prepared decoder buffer. The probe tested that one byte as an alternate entry for those exact pages. It required the first qualified display callback’s `RSI` **and** the verified textbox’s effective source (`source + offset`) to equal `page.start - 1`. The existing vtable, flags, body callers and same-object binding still applied. The page body and its boundary still had to match the exact inspected bytes. At all three pages both pointers were at `-1`; on the ordinary Jessica page and Michael 3 they were at `0`. The original `RSI === page.start` check therefore explains the first pass’s association misses on this replay, independently of the decoder’s formatting rejection. This isolated condition retained the original ordered body and metric checks.

| Page | Visits and time from display | Native result after probing the measured source entry |
| --- | --- | --- |
| Jessica 1 | 384, 1.83 s | 33 cells, bound, ordinary control. Origins `(539, 75)`, `(539, 121)`, `(539, 167)`. |
| Jessica 2 | 256, 0.89 s | 18 cells from two ordered exact runs, 10 and 8 characters. The second window had 11 complete matching frames. Origins `(552, 75)` and `(552, 121)`, height `42`, advance `32.375`. The authored newline at decoded index `10` has no cell. Bound, then `native-close` for that occurrence with no replacement page. |
| Michael 3 | 640, 5.74 s | Bound at page start, with the same four-run sequence and fixed-advance failures. No cells. |
| Michael 4 | 135, 0.66 s | Bound. `readFixedRun` received an in-order exact body line and stopped on `run does not have a positive fixed advance`. No cells. |
| Michael 5 | 640, 5.69 s | Bound. Four qualifying runs in the fully revealed frame. The first segment differs from the full authored line. No cells. The bound occurrence later invalidated with `native-close`. |

Michael 5’s run order was `政府からの要請`, `オーダー`, `──`, then `見事に果たしてもらうぞ。`. The first main-text segment failed the fixed-advance check in the diagnostic. The annotation had origin `(713, 70)`, height `21` and advance `16.1875`. The following `──` had origin `(777, 85)`, height `42` and advance `34.125`. The second line had origin `(550, 131)`, height `42` and advance `32.375`. The smaller, elevated annotation and separate body segments are direct evidence of a geometry-affecting format. They do not establish the base-span rule. The probe left the body segments separate and assigned no cell to any ruby character.

## Focused metric pass on Michael 4

The final attachment admitted Michael 4 alone. It logged the advance vector that `readFixedRun` already computes immediately before enforcing uniformity. The observer could continue to the second line after the first run rejected the frame. No rejected frame could become a candidate, and the probe produced no cells. Both exact full lines appeared in order in 42 completed parser frames across windows three to five. The 640 visits took 6.03 seconds from display. Both native source pointers were again at `-1`, with dismissal binding established.

| Body run | Origin | Height | Native advances in decoded order |
| --- | --- | ---: | --- |
| `何はともあれ、君たちの` | `(971, 75)` | `42` | `33.25` for `何`, then `32.375` for the other 10 characters. |
| `成果には期待させてもらう。` | `(971, 121)` | `42` | `32.375` for all 13 characters. |

All 42 complete observations had identical widths and origins. The first character’s advance is `0.875` native units larger. The existing fixed-width contract rejects the line on that difference. The stable, positive per-character values support a candidate reconstruction from this body path. Their physical alignment remains unverified, and the replay did not isolate the cause of the different advance. A later occurrence with the same decoded Michael 4 text had a 75-byte body and was marked ordinary by the production decoder. The probe excluded it because the recorded rejected form has an 85-byte body. Each attachment unloaded and detached at the deadline or explicit stop. The game remained responsive, and the temporary files were removed.

## Compatibility and proposed contract

| Control or form | Evidence and confidence | Compatibility on this replay |
| --- | --- | --- |
| `0x01` | Authored line break. The ordinary and Jessica 2 runs preserve it through their ordered line origins. High confidence that it affects layout and takes no glyph cell. | Supported within the existing authored multiline path. |
| `0x02` and `0x03` | Structural page delimiters. The three later pages shared a verified `0x03` source entry immediately before their decoded start. High confidence for these occurrences. | The observed separator needs explicit identity handling alongside the exact-start case. |
| Leading `#k` | Omitted from the sampled ordinary body. It is accepted on Jessica 1. The specific native purpose remains unknown. | Compatible for the ordinary tested form. Michael 3 also has a separate ruby token. |
| Jessica 2’s `#E_2#M_A#B_0` | High confidence that this exact combination leaves two complete render runs corresponding to the cleaned text. No individual tag was varied, so text-only or presentation-only semantics for any one tag remain unknown. | Compatible with native cell reconstruction and dismissal on this page after verified separator binding. Physical outline alignment for this page remains unverified. |
| Michael 4’s `#E_0#M_0#B_0` | The exact two body lines had stable metrics in 42 fully revealed frames. Only `何` differed from the common advance. The effect of individual tags on those widths remains unknown. | Incompatible with the current fixed-advance contract. Reconstruction from measured per-character advances is plausible on this page, pending visual validation. |
| `#6R…#`, `#4R…#` | The pinned decoder labels these furigana. Both native draws insert a distinct annotation and split the main line. The sample for Michael 5 also shows a smaller, elevated run. High confidence that these forms affect native run structure and geometry. | Incompatible with one complete run per authored line. An association change alone cannot resolve them. |

A separate owner-approved implementation could start with the verified Jessica combination and the separator identity case. Require the actual separator inside the same prepared buffer, qualified parser and effective textbox source agreement, a bound occurrence, complete exact decoded lines, the existing glyph and metric checks, and close/reset invalidation. Include rejection cases for mismatched separators, neighboring page starts, stray controls, segmented runs and nonuniform metrics. Compare diagnostic outlines with the live Jessica page at a qualified viewport before treating the physical alignment as verified. A token allowlist by itself cannot pass the existing identity check on this occurrence. The decoder already produces the correct text for all four pages, so the reported evidence does not require further text cleanup.

Michael 4 warrants a separate, narrowly defined comparison of the existing per-glyph advances with visible glyph placement on that same fully revealed page. This would test whether the stable metrics support an accurate per-character-advance contract. The ruby samples justify retaining their rejection. Any later ruby task would need a bounded experiment identifying the annotation run and main-text span without counting annotation glyphs as main-text characters. Positive native visibility and behavior with other tag combinations, wraps, viewports and builds remain open.

## Reproduction and regression checks

1. Use the fingerprinted Japanese Steam executable and the local script offsets above. Open fresh dialogue at the 4/23 field exercise camp, reveal each page fully with auto-advance off, and keep it visible for at least seven seconds. Replay Jessica’s two pages first, then Michael’s three pages. Dismiss the final page of each conversation and record the associated close event.
2. For the original gate, run `.\.venv\Scripts\python.exe -m shizuru --native-positioning` from the baseline. Compare the page IDs, the explicit `#M_A` rejection for Jessica and the ordinary-path rejection for all three Michael pages. Exit that session before the isolated probe.
3. Assemble the baseline `sen3_sample.js`, `sen3_active.js`, and `sen3.js` as `positioning_source()` does. In a temporary diagnostic host, limit admission to exact displayed-page byte matches at the table offsets, including each boundary, and log the original decoder verdict. Keep the existing source equality and full-run checks for the first pass. For the second pass, record the delta of the first `RSI` and bound textbox effective source from `page.start`. Accept delta `-1` only for a verified `0x03` before a known page start and only if both native pointers agree and the textbox binds. Keep the existing run checker and `map_page` for any candidate. Compare draws from the same parser invocation and keep experimental results local. The report records the complete conditions and finite limits above.
4. To reproduce the metric evidence alone, admit Michael 4 and copy the vector immediately before `readFixedRun` enforces uniform advances. Retire the failing frame from candidacy and let the observer finish its bounded window. Compare vectors only across frames with both exact decoded lines in order. Stop the host and unload the probe after the target replay.

Regression checks on the unchanged production code passed all 20 Python and 24 Node tests.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
node --test tests/sen3.test.cjs tests/overlay.test.cjs
```
