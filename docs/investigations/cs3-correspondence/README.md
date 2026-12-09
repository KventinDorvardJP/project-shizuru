# CS3 offline dialogue correspondence and local indexing

## Finding

**Feasible for a qualified subset of the fingerprinted Japanese Steam build.** Offline command coverage rose from **22,333 to 50,431 of 54,916** decoded Japanese commands. Displayed-page candidates rose from **16,681 to 36,337 of 75,643** Japanese pages readable by the same narrow parser. The index stores positions and fingerprints. It retrieves the selected English page from the original installed `.dat` resource. Structural coverage, archived display coverage and bilingual verification are separate measurements. [Issue #17](https://github.com/KventinDorvardJP/project-shizuru/issues/17) · [Astra’s baseline](../cs3-script-identity/README.md)

The census used Windows 11 x64 build 26300, CPython 3.12.10 and Shizuru starting revision `1b608e022c91745c1b6650147c47c686fc7d2426` on 2026-12-09. Steam app 991270 build 16668702 and the Japanese executable SHA-256 matched #16. The full JP/EN pair manifests matched for all 364 `scena` and 96 `talk` resources. The audit reused the pinned ED83 reader and retained receipts. No new gameplay or VM investigation was needed.

## Command correspondence

The census reproduced 12,765 decoded function pairs, 54,916 JP commands and 54,915 EN commands. It excluded 2,917 unnamed or data function entries and one code pair whose control flow left the decoded function. Command counts include compiled paths, debug entries and possible non-dialogue uses of the same opcodes. Other script families were outside the alignment census.

| Outcome by #16 decision | #16 Japanese commands | Mapped by #17 | Still withheld |
| --- | ---: | ---: | ---: |
| Whole normalized function or verified target block | 22,333 | 22,333 | 0 |
| Repeated header in an otherwise matching block | 29,397 | 27,295 | 2,102 |
| Different target block | 959 | 731 | 228 |
| Different function control flow | 2,225 | 72 | 2,153 |
| Conflicting readable voice sequences | 2 | 0 | 2 |
| **Total** | **54,916** | **50,431 (91.83%)** | **4,485** |

- **Repeated headers.** Compare windows of one to three instructions on each side of the candidate. The window must occur once in each block for the same header, with evidence beyond the return, jump and message wait delimiters. Exact masked instruction bytes retain nontext operands. The matched block, unique window and agreed slot jointly identify a candidate. Crossing or competing context and voice anchors veto new matches. Two unvoiced commands with otherwise indistinguishable context can still tie.
- **Edited blocks.** Within unchanged function control flow, exact, unique two-sided windows matched 441 commands despite shifted positions. Readable voice sequences unique within the same header in both blocks supplied 74 additional results. Masking only the string of subcommand `01` for ED83 `0x29` and `0x75` preserved the selector and trailing 32-bit operand and qualified 216 commands with unique headers in a normalized block. Across the 354 differing target blocks, `0x29` and `0x75` accounted for 676 and 571 changed-token instances on each side. Their parsed operand forms explain a large source of apparent instruction differences. Several other opcodes and a few actual dialogue instruction edits remain.
- **Changed control flow.** All 59 affected dialogue-bearing functions had identical JP/EN command counts, and all had more English blocks, in increments of three. Identical predicates and labeled edges from entry, a unique normalized target block and local anchors recovered 58 commands. A further 14 qualified under a stricter graph projection, one of which also qualified via a shared branch. The projection recognized five EN conditional branches in three functions where both arms execute one `0x23 05` with different first operands before rejoining. It requires the exact observed condition bytes, no outside entry into the arms or join, identical remaining `0x23` operands and equality of the entire projected JP and EN functions. The nontext control variant is directly observed. The study leaves the selector’s runtime purpose and the other graph changes unclassified. Extending the rule to every three-block difference would require new evidence.

Blind ordinal alignment proposes a target for all 29,397 repeated-header abstentions, including 1,623 with unreadable voice metadata. The prototype withholds the 2,102 that still lack qualifying context or conflict checks. In an independent signal check, context windows alone agreed with **6,085 of 6,085** available unique voice-sequence anchors for repeated headers. Voice anchors were withheld from that predictor and used afterward for comparison. This check favors voiced entries and measures command identity, with no equivalent reference for all unvoiced dialogue. Synthetic swaps demonstrate both outcomes. Reordering distinct voice keys creates detectable conflicts. Exchanging only unvoiced strings while preserving unique surrounding bytecode can still pass the structural rule.

## Displayed pages

The denominator of **75,643** covers readable JP pages across *all* decoded Japanese commands, including commands with no English counterpart. Another 2,853 JP commands fall outside the narrow page reader. The ED83-width survey counted 2,895 `02` tokens in those commands, which does not establish that all are displayed pages. The recurring unsupported bytes include `07`, `06`, `0c`, `08` and the operand-bearing `10`. The audit consumes recognized operand widths before counting separators. It leaves unsupported rendering and page behavior unqualified.

| Per readable Japanese page | #16 | #17 |
| --- | ---: | ---: |
| Whole record is one page in both languages | 12,949 | 32,427 |
| Individual page with an ordered, unique leading voice anchor | 3,732 | 3,910 |
| Enclosing English command only | 16,508 | 36,217 |
| English command unavailable | 42,454 | 3,089 |
| **Page candidate** | **16,681 (22.05%)** | **36,337 (48.04%)** |

Every #16 command and page candidate was preserved. Most page gains came from finding the enclosing single-page command. Among mapped commands, 932 pairs had one or both operands outside the narrow reader. In readable pairs, 19,803 changed the authored line count on at least one equally paginated page. One matched command in `talk/dat/tk_wayne.dat` at JP `0x37d0` and EN `0x2d72` went from two Japanese pages to one English page. Neither Japanese page gets a mapping. The inverse split and redistribution between equal-count pages are covered by synthetic cases. Matching all page text projections yielded zero additional candidates on the installed pair.

Equal counts leave 36,215 unresolved page occurrences after command mapping. An equal count cannot determine where a localized thought ends. A leading voice anchor supports identity, and even an unchanged voice sequence can accompany redistributed English text. The diagnostic withholds unvoiced continuations without equivalent page evidence and offers no operation that returns a whole command’s text. A production proposal needs explicit evidence that a selected English span contains only text appropriate to the currently displayed Japanese page.

## Retained evidence and semantic spot checks

- **Live receipts from #16.** All six recorded displays still resolve to the same four English command PCs. One automatically indexed page was read from the installed EN resource and reproduced the #16 SHA-256. The other five remain command-only in the diagnostic. Astra’s earlier bilingual review confirmed four pages of the two complete exchanges and the indexed single page. The unseen continuation was outside review. [Live evidence](../cs3-script-identity/README.md#live-evidence)
- **179 archived displays.** The content-independent EN choice was replayed after #16’s retrospective JP byte binding. Of 74 previous abstentions, 24 now have a page and 46 have a command only. Across all displays, **127 have a page candidate** (previously 103), **48 are command-only** (previously two), and **four still lack unique JP identity**. The three formerly blocked by control flow all resolved to a command. One qualified for a page. Archived specimens omit the VM PC, so their binding uses the exact prior Japanese bytes, decoder boundaries and a unique match across resource families. These counts describe the retained sample.
- **Bilingual review of new results.** From 20 unique newly recovered single-page repeated-header commands in the archive, review used every third entry after sorting by JP resource and PC, plus the newly indexed selector-graph narration page. Seven of eight pairs conveyed the same idea within the visible page. One short reply was context-dependent and left inconclusive. The checked JP PCs were `c3030:16a7`, `t0210:312f6`, `t0250:5285`, `t9000:19a6`, `t9000:21c0`, `t9000:24fd`, `tk_common:39d2a` (inconclusive), and `t0210:2b322` (selector graph). Only previously displayed JP pages and their single English page candidates were inspected. This small, retrospective check does not estimate corpus-wide correctness.

## Metadata-only index

The diagnostic gzip JSON records an index version, the pinned decoder revisions, executable fingerprint, resource path and each file’s full SHA-256. Each command row stores its JP PC and length, EN PC and length, and method. Page rows add the JP and EN byte spans relative to each text operand and the page method. An inspection of the finalized artifact counted 50,431 command rows and 36,337 page rows and found only the defined metadata fields. The retained `.dat` files are the translation source. No upstream tools, compiled resources, dialogue corpora, private receipts or generated indexes are committed.

`Index.verify_pair()` checks the requested runtime JP resource digest and both installed file digests against the index. It returns a read-only bytes snapshot for that verified generation. Lookup requires an exact JP PC and page span, verifies decoded page boundaries in both original records and returns only the selected EN page projection. Synthetic checks reject the wrong executable fingerprint, schema or decoder revision, runtime digest, one-byte changes to either disk file, missing resources and mismatched spans even when the file hashes are valid. The private index itself is assumed trusted. Fresh validation sees file changes. The snapshot models an already-loaded generation and does not monitor the disk. The earlier live receipts establish the loaded header and command bytes. They do not supply a full loaded-resource digest for an application.

| Cost on the research machine | Result |
| --- | ---: |
| Build and compare against #16 | 35.9 s |
| Compress and write | 0.51 s |
| Index size | 732,544 bytes (715 KiB) |
| Load and decode the index | 74 ms |
| First lookup with both resource hashes, median / p95 | 319 / 706 µs |
| Same verified snapshot, median / p95 | 2.1 / 4.8 µs |

Lookup timings cover one page from each of 395 resources with page mappings and 20 warm repetitions per snapshot. The index was already loaded and the preceding census had read the files. Cold disk, frame pacing and runtime provenance checks were unmeasured.

## Fandom tools and implementation implications

- The pinned **Ouroboros ED83** instruction table and disassembler supplied reachable instruction boundaries, branch operands and text control widths. Using them in memory retained PCs for both languages. No decompiled files were needed. The inspected Falcom and PyLibs revisions have no project-wide license grant covering those modules. Keep them separately installed for research. Seek permission or validate an appropriately licensed reader before distribution. [ED83 opcode table](https://github.com/Ouroboros/Falcom/blob/069d7d1ec08c9c2b5367b120e482a51390eb5288/Decompiler2/Falcom/ED83/InstructionTable/scena.py) · [Pinned PyLibs](https://github.com/Ouroboros/PyLibs/tree/5a66576b3e58ab078eab72994ba990dc851df5dd)
- **TITDB’s CS3 extractor** walks Decompiler2 output with Python AST, filters animation-trigger calls, associates speaker metadata, and aligns rows by longest common subsequence over `(scene, kind, character)`. The signature helps when rows are inserted or omitted. Repeated equal signatures allow several valid alignments, and row order supplies neither byte provenance nor page boundaries. Its GPL-3.0 repository code was inspected without copying it. Native script stems can constrain TITDB search. Native PCs cannot serve as TITDB row numbers. [Pinned CS3 extractor](https://github.com/the-database/trails-in-the-database/blob/f9b87a3750ed05255f522f646d10a4d11e4096f6/extract/8D-cs3-extractscripts-database.py) · [License](https://github.com/the-database/trails-in-the-database/blob/f9b87a3750ed05255f522f646d10a4d11e4096f6/LICENSE)
- **SenScriptsDecompiler** advertises CS3 `.dat` support under MIT and emits spreadsheets. Its own documentation recommends Ouroboros for CS3/CS4. An in-memory subset could be investigated for a redistributable reader, with instruction, branch and page coverage tested against the same manifests first. Its output was outside the installed-file comparison. **Calmare/Themelios** lacks an ED83 game entry in the inspected instruction-set selector. [SenScriptsDecompiler](https://github.com/TwnKey/SenScriptsDecompiler) · [Calmare game data](https://github.com/Aureole-Suite/Calmare/blob/main/themelios-gamedata/src/lib.rs)

Keep TITDB as the initial provider under the approved architecture. Consider a separately authorized local CS3 provider for build-qualified resources with proven loaded-file provenance. Resolve English off the capture path, bind each result to the current display occurrence, and keep uncertain pages unavailable. Practical follow-up would validate a distributable reader and independently review representative unvoiced boundaries and voiced redistribution. The changed-graph residue and unsupported control families merit further work only where observed play exposes a material gap. This investigation establishes technical feasibility with incomplete semantic validation. [Translation architecture](../../../ARCHITECTURE.md#9-translation-subsystem)

## Reproduction

Use the environment and pinned reader setup documented in [Issue #16](../cs3-script-identity/README.md#reproduction). From the repository root:

```powershell
$env:PYTHONPATH = (Resolve-Path .local/i16-falcom/Decompiler2).Path
$game = 'C:/Program Files (x86)/Steam/steamapps/common/The Legend of Heroes Trails of Cold Steel III'
$probe = 'docs/investigations/cs3-correspondence'
.\.local\i16-env\Scripts\python.exe "$probe/checks.py" -v
.\.local\i16-env\Scripts\python.exe "$probe/study.py" $game .local/i17-index.json.gz
```

Add `--live .local/i16-live.jsonl --specimens .local/cs3-specimens` to replay the private evidence. The study prints counts, timing and receipt comparison metadata. It opens game files read-only. The final checks passed 14 #17 synthetic checks, five #16 synthetic checks, 69 repository Python tests and 81 Node tests.
