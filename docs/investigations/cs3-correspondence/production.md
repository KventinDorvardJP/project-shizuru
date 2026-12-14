# CS3 production English reader validation

Issue #20 is feasible on the fingerprinted Japanese Steam build 16668702 and its installed scenario and talk resources. The preparation command produces a metadata-only index. The reader consumes the qualified #19 identity and returns one official English page with correspondence and source provenance. Validation used the installed files and retained private evidence on Windows 11 x64, CPython 3.12.10 and Visual Studio 2022 MSVC. Work began at `b4d9db38ad83071bd633076db766d351a0eed4f1`. [Issue #20](https://github.com/KventinDorvardJP/project-shizuru/issues/20) · [Setup and contract](../../specifications/cs3-local-official-english.md)

## Decoder and license

The pinned SenScriptsDecompiler revision `0e841a9ee1a759c9556d38ed1593630540aedf2f` grants MIT permission from TwnKey. The build uses only `CS3InstructionsSet.h` and `exceptions.h`. Source and history review found the CS3 implementation developed in that project, with a README acknowledgment of EDDecompiler as inspiration. No dependency on, or copied-code attribution to, EDDecompiler or Ouroboros was found in the two selected headers. The application build's Qt and QXlsx dependencies and a separately attributed number-conversion snippet in `utilities.cpp` are outside the bridge. The bridge supplies bounds-checked byte reads and collects branch operand positions from the instruction constructors. Shizuru walks reachable instructions within each function and validates targets, overlaps and the normalized graphs. No broad decoder rewrite was needed. Ouroboros and PyLibs are used only by the separate research comparison. [Pinned code and MIT license](https://github.com/TwnKey/SenScriptsDecompiler/tree/0e841a9ee1a759c9556d38ed1593630540aedf2f) · [Local license notice](../../../licenses/sen-scripts-decompiler-MIT.txt)

Compared instruction ends, branch operand positions and values, and terminal flags at 1,804,733 reachable top-level instruction visits. The reference decoded 25,530 individual JP or EN functions and rejected two language instances of the same pair. The comparison found one width disagreement in four language instances of two function pairs. At the `54 4f 04` model subcommand, the pinned SenScripts constructor consumed eight bytes and the reference consumed nine. Preparation withholds those two pairs and their 48 JP dialogue commands. The sites are `e1000.dat` (JP `0x7dd`, EN `0x7bf`) and `r4200.dat` (JP `0x9744`, EN `0x8ca8`). The separate reference-rejected pair also remains unavailable.

## Corpus comparison

Both all-file manifests matched #17. The corpus spans 364 scenario pairs and 96 talk pairs. Books, other resource families and other executable or resource builds are outside qualification. Candidate counts measure structural coverage.

| Measure | #17 | #20 |
| --- | ---: | ---: |
| Decoded function pairs | 12,765 | 12,763 |
| Decoded JP commands | 54,916 | 54,868 |
| Readable JP pages | 75,643 | 75,582 |
| Command candidates | 50,431 | 50,383 |
| Conservative page candidates | 36,337 | 36,300 |
| Inferred page candidates | 36,215 | 36,191 |
| Total page candidates | 72,552 | 72,491 |

All shared commands had the same counterpart PC, lengths and command method. All shared pages had identical English PC, byte span and conservative/inferred classification. The only losses were the two withheld function pairs. The known two-JP-to-one-EN pagination change at `tk_wayne:37d0` still withheld both pages. The narrow reader withheld 932 pairs with an unsupported page form on either side. Equal-count decisions are still vulnerable to undetected redistribution between pages. [Accepted #17 baseline](execution-followup.md)

## Retained evidence

| Evidence | Result |
| --- | --- |
| 14 qualified #19 identities, including seven continuations | 14/14 matched installed English provenance, exact selected span and #17 page text. Two conservative and 12 inferred. |
| Six #16 display receipts reconstructed using their verified JP bytes and the installed full digest | 6/6 reproduced the #17 selections. One conservative and five inferred. The original receipts predate the full loaded-resource fingerprint. |
| 179 archived displays | 175 matched the #17 selections after retrospective JP binding. 127 conservative, 48 inferred. Three ambiguous and one exceeded the repeated-byte match cap. |
| Previously reviewed omission at `tk_common:39a4c`, first page | The English page matched the official byte span and preserved the omission of the two Japanese referents. |

Synthetic tests exercise a faithful official rewrite, exact spans and continuation isolation, split and merged pagination, contradictory voice and exact-text anchors, repeated command ambiguity, invalid build/resource/opcode identity, edited or missing installed files and stale, malformed or missing indexes. The #19 receipts cover one scenario file and `ChrTalk`. The archive also covers generic `Talk`. These checks establish agreement with the available evidence. The task used no historical gameplay replay or new live session, and it did not measure the frequency of undetected cross-page redistribution.

## Cost and reproduction

Preparation took 11.07 s and wrote a 982,655-byte gzip index. Opening the index and verifying the executable took 190 ms. The first verified lookup per mapped resource had a 427 µs median and an 881 µs p95 over 399 resources. An additional 20 calls per resource on the same cached pair had a 53 µs median and 135 µs p95. First-use timings followed the corpus read and represent a warm OS file cache. The cached reader checks file stamps on each call. Cold storage and live frame pacing were outside this measurement.

To reproduce the **historical #20 comparison**, use a separate worktree at [`fdbb98e`](https://github.com/KventinDorvardJP/project-shizuru/commit/fdbb98e2d7cf860606d612daf6c882835f43f32e) and the original #20 index. The comparison uses the checkout's page parser to reconstruct #17 expectations. The [#42 system forms](../cs3-system-reading/README.md#reproduction) expanded that parser, so a current checkout can fail the historical equality assertion even with the original index. For the current reader, use the #42 comparison with both index revisions.

Build and prepare using the [production setup](../../specifications/cs3-local-official-english.md#prepare-and-check-an-installation). Recreate the research environment and baseline index using the [#17 reproduction steps](README.md#reproduction) if they are unavailable. From the repository root:

```powershell
$env:PYTHONPATH = ((Resolve-Path .local/i16-falcom/Decompiler2).Path, `
    (Resolve-Path docs/investigations/cs3-script-identity).Path) -join ';'
.\.local\i16-env\Scripts\python.exe docs/investigations/cs3-correspondence/compare_production.py `
    $game .local/cs3-localization.json.gz .local/i17-index-complete.json.gz `
    --decoder .local/cs3-decoder/cs3_decoder.dll --live19 .local/i19-overlay-bound.log `
    --live16 .local/i16-live.jsonl --specimens .local/cs3-specimens
```

The three private evidence arguments are optional. Compared against the starting code's existing suites with 83 Python tests, 84 Node tests and 32 #16/#17 checks passing. The bridge and index preparation ran locally. The generated index, private specimens, receipts and game scripts are excluded from changes.
