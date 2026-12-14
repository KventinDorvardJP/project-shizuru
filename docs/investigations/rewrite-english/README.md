# Rewrite+ English scenario correspondence

**[Run the experimental English preview](PREVIEW.md)** · The [owner's #51 amendment](https://github.com/KventinDorvardJP/project-shizuru/issues/51#issuecomment-7701752368) authorizes a separate click-through display for personal evaluation, including clearly marked record-only candidates. The investigation below describes the original strict resolver, which still withholds those literals.

[Issue #51](https://github.com/KventinDorvardJP/project-shizuru/issues/51) · [Japanese capture](../rewrite-capture.md) · [Native page evidence](../rewrite-positioning.md) · [Provider precedent](../../specifications/cs3-local-official-english.md#live-overlay)

**2026-12-14 · Partially feasible.** On the tested Japanese build we can identify the current literal directly from the VM and find a corresponding English record without reading from the start of the route. All ten fresh completed Japanese pages had structural English counterparts. Four passed the prototype's page checks, including both visual wraps. Six had a unique matching voice cue, but a preceding script call left the English page boundary unresolved. The reader withheld their text. The original trial ran without a display.

The strongest evidence is the combination of loaded scene identity, a specific executed instruction, a fully consumed and revealed Japanese span, and a separately located English command between verified boundaries. Using a shared numeric offset, read flag, line number or matching Japanese text alone is unsafe. **Investigate the unresolved call and overflow cases before production.**

## Evidence and resources

The starting point was [accepted #50](https://github.com/KventinDorvardJP/project-shizuru/issues/50#issuecomment-7700651756) on [`1bbcfa0`](https://github.com/KventinDorvardJP/project-shizuru/commit/1bbcfa040c6dbe13d6deabba16778bf9df0f9f79). The [research scripts and fixtures](https://github.com/KventinDorvardJP/project-shizuru/commit/d2a975401f2061535e34e3a6b635d000ad6dbd58) consolidate the working probes. Kotarou built the offline reader and comparison. Astra traced native execution and built the identity sampler. Kagari checked the files, loaded contents, dispatch paths, source lines and correspondence, ran the live host and repeated the offline checks. The owner operated the game. See the [assignments](https://github.com/KventinDorvardJP/project-shizuru/issues/51#issuecomment-7700784732) and [confirmed settings](https://github.com/KventinDorvardJP/project-shizuru/issues/51#issuecomment-7700838743).

The requested settings matched each session's local turn context. Kagari and Astra used `gpt-6.3-astra` at Max. Kotarou used `gpt-6.2-sol` at Max. No model or reasoning substitutions were needed.

The host ran Windows 11 x64, CPython 3.12.10 x64, Frida 17.30.1 with IA-32 QJS and Node 24.22.2. The local Japanese game directory was `C:\Games\Key\Rewrite_PLUS`. The owner confirmed the extra dot in the issue was a typo. Both packages remained read-only.

| File relative to the game directory | Bytes | SHA-256 |
| --- | ---: | --- |
| `SiglusEngine.exe` 1.1.101.0, PE32 i386 | 6,003,200 | `739153681fbb0bc1d98f8a41f4e4ee94b35b01c4f61f47b99ba9bbd97ccc5570` |
| `Scene.pck` | 17,338,693 | `39a1d29a48f9d27035e760d5a49c27013d072da9082441589f0a18670334979b` |
| `SceneEN.pck` | 22,602,718 | `b176d779587c21fd661127b8223387f5a31217bb6a1f005b71108e8c1ea203ec` |

**English provenance.** The supplied bytes equal the installed [Steam Rewrite+](https://store.steampowered.com/app/1680000/Rewrite/) copy at `steamapps/common/Rewrite+/SceneEN.pck`. The local `appmanifest_1680000.acf` identified English build 9931954, depot 1680001, manifest 5612779521423029409. The adjacent Steam executable reported 1.1.137.0. In the cached depot manifest I read the [file mapping](https://github.com/SteamDatabase/Protobufs/blob/master/steam/content_manifest.proto) and checked its name, size, content SHA-1 (`434df4624c29d454f98cee8cfb4b2548df7a0168`) and all 22 consecutive chunk hashes against the supplied file. This is local Steam provenance. I did not independently verify a publisher signature or run the English edition. Japanese retail distribution history remains unknown.

**Loaded Japanese content.** On the single verified process, read the VM pointer at main module RVA `0x6d3d38`. VM offsets `0/+4/+8` describe the decoded allocation. Its prefix `[0,0x3b44)` matched the original Japanese file, SHA-256 `68503aeeeb092be83c4964d4a2896d98cc21c06dce06af62dcf243dac0b1e706`. The engine rewrites the directory for decoded sizes. At `+0x3b44` read 160 pairs of 32-bit offset and length relative to `+0x4044`. I independently compared each region by length and SHA-256 with the corresponding local scene decoded in memory. **160/160 matched**, 36,996,750 decoded bytes contiguous through the allocation end. Each start also matched its descriptor. This establishes loaded scenario content for this process. The initial file open and trailing embedded sources were outside the observation.

## What survives localization

Both files have a 92-byte Siglus package header, named property and command tables, a scene directory, compressed scene data and a trailing source section. The Japanese extra transform flag is set and its own embedded material suffices for the reader. The English flag is clear. No external key file is needed.

- All names within each scene directory are unique. **159 of 160 Japanese and 168 English scenes pair by exact name, zero at the same slot.** English has nine unmatched entries, Japanese one. The shifts for matched scenes are +1 (4), +4 (154) and +8 (1). Do not force a match for JP 87 and EN 91. All 148 Japanese global command names survive among 156 English names, with 129 shifted by eight. The property table grows from 49 to 411.
- [Source inspection](source_check.py) found 173 and 190 embedded entries respectively. The original `.ss` files yielded 80 and 81 distinct script IDs. All 80 shared IDs agreed by name. Many scenes lack one. Use the compiled program for execution identity, with source as corroboration.
- [Disassembly](offline_format.py) completed for all 159 matched pairs. 87 contain text on at least one side. Only 64 have identical bytecode. Requiring equal labels and normalized statements as well leaves 34. Equal text counts occur in 118 pairs, equal string counts in 100 and equal conditional branch counts in 142. The following totals exclude unmatched scenes.

| Compiled evidence across paired scenes | Japanese | English |
| --- | ---: | ---: |
| String table entries | 245,427 | 245,351 |
| Text commands | 101,556 | 101,344 |
| Recognized direct literal statements | 101,551 | 101,340 |
| Repeated direct literals beyond first use in each scene | 5,718 | 6,931 |
| Name commands | 55,677 | 55,678 |
| Conditional jumps | 38,977 | 39,551 |
| Voice calls / recognized two-integer calls | 32,039 / 32,037 | 32,039 / 32,037 |
| Text commands immediately before a supported wait statement | 99,791 | 99,773 |

Every paired scene has the same ordered sequence of recognized voice arguments. I independently matched the two integer operands in compiled order. Two calls on each side fall outside this form. Voice numbers can repeat. A name command can supply a separate speaker. Narration can have neither.

### Why the reader abstains

These are zero-based scene slots and bytecode PCs. Source line numbers use the compiler's numbering. I checked the indicated neighborhoods on both sides.

| Location (JP → EN) | Observation | Consequence |
| --- | --- | --- |
| 20 → 24, between unique voice calls at lines 1677 and 1712 | Both intervals have 25 text commands and six names. Advance waits differ, 21 → 22. | Equal counts can hide a changed page break. |
| 72 → 76, voice interval starting at line 1214 | Six texts and six waits become five and five. | A missing step cannot be repaired by indexing the next page. |
| 70 line 4282 → 74 line 4277 | Six text commands and one `r` become five and two amid pauses, indentation and calls. | Authored waits split differently. |
| 69 line 350 → 73 line 349, and 69 line 5953 → 73 line 5947 | Two text operations become one in the first case, one becomes two in the second. Each side keeps one `r` per case. | Combining or splitting literals need not change the number of waits. |
| 85 → 89, line 612 | Three text commands with two ruby calls become one text command without those calls. | Abstain on the changed control sequence. |

The interval comparisons count instructions in file order, without assuming all branches execute. They show structural edits. They cannot distinguish every insertion or deletion from a rewrite, establish semantic alignment, or predict overflow in the English window.

## From a fresh Japanese page to a record

1. **Sample at the admitted call.** [identity.js](identity.js) runs inside the [#48 renderer entry](../rewrite-capture.md#evidence-for-the-capture-point) at `0x1b5740` from `0x2234e6`. The VM handles `CD_TEXT` (`0x31`) at `0x2492d4` and calls the wrapper at `0x249318`. Require its return RVA `0x24931d` at EBP+4, read flag at +8 and fresh argument 1 at +12. Before expansion the wrapper copies scene and flag to `*(main+0x6d3d34) +0x328/+0x32c`. Check both.
2. **Identify the instruction.** VM `+0x64` holds the active scene, `+0x68` the last line marker. At `+0x54` the descriptor vector has stride `0x54`. In this descriptor `+8` points to code, `+0x14/+0x18` to the string index and pool, `+0x40` to the read-flag line table. Subtract the code pointer and five bytes from the IP at VM `+0x60`. Require a direct preceding string push (form 20), correct text opcode and flag, matching line and in-bounds string offset and length in UTF-16 units. Compare the prefix and full active scene digest. A paused IP may already have advanced past the wait instruction. Polling it later is unreliable.
3. **Qualify the displayed span.** [live.py](live.py) compares the exact consumed body with the entire decoded literal and requires the same occurrence's first [completed #49 map](../rewrite-positioning.md#reveal-collection-and-visibility). The admitted local span is `[0, units)`. An indent or visual wrap adds no character. A changed expansion, partial consumption, appended body, unsupported control or missing reveal cannot qualify. A possible queued overflow path calls the wrapper from `0x1288f2` with a different return address and fresh argument zero. It is excluded. True overflow and variable expansion were not observed live.
4. **Confirm the ordinary wait.** After the literal, require a same-line zero-argument `global.r` statement. On the Japanese build, the command dispatch table at `0x1266c4` entry 14 selects `0x125d10`. The secondary table at `0x12922c` entry 25 selects `0x128a08` leading to `0x2250d0`. The ordinary path schedules states 18, 26 and 25, with completion before the advance wait. I checked the call targets, tables and state stores against the mapped image. At a held page, state 26 and IP = text PC + 37 agreed with that sequence. This supports the Japanese script boundary. English renderer capacity is still unknown.
5. **Resolve independently.** [offline.py](offline.py) takes the exact two package snapshots, matches a unique scene name and revalidates the Japanese scene digest, instruction, flag, source line, string ID and span. Look up the English PC and literal in its own program. No previous page, corpus text search, semantic comparison or machine translation is involved. Repeat executions get fresh occurrence IDs. Local jumps and cross-scene transfers can change the PC or scene directly.

### Match rules and candidate counts

The reader groups instructions at line markers. It compares the bytecode, label tables and statement fingerprints. For changed programs, it normalizes line numbers, text and voice read flags, and display/name string indices. It retains opcode order, other operands, resolved non-display string fingerprints and command names. Each pair of bounding statements must be unique in both scenes, adjacent in the shared anchor order and in the same order. It rejects branch targets and transfers in the interval, different lengths, differing statement shapes and differing relative source-line patterns. Matching the structure of a run can still miss content moved between identical statements.

Across changed programs the reader recorded 43,362 shared anchors. It rejected nine intervals for inconsistent anchor order or adjacency, 2,605 for control flow, 95 with fewer English text commands, 20 with more and 900 with other structural differences. It retained 39,612 intervals, including some with no text. An order conflict alone does not prove which line moved.

A page candidate requires a single direct literal, a following wait, a preceding supported wait with only recognized name/voice statements intervening, no branch entry in the page and agreeing speaker and voice context. An opaque far call can support record metadata only under the narrower matching voice, name and wait checks. Other unsupported cases produce no page.

| Disposition of 101,556 Japanese text commands in shared scenes | Count |
| --- | ---: |
| Exact bytecode, flow and statement structure with supported page | 265 |
| Changed program, matched interval and unique voice with supported page | 10,723 |
| Inferred position inside matching structure with supported page | 43,617 |
| Unique voice-linked record only, prior call unresolved | 18,075 |
| Other unproved or unsupported page boundary inside a matched interval | 10,485 |
| No structural candidate | 18,391 |

**54,605 offline page candidates** passed this policy. These are counts of compiled operations, including possibly unreachable code. They measure neither correctness nor gameplay coverage. The 43,617 inferred results need separate qualification. A localization omission or mistranslation is not a reason to change or reject a structurally corresponding official page.

## Live evidence and limits

The owner advanced the supported Japanese game. I waited for each terminal ready acknowledgement, used the existing capture host and a bounded read-only observer, and detached both times with exit 0. The sandbox denied Frida attachment, so both runs used approved access outside it. The first used a local wrapper around the preliminary decoder with both file hashes checked. The second used the integrated pair reader. Both used the same native and whole-literal checks. No stale held page was emitted. No input was automated. The game remained running.

There were six completed submissions in A (one advance followed by five reported advances) and four in B. All were named speech in slot 69 → 73. All ten matched the native Japanese span. For all ten on **both** sides, the literal or its quoted escape spelling appeared on the indexed embedded source line ending in `R`. This is corroboration of the record, independent of whether the prior page was closed. English retrieval took place offline from the private identifiers. Each cell below gives **PC / string ID / UTF-16 pool start + length**. Adding length gives the exclusive end.

| Run and page | Japanese | English | Result |
| --- | --- | --- | --- |
| A1 | 1196733 / 10089 / 41327 + 6 | 1197119 / 10099 / 230119 + 12 | Record only |
| A2 | 1197080 / 10091 / 259 + 24 | 1197466 / 10101 / 188116 + 62 | Record only |
| A3 | 1197427 / 10093 / 64884 + 18 | 1197813 / 10103 / 314903 + 24 | Record only |
| A4 | 1197552 / 10095 / 53343 + 7 | 1197938 / 10105 / 366307 + 19 | Inferred |
| A5 | 1197899 / 10097 / 111675 + 20 | 1198285 / 10107 / 153303 + 29 | Record only |
| A6 | 1198024 / 10099 / 30983 + 5 | 1198410 / 10109 / 225818 + 9 | Inferred |
| B1 | 1198371 / 10101 / 195884 + 9 | 1198757 / 10111 / 74329 + 23 | Record only |
| B2 | 1198718 / 10103 / 162976 + 21 | 1199104 / 10113 / 28532 + 34 | Record only |
| B3 | 1198937 / 10105 / 63156 + 30 | 1199323 / 10115 / 308200 + 108 | Unique voice, two Japanese rows |
| B4 | 1199156 / 10107 / 91870 + 33 | 1199542 / 10117 / 321986 + 53 | Unique voice, two Japanese rows |

The first reader missed the void pop following the voice call. Kotarou corrected the recognized form. Six voiced records still have a preceding `global.farcall` whose nested effects are unqualified. Their English text stays unavailable. I replayed all ten in reverse twice and checked the four returned literals directly against their encoded spans. Changed scene and prefix hashes, PC, source line, string ID, offset, length and read flag were rejected. A1 alone illustrates the danger of shared flags. JP flag 8486 corresponds to EN 8496. EN 8486 belongs to a different voice.

**Separate retrospective check.** For narration, wrapping and duplicates I compared the private 51 completed bodies from [#49's second attachment](../rewrite-positioning.md#live-diagnostic-qualification) to the ordered compiled literals of scene 69. One contiguous run matched all 51 starting at zero-based text ordinal 6983. These are modeled PCs, since #49 captured no live IP. Independent lookup at those PCs gave nine unique-voice and 21 inferred candidates, including wrapped narration on pages 34 and 35. The other 21 abstained. Identical five-unit bodies on pages 9 and 36 occurred 135 times in the scene. Their modeled PCs 1186902 and 1190192 led to abstention and a unique-voice match respectively. Across that scene, 18 distinct repeated Japanese bodies had more than one English literal among eligible candidates. Text alone loses occurrence identity.

The original strict trial covered no live route change, reload, overflow or English display comparison. The later [preview trial](PREVIEW.md#owner-trial-on-2026-12-14) let the owner compare English candidates with the Japanese game. Repeated PCs and reload have synthetic coverage. The earlier [#48 repeated save](../rewrite-capture.md#live-checks) established repeated capture only. The ten fresh samples cannot qualify other scripts, font settings, controls or routes.

## Recommendation and review

**Accept the bounded investigation.** A focused follow-up should qualify the common preceding call and the safe English span for a complete single-wait record. Start with the six withheld cases and the two wraps. Compare the relevant helper paths and, only if authorized, the official English edition's own layout and continuation behavior in its separate installation. Use the edited wait intervals as negative controls. Abstain on unexplained splits or merges, partial spans and conflicting evidence. No adjacent English text should be exposed. An English script wait alone cannot exclude runtime overflow.

For a subsequent authorized implementation:

- Keep Siglus-specific execution identity and page validation optional. Verify the executable, both package digests and loaded Japanese content per attachment. Bind an immutable resource generation to the session. Invalidate on changed installation, scene storage or failed provenance checks. Keep capture and Yomitan independent.
- Resolve by scene identity, instruction and displayed span. Prefer exact structure and unique voice with proved boundaries. Keep inferred matches distinguishable and separately qualified. Preserve the English source exactly, with method, resource, instruction, span and explicit unavailable reason. Avoid a bilingual database, sequential reader or approximate text fallback.
- **P2 production risk.** The probe copies and hashes up to 2,175,550 bytes per submission on the game thread. The Python prototype disassembles a scene pair on demand. A single reverse replay of ten records took about 2.2 seconds including the first scene parse, then about 16 ms cached for all ten, excluding package opening. These are local observations, not latency guarantees. Move expensive validation off the renderer path while preserving scene lifetime checks. Consider a build-qualified, versioned metadata-only index with validated offsets and a bounded decoded-scene cache. Read the requested English literal locally. Do not persist the string pools.
- Reuse [`PageTranslations`](../../../shizuru/translation.py) and the [official output contract](../../specifications/cs3-local-official-english.md#live-overlay). [RewriteState](../../../overlay/rewrite.cjs) currently filters for active pages and sessions. It would need explicit result handling, a Siglus-safe plain-text presentation path and retirement on replacement, reset, hide, map expiry, viewport change, detach or shutdown. Validate the current session and page again before presentation. No shared provider or launcher behavior changed here.

No unresolved P0 or P1 finding blocks the research conclusion. Incomplete page evidence blocks broader production use. No review or owner acceptance of a new architecture is implied.

## Reproduce privately

Use the [project interpreter](../../../README.md#building-and-running). The research-only dependency is the pure Python wheel [siglus-ssu 0.5.10](https://pypi.org/project/siglus-ssu/0.5.10/), profile 0. Its [license](https://github.com/Jirehlov/SiglusSceneScriptUtility/blob/73f0e8a561613ee03ef16e0bcff3909af95998f8/LICENSE) offers Unlicense or 0BSD for code and Unicode-3.0 for character tables. The existing Frida binding's license is recorded in [#48](../rewrite-capture.md#provenance). No tool source, wheel, key or game data is redistributed. Review those terms and retain required notices if packaging dependencies later. Internal library interfaces are version-specific. Use the silent embedded-only reader. The upstream automatic resolver can print sensitive material to stderr.

In a fresh PowerShell session at the repository root, use the already staged ignored reader directory below or unpack the named wheel there with the verification commands. The project environment and requirements remain unchanged.

```powershell
$d = 'docs/investigations/rewrite-english'
$game = 'C:\Games\Key\Rewrite_PLUS'
$work = '.local/issue51'
$reader = "$work/kotarou/tool"
# For a fresh setup, download the py3-none-any wheel from the linked PyPI release into $work.
$wheel = "$work/siglus_ssu-0.5.10-py3-none-any.whl"
if (-not (Test-Path -LiteralPath "$reader/siglus_ssu")) {
    if ((Get-FileHash -LiteralPath $wheel -Algorithm SHA256).Hash -ne 'c52f5baab3a936400f0be1430111ef37ad32a95f49537fa1ff88f3d671f2c441') {
        throw 'Unexpected reader digest'
    }
    .\.venv\Scripts\python.exe -B -m zipfile -e $wheel $reader
}
$env:PYTHONPATH = "$($PWD.Path);$((Resolve-Path $reader).Path)"
.\.venv\Scripts\python.exe -B "$d/offline.py" "$game/Scene.pck" "$game/SceneEN.pck"
.\.venv\Scripts\python.exe -B "$d/source_check.py" $game
.\.venv\Scripts\python.exe -B -m unittest discover -s $d -p 'test_*.py' -v
node --test "$d/test_identity.cjs"
```

Append `--scene 69` to the comparison for one pair. To check an edited line, inspect the corresponding `Pair.jp.scene(slot)` and `Pair.en.scene(slot)` statement groups by `line`. Count `CD_TEXT`, `CD_NAME` and `global.r` in their effects. For voice intervals, count from the first indicated voice statement up to the next voice statement, exclusive, checking both endpoint arguments and uniqueness on both sides. Do not print string tables or source lines. The native trace used scoped Windows process reads and MSVC 14.51.36231 dumpbin on temporary mapped instruction slices. Recheck the RVAs above on the verified build. The diagnostic itself does not require dumpbin.

For an authorized live repeat, keep one supported Japanese process open at a safe point without competing hooks. The local operator starts the probe. Only the owner advances the game after `rewrite: ready`. Let each page finish. Ctrl+C or timeout detaches and leaves the game running. Keep the observations private. One file represents one attachment. The ordinary console text is discarded.

```powershell
$observations = "$work/pages-$([guid]::NewGuid()).jsonl"
.\.venv\Scripts\python.exe -B "$d/live.py" --seconds 180 > $observations
.\.venv\Scripts\python.exe -B "$d/replay.py" $game $observations
.\.venv\Scripts\python.exe -B "$d/source_check.py" $game $observations
```

[Replay](replay.py) trusts locally generated complete-map receipts. It never prints English. Check `retrieved` separately from `en_record`. The optional source audit checks for literal or quote-escaped substring presence and a trailing `R` on the reported line. It cannot prove a boundary by itself. The prototype keeps the two archive snapshots and one parsed pair in memory. The source audit additionally decodes source entries transiently.

Seven Python and two Node research tests passed. A separate in-memory run of the ten existing positioning fixtures with the composed research script also passed after accounting for the extra identity field on synthetic starts. No full regression, live CS3 check or production integration was part of this investigation.
