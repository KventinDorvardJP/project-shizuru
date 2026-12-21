# CS3 official English for t0010.dat function 150

[Issue #71](https://github.com/KventinDorvardJP/project-shizuru/issues/71) adds the 35 pages missing from [#69 p2–36](https://github.com/KventinDorvardJP/project-shizuru/issues/69#issuecomment-7914482072) on Japanese Steam build 16668702. The [accepted #70 investigation](https://github.com/KventinDorvardJP/project-shizuru/issues/70#issuecomment-7915358984) contains the executable trace, four selector sites and all 25 command pairs with their exact page spans. This check covers offline correspondence and installed reader output. Live subtitle placement, timing and appearance remain untested for these pages.

## What identifies the source

The English function has four extra tests of the language selector. Each arm sets the popup position and reaches the same talk. The [preparation code](../../../shizuru/engines/phyre/sen3/sen3_t0010.py) checks both complete paths through each site before comparing the common instruction sequence. The second site has X = 1150 in Japanese, 1030 or 1100 in English. The other operands must match the reviewed tuples. Preparation checks the join, setup and reset, rejects outside entries and requires agreement across the entire function.

The two nearest independent instructions surrounding each talk form a unique pair. They must identify the same commands as the whole-function comparison, in order. Two examples show why additional checks matter.

- **P5 and p11–12.** The header and three nearest normalized instructions in each direction agree. The fourth following instruction distinguishes the two commands. P5 maps from JP `4dcfb` to EN `486ec` with one span `[0,87)`. P11 and p12 map from JP `4e07a` to EN `48a0b`, with separate spans `[0,34)` and `[35,133)`. PCs are hexadecimal. Spans are decimal byte offsets from PC + 7.
- **Same-header swaps.** Of 78 English record swaps, 66 fail the page controls or framing alone. Twelve survive, including p28/p29, where the reviewed second PC changes. Moving equal amounts of literal text between pages can preserve controls, PCs and spans. Both full resource digests are essential. The checks cannot establish whether the localization itself redistributed clauses.

## Installed comparison

The baseline was [`dc6a373`](https://github.com/KventinDorvardJP/project-shizuru/commit/dc6a373652a0ea709fa4079ef9022c1683fabe8a). The production code and regressions are at [`48b2bcb`](https://github.com/KventinDorvardJP/project-shizuru/commit/48b2bcbb10bca9c533de785eac5760acee3bd115). A fresh v4 preparation reproduced the configured index byte for byte after decompression. Before integration I hashed the ordered identities and complete results from that revision. The same comparison with the updated reader and v4 data reproduced that digest.

| Installed metadata or output | v4 | v5 | Added |
| --- | ---: | ---: | ---: |
| Resource pairs | 460 | 460 | 0 |
| Commands | 50,562 | 50,587 | 25 |
| Conservative pages | 36,744 | 36,759 | 15 |
| Inferred pages | 36,191 | 36,211 | 20 |
| All pages | 72,935 | 72,970 | 35 |

Only `scena/dat/t0010.dat` changed, from 985 to 1,010 command rows. All prior rows, including 670 without a page across the corpus, stayed identical. Each earlier result matched in text, command and page methods, classification and source. All additions carry `verified-position-selector`. The ten opening/continuation pairs retain `equal-count` inference.

The frozen #69 log matched its original and inventory digest. V4 returned `command-unmapped` on all 35 identities. The v5 reverse replay requested every continuation before its opener. All 35 results matched the reviewed source and installed English text, including 27 authored breaks. The provider also returned p12 on its first request, followed by p5 and p11. All 245 single-field variants were unavailable after changing the page boundary, start, end, PC, resource digest, executable digest or opcode.

I verified the staged v5 file, saved and checked a byte-identical v4 copy at `.local/i42/reading-v4-before-71.json.gz`, then replaced the launcher file at `.local/i42/reading.json.gz`. The active file matched the stage and a new provider opened it successfully. Its SHA-256 starts with `ff8e7ca1518accee`. The rollback copy retains `5e69258748efd149`. The overlay default and launcher settings stayed unchanged.

### Decode failure during review

An injected one-time decoder failure at EN `48c14` initially allowed a second walk to succeed and add all 25 commands. The corrected preparation decodes function 150 once and requires successful walks of the other 172 named code functions in each file. I repeated the failure separately at the selector and at the start of English function 3. Both trials visited the failing instruction once, kept the 985 previous rows and added none. The pinned decoder showed no such failure on the installed pair.

## Reproduction

Use Windows x64, the project interpreter (3.12.10 here), the pinned [decoder and installation](../../specifications/cs3-local-official-english.md#prepare-and-check-an-installation) and a retained v4 index with the qualified item table. For a new comparison, prepare v4 at the baseline revision and v5 at the current revision, each at a fresh private path. Run these commands from the repository root with `$game` set to the game directory. The example uses the retained v4 copy and activated v5 file. Before activation, point `$v4` at the current v4 file and `$v5` at the fresh candidate.

```powershell
$env:SHIZURU_CS3_TEST_GAME = $game
$env:SHIZURU_CS3_TEST_DECODER = (Resolve-Path .local/cs3-decoder/cs3_decoder.dll).Path
.\.venv\Scripts\python.exe -B -m unittest tests.test_sen3_t0010 tests.test_sen3_localization tests.test_sen3_identity
$v4 = '.local/i42/reading-v4-before-71.json.gz'
$v5 = '.local/i42/reading.json.gz'
.\.venv\Scripts\python.exe -B docs/investigations/cs3-correspondence/check_71.py $game $v4 $v5
```

The [regressions](../../../tests/test_sen3_t0010.py) include mutations in memory that bypass fingerprint qualification to test the structure independently. Omit the two environment variables to run just the portable cases. The [index audit](check_71.py) checks all previous results, reads the new spans directly from the installed files and compares the ordered locator list against the published table. It reconstructs requests by default. Append `--log <private-full-log>` for the recorded #69 requests. The audit checks that those identities match the installation before passing them to the reader. Keep the private log, indexes and game resources local.
