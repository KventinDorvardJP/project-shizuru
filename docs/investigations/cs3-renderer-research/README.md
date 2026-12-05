# CS3 source text and native glyphs

Research for [issue #10](https://github.com/KventinDorvardJP/project-shizuru/issues/10) began on 2026-12-06 at `80857e5f34bf078fba12c75e3753e7334967c317`, verified against remote main. The local Steam manifest identifies app 991270, build 16668702. The Japanese AMD64 executable reports version 1.0.7 and hashes to `d9016f20dc5b7edee40c1e8128d8badc0103491296b343984d687e2317411f53`. Addresses in this report are relative to that image. The offline tools were CPython 3.12.10 and MSVC 14.44 DUMPBIN on Windows x64.

## What the gameplay logs measured

Three completed full logs from December 5 reproduce the issue's totals. Each header records Shizuru `555d73c1284d3db53772bd35053c1540dc0727eb`. Each contains one capture session for the executable above. Count occurrences by session and page ID. Other local logs include smoke tests and different sessions.

| Local start time | SHA-256 of original log | Observed | Sampled and dismissal-bound | Failed |
| --- | --- | ---: | ---: | ---: |
| 09:54:11 | `2398f63202b2a7ad2ea131e0a04879211204175d1edfd8529e656f7714637b6e` | 62 | 45 | 17 |
| 10:00:57 | `2c8d02c65c9a08f4a5c38ad2af52647847eeafc764178373a0409aa52aaf91f5` | 65 | 51 | 14 |
| 10:06:58 | `0d3c8b80bbd6344f0b08243b54d65b1d316be89892c74d613e4cbf0d3e535219` | 399 | 210 | 189 |

All 220 individual failure records have zero visits. The detailed messages give 188 outside the ordinary geometry path, 28 rejected for capture-only controls, and four rejected for the `#M_A` rule. Four already had a dismissal binding at the time of that result. These are decisions made before collecting geometry. The logs supply no drawn glyphs for any of the 220. Geometry on those pages is **inconclusive**.

There are 219 distinct failed body strings. The longest decoded line occupies 69 UTF-8 bytes, within the sampler's 96-byte per-run limit if the native run equals that line. In 83 occurrences the *already decoded and emitted* body still contains a literal hash. Examples of the adjoining ASCII forms include `#P`, `#1C` and `#5S`. This identifies a second correspondence question. If the renderer consumes a token that the capture stream still exposes, a complete set of drawn body glyphs can still have fewer characters than the public text. The presence of a hash alone does not establish which bytes the renderer consumed. The other 137 occurrences have no such hash in their emitted text.

To reproduce locally, parse the three fingerprinted files in `.local/logs` as UTF-8 JSON Lines. Read `session-summary`, count distinct `(session_id, page_id)` in `geometry-failure`, group the latter by `detail`, `visits` and `dismissal_bound`, and test for U+0023 in each failure's `text`. Raw text and source assets stay local. [Logger](../../../overlay/diagnostic-log.cjs) · [Eligibility and binding](../../../shizuru/sen3_active.js)
