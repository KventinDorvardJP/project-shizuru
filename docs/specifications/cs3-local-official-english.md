# CS3 local official English reader

Issue #20 provides a preparation command and a read-only Python lookup for the fingerprinted Japanese Steam build 16668702. It covers the qualified installed `scena` and `talk` pairs. The input is the `script_identity` object from an [active-page occurrence](cs3-script-identity.md). [Approved localization decision](../decisions/2026-12-09-cs3-official-localization.md) · [Issue #20](https://github.com/KventinDorvardJP/project-shizuru/issues/20)

## Prepare and check an installation

Use x64 Python 3.12 and a Visual Studio x64 Developer PowerShell with MSVC C++ tools. From the Shizuru repository root, download the MIT-licensed decoder source separately and build its read-only bridge.

```powershell
git clone https://github.com/TwnKey/SenScriptsDecompiler.git .local/sen-scripts-decompiler
git -C .local/sen-scripts-decompiler checkout 0e841a9ee1a759c9556d38ed1593630540aedf2f
.\tools\build_cs3_decoder.ps1 -Source .local/sen-scripts-decompiler

$game = 'C:/Program Files (x86)/Steam/steamapps/common/The Legend of Heroes Trails of Cold Steel III'
python -m shizuru.sen3_localization prepare $game .local/cs3-localization.json.gz `
    --decoder .local/cs3-decoder/cs3_decoder.dll
```

The build verifies the two upstream headers by SHA-256. Preparation checks the Japanese executable and the full 460-pair corpus digests before decoding. It reads the installed files under `data/scripts/<family>/dat` and `data/scripts/<family>/dat_en`. It prints candidate counts and atomically writes a compressed JSON index of metadata. It exits unavailable if either language is missing from the qualified corpus or the installation differs. Keep the index, downloaded source, compiled bridge, receipts and game files local. A different corpus requires decoder qualification against that corpus.

Save a previously seen #19 `script_identity` object, or one JSON event containing it, in `.local/seen-page.json`. The diagnostic prints provenance or the unavailable reason and exits with status 1 when unavailable. Add `--show-text` to print the selected official page locally.

```powershell
python -m shizuru.sen3_localization lookup $game .local/cs3-localization.json.gz .local/seen-page.json
```

The bridge uses the pinned SenScriptsDecompiler headers for instruction extents and branch operand locations. It compiles without Qt or QXlsx, and only preparation loads the bridge. The runtime reader uses Python's standard library. [Upstream license](https://github.com/TwnKey/SenScriptsDecompiler/blob/0e841a9ee1a759c9556d38ed1593630540aedf2f/LICENSE.md) · [Local license notice](../../licenses/sen-scripts-decompiler-MIT.txt) · [Validation and provenance review](../investigations/cs3-correspondence/production.md)

## Python contract

```python
from shizuru.sen3_localization import OfficialEnglishReader, OfficialPage, Unavailable

try:
    reader = OfficialEnglishReader(game_directory, index_path)
except Unavailable as error:
    report_unavailable(str(error))
else:
    result = reader.lookup(event.get("script_identity"))
    if isinstance(result, OfficialPage):
        show_current_occurrence(result)
    else:
        report_unavailable(result.reason)
```

Keep one reader per installation and index generation. A lookup consumes the already-qualified Japanese identity. The caller checks the occurrence's `session_id` and `page_id` before displaying a result. A PC can be used independently in successive occurrences.

- **Input.** The reader requires the exact executable SHA-256, family, filename, loaded Japanese resource SHA-256 and size, instruction PC and opcode, and displayed page span and boundary. The #17 and #19 offsets agree for the narrow reader's supported `0x02` pages. The PC is an absolute, zero-based resource offset. Each page span is half-open relative to the text operand, which starts at `pc + 3` for `0x22` or `pc + 7` for `0x24`. The span includes its final `0x02` and excludes the preceding `0x03` continuation separator and final `0x00` operand terminator. #19 can capture additional boundary and control forms. The reader abstains on those forms.
- **Result.** `OfficialPage` includes `text`, `method` (`conservative` or `inferred`), `command_method`, `page_method` and an English `source`. The source gives the installation-relative path, Japanese executable fingerprint under which correspondence was qualified, English resource digest and size, and English PC, opcode, page span and boundary using the same conventions. The text preserves authored UTF-8 and line breaks. Recognized binary voice and presentation controls are consumed and printable inline markup is preserved, matching the #17 projection. The selection uses structural and page evidence and reproduces the official wording, including localized omissions and rewrites.
- **Method.** The #17 independent structural rules qualify the enclosing command. For readable pairs, a single page, an ordered unique leading voice anchor or a shared exact projection can supply a conservative page result. The inferred fallback requires equal readable page counts, equal ordered page voice sequences and agreement with distinctive shared exact page anchors. A split, merge, contradictory evidence or unsupported page leaves that mapping unavailable. Equal counts can still mask a clause moved between pages.
- **Index and cache.** Schema, reader, decoder and correspondence policy revisions and pair manifests are checked on open. Index lengths, paths, digests, PCs, non-overlapping spans and method values are validated. Treat the index as locally generated trusted metadata. A new reader hashes the installed Japanese executable. First use or a changed file stamp hashes the full original JP and EN snapshots for that pair. Warm lookup uses up to eight read-only pairs and checks the executable and pair file stamps (identity, size and timestamps). Reopen the reader after replacing the index or installation or restoring file timestamps. The cache relies on ordinary filesystem change metadata between lookups. It is not a monitor for concurrent mutation or deliberate timestamp-preserving edits. Page verification walks encoded boundaries through the selected page, and only its EN text is decoded for return.

## Live overlay

Issue #21 wires the local reader to the opt-in `official-en` output. The shared Python worker opens a provider in the background for each capture attachment, using the installation of the verified process image. The overlay submits the #19 identity on a new display or on late qualification of that occurrence. The worker keeps the latest request and discards stale completions. Electron also checks the attachment and page IDs against the current active page. Native close/reset, replacement, detach and shutdown retire the output. Repeated PCs and identical text can produce fresh occurrences, and a continuation is looked up using its own displayed byte span.

Provider readiness and page outcome travel in `translation-provider` and `translation-page` events. A page result includes `output`, `provider`, `session_id`, `page_id`, `state`, and either the official text, method and source from the reader or an unavailable reason. A page can first report missing identity and then receive English after late qualification. Geometry and OCR updates leave the request and provenance intact. The optional diagnostic log keeps English source and method metadata. English page text passes over the private overlay connection and stays in memory.

The existing click-through presenter applies foreground, full-client and fresh-page gates. Placement defaults to the top center, with bottom center available. The subtitle wraps as plain text and preserves authored line breaks. The renderer omits recognized ruby annotations and presentation markup such as leading expression/motion/balloon groups, numeric `#B[…]` and the observed `#0T#2F` pair. Unknown markup stays literal. Unsupported byte controls, unmapped pages and pagination conflicts remain unavailable. Equal-count inference can miss text moved between pages. [Launch options](../../README.md#official-english-subtitles) · [Issue #21](https://github.com/KventinDorvardJP/project-shizuru/issues/21)
