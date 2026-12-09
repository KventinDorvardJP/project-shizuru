# CS3 execution identity and local English dialogue

## Finding

**Feasible on the fingerprinted Japanese Steam build for a qualified subset.** Six naturally displayed pages led from the Japanese VM to four physical commands in three installed talk scripts. Each command resolved to an English record through the script, named function and control flow, without searching Japanese dialogue. The evidence for an individual English page varies. One live display qualified automatically for a single English page. The other five qualified for the enclosing English command.

Across the installed scenario and talk scripts, the conservative check accepted **22,333 of 54,916 decoded Japanese commands**. Repeated commands with indistinguishable headers in the same branch account for most abstentions. Of 179 earlier private gameplay specimens, 103 qualified for a specific English page and two more for the record alone. These are structural results on a particular resource pair. Semantic accuracy across the story and support for every dialogue route remain inconclusive.

Consider a local CS3 reader alongside TITDB. Let capture emit optional execution metadata and let a separate worker handle translation on demand. The approved Phase 5 direction still gives TITDB priority. This investigation introduces only research probes. [Assignment](https://github.com/KventinDorvardJP/project-shizuru/issues/16) · [Translation architecture](../../../ARCHITECTURE.md#9-translation-subsystem) · [Phase 3B](../../../ROADMAP.md#phase-3b--native-script-metadata)

## Build and resource pair

Investigated on 2026-12-09 from Shizuru `4b8626eacb3cf7ec0f341381f198ab382580fb3b`. Windows 11 x64 build 26300, CPython 3.12.10, Frida 17.30.1 QuickJS. Steam app 991270, build 16668702, installed manifest 3631129077322616883. Japanese `bin/x64/ed8_3_PC_JP.exe` SHA-256 `d9016f20dc5b7edee40c1e8128d8badc0103491296b343984d687e2317411f53`. The observer used the project executable check before attaching.

The install contains directly readable compiled resources under `data/scripts/<family>/dat` and `dat_en`. The audit enumerated filenames separately in each directory. French resources also exist. The paired-manifest hash covers a sorted JSON list of filename, full Japanese file SHA-256 and full English file SHA-256, using the serialization in the audit.

| Family | Japanese files | English files | Same filename | Pairs with all function starts equal | Byte-identical pairs |
| --- | ---: | ---: | ---: | ---: | ---: |
| scena | 364 | 364 | 364 | 33 | 26 |
| talk | 96 | 96 | 96 | 51 | 2 |
| ani | 299 | 299 | 299 | — | — |
| battle | 474 | 475 | 474 | — | — |
| book | 18 | 18 | 18 | — | — |
| minigame | 2 | 2 | 2 | — | — |

Scenario pair manifest `dc154682e645e08742a6082317b75cabed9e028c085eab01feca8d2869e23be2`. Talk pair manifest `fd57edb6263793ac5c928c4d672a9dfad2bbd1def9797c5ccafa1f9712fdc10e`. All 460 scenario/talk pairs agreed on the internal script name and ordered function names. In 77 scenario scripts at least one name occurred more than once, including unnamed entries. Bind caches to both file digests, the executable fingerprint and parser revision. A matching filename or Steam build ID alone gives insufficient assurance after a language update or a local override.

## From resource loading to display

The following RVAs are static observations from the qualified Japanese executable. The preparation and display checks in the next section are live observations.

| Stage | Evidence on this build |
| --- | --- |
| Select and read a script | The talk path at `0x258116` formats `data/scripts/talk/dat/%s.dat` and calls `0x3c0150` at `0x258195`. The scenario path at `0x2bf030` formats `data/scripts/scena/dat/%s.dat` and reaches the same loader at `0x2bf088`. Other callers select system and common talk assets. The loader allocates storage, reads into it at `0x3c02dc`, records pointers at owner offsets `+0x6b8/+0x6c0`, checks the 32-byte header size and copies the name from the file-relative offset at header `+4`. Calling it would change game state. |
| Select a function | On the path through `0x3be09e–0x3be0e2`, the loaded resource becomes the temporary execution context's base. At `0x3e8330`, the name search reads the base at context `+0x70`, the name-table offset at file `+0x10` and the count at `+0x14`. It compares names reached through 16-bit offsets and passes the matched index to `0x3e8460`. Helper `0x3bd090` bounds-checks index × 4 and reads a 32-bit file offset from the entry table at file `+8`. The caller writes the result to context `+0x78`. The offline parser checks ordered function extents, then requires a decoded instruction boundary within the unique named function. |
| Dispatch | At `0x3bdd71–0x3bdd8a`, the loop reads the opcode at **script base + 32-bit PC**, stores the opcode at context `+0x84` and calls owner virtual slot `+0x18` with that context. The talk owner vtable at `0x7ed0a8` points this slot at `0x3bda60`, which indexes 16-byte entries at `0x1a25fd0`. The initialization around `0x058abd–0x058b28` installs the two handlers below. Another vtable at `0x7ed078` selects a different table. The checks cover two observed textbox paths. |
| Ordinary dialogue | `0x24 ChrTalk`, handler `0x3dfec0`, reads the 16-bit character operand and 32-bit flags, then passes **base + PC + 7** to the text walker at `0x48cbf0`. It retains the execution context in R14 and the original operand in R13. At `0x3e0302` it calls `0x493090`, which stores that pointer at textbox `+0x7b8`. The preparation call at `0x3e0408` reloads the pointer into R8. At `0x3e045e–0x3e0467` the handler writes the next PC from the walker's end pointer minus base. |
| Generic talk and narration | `0x22 Talk`, handler `0x3d94d0`, reads a 16-bit character operand and passes **base + PC + 3** to the same walker. RBP retains the VM and R15 retains the opcode address. The setter at `0x3d95d8` targets an embedded textbox. The call at `0x3d96e1` reloads its source into R8. At `0x3d96eb–0x3d96f8` the next PC is written back. A previously documented narration record has header `22 ff ff` and a leading `0b`. Nine archived displays used this preparation site. |
| Individual display | The two preparation hooks see an operand pointer stored by the setter. The recorder's private byte snapshot is a copy. At `0x301e76` RSI walks the active textbox bytes. Its position inside one prepared page identifies the displayed Japanese slice. A preparation generation and first cursor in that slice distinguish actual displays, including continuations and repeated executions. A prepared multi-page command can contain pages the player has yet to see. |

The on-disk header has eight little-endian 32-bit fields. Besides the tables above it has the entry-table byte size at `+0x0c`, full header extent at `+0x18` and marker `0xabcdef00` at `+0x1c`. Function names and text use nul termination. Text controls can carry zero bytes in their operands, so a byte search for the first zero cannot delimit a command. Community ED83 opcode descriptors independently identify the character, flags and text operands. [ED83 opcode table](https://github.com/Ouroboros/Falcom/blob/069d7d1ec08c9c2b5367b120e482a51390eb5288/Decompiler2/Falcom/ED83/InstructionTable/scena.py) · [Header and name tables](https://github.com/Ouroboros/Falcom/blob/069d7d1ec08c9c2b5367b120e482a51390eb5288/Decompiler2/Falcom/ED83/Parser/scena.py)

## Live evidence

The owner advanced naturally available dialogue once the observer was ready. At each preparation the probe required the opcode at the VM PC, the handler's original operand and the textbox's R8 pointer to agree. At first display it bound RSI to a decoded page and rechecked the complete command bytes. On the host, the full in-memory header and the complete command at that exact PC matched one installed Japanese file among all six families. The same VM address selected three different script bases during this short session. An address by itself would have misidentified the resource.

| Observed script | JP PC → EN PC (hex) | Displayed JP page starts relative to text operand | English evidence |
| --- | --- | --- | --- |
| `tk_tita` | `6254 → 4be1` | 0, 65 | Two pages on each side. The target block agreed within a function with an extra English instruction elsewhere. |
| `tk_tita` | `630b → 4c70` | 0 | Single page on each side. Official English page digest `28eff46b1ccf6377fcb8ebfd35c4bd4ba7970e10692c1d2ee40e1cc7c700debc`. |
| `tk_fredy` | `27b2 → 23df` | 0, 83 | Two pages on each side. The normalized whole function agreed. |
| `tk_sandy` | `33aa → 2ae4` | 0 | First page observed from a two-page command. The normalized whole function agreed. |

These are four unique commands and six displays. Private bilingual inspection of the two complete unvoiced exchanges confirmed that their thought breaks lined up on both pages. The single-page reply also matched. The automatic rule withheld individual-page selection for all five displays from multi-page commands. The unobserved continuation was excluded from human review. The observer completed, unloaded and detached. The game process was responsive afterward.

The saved evidence from Issue #8 supplies a check for genuinely repeated dialogue. Two displays with identical Japanese body text came from distinct `t2200` instructions at `0x46e4` and `0x4751`. The local reader resolved them to `0x4200` and `0x424a` in English. Their English page digests are identical and their complete English command digests differ. The narration command at JP `0xc337` resolved to EN `0xb88b`. These three JP locations come from the earlier source investigation. They were checked offline against the installed pair. [Earlier capture, duplicates and narration](../cs3-control-family-coverage.md)

## Cross-language decision rule

1. Resolve the current **Japanese** resource and PC. Keep the occurrence generation and Japanese page byte span separate. Look up the English resource by family and filename, check the internal name, then find the Japanese function's unique name in the English table.
2. Decode both functions from their own entries with the pinned community instruction reader. Follow explicit branch targets and fallthrough. Reject escaped edges, overlapping instructions, invalid operands or decode failures. Compare the ordered basic blocks, branch predicates, switch operands, successor blocks and fallthroughs. Rewrite verified branch addresses to their target block numbers for comparison.
3. Within the candidate block compare every instruction in order. Mask the dialogue text operand, the display-name string in `0x1d CreateChr` and the string in `0x27`. Retain character IDs, flags, model strings and other operand bytes. An edit in a separate block can qualify only if the complete function's branch structure and the target block agree. The PC identifies a particular slot in this verified block. A command ordinal alone has no admission path.
4. Reject conflicting readable voice sequences. Where the same dialogue header repeats inside a block, require an identical, unique nonzero voice sequence within that header group in each language. An unreadable competing sequence, repeated sequence or unvoiced tie causes abstention. A shared voice key outside this context cannot select a command.
5. Read the English UTF-8 operand externally. The narrow page reader accepts bounded `02` endings, `02 03` continuations, authored newlines, `0b` and four-byte `11` voice operands. It preserves printable control strings in the diagnostic projection. One JP and one EN page with agreeing voice metadata give a single-page result. For multiple pages, require the same ordered page voice lists and a unique, nonzero leading key on the requested page in both records. Otherwise retain command-level evidence and withhold the page. Split/merged counts, silently redistributed sentences, repeated or zero voice keys, and an unsupported control invalidate a simple page-index rule.

The resource and PC identify the executed Japanese instruction deterministically on the live paths tested. The English mapping is an inference from the two compiled programs. A localization can change meaning or exchange two strings while preserving the surrounding code. Even a successful structural comparison cannot detect every editorial change. Showing an entire multi-page command on its first display could reveal later dialogue. Expose only a qualified page on demand.

## Installed-script census

The audit attempted named scenario/talk code functions, following the ED83 function classification and omitting unnamed or data entries. Of 15,683 table entries, it excluded 2,917 by this rule, and one function pair failed the instruction checks. The 12,765 decoded pairs contained 54,916 Japanese and 54,915 English `Talk/ChrTalk` commands. Two functions differed in command count. One contained two Japanese commands and zero English commands. Counts include compiled paths the player may never take, debug scripts and possible non-dialogue tokens.

| Outcome per decoded Japanese command | Count |
| --- | ---: |
| Qualified with the whole normalized function equal | 18,634 |
| Qualified with the target block equal and matching function control flow | 3,699 |
| Repeated header without a distinguishing command anchor | 29,397 |
| Different function control flow | 2,225 |
| Different target block | 959 |
| Conflicting voice sequence | 2 |

Only 222 of the 22,333 qualified pairs had the same absolute opcode offset. Even within the conservative group there were 250 distinct Japanese single-page text projections associated with multiple English projections, and 587 nonzero voice IDs reused across Japanese commands. The audit compares projections byte-for-byte after decoding, with printable controls retained. These counters never participate in record selection.

Of the qualified commands, 932 were outside the narrow page reader on at least one side. Among the other 21,401 pairs, 8,627 changed the authored line count on at least one corresponding page. All 21,401 had equal page counts. This result supplies no bound on splits or merges in excluded records, and equal counts supply no semantic proof of equal page breaks. The reader admitted 12,949 Japanese pages as singleton counterparts and 3,732 via within-record voice anchors. It retained 16,508 at command level. Synthetic split, merge, equal-count unvoiced, repeated-key and reordered-key checks exercise the abstention paths.

### Earlier private gameplay

The 179 saved native specimens contained 165 distinct raw byte slices. Each had a display cursor and an observed preparation slice through its boundary. These older records omit the VM base and PC. For this retrospective check only, the audit searched exact **binary Japanese slices** across all 1,253 Japanese scripts. It used the saved preparation-site opcode, page offset and operand width to recover candidate PCs, and checked the instruction boundary and page extent. This method can establish a retrospective candidate. The fresh live method gets the PC directly before reading any dialogue.

| Outcome per archived display | Generic talk `22` | Character talk `24` |
| --- | ---: | ---: |
| Qualified single English page | 1 | 31 |
| Qualified page with matching voice anchor | 0 | 71 |
| English record only | 0 | 2 |
| Repeated command could not be distinguished | 4 | 63 |
| Different control flow | 3 | 0 |
| Ambiguous JP candidate or 128-hit search cap | 1 | 3 |

Three searches had multiple candidate PCs. One reached the search cap. Thus 103 archived displays had a specific English page, two more had an English record, and 74 abstained. The recorder's mix of failures and controls came from earlier research sessions. These totals do not estimate everyday success rates.

## Cost, limits and recommendation

The observer used two preparation hooks and a first-display cursor hook, disarming the latter after all prepared pages were seen or on replacement. It read a bounded header and command at preparation and rechecked the command at display. It executed zero game functions for English lookup. The offline run over both installed languages, live receipts, examples and specimens took about 44 seconds on this machine. A separate process took 102 ms for the first six lookups including decoding and the diagnostic function survey. Repeating those six lookups 100 times with warm caches took a median 7.9 µs and a 95th percentile of 17.7 µs per lookup, excluding output. Frame pacing and incremental hook cost were unmeasured.

An implementation proposal could cache a verified resource generation and move file I/O, decoding, structural validation and English retrieval to a worker. Keep the in-process observation to the qualified VM fields and displayed occurrence. Invalidate on a new preparation, detach, differing executable/resource hashes, missing English file, ambiguous resource or function, unknown handler or stale display. The live proof compared the loaded header and full target command to disk. A mod could alter other instructions while leaving both byte ranges intact. A persistent cache would need to verify the full loaded asset or establish equally strong loader provenance.

Current evidence covers live `0x24` talk and older `0x22` displays. Live scenario loading, nested interpreter contexts, concurrent textboxes, non-VM messages, battle/active-voice tables, menus, other builds and other languages need separate evidence. The diagnostic uses the capture decoder's current-preparation semantics. An application would need per-owner/generation correlation if multiple preparations can overlap.

For TITDB, the verified script stem gives a practical search constraint. The pinned CS3 extractor derives `fname` from the file stem, traverses decompiled functions, filters some calls, aligns dialogue per scene using a longest common subsequence on scene/kind/character, and generates its own per-file row numbers. The native PC, block slot, page index and function table index cannot serve directly as TITDB row IDs. Deployed database contents were outside this comparison. Use existing contextual matching when native identity or cross-language correspondence is unavailable. [TITDB CS3 extractor](https://github.com/the-database/trails-in-the-database/blob/f9b87a3750ed05255f522f646d10a4d11e4096f6/extract/8D-cs3-extractscripts-database.py)

## Reproduction

Use a local installation and the project's existing Frida environment for the optional observer. The offline probe calls the instruction decoder in Ouroboros's Decompiler2 in an isolated research environment. It never generates or executes a decompiled script. Upstream's ED83 reader and PyLibs are separately obtained tools. Their inspected revisions supplied no project-wide license grant for redistribution of these modules. No upstream implementation was copied into this repository. TwnKey's MIT-licensed SenScriptsDecompiler is a candidate for a distributable parser and itself points CS3 users to Ouroboros. Its output was not validated here. [Decompiler2 instructions](https://github.com/Ouroboros/Falcom/wiki/Decompiler2-ED8-Usage) · [Pinned PyLibs](https://github.com/Ouroboros/PyLibs/tree/5a66576b3e58ab078eab72994ba990dc851df5dd) · [SenScriptsDecompiler](https://github.com/TwnKey/SenScriptsDecompiler)

From the repository root, prepare the two public source checkouts in the Git-ignored directory and create the isolated environment. The pinned Falcom checkout only needs `Decompiler2`.

```powershell
git clone --filter=blob:none --sparse https://github.com/Ouroboros/Falcom .local/i16-falcom
git -C .local/i16-falcom checkout 069d7d1ec08c9c2b5367b120e482a51390eb5288
git -C .local/i16-falcom sparse-checkout set Decompiler2
git clone https://github.com/Ouroboros/PyLibs .local/i16-pylibs
git -C .local/i16-pylibs checkout 5a66576b3e58ab078eab72994ba990dc851df5dd
.\.venv\Scripts\python.exe -m venv .local/i16-env
.\.local\i16-env\Scripts\python.exe -m pip install .local/i16-pylibs
$env:PYTHONPATH = (Resolve-Path .local/i16-falcom/Decompiler2).Path
$probe = 'docs/investigations/cs3-script-identity'
$resources = 'C:/Program Files (x86)/Steam/steamapps/common/The Legend of Heroes Trails of Cold Steel III/data/scripts'
.\.local\i16-env\Scripts\python.exe "$probe/checks.py" -v
.\.local\i16-env\Scripts\python.exe "$probe/audit.py" $resources --examples --census
```

The examples recompute the reported live file offsets and three earlier source locations from disk. To check the privately retained runtime evidence, add `--live .local/i16-live.jsonl --specimens .local/cs3-specimens`. A new observation requires a naturally available conversation and the qualified Japanese game. The owner can advance after the ready event. The observer ends after six displays or its deadline.

```powershell
.\.venv\Scripts\python.exe "$probe/observe.py" --seconds 240 | Tee-Object -FilePath .local/i16-new-live.jsonl
.\.local\i16-env\Scripts\python.exe "$probe/audit.py" $resources --live .local/i16-new-live.jsonl
```

For an independent static check, use MSVC `dumpbin /disasm:nobytes /range:0x1403DFEC0,0x1403DFF30` on the hash-qualified executable. Apply the same preferred image base `0x140000000` to the loader, dispatch, setter and generic-handler RVAs above.

All five isolated synthetic checks, 69 repository Python tests and 39 JavaScript capture tests passed. In a separate offline check, replacing either hash on the first live receipt produced `receipt-mismatch`. Moving its page start by one byte produced `jp-page-boundary`. Moving its PC by one byte produced `pc-is-not-a-decoded-dialogue`. Kagari's independent review and owner acceptance remain pending.
