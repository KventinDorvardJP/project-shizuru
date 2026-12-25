# CS3 local official English reader

Issue #20 provides a preparation command and a read-only Python lookup for the fingerprinted Japanese Steam build 16668702. It covers the qualified installed `scena` and `talk` pairs. The input is the `script_identity` object from an [active-page occurrence](cs3-script-identity.md). [Approved localization decision](../decisions/2026-12-09-cs3-official-localization.md) · [Issue #20](https://github.com/KventinDorvardJP/project-shizuru/issues/20)

## Prepare and check an installation

For the original #20 mappings, the verified index at `.local/i20-index.json.gz` is still supported. You can pass `--official-index .local/i20-index.json.gz` or copy it to the default path from the repository root. The following operation keeps the old file and refuses to overwrite an existing destination. Skip the copy for a new installation. Earlier research indexes use a different format.

```powershell
$prepared = (Resolve-Path .local/i20-index.json.gz).Path
$default = Join-Path (Get-Location).Path '.local/cs3-localization.json.gz'
if (-not (Test-Path -LiteralPath $default)) {
    [System.IO.File]::Copy($prepared, $default, $false)
}
```

Use x64 Python 3.12 and a Visual Studio x64 Developer PowerShell with MSVC C++ tools. From the Shizuru repository root, download the MIT-licensed decoder source separately and build its read-only bridge.

```powershell
git clone https://github.com/TwnKey/SenScriptsDecompiler.git .local/sen-scripts-decompiler
git -C .local/sen-scripts-decompiler checkout 0e841a9ee1a759c9556d38ed1593630540aedf2f
.\tools\build_cs3_decoder.ps1 -Source .local/sen-scripts-decompiler

$game = 'C:/Program Files (x86)/Steam/steamapps/common/The Legend of Heroes Trails of Cold Steel III'
.\.venv\Scripts\python.exe -m shizuru.sen3_localization prepare $game .local/cs3-localization.json.gz `
    --decoder .local/cs3-decoder/cs3_decoder.dll
