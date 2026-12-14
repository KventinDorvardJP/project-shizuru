# CS3 source text and native glyphs

**Start with the [consolidated implementation recommendation](implementation-recommendation.md).** It gives the acceptance rule for native positioning, the OCR handoff, the diagnostic recording contract and the remaining release questions. The [game-window pixel experiment](pixel-results.md) validates nine characters of one native row against the rendered image.

The [failure specimen study](failure-specimens.md) gives a proposed recording strategy for ordinary gameplay and reports what could be recovered offline from original parser and glyph data. The [second round](round-two.md) covers cheaper source anchors, false matches in partial text and ambiguous ruby origins. [Continuation notes](CONTINUE.md) locate the private evidence and reproduction commands.

Research for [issue #10](https://github.com/KventinDorvardJP/project-shizuru/issues/10) began on 2026-12-06 at `80857e5f34bf078fba12c75e3753e7334967c317`, verified against remote main. The local Steam manifest identifies app 991270, build 16668702. The Japanese AMD64 executable reports version 1.0.7 and hashes to `d9016f20dc5b7edee40c1e8128d8badc0103491296b343984d687e2317411f53`. Addresses in this report are relative to that image. The offline tools were CPython 3.12.10 and MSVC 14.44 DUMPBIN on Windows x64.

**Result.** On a freshly prepared two-line dialogue page that Shizuru's source gate rejected, the native parser exposed the source span and draw position for **28/28 body characters**. The active font independently confirmed every character. A cheaper, once-per-run source cursor recovered one of those two rows and both rows of a separate 27-character textbox. A six-line surface also exposed a concrete mismatch between the renderer and Shizuru's decoder. [Native evidence and reproduction](native-path.md)

## What the gameplay logs measured

Three completed full logs from December 5 reproduce the issue's totals. Each header records Shizuru `555d73c1284d3db53772bd35053c1540dc0727eb`. Each contains one capture session for the executable above. Count occurrences by session and page ID. Other local logs include smoke tests and different sessions.

| Local start time | SHA-256 of original log | Observed | Sampled and dismissal-bound | Failed |
| --- | --- | ---: | ---: | ---: |
| 09:54:11 | `2398f63202b2a7ad2ea131e0a04879211204175d1edfd8529e656f7714637b6e` | 62 | 45 | 17 |
| 10:00:57 | `2c8d02c65c9a08f4a5c38ad2af52647847eeafc764178373a0409aa52aaf91f5` | 65 | 51 | 14 |
| 10:06:58 | `0d3c8b80bbd6344f0b08243b54d65b1d316be89892c74d613e4cbf0d3e535219` | 399 | 210 | 189 |

All 220 individual failure records have zero visits. The detailed messages give 188 outside the ordinary geometry path, 28 rejected for capture-only controls, and four rejected for the `#M_A` rule. Four already had a dismissal binding at the time of that result. These are decisions made before collecting geometry. The logs supply no drawn glyphs for any of the 220. Geometry on those pages is **inconclusive**.

There are 219 distinct failed body strings. The longest decoded line occupies 69 UTF-8 bytes, within the sampler's 96-byte per-run limit if the native run equals that line. In 83 occurrences the *already decoded and emitted* body still contains a literal hash. Examples of the adjoining ASCII forms include `#P`, `#1C` and `#5S`. This identifies a second correspondence question. If the renderer consumes a token that the capture stream still exposes, a complete set of drawn body glyphs can still have fewer characters than the public text. The presence of a hash alone does not establish which bytes the renderer consumed. The other 137 occurrences have no such hash in their emitted text.

To reproduce locally, parse the three fingerprinted files in `.local/logs` as UTF-8 JSON Lines. Read `session-summary`, count distinct `(session_id, page_id)` in `geometry-failure`, group the latter by `detail`, `visits` and `dismissal_bound`, and test for U+0023 in each failure's `text`. Raw text and source assets stay local. [Logger](../../../overlay/diagnostic-log.cjs) · [Eligibility and binding](../../../shizuru/engines/phyre/sen3/sen3_active.js)

## Which rejected pages are worth a replay

An offline audit searched 364 Japanese scenario and 96 talk files for three candidate starts observed in compiled scripts. These occur immediately after `02 03`, after `22 ff ff`, or after `24`, a two-byte field and four zero bytes. The audit scanned to `02`, skipping complete binary operands, and ran the real Shizuru decoder with the candidate entry form. Both the *entire* emitted body and the detailed pre-sampling gate had to match the log. The decoder and gate files are identical between the log revision and the research baseline. This bounded search covers only some script record formats. Each match identifies a candidate on disk. Runtime identity requires live evidence.

Of 220 occurrences, 174 had a single matching candidate, 38 had multiple and eight had none. For 197 occurrences every matching candidate agreed on the following classification. The other 15 with candidates had different possible classes. A hash means source byte `23` outside a binary operand. “Other binary” excludes line breaks, the page delimiter and the four-byte voice operand.

| Features present in every matching candidate | Occurrences |
| --- | ---: |
| Voice opcode `11` and hash | 161 |
| Hash alone | 21 |
| Other binary alone | 6 |
| Other binary and hash | 4 |
| Voice and other binary | 2 |
| Voice, other binary and hash | 3 |

The 161 give a better replay target than the broad rejection label. Combining voice with markup can reject an otherwise straightforward body. An increase to the draw-visit budget cannot affect that decision.

### Conditional comparison with captured indices

The audit also predicted body characters from a smaller set of native branches. It assumes a fully rendered mode-3 pass with hash commands enabled. It handles ordinary UTF-8, binary `01` and `11`, and hash commands with zero to six decimal digits followed by one of `K k P W T C S`. The parser dispatch is at `0x302e36`. The voice path skips four argument bytes at `0x302c4c`. The K/k, P, W and T branches advance through command text. C and S can flush and clear the preceding run at `0x303ee1` and `0x304257`. The comparison predicts the concatenated body with authored line breaks. It does not predict timing, geometry, wrapping, or eligibility for a particular draw pass.

On **114** failures, all matching candidates fell within this subset and yielded one predicted body. It equaled the logged text on **62**. On **52**, the predicted body had a unique ordered placement in the logged text with gaps for retained characters. The audit established uniqueness by comparing the earliest and latest possible embedding of *every code point*. The other 106 were outside this comparison. These are offline predictions. Neither 114 nor 52 is a count of newly positioned pages.

The 52 cases explain why loosening the eligibility gate alone can still fail. Where the capture text retains markup, equating glyph ordinal with captured index can shift every following lookup. A mapping can retain the original capture and leave holes in its index space. Source-byte evidence provides a way to check that mapping even when the same character appears more than once.

Reproduce with Node 24.22.2 from the repository root. Set `$cs3Data` to the installed Japanese game's `data` directory. The script prints aggregate counts and fingerprints. The combined fingerprint of this 460-file corpus is `a64e8a4ec28edea3a28ec407a532e06376b1a40bad402f35dce0479082b8dfc0`. [Offline audit](audit.cjs)

```powershell
node docs/investigations/cs3-renderer-research/audit.cjs "$cs3Data" .local/logs/2026-12-05_09-54-11_full.log .local/logs/2026-12-05_10-00-57_full.log .local/logs/2026-12-05_10-06-58_full.log
```

## Recommendation

Retain the accepted dialogue capture, measured advances, qualified geometry and close/reset handling. For broader coverage, use the native body-buffer identity and font keys to test a source-span mapping for the *same prepared occurrence*. The fresh rejected page shows this works beyond today's gate. The 52 offline predictions with retained markup are a different, higher-value next test: can every drawn character be mapped to the right captured index even when the full strings differ? Several surfaces share the renderer, so that comparison also needs the typed textbox and its current effective source.

The per-character observation is a research reference. The cheaper per-run check is viable for verified contiguous delimiter flushes. Its failure on one row with fully recoverable geometry argues for retaining a source-span fallback. A repeated substring, inserted symbol, missing-font fallback or same-text ruby annotation is a useful discriminating test. Measure agreement and sampling cost before choosing a production strategy. Positive visibility, automatic wrapping, fractional segment joins outside the qualified ruby case, and ownership across page replacement remain separate questions. A trial on another executable would need its own font, parser and object-layout evidence.

**Validation.** The three-log audit reproduced the counts above. Both live probe modes completed, detached, and left the same CS3 process responding. All 31 existing Python tests and 56 Node tests passed. The changes are confined to the investigation directory.
