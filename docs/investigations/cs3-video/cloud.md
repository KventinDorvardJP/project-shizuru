# Sen3 PS5 cloud OCR comparison

**[Issue #64](https://github.com/KventinDorvardJP/project-shizuru/issues/64) · 2026-12-17 · Research only**

**Luna is the best candidate for a selective retry.** Luna and Terra both resolved the same 17 of 19 Japanese displays and their installed English on every pass. Luna had the lowest median latency and cost. Terra had two fewer raw character edits across four passes. Nano had the lowest p95. This one clip gives little basis for ranking small differences.

Keep local OCR first. It already returned 16 pages with some positions at a warm median of 156 ms after full reveal. Cloud transcription added one recoverable page, supplied no glyph coordinates and took longer even when measuring only the request. A new trial would need separate authorization for any external images. Production and the #63 work are unchanged.

## Measurements

All 304 requests completed successfully without retries. Each model received the same 19 crops four times. The table uses 76 complete requests and 1,804 reference code points per model. A database hit requires both the exact Japanese source and the paired English span and text. The final two columns are independent of presentation time.

| API model | Median ms | p95 ms | Maximum ms | Edits | Character accuracy | Exact pages / 76 | Database hits / 76 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| gpt-6-luna | 819 | 1,222 | 2,878 | 22 | 98.78% | 61 | 68 (89.47%) |
| gpt-6.1-terra | 2,093 | 3,706 | 4,032 | 20 | 98.89% | 62 | 68 (89.47%) |
| gpt-5.4-nano | 925 | 1,181 | 1,359 | 65 | 96.40% | 38 | 61 (80.26%) |
| gpt-5.4-mini | 967 | 1,458 | 1,656 | 63 | 96.51% | 42 | 63 (82.89%) |

| Model | First pass exact / 19 | First pass resolved / 19 | Resolved on all four passes / 19 | Resolved outside detector development / 56 | Conservative / inferred / withheld |
| --- | ---: | ---: | ---: | ---: | ---: |
| Luna | 15 | 17 | 17 | 48 | 32 / 36 / 8 |
| Terra | 15 | 17 | 17 | 48 | 32 / 36 / 8 |
| nano | 11 | 14 | 14 | 41 | 28 / 33 / 15 |
| mini | 10 | 15 | 14 | 43 | 28 / 35 / 13 |

Japanese and English success counts agreed on every call. There were zero observed wrong returns. Nine of the 17 distinct resolved displays rely on matching page order in multi-page commands. Only 14 distinct displays were outside the earlier detector development intervals. Raw output changed between passes on 4, 4, 13 and 12 displays respectively. Spacing, punctuation and character substitutions all count. None reproduced the exact two-space reference indentation on display 19.

### What the extra match buys

- Displays 8 and 14 were always withheld. Every model read display 8 exactly in all four passes. Luna also read the common short reply on display 14 exactly four times. Neither transcription identifies a unique acceptable page under the [original safeguards](README.md#why-three-displays-were-withheld). Retrying clear ambiguity offers little benefit.
- Display 17 had lost terminal punctuation locally. All 16 cloud attempts allowed the matcher to recover the correct installed page. Terra copied the body exactly four times. Luna differed in punctuation or spacing all four times. Recovering the original from the installed source matters.
- **Modeled timing only.** Compare each request duration with the remaining interval from the saved first local submission to the earlier of panel invalidation or annotated end. Correct pairs fitting this interval numbered 64/76 for Luna, 34/76 for Terra, 57/76 for nano and 59/76 for mini. This optimistic comparison ignores queuing, encoding, matching, rechecking and display. It does not replay actual cloud responses through a live tracker.
- On display 17 specifically, the recorded local abstention took another 167 ms of the 2,264 ms window. Adding Luna's four measured requests of 723–1,270 ms individually still leaves at least 826 ms before that boundary. This is one case. If cloud use is authorized again, test a tightly scoped retry for incomplete OCR on a stable page, keep ambiguity rejection and recheck the current panel before using any result.

## Expenditure

I checked 304 distinct completed response IDs and the 304 local request markers. The run spanned 13:18:30–13:25:23 UTC, including a pause after the first four calls. The total for **32,304 measured input and 6,789 measured output tokens was USD 0.03563005 at standard rates**.

| Model | Input | Output | USD for 76 calls | USD per 1,000 similar calls, extrapolated |
| --- | ---: | ---: | ---: | ---: |
| Luna | 8,076 | 1,685 | 0.00165010 | 0.0217 |
| Terra | 8,076 | 1,688 | 0.01651600 | 0.2173 |
| nano | 8,076 | 1,717 | 0.00376145 | 0.0495 |
| mini | 8,076 | 1,699 | 0.01370250 | 0.1803 |

The API did not return a per-request dollar charge. Its billing field identified the payer. The project key received HTTP 403 on a read-only [Costs API](https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/costs) request for the test window. The figures above are the metered token quantities at published standard rates. They exclude any account-specific pricing or credits. The actual account debit remains unverified.

I checked the standard prices on 2026-12-17. Per million input / output tokens they were [$0.10 / $0.50 for Luna](https://developers.openai.com/api/docs/models/gpt-6-luna), [$1 / $5 for Terra](https://developers.openai.com/api/docs/models/gpt-6.1-terra), [$0.20 / $1.25 for nano](https://developers.openai.com/api/docs/models/gpt-5.4-nano) and [$0.75 / $4.50 for mini](https://developers.openai.com/api/docs/models/gpt-5.4-mini). The image tokens are already included in input. No cache read, cache write or reasoning tokens were reported. All responses confirmed the requested models, effort `none`, standard tier and `store=false`. The GPT-5.4 snapshots were dated 2026-03-17. Luna and Terra returned the requested names without a dated suffix.

## Test design

The [owner amendment](https://github.com/KventinDorvardJP/project-shizuru/issues/64#issuecomment-7807156826) allowed this specific OpenAI API comparison after the [local investigation](README.md) at `8f1ac19fc091b61ad0dfb25058db073160708d0f`. [Four passes](https://github.com/KventinDorvardJP/project-shizuru/issues/64#issuecomment-7807199094) balance the request order and improve the latency sample. All 19 first-submission PNGs matched re-encoding those exact PS5 video crops byte for byte. These are the same inputs as the [paired local rescans](README.md#same-crop-comparison), including the difficult pages. No PC or notebook images were included.

[Acquisition](cloud.py) sent one small unmodified dialogue crop per synchronous Responses API call, with the same literal transcription prompt, original image detail, 192 output token limit, no tools, `reasoning.effort=none`, standard service and `store=false`. Only image and prompt supplied task content. The key was read by the existing #56 parser and used only in the HTTPS authorization header. No manual text, installed resources, answers, neighboring frames or game state went into the request. Disabling response storage does not establish zero provider retention.

One serial client rotated all four models through all four positions on each crop. Four initial requests verified the settings. The remaining 300 used a second invocation. All calls count, including the first. Connections were established before timing and reused when available. Latency measures the interval from starting the HTTP request to reading the complete response body, including upload and network delay. It excludes setup, image encoding, JSON parsing, local matching, any frame or capture delay and display. Nearest-rank p95 is observation 73 of 76 in sorted order. This is one client, connection path and test period. A repeat uses the same image, so there are only 19 distinct displays.

[Scoring](cloud_score.py) uses exact response text including punctuation, spaces and LF. Character accuracy is one minus total unit-cost Unicode edit distance divided by 451 reference code points per pass. No trimming, normalization or best-of-four selection. The [original private annotations](README.md#what-counts-as-correct) and installed reference remain fixed. One indentation in the labels uses the installed encoding of a visual gap. Exact page accuracy is therefore sensitive to layout conventions. We checked Japanese source identity and paired official English independently of raw OCR quality. Withholding ambiguous matches is expected.

Kagari cross-checked the metrics using the earlier [#55 edit function](../rewrite-memory/compare.py), independent quantile and integer cost calculations, and direct reading of paired Steam command bytes from the #17 census. Each verified source had to reproduce the visual Japanese and the selected English span and text digest. This checks the installed source. There is still no English PS5 reference or independent console execution identity.

## Reproduction

Use the [original installation, indexes and annotations](README.md#reproduction) from the repository root. The private inputs are the original `.local/i64/ps-cascade.json`, `.local/i64/console/truth.json` and the corresponding first-job PNGs. To reconstruct the PNGs, take the first job with `full <= frame < end` for each display. Use the BGR frame from `replay.frames` and its recorded `(x, y, w, h)` rectangle. Save `cv2.imencode(".png", frame[y:y+h, x:x+w])[1].tobytes()` unchanged as `.local/i64/console/job{frame}.png`. Acquisition checks the aggregate digest before any request.

The following commands are offline. The scorer requires the retained private receipts. The optional `--passes 1` restricts it to the first pass.

~~~powershell
$env:PYTHONPATH = (Get-Location).Path
$probe = 'docs/investigations/cs3-video'
$game = 'C:/Program Files (x86)/Steam/steamapps/common/The Legend of Heroes Trails of Cold Steel III'
.\.venv\Scripts\python.exe -B "$probe/cloud.py"
.\.venv\Scripts\python.exe -B "$probe/cloud_score.py" $game .local/i42/reading.json.gz .local/i17-index-complete.json.gz
.\.venv\Scripts\python.exe -B -m unittest discover -s $probe -p test_cloud.py
~~~

The paid runs appended `--send 4` and then `--send 300` to the first command. That option authorizes up to the given number of new calls from the fixed schedule using the root `.env` assignment for `OPENAI_API_KEY`. A completed slot is verified and skipped. A start marker without a receipt stops the run to prevent accidental duplicate spending. The [synthetic tests](test_cloud.py) exercise order, request restrictions, response validation, duplicate prevention, rates, quantiles, ambiguity and timing. Never publish the private inputs or receipts. A new paid run requires separate authorization.