```

For an upgrade, keep the old index and use a fresh destination **instead of running the last command above**. With the same bridge and `$game`, prepare the current reader metadata once. If the destination already exists, check which index you have before replacing it.

```powershell
$index = '.local/i71/reading.json.gz'
if (-not (Test-Path -LiteralPath $index)) {
    New-Item -ItemType Directory -Force -Path .local/i71 | Out-Null
    .\.venv\Scripts\python.exe -m shizuru.sen3_localization prepare $game $index `
        --decoder .local/cs3-decoder/cs3_decoder.dll
}
```

Pass `--official-index .local/i71/reading.json.gz` or substitute your own file. The [PowerShell launcher](../../README.md#everyday-powershell-launcher) selects `.local/i42/reading.json.gz` separately from the overlay default. A filename alone cannot identify a revision. Check the metadata of the file you intend to use.

```powershell
.\.venv\Scripts\python.exe -B -c "import gzip,json,sys; print(json.load(gzip.open(sys.argv[1]))['reader'])" $index
```

The current reader opens schema 1 indexes v1–v4 with `independent-17-guarded-equal-count-1` and v5 with `independent-17-guarded-equal-count-2`. All five use the same decoder and script manifests. Existing indexes keep their original coverage. Rebuild to get new mappings. Older readers cannot open v5.

| Reader | Addition on the qualified installation | Total pages |
| --- | --- | ---: |
| `cs3-narrow-page-1` | Original #20 mappings, including both #42 continuations | 72,491 |
| `cs3-narrow-page-2` | 61 single pages with trailing controls | 72,552 |
| `cs3-narrow-page-3` | 129 quest-start and six voiced pages | 72,687 |
| `cs3-narrow-page-4` | 248 [item pages](#item-notices) with the qualified item table | 72,935 |
| `cs3-narrow-page-5` | 35 [function 150 pages](#t0010dat-function-150) | 72,970 |

For an upgrade from v4, [check both indexes](../investigations/cs3-correspondence/function-150.md#reproduction) before replacing the configured file. Keep a byte-for-byte copy of the previous file at a separate path. Replace the index at the existing path and reopen the reader. To roll back, restore that copy at the same path and reopen the reader. The #71 launcher upgrade retains v4 at `.local/i42/reading-v4-before-71.json.gz`. The default and other custom files are independent.

The build verifies the two upstream headers by SHA-256. Preparation checks the Japanese executable and the full 460-pair corpus digests before decoding. It reads the installed files under `data/scripts/<family>/dat` and `data/scripts/<family>/dat_en`. It prints candidate counts and atomically writes a compressed JSON index of metadata. It exits unavailable if either language is missing from the qualified corpus or the installation differs. Keep the index, downloaded source, compiled bridge, receipts and game files local. A different corpus requires decoder qualification against that corpus.

Save a previously seen #19 `script_identity` object, or one JSON event containing it, in `.local/seen-page.json`. The diagnostic prints provenance or the unavailable reason and exits with status 1 when unavailable. Add `--show-text` to print the selected official page locally.

```powershell
.\.venv\Scripts\python.exe -m shizuru.sen3_localization lookup $game .local/cs3-localization.json.gz .local/seen-page.json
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
- **Method.** The #17 independent structural rules or the [v5 function 150 check](#t0010dat-function-150) qualify the enclosing command. For readable pairs, a single page, an ordered unique leading voice anchor or a shared exact projection can supply a conservative page result. The inferred fallback requires equal readable page counts, equal ordered page voice sequences and agreement with distinctive shared exact page anchors. A split, merge, contradictory evidence or unsupported page leaves that mapping unavailable. Equal counts can still mask a clause moved between pages.
- **Index and cache.** Schema, reader, decoder and correspondence policy revisions and pair manifests are checked on open. Index lengths, paths, digests, PCs, non-overlapping spans and method values are validated. Treat the index as locally generated trusted metadata. A new reader hashes the installed Japanese executable. First use or a changed file stamp hashes the full original JP and EN snapshots for that pair. Warm lookup uses up to eight read-only pairs and checks the executable and pair file stamps (identity, size and timestamps). Reopen the reader after replacing the index or installation or restoring file timestamps. The cache relies on ordinary filesystem change metadata between lookups. It is not a monitor for concurrent mutation or deliberate timestamp-preserving edits. Page verification walks encoded boundaries through the selected page, and only its EN text is decoded for return.

### t0010.dat function 150

During preparation only, [#71](https://github.com/KventinDorvardJP/project-shizuru/issues/71) checks the reviewed `scena/dat/t0010.dat` and `scena/dat_en/t0010.dat` pair on Japanese Steam build 16668702. Both full file fingerprints and the unique function at zero-based index 150 must agree. The four extra English language tests select popup X positions. At the second site both English X values differ from Japanese. Each branch must have the reviewed predicate, operands, edges, join and reset, with no outside entry.

The entire function must agree after accounting for those four selectors and localized fields. Each talk must also have unique, ordered context on both sides. The reviewed command PCs, page controls and exact byte spans must all match. A discrepancy withholds the whole addition. The [accepted analysis and locator table](https://github.com/KventinDorvardJP/project-shizuru/issues/70#issuecomment-7915358984) explain why similar headers or page counts alone cannot identify a source.

The 25 commands carry `command_method=verified-position-selector`. Fifteen single pages use `single` (conservative). Ten two-page commands have matching opening and continuation controls and use `equal-count` (20 inferred pages). Each continuation requires its own current Japanese span. The reader returns the corresponding official span with its own text and line breaks. No prior page request is required.

## Live overlay

Issue #21 wires the local reader to the opt-in `official-en` output. The shared Python worker opens a provider in the background for each capture attachment, using the installation of the verified process image. The overlay submits the #19 identity on a new display or on late qualification of that occurrence. The worker keeps the latest request and discards stale completions. Electron also checks the attachment and page IDs against the current active page. Native close/reset, replacement, detach and shutdown retire the output. Repeated PCs and identical text can produce fresh occurrences, and a continuation is looked up using its own displayed byte span.

Provider readiness and page outcome travel in `translation-provider` and `translation-page` events. A page result includes `output`, `provider`, `session_id`, `page_id`, `state`, and either the official text, method and source from the reader or an unavailable reason. A page can first report missing identity and then receive English after late qualification. Geometry and OCR updates leave the request and provenance intact. The optional diagnostic log keeps English source and method metadata. English page text passes over the private overlay connection and stays in memory.

The click-through presenter applies foreground, full-client and fresh-page gates. English has its own offscreen bitmap and native window. Yomitan lookup transitions and Shift release can clear the lookup window while the current English stays visible. The subtitle wraps as plain text and preserves authored line breaks. The renderer omits recognized ruby annotations and presentation markup such as leading expression/motion/balloon groups, numeric `#B[…]` and the observed `#0T#2F` pair. Unknown markup stays literal. Unsupported byte controls, unmapped pages and pagination conflicts remain unavailable. Equal-count inference can miss text moved between pages. [Launch options](../../README.md#official-english-subtitles) · [Issue #21](https://github.com/KventinDorvardJP/project-shizuru/issues/21) · [Issue #26 correction](https://github.com/KventinDorvardJP/project-shizuru/issues/26#issuecomment-7584895815)

The [#42 display audit](../investigations/cs3-system-reading/README.md) extends the projection to verified single-letter and decimal commands, expression, motion, balloon and related bracket or underscore forms, and supported adjacent groups. In particular, a `T` control ends before an authored initial and hyphen. Numeric `P` can directly precede prose. The renderer scans the original text once, preserves the ruby base, punctuation and authored line breaks, and leaves unknown bracket families, ambiguous identifiers and possible icons literal. It never edits the installed files, index, returned text or source metadata.

### Quest names

On Japanese Steam build 16668702, `--official-english` enables a [separate quest reader](../../shizuru/engines/phyre/sen3/sen3_quest.py). It checks the executable and the sizes and SHA-256 hashes of both installed `data/text/{dat,dat_en}/t_quest.tbl` files at attachment. The dialogue index stays unchanged. Validate the directory, type counts, unique key sets, flags, matching trailers and end of file. For `QSTitle`, read the little-endian 16-bit key, flags byte, two NUL-terminated UTF-8 strings and 13 trailing bytes. Only English keys 200–241 with flags 1 declare four bytes less than the typed length. Reject any other difference.

The current [quest display](cs3-positioning-contract.md#quests) supplies one native key and its exact Japanese name without the badge. Require equality with the keyed Japanese field, including whitespace. Duplicate strings are valid under different keys. Return only the first English string from the same key, with the record index and half-open byte span. A missing or changed resource, unknown key or mismatched title suppresses this result independently of Japanese lookup.

The `cs3-quest` worker sends `translation-quest` for the current session and occurrence. One fixed top-center name follows the selected notebook entry, envelope highlight or open sheet. Hover, keyboard lookup and Shift release leave the name alone. Back restores the current envelope selection. The foreground quest owns the subtitle layer even if its name is unavailable. Retirement rejects late results. No quest prose or metadata goes to a translation provider and no quest placement OCR runs. [Record evidence](../investigations/cs3-quests/README.md#official-source-and-presentation) · [Presentation decision](https://github.com/KventinDorvardJP/project-shizuru/issues/59)

### Vantage Masters

With `--official-english`, the [selected match preview](cs3-positioning-contract.md#vantage-masters) uses the English version of the printed strip. The [installed reader](../../shizuru/engines/phyre/sen3/sen3_vm_assets.py) verifies the executable, Japanese card table and Japanese source member. It separately verifies the localized `data/asset/D3D11_us/I_MG08_CARD.pkg` and decodes the top-level `mg08_card.dds.phyre` pixels. For key `k` the 300 × 160 region starts at `(300 × (k mod 6), 2576 + 160 × floor(k / 6))` in top-down coordinates in both textures. Require an occupied slot. Recheck file identity when opening a new display.

The host sends the selected English RGBA strip as lossless PNG with the occurrence. It has no dependency on Japanese position estimates, dictionary results, the dialogue index or subtitle placement OCR. Preserve the complete original image, including printed differences from the enlarged text. A missing or changed English resource suppresses that image independently. The overlay draws it at original size on an opaque backing at (1495, 845) over the deck backs, clear of the deck count and Japanese card. A conflicting lookup popup takes priority. [Source checks and limits](../investigations/cs3-vm-preview/README.md)

### In-battle monster descriptions

On Japanese Steam build 16668702, `--official-english` enables [a read-only battle reader](../../shizuru/engines/phyre/sen3/sen3_battle.py). Only a qualifying [current panel draw](cs3-positioning-contract.md#in-battle-monster-descriptions) can request this output. The Battle Notebook remains dictionary-only. No dialogue index change, script PC, dictionary match or placement request is needed for the panel.

At attachment, verify the executable and the size and SHA-256 of both installed `data/text/dat/t_mons.tbl` and `data/text/dat_en/t_mons.tbl`. Require complete framing, one status record per key, identical key sets and matching metadata up to the localized name field for every keyed pair. A request contains the selected key and the exact Japanese displayed source including line feeds. The Japanese body must match the installed keyed row. Rows with the same prose can have different English. A string search, array ordinal or similar meaning cannot select a record.

Recheck file stamps on lookup. Return the keyed English description verbatim, with executable and file fingerprints, path, size, zero-based English record index and half-open byte span excluding NUL. Preserve localized differences and authored line breaks. Unavailable identity, mismatches, changed files or missing English withhold the subtitle without invalidating an independently qualified Japanese lookup. Reattach after an installation change.

The separate `cs3-battle` worker returns `translation-battle` keyed by session and battle occurrence. A fresh foreground draw is required. Use **fixed top center** even with Bottom or Auto selected. The shared subtitle layer keeps eligible ordinary/system and Active Voice subtitles in their prior order, then considers a still-current battle subtitle. Shift, mouse, keyboard and position updates leave that subtitle in place. Invalidation, viewport loss or session end clears eligibility. Stale results are ignored. [Evidence and limitations](../investigations/cs3-battle-panel/README.md)

### Active Voice

On Japanese Steam build 16668702, `--official-english` also enables a separate read-only provider for the installed `data/text/dat/t_active.tbl` and `data/text/dat_en/t_active.tbl` pair. There is no extra preparation or change to the dialogue index. The adapter requires a fresh window preparation followed by a matching text draw. A queued record, audio start or a string setter alone cannot request English.

The [Active Voice reader](../../shizuru/engines/phyre/sen3/sen3_active_voice.py) verifies the executable and both table snapshots, including sizes, SHA-256 and corresponding record metadata. The native resolved zero-based ordinal selects the row. Its group, record ID, line number, voice ID and original Japanese text must all agree. Voice-zero markers are unavailable. The result preserves the selected English string and its line feeds, with the original file, digest, size, row fields and half-open file byte span. Only the presenter applies the existing display projection. Reattach after changing the installation. File stamps guard warm reads under the same assumptions as the dialogue reader.

An `active-voice` event is keyed by attachment and increasing `occurrence_id`. Its start carries the native display clock. The `cs3-active-voice` provider runs independently of the ordinary page worker and returns `translation-active-voice` for that occurrence. The overlay accepts only a current result after the foreground client became eligible. Closing, reset, replacement, lost display evidence, detach or shutdown clears the occurrence. Repeated records need fresh evidence. Capture and lookup for ordinary pages retain their own IDs, placement area and retirement.

Use the existing English layer at **top center** even with manual Bottom or Auto selected. Active Voice requests no position data, OCR, placement area or dictionary lookup. An eligible ordinary subtitle keeps the layer if both are current. When it clears, only a still-current Active Voice line can appear. [Mechanism and qualification](../investigations/cs3-extended-text/README.md)

### Green system pages

For [qualified green system messages](cs3-script-identity.md#embedded-green-system-messages), the initial unavailable result can be superseded by late execution identity on the same page. The existing reader verifies the JP resource, executed PC and displayed span and selects the corresponding installed English page under the same policy as ordinary dialogue. Only that page goes to the subtitle layer. The lookup can finish before character geometry is available. Auto still waits for safe placement, and the manual settings retain their existing behavior. [Paired resources and live evidence](../investigations/cs3-system-english/README.md)

Two first continuations can use their own exact page spans and the existing guarded equal-count rule. The two additional single-page shapes require a no-speaker `22 ff ff` header, `0b` and a plain line or `0c` and the qualified two-line layout, then exactly `06 02 00`. The two-line form can carry the verified inline color sequence or the plain counterpart. Only a complete matched frame permits consuming `0c` and `06`. Printable colors remain in the reader result. The loaded resource, execution, owner and [page checks](cs3-script-identity.md#embedded-green-system-messages) still apply.

### Quest-start and voiced notices

The [v3 additions](../investigations/cs3-system-notices/README.md) require an independently paired no-speaker Talk (`22 ff ff`) and full frames in both languages. A qualifying command can still lack a page match.

- A single JP quest-start page has `0c`, two nonempty plain segments separated by `07`, then `06 02 00`. Its EN counterpart has `0c`, one plain segment inside `#3C` and `#0C`, then the same tail. Use the single-page match.
- One or two voiced pages have an initial `07` or continuation separator `03`, followed by `11`, a nonzero little-endian 16-bit voice key and two zero bytes. The initial prefix is `#T#8C#800W`, the continuation prefix `#8C#800W`. EN requires one additional `#8C` immediately after each prefix. Allow up to two JP or three EN nonempty plain rows separated by `01`. Each page ends at `02` and the record at `00`. Require the same ordered keys, unique within each command. Use `single` or `anchored`. Exclude equal-count inference for these frames.

The reader checks both frames, exact spans and page method again at lookup. Only the selected English page is decoded for output. Printable commands remain in that result. The renderer handles their display. Missing identity, asymmetric framing, a changed anchor or a mismatched span withholds English. Quest list names and Active Voice have separate table providers.

### Item notices

The [v4 additions](../investigations/cs3-item-notices/README.md) require an independently paired no-speaker Talk (`22 ff ff`) with one complete page in each language. Match one to three distinct **direct** item IDs in the same order. Consume both little-endian bytes after `10` before looking for delimiters. Each Japanese row starts with `0c 10 <id> 07` and has a plain suffix. English may put literal text before a name and use different line breaks. Both records end with `06 02 00`. Verify each original span independently. Use only the conservative `single` page method.

At preparation and each selected item lookup, verify `data/text/dat_en/t_item_en.tbl` against the pinned SHA-256, framing, counts and record lengths. Only a unique ordinary `item` record qualifies. Its name begins 128 bytes after the flags string's terminator. Substitute this installed UTF-8 name at the corresponding English operand and preserve English literals and authored line breaks. The index stores metadata only. No persistent name cache is needed.

Missing or changed table data, unknown or ambiguous entries, repeated IDs, different operand order, unsupported layouts and runtime selection (`9998`) withhold the item mapping. Other pages remain available. In particular, two scripts can display identical Japanese and use different English. Only a qualified execution identity selects between them.

### Automatic placement

Auto measures the actual wrapped subtitle against a protected Japanese text area. It prefers top center, then tries bottom center. When evidence is pending or unavailable, or both positions intersect the protected area, English stays hidden until useful evidence or a new page arrives. Manual Top and Bottom overrides place English at the selected edge.

Dismissal-bound native cell geometry supplies a padded extent in the current client. On explicit native failure the first placement attempt can start 450 ms after capture, once binding has also settled. A native path that stays pending has a two-second opportunity. The first attempt uses the full client. The retry can use a crop proposed by the optional #15 color detector before trying full-client Windows OCR again. The crop must supply corroborating text.

Windows placement needs at least half of the projected tokens, with a minimum of three. An unmatched authored row of up to four tokens can be covered by the band when its adjacent authored row has at least five aligned Japanese tokens. Short rows outside the observed extent receive extra vertical clearance. The existing speaker-label and character alignment rules still govern dictionary cells. A Shift lookup request takes priority and can cancel a placement capture or OCR stage. A current Windows dictionary result can supply corroborated placement from the same frame. Placement runs independently of dictionary activation.

With `--hybrid-ocr`, the second placement attempt for a bound ordinary dialogue page can also check full-client PP-OCRv5 after Windows cannot establish a safe area. Require at least two authored token rows and at least five aligned Japanese characters in one Windows row. The PP result must independently extend the Windows positions on that frame, represent at least five Japanese characters on every row, pass the [dialogue consistency checks](cs3-positioning-contract.md#ocr-fallback) and satisfy the same protected-band rules. The log source is `pp-ocrv5-mobile`. A standalone placement job never publishes lookup cells. A newly published Shift retry can also supply this evidence for a current request with no placement, logged as `dictionary-pp-ocrv5-mobile`. English still requires its own verified source and displayed page.

For the four #42 forms, the existing second Windows attempt waits until at least two seconds after capture to allow reveal. The single-line `0b` notice with trailing `06` can also reuse a newly published Shift dictionary result from PP-OCRv5 Mobile. It needs the same current subtitle request, viewport and position revision, one matched row, exactly all projected token indices in order, no withheld speaker cells and a passing protected-band check. An existing placement takes precedence. This reuse adds no OCR request. The log source is `dictionary-pp-ocrv5-mobile`.

The OCR band's result is tied to the attachment, occurrence and viewport epoch. Native geometry takes priority when it arrives. The renderer can reuse the displayed bitmap when new placement evidence leads to the same measured position. Capture turnover, an unsafe position or a stale viewport still clears it. A position-only window move preserves client-local geometry. After focus loss or a viewport change, open a fresh page. Native cells and OCR bands approximate where the Japanese text is drawn. Missing Windows components, unreadable rows, unbound dialogue and unusual layouts can leave English hidden. [Evidence and limitations](../investigations/cs3-live-official-subtitles.md#native-first-scheduling-and-stable-rendering)

#### Optional panel-assisted retry

Reuse the existing hybrid OCR environment at `.local/ocr-env` or configured through `SHIZURU_OCR_PYTHON`. For placement alone, the worker needs these three packages. From the repository root, create the environment if needed.

```powershell
if (-not (Test-Path -LiteralPath .local/ocr-env/Scripts/python.exe)) {
    .\.venv\Scripts\python.exe -m venv .local/ocr-env
}
.\.local\ocr-env\Scripts\python.exe -m pip install opencv-python==5.1.0.95 numpy==2.5.5 psutil==7.2.2
```

The default subtitle launch picks up this environment. A missing or unsuccessful detector leaves the retry available on the full client. The optional hybrid path for dictionary and Auto retries requires the separate model setup. [Hybrid OCR setup](../../README.md#opt-in-hybrid-ocr-trial)
