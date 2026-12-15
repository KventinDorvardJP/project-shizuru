# Rewrite+ Memory · Whole-card OCR and lookup across wraps

[Issue #56](https://github.com/KventinDorvardJP/project-shizuru/issues/56) · [Research code](https://github.com/KventinDorvardJP/project-shizuru/commit/4648065723ffcfb88e79a4069a5cb5e85ffe6826) · 2026-12-15

**Lookup across a split word works when the line boundaries are correct.** The original control passed, including the paragraph stop. On the two confirmed Friend cards, Terra kept all 16 rows in order and made two character substitutions. On the card with perfect transcription it also joined two likely paragraphs. That changed one lookup suffix from 1 character to 71.

**Keep the reversible lookup method. Prefer local OCR for further work on these cards.** Terra matched the edit count of local PP-OCRv5 and took 16–37 seconds per uncached card. These results do not justify automatic cloud OCR during play. A deliberate, privately cached second reading remains feasible. Check a proposed join against local layout and stop at doubtful boundaries. A cached transcription can still be wrong.

No production change. The owner reports that moving the pointer onto the card dismisses it. This investigation did not run the game, test the cursor, establish current visibility or invoke Yomitan.

## What we measured

I started on `2e9c7d7abad2fc8987ac31b57ffb7565fab41147`, one Git ignore update after [accepted #55](https://github.com/KventinDorvardJP/project-shizuru/issues/55#issuecomment-7720926710). Windows 11 x64 build 26300, project CPython 3.12.10, pinned `siglus-ssu` 0.5.10, existing isolated OCR environment with OpenCV 5.1.0 and Pillow 13.0.0.

I used the [#55 reader](../rewrite-memory/memory_source.py) on just the two Japanese PC resources confirmed on screen there. Their BGRA bytes matched the private live reference digests and saved source pixels. Both PNGs decoded identically in all four channels. The name and body are part of the card. The separate entry number is absent. No frame, game path, reference text, label, neighboring resource or telemetry went into the OCR input.

[Before recognition](https://github.com/KventinDorvardJP/project-shizuru/issues/56#issuecomment-7721387995) I used the existing private #55 transcriptions, including the full-width space in each name. I labeled the two headings and six short completed body rows as breaks, five continuing body rows as soft wraps, and one full-width sentence ending as uncertain. These are visual judgments. The author’s break intent is known only on the new three-line Japanese fixture. Its first row ends after character two of a six-character word. An extra vertical gap precedes the third row.

[The probe](probe.py) sent one image per synchronous [Responses API](https://developers.openai.com/api/reference/resources/responses/methods/create) request. Each used original image detail, fixed transcription instructions and a [strict JSON schema](https://developers.openai.com/api/docs/guides/structured-outputs) for visible rows and their following boundaries. No tools, redirects or automatic retries. Response storage was disabled. [Explicit prompt caching](https://developers.openai.com/api/docs/guides/prompt-caching) used no breakpoints. These settings do not establish zero provider retention.

The API returned the requested `gpt-6.1-terra`, `medium`, default tier and `store: false` on all three calls. The initial sandbox attempt stopped with a permission error. The authorized network run succeeded on the fixture first and then on each card once.

| Image | PNG pixels | Bytes | Request ms | Input tokens | Output tokens | Of which reasoning | Estimated USD | First separate-process hit ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original control | 292 × 160 | 9,549 | 6,244.68 | 276 | 140 | 82 | 0.000976 | 19.62 |
| `f0011` | 504 × 262 | 85,710 | 36,845.47 | 388 | 1,618 | 1,338 | 0.008478 | 12.13 |
| `f0020` | 504 × 182 | 52,101 | 16,191.91 | 331 | 560 | 390 | 0.003131 | 16.78 |

The timer covers the backend send through reading the response, including local credential loading and connection setup. Cache timing starts with the PNG already in memory and includes building the key, reading, checking and parsing the entry. Neither includes interpreter startup or source acquisition. These are individual observations. No distribution or repeatability claim.

**Estimated total USD 0.012585** for 995 input and 2,318 output tokens, including 1,810 reasoning tokens. [Terra standard rates](https://developers.openai.com/api/docs/models/gpt-6.1-terra) were USD 1 per million input and USD 5 per million output on the test date. The probe recorded zero cached and written input tokens, treating an absent write count as zero. The two cards account for USD 0.011609. No credits assumed or billing statement inspected.

## Reading and lookup evidence

[Lookup and scoring](lookup.py) retain every code point. The raw comparison separates visible rows with LF. The reconstructed comparison inserts LF at breaks and uncertain boundaries, joins soft wraps without a separator and adds nothing at the end. The lookup itself keeps separate strings so a suffix cannot cross an admitted stop. All edit counts use unit-cost code-point distance with the [#55 tie order](../rewrite-memory/compare.py). No whitespace removal, normalization or spelling fixes in these scores.

| Case | Exact rows | Characters including spaces | Raw edits | Reconstructed edits | Reference length raw → reconstructed |
| --- | ---: | ---: | --- | --- | ---: |
| Control | 3/3 | 27 | 0 | 0 | 29 → 28 |
| `f0011` | 8/10 | 231 | 2 substitutions | 2 substitutions | 240 → 238 |
| `f0020` | 6/6 | 136 | 0 | 1 missing separator | 141 → 138 |

No visible character insertions or deletions. Both names, all punctuation and kana matched. On `f0011`, the first character of body row 1 and character 12 of body row 3 were different kanji. I checked the source at both positions. The private reference and both retained local recognizers agreed there. The uncertain boundary follows body row 3. Terra labeled it a break, which also stops the suffix. It remains unresolved.

The automatic join score requires two adjacent, exact rows uniquely paired across all longest common row subsequences. It compared both control boundaries and 10 of 14 card boundaries. Four `f0011` boundaries touched the two changed rows. I checked those positions separately against the image, row order, unchanged lengths and isolated substitutions. This added three comparable boundaries and left the one uncertainty. Across the 13 known card labels, all five soft wraps continued, seven breaks stopped and one break was joined. No missed joins. Terra returned no uncertain labels.

All positions below are zero-based. The heading is row 0 on the cards. A position identifies a Unicode code point. The check is a dictionary input string, without a dictionary response.

- **Control.** From (0, 8) the exact 11-character suffix began with the complete split word. Its six characters map to (0, 8), (0, 9) and (1, 0–3). From (1, 8) only the last character remained. No character from row 2 entered either query.
- **Real continuation.** On `f0011` the suffix at (6, 31) included the final character on that row and all 14 on the next, exactly matching the reference.
- **Erroneous join.** On `f0020` the suffix at (2, 28) extended 70 characters into the next passage. Row 2 finishes a sentence with three empty cells. This was the only proposed soft wrap before unused slots. Withholding that join would stop the query there. This is a retrospective check on these samples.
- **Reversibility.** All 394 observed positions, including the fixture, round-tripped between row/column and segment/offset. Independently slicing the returned rows through the next stop reproduced every suffix. This verifies the mapping even where the recognized text or boundary was wrong.

## Comparison with local recognition

For this table only, I removed layout whitespace as in [#55](../rewrite-memory/README.md#matched-local-ocr). All three recognizers used the same source images, with a white backing behind transparent corners in the local whole-card trial. The local body scores used dedicated crops. Terra’s body scores came from the single whole-card response after the exact name row.

| Recognizer | Whole source edits per 365 | Body edits per 357 | Exact body rows |
| --- | ---: | --- | ---: |
| Windows Japanese OCR, #55 | 10 | 3 substitutions, 1 omission | 11/14 |
| PP-OCRv5 mobile CPU, #55 | 2 | 2 substitutions | 12/14 |
| Terra, #56 | 2 | 2 substitutions | 12/14 |

I rechecked the retained local body outputs. PP and Terra missed different characters. The prior warm body medians were 35 and 21 ms for Windows and 845 and 505 ms for PP. Those exclude a warm-up and differ in workload from the single network requests. The sample does not establish general accuracy, typical latency or automatic consensus rules.

## Can the text be placed on the image?

**Local pixel measurements support a fixed grid on these two PNGs.** Terra supplied no pixel coordinates. I inspected the source pixels and tested the following cell estimates relative to the top-left of the PNG, with right and bottom edges excluded.

| Region | Left | Top | Width × height | Check |
| --- | --- | --- | --- | --- |
| Body row `r` from 1, column `c` from 0 | `27 + 14c` | `54 + 20(r − 1)` | 14 × 20 | 32 slots per row |
| Heading, column `c` from 0 | `71 + 18c` | 18 | 18 × 20 | Five slots including a space |

Across 14 body rows, the last cell of the last row provided a blank template on each image. All 357 character slots differed from it and all 91 unused slots matched. The 156 distinct reference characters gave exactly 156 distinct BGRA patches. Every repeated character reproduced its patch. A one-pixel shift left or right still separated blanks, but split 40 or 37 character identities into multiple patterns. This is stronger evidence for the horizontal origin than blank detection alone. Both heading spaces and all eight occupied heading slots agreed with a separate flat-color check. All returned row lengths agreed.

For example, the real continuation above moves from `[461,475) × [154,174)` to `[27,41) × [174,194)`. The mapping assumes this font, spacing, origin and line segmentation. A substitution can occupy the right cell and still produce the wrong query. Neither reading order nor an image hash establishes current client placement. Other cards, scaling, visibility, hit testing and the dismissal interaction remain untested.

## Cache and failure behavior

The private cache key hashes the version and canonical request, including PNG bytes, model, prompt, schema and settings. The credential and reference are outside the key. Successful entries contain validated lines, usage, timing, a binding to the key and a checksum. A temporary file is replaced only after a complete write. The checksum detects incidental damage. The cache is local plaintext and assumes one operator. It has no concurrent request coordination or protection against a hostile local writer.

Every fresh-process repeat hit the persistent cache. I repeated each lookup 20 times with a mock that would raise on a network call. All 60 reads succeeded without calling it. The mock suite checks image, model, prompt, schema and version changes, HTTP failure, transport exceptions, refusals, incomplete output, malformed JSON, duplicate fields, inconsistent usage, invalid rows, damaged entries and failed publication. Corrupt entries stop acquisition. The cache distinguishes a structurally valid answer from a transport failure. It cannot detect a plausible misreading.

## Reproduce

Use the repository root. The [project environment](../../../README.md#rewrite-english-subtitles) includes the pinned decoder. Only offline rendering and geometry replay use the [isolated OCR environment](../../../README.md#opt-in-hybrid-ocr-trial). No OpenAI SDK installation is needed.

**Offline tests** use synthetic values and no key or game files.

```powershell
$study = 'docs/investigations/rewrite-memory-ocr'
.\.venv\Scripts\python.exe -m unittest discover -s $study -v
.\.venv\Scripts\python.exe -m unittest discover -s docs/investigations/rewrite-memory -p test_memory_source.py
.\.venv\Scripts\python.exe -m unittest tests.test_rewrite_capture tests.test_rewrite_diagnostics
```

**Private replay** requires the original local inputs. Keep the #55 name-plus-body UTF-8 files under `.local/issue55/0011.txt` and `0020.txt`. The original control at `.local/issue56/fixture.txt` has three lines of 10, 9 and 8 code points. Its image uses Meiryo 26 px at x = 16, y = 12, 49 and 116. [Preparation](prepare.py) regenerates the private PNGs and labels, verifies the reviewed image hashes and refuses to overwrite differing inputs. Exact replay needs these private sources, matching encoders, font and cache. No original or recognized text is distributed.

```powershell
git check-ignore -v -- .env .local/issue56/cache
git ls-files -- .env .local/issue56
.\.venv\Scripts\python.exe "$study/prepare.py" --g00 'C:\Games\Key\Rewrite_PLUS\g00'
.\.local\ocr-env\Scripts\python.exe "$study/prepare.py"
.\.venv\Scripts\python.exe "$study/probe.py" fixture
.\.venv\Scripts\python.exe "$study/probe.py" f0011
.\.venv\Scripts\python.exe "$study/probe.py" f0020
.\.local\ocr-env\Scripts\python.exe "$study/review.py"
```

The first Git check should list both ignore rules. The second should print nothing. These probe commands are cache-only and stop on a miss. [Review](review.py) reads all three entries offline and prints aggregate results.

**Paid acquisition used in this study.** Only the Python backend reads the repository-root `.env` assignment for `OPENAI_API_KEY`, on an explicitly enabled miss. The key goes in the HTTPS authorization header. For an authorized single acquisition, append `--send` to the relevant probe command, for example `.\.venv\Scripts\python.exe "$study/probe.py" fixture --send`. The CLI accepts only the three reviewed image hashes. Use the saved results for verification. Never publish the private folder.

## Provenance and limits

[Assignment](https://github.com/KventinDorvardJP/project-shizuru/issues/56#issuecomment-7721329918) · [Confirmation and controls](https://github.com/KventinDorvardJP/project-shizuru/issues/56#issuecomment-7721387995) · [API results](https://github.com/KventinDorvardJP/project-shizuru/issues/56#issuecomment-7721495551)

Kotarou wrote the offline lookup and scoring module and its synthetic tests. Kagari prepared the private references and source images, ran the API experiment, verified the cache and pixel evidence, reviewed the code and independently checked the scores against #55’s edit function and the retained samples. Local turn metadata confirmed the requested `gpt-6.2-sol` / `high` for Kotarou and `gpt-6.3-astra` / `max` for Kagari. The OCR model and effort came from the API responses.

The first 20 offline tests ran before paid calls. Two further tests cover cache publication failure and usage accounting. During replay I corrected a two-pixel error in the blank comparison crop by anchoring it to the measured last body row. This affected only the offline measurement. The code revision above reproduces the inputs and replays the recorded observations without new requests. The evidence supports this bounded experiment. Production adoption remains open.
