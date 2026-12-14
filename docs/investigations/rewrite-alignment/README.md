# Rewrite+ offline correspondence and private SQLite lookup

[Issue #53](https://github.com/KventinDorvardJP/project-shizuru/issues/53) · 2026-12-15 · [Accepted #52 reference](https://github.com/KventinDorvardJP/project-shizuru/issues/52#issuecomment-7703885795) · [Run the study](#reproduce-privately)

**Feasible for inspection and faster first lookup. Keep the [#52 provider](../../specifications/rewrite-official-english.md) in use.** Precomputing its results removes disassembly from lookup. Wider alignment finds credible records around edits, including a Japanese line that splits in English and a pair that merges. It also loses 464 existing results. No route-wide accuracy gain or English renderer boundary has been established. The prototype returns English only for the selected #52 policy. The new links are metadata for investigation.

If further work is authorized, test the strongest *additional* single-literal cases against independent occurrence and page evidence. Start with the 509 voiced cases and keep unvoiced inference separate. Retain #52 wherever the proposed alignment abstains. Consider a metadata index for cold latency independently of changing correspondence policy. No change to provider defaults, game, overlay, launcher or project architecture is proposed for acceptance here.

## What the comparison measures

I used the [accepted revision](https://github.com/KventinDorvardJP/project-shizuru/commit/79724981deea523026a7181fa169f701a0e5e894) and [research code](https://github.com/KventinDorvardJP/project-shizuru/commit/199aa96efa2d49a29613ca0466387e024afcdf45). On Windows 11 x64, CPython 3.12.10, SQLite 3.49.1, I rechecked the size and SHA-256 of all three [specified files](../../specifications/rewrite-official-english.md#supported-files) using the existing pinned siglus-ssu 0.5.10 profile 0 reader. The Japanese executable was 1.1.101.0. The English file matched the hash previously traced to [Steam build 9931954](../rewrite-english/README.md#evidence-and-resources). I did not repeat the depot or live loaded-memory checks. The Japanese game was running. Work was offline on read-only file snapshots.

The decoder paired 159 unique scene names among 160 Japanese and 168 English scenes. Paired scenes had **101,556 Japanese and 101,344 English compiled text commands**. Everything below uses these scenes. JP 87 had 78 unpaired commands. EN 91 had 1,301 and EN 163 had five. Unpaired EN 0, 5, 6, 7, 164, 165 and 166 had none. No cross-name pairing was attempted.

A command is an instruction. A group here is an ordered set of direct literals on one authored line ending in a single recognized `global.r` advance wait. A displayed span also depends on actual execution, consumption, reveal, other calls and overflow. File order includes alternatives and potentially unreachable code. None of these counts measures how often a player sees a correct subtitle.

### Baseline and pilot

[study.py](study.py) calls both actual [#52 readers](../../../shizuru/engines/siglus/rewrite/english.py), sharing their parsed pair and policy-independent alignment. It reconstructs the full Japanese span and models a fresh complete identity for every nonempty entry. This includes the four oversize inputs rejected at validation. It records 431 empty entries as ineligible without fabricating a key. Successful strict results must agree on method, English PC and literal in evaluation.

First I built the pilot for 69 → 73 plus JP 20, 70, 72 and 85, covering split, merge, changed wait, missing text and ruby controls. On 27,424 JP / 27,386 EN commands the baseline yielded 15,485 strict and 4,647 additional evaluation results. The proposed alignment yielded 22,763 one-to-one links and nine groups covering 20 more JP commands. It withheld 223 baseline results. Both 69 edits were isolated as groups. The four affected JP 20 commands and the ambiguous five-versus-four run in 72 stayed unresolved. This justified a full run. The final pilot rebuild took 13.58 s and 4,763,648 bytes.

| Actual #52 outcome on paired JP commands | Total | Same one-to-one target proposed | Withheld by proposed alignment |
| --- | ---: | ---: | ---: |
| Strict, exact structure | 265 | 265 | 0 |
| Strict, unique voice | 10,722 | 10,722 | 0 |
| Strict, anchored inference | 43,617 | 43,166 | 451 |
| **Strict total** | **54,604** | **54,153** | **451** |
| Additional voice record only | 18,075 | 18,075 | 0 |
| Additional bounded narration | 2,751 | 2,738 | 13 |
| **Evaluation total including strict** | **75,430** | **74,966** | **464** |

The remaining 26,126 JP commands comprise 431 empty spans, four invalid identities, 18,225 with no structural match, 7,444 unsupported page boundaries and 22 unverified boundaries. The [#51 count](../rewrite-english/README.md#match-rules-and-candidate-counts) was one higher in strict. I replayed JP 84 PC 131809 through the #51 resolver and confirmed a unique-voice result at EN 88 PC 130990. The Japanese line has 151 UTF-16 units. It passes the two script contexts but exceeds the 128-unit native/provider limit. Three oversize commands have new record hypotheses. I corrected the initial screen to exclude all invalid identities from the single-literal subset.

### Proposed relations

[align.py](align.py) starts afresh on each uniquely paired program. The exact-program path checks code, labels, command entries, line structure and PCs. Otherwise, it uses scene-unique matching voice arguments and distinctive non-display command lines with matching operands. It marks both sides of inversions in anchor order. Voice links require matching speaker and statement evidence. Gaps bounded by stationary anchors reject branch entries and transfers. Repeated control commands can refine a gap when unique inside it on both sides.

Within those intervals, the method compares statement signatures, relative line positions and line counts. An unequal literal count can support a collective link at a matching unique voice or for one isolated named group between anchors. A simple in-body pause can separate literals. Complex controls, missing waits, changed line runs and ambiguous gaps are withheld. A matched multi-literal group supplies no per-part correspondence. No translation, semantic scoring, nearest-text search or blanket ordinal fallback is used.

| Proposed relation | Groups | JP commands | EN commands |
| --- | ---: | ---: | ---: |
| One-to-one | 85,923 | 85,923 | 85,923 |
| One-to-many | 1 | 1 | 2 |
| Many-to-one | 13 | 40 | 13 |
| Many-to-many | 20 | 50 | 50 |
| Ambiguous | 13,329 | 13,433 | — |
| Unsupported | 1,807 | 2,109 | — |
| Isolated empty opposite interval | 0 | 0 | — |

15,356 EN commands remain unlinked. Ambiguity includes 7,749 JP commands behind flow boundaries, 4,321 in changed intervals, 1,347 without qualifying anchors and 16 affected by anchor-order conflicts. A missing step within a run cannot identify which line was omitted. Neither a lack of links nor a localization rewrite establishes a deletion.

No retained #52 result changed target. No English PC was reused or out of order within the proposed links. Both approaches withheld 15,078 JP commands. Of the **10,957 additional one-to-one proposals**, 6,886 already had the same underlying #52 structural target and 4,071 were outside it. The 91 JP commands in collective links include 47 with an existing structural target inside the group. There were no contrary existing structural targets. Agreement alone cannot establish correctness.

## Correspondence audit

[The audit](audit.py) reopens the embedded `.ss` source by scene name, checks the complete ordered list of compiled text PCs on each selected line, reads the addressed spans, and finds their literal or quote-escaped spellings in order before the final advance. The compiler data remains authoritative. I found a concrete trap in 85 → 89. The JP source at line 4229 also appears as a comment at EN 4185 with no compiled text there. JP PC 439055 maps by active voice to EN PC 437891 on line 4227. The checker also initially flagged nine otherwise matching pairs because comments followed the final `R`. I checked the suffixes and corrected the audit to handle that form.

**Bounded review.** I selected 20 new relations, three retained controls and four withheld #52 results across six pairs. All 27 had the expected source spans in order. Ten matched on the voice arguments of the line itself. The other 17 had the same surrounding voice arguments and the same rank from both ends when counting distinct text-bearing source lines. In 15 of these, replacing each text line by one marker left identical intervening source layout, including code, blank lines and comments. For JP 69 PC 619140 and JP 85 PC 585810 the wider layout differed at one and three non-text lines respectively. I inspected their local calls and waits. Their inferred positions remain plausible. None of these checks rules out a hidden reordering.

| JP evidence | What I found |
| --- | --- |
| 69 PCs 25150 + 25233 → 73 PC 25150 | Named line 350 → 349 between matching voices. JP contains a pause. Each side has one final advance. The relation is collective. |
| 69 PC 523214 → 73 PCs 523591 + 523637 | Same voice on 5953 → 5947, one advance each. The two EN parts occupy distinct spans of 1 and 9 units. Returning either part or both as a displayed page would require more evidence. |
| 17 PCs 129934 and 130245, 20 PCs 24647 and 93435 | Three additional merged groups and one two-to-two group. I checked all parts in source order. No sub-record mapping inferred. |
| 69 PCs 220730, 221062, 427851 and 523463 | Newly linked unnamed records at different EN offsets, including narration after the split. Both voice interval rank and intervening source layout agree. |
| 72 PC 81604 → 76 PC 81604, then 82494 → 82411 | Matching voices survive the intervening edit. JP lines 1218–1222 have five unvoiced steps against four. The algorithm leaves the run ambiguous. |
| 20 PCs 169502, 169585, 169668, 169751 | The JP line lacks the EN line's final advance. The larger interval has 25 text operations on each side and 21 vs 22 waits. Both policies withhold. The proposed alignment also abstains on the irregular line in 70:4282, ruby change at 85:612 and order conflicts in 85. |
| 20 PC 170061, 69 PC 184486, 85 PCs 13447 and 203703 | The proposed alignment abstains on a broader edit, a flow boundary or missing brackets. All four #52 targets still have matching source layout and voice interval ranks. These losses are reasons to preserve the reference. |

**Stress test of new one-to-one proposals.** Only **2,815** of 10,957 also have valid modeled identity and matching #52 single-literal contexts without an unresolved preceding call. This check deliberately omits #52's alignment prerequisite. These are hypotheses, never extra strict results. The other 8,142 include three invalid identities. I checked the 2,815 against their own source lines and broader voice context automatically. All had literal and trailing advance support. All 509 voiced cases matched the direct arguments. For the remainder, the broader check ignores translated bodies and counts a multi-command text line once.

| Unvoiced subset | Same surrounding voices, rank and layout | Same voices and rank, edited layout | Rank differs | No two-sided bracket |
| --- | ---: | ---: | ---: | ---: |
| Named (339) | 240 | 54 | 31 | 14 |
| Unnamed (1,967) | 1,206 | 588 | 118 | 55 |

This cross-check shares the reader and some structural evidence with the aligner. A changed rank can reflect a real insertion or deletion elsewhere. It weakens corroboration and does not by itself prove a bad target. **No wrong real target was established in the bounded review.** A [synthetic hidden swap](test_study.py) with known construction yields two wrong targets from both methods when the instruction structure stays identical. It demonstrates why agreement, even on identical bytecode, cannot substitute for independent ground truth.

### Receipts and exact retrieval

I privately replayed the ten [#51 observations](../rewrite-english/README.md#live-evidence-and-limits) in reverse with reconstructed bodies, checked the 16 [#52 emitted results](../../specifications/rewrite-official-english.md#owner-operated-japanese-game) against the logged Japanese bodies and source locators, and reconstructed the two unique narration positions from the second subtitle run. All 28 proposed targets agreed with the reference and original encoded EN spans. Ten earlier identities gave four strict plus six voice candidates. I changed eleven fields one at a time on each of those ten identities. Both policies rejected all 110 mutations. The two reconstructed positions 1208042 → 1208428 and 1210102 → 1210488 require evaluation. The earlier storage rejection had no qualified identity and was excluded.

For local reproduction with the retained receipts, validate all recorded scene, instruction, string, flag, line, span and digest fields against `study.identity`, restore the recorded page and generation where available, and call `Lookup.lookup` in each policy. Correlate #52 sampled pages with their captured bodies and translation sources. Only for the two missing PCs use the unique-body reconstruction above. Compare the target instruction and decoded span to the recorded source. The public timing controls use reconstructed identities and require no private logs.

Repeated Japanese bodies can lead to different English results. Reverse lookup of identical JP bodies at 69 PCs 149955 and 145556 returned distinct English literals at 149872 and 145473 in evaluation. Identical JP bodies at 1186902 and 1190192 led to abstention and a unique-voice result respectively in #52. The proposed alignment links both. No lookup requires previously reading the scene.

## Private storage and cost

[storage.py](storage.py) schema version 1 stores the executable and both package digests, reader version, pilot/full scope and a SHA-256 over the normalized generator sources (aligner, storage, study, provider and format reader). One `scene_pair` row records both slots, sizes and decoded digests. The source tables use the paired JP slot and each side's own PC, with string ID, read flag, line, UTF-16 pool start and units. Each full span is `[0, units)` within its literal. Missing locators stay nullable. Relations carry kind, evidence method, ordered members and a stable ID equal to the first JP PC. The separate baseline table stores accepted method and EN PC. English records without a proposed link have null membership.

The CLI opens a verified installation through #52. Build runs integrity and foreign key checks before replacing the private file. A schema, generator, scope or resource mismatch requires rebuilding. Read-only lookup validates the complete native key and body against original bytes, checks file stamps, and caches at most one decoded pair. It reads only the addressed English literal. It trusts the privately generated mapping itself. Fingerprints do not authenticate arbitrary edits to the database. Never load a shared index. Freshness, reveal, visibility and storage lifetime checks would still belong to the live host.

[validate.py](validate.py) compared state, method, English PC and exact text against both #52 policies on **101,125 nonempty JP spans each**, with no difference. The four oversize cases were unavailable. The remaining 431 empty commands have no valid input. Two full corrected builds took 51.68 and 52.97 seconds including opening, disassembly, both reference policies, proposed alignment, SQLite writes and integrity checks. Both produced the same 17,289,216 bytes and SHA-256 `e0808dd5440106bf643b475928fe314363f5d03715e10934c38cbd223ef5edb7`. This is a local reproducibility check under SQLite 3.49.1. Generator changes or a different SQLite version can change the file.

### Same-input lookup comparison

Three runs at `199aa96` each used fresh readers, new read-only connections and the same 12 scene 69 controls repeated ten times in evaluation. The first request uses an empty scene cache. The other 119 supply each run's warm median. Windows file caches were not flushed. Opening and checking the installation took 55.36–59.03 ms separately. Opening SQLite took 0.27–0.35 ms and checking schema and provenance including hashing code took 1.01–1.22 ms.

| Path | Additional SQLite bytes | First query | Range of warm medians |
| --- | ---: | ---: | ---: |
| #52 on demand | 0 | 2,038–2,090 ms | 0.042–0.043 ms |
| Private metadata index + original spans | 17,289,216 | 750–787 ms | 0.082–0.087 ms |
| Bilingual copy in memory | 31,809,536 | 0.041–0.135 ms | 0.018 ms |

The metadata path still decodes the JP and EN scenes. It avoids disassembly but does more warm lookup work and returns less provenance than the production result. The in-memory variant copies the metadata and adds two SQLite text tables for all 101,556 JP and 101,344 EN commands. Size is page count × page size. Its query validates the modeled identity and file stamps but trusts the copied bodies. It measures a resident query, excluding materialization, disk startup and original-span revalidation. It is an optimistic cost comparison. No text database is written. No timing includes the renderer, deferred hashing, overlay or gameplay. See the separate [#52 live measurements](../../specifications/rewrite-official-english.md#timing-and-boundaries).

Both designs require a private per-build generator and regeneration after incompatible changes. Text tables ease manual reading and avoid scene decode. They duplicate proprietary dialogue and could diverge from original bytes. Metadata lets a reviewer check corrections as changes to specific source locations, with literal inspection requiring the installed pair. Inspect a single relation by PC with the command below. A future reviewed correction could bind replacement ordered PCs to these fingerprints in a separate local override, leaving the global algorithm and originals unchanged. This study implements inspection only. Keep both designs private. The [reader's license and notices](../rewrite-english/README.md#reproduce-privately) concern tooling and grant no permission here to distribute game content.

**Recommendation.** The metadata option is the better candidate if first-scene stalls justify setup. For current use I would keep #52 and avoid an extra build step. If a later integration is approved, preserve its `official-en` contract, occurrence retirement and uncertainty labels. Use the same strict and bounded evaluation policies, revalidate source identity and return only one qualified span. Fall back to the verified reader for a missing or stale index. Fail closed for incompatible game files or conflicting source evidence. Never display neighboring parts of a group on the strength of a single observed part.

## Reproduce privately

Use the [existing project environment and pinned Rewrite+ reader](../../../README.md#rewrite-english-subtitles) at the repository root. No game launch, hooks, network service or new environment is required. The build replaces only the selected generated index under ignored `.local/issue53/`. Commands emit metadata and counts. Keep all generated files and logs local.

```powershell
$python = '.\.venv\Scripts\python.exe'
$d = 'docs/investigations/rewrite-alignment'
$game = 'C:\Games\Key\Rewrite_PLUS'
$env:PYTHONPATH = "$PWD"
& $python -B -S -m unittest discover -s $d -p 'test_*.py'
& $python -B -m unittest tests.test_rewrite_english
& $python -B "$d/study.py" $game --pilot build
& $python -B "$d/study.py" $game build
& $python -B "$d/study.py" $game inspect 69 523214
& $python -B "$d/validate.py" $game
& $python -B "$d/audit.py" $game
& $python -B "$d/audit.py" $game --extensions
```

The inspection example returns no baseline target, one JP member and two ordered EN locators. For reproducibility, repeat the full build and compare the reported digest. For private single-key lookup see `Lookup.lookup(identity, policy)` and the synthetic [storage fixtures](test_storage.py). The default is strict.

**Review and attribution.** [Kagari assigned](https://github.com/KventinDorvardJP/project-shizuru/issues/53#issuecomment-7703996583) Kotarou the aligner and 14 fixtures, and Sol the storage module and nine fixtures. Kotarou also reported a 12-relation source check. I inspected the code and independently ran the comparisons, source and receipt checks, 25 research tests including two measurement controls, and 12 provider tests. [Local turn contexts](https://github.com/KventinDorvardJP/project-shizuru/issues/53#issuecomment-7704033000) confirmed requested settings of Kagari `gpt-6.3-astra` Max, Kotarou `gpt-6.2-sol` Max and Sol `gpt-6.2-sol` high.

No P0/P1 finding blocks the investigation. P2 limitations remain for inferred links, hidden edits, cold decode, private index trust and unverified English pagination. The P2 oversize counting issue and P3 source comment check were corrected. I recommend owner acceptance of the research only. [#53](https://github.com/KventinDorvardJP/project-shizuru/issues/53) remains open for the owner.
