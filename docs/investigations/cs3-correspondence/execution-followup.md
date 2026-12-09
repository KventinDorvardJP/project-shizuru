# Equal-count pagination and execution-synchronized lookup in CS3

Independent lookup gains substantial coverage by choosing the same page index in a matched command when both readable page counts agree and no known anchor contradicts it. Treat the result as inferred. The bounded stateful reader recovered 12 extra command/page candidates on constructed traces. The same two anchors supplied all 12 candidates offline, and the retained live receipts supplied no additional mappings through sequencing. Prefer independent lookup by qualified JP resource, command PC and displayed-page span, with an explicit equal-count fallback. [Owner assignment](https://github.com/KventinDorvardJP/project-shizuru/issues/17#issuecomment-7549153245)

## Installed corpus and retained displays

The follow-up started from `846d5ab166992253ff724397d10f8291a358494b` on Windows 11 x64 build 26300 and Python 3.12.10. It reused the original #17 index, ED83 reader, Japanese Steam build 16668702, six retained #16 display receipts and 179 private specimens. All 460 paired `scena` and `talk` resource digests matched the existing manifests. The comparison does not cover books, newspapers, other script families or other builds. There was no new gameplay or interpreter instrumentation. [Original #17 census, scope and index](README.md)

| Policy | Corpus command candidates / 54,916 | Corpus page candidates / 75,643 readable JP pages | Retained live page candidates / 6 | Archived page candidates / 179 |
| --- | ---: | ---: | ---: | ---: |
| Original #17 conservative index | 50,431 | 36,337 | 1 | 127 |
| Independent index with equal-count inference | 50,431 | 72,552 (+36,215) | 6 (+5) | 175 (+48) |
| Same policy plus offline bracketed gaps | 50,443 (+12) | 72,564 (+12) | 6 | 175 |
| Same policy plus stateful reader | 12 extra on complete constructed traces | 12 extra on complete constructed traces | 6 | 175 |

All policies bind the same four unique commands across the six retained live displays and the same 175 archived display occurrences to indexed commands. The four remaining archive records lack a unique retrospective JP binding. The 12-gap result has no demonstrated live coverage. Archive order is unproven, so the comparison evaluates each archived display without prior state.

### Equal-count page policy

Use the conservative mapping first. The additional policy requires a known JP command and its qualified EN record, the exact JP page byte span, and readable page boundaries in both operands. Equal counts authorize the same ordinal only when the ordered per-page voice lists agree and no distinctive exact page projection occurs at a different unique ordinal. The text check tolerates line wrapping and uses only exact shared projections. No bilingual model or word-length heuristic participates. Read one selected page from the verified installed English `.dat` snapshot. The diagnostic emits only counts and receipt digests.

- **Corpus.** Of 50,431 indexed command pairs, 49,498 passed the equal-count guards. The narrow parser excluded 932 pairs. The known two-JP-to-one-EN case at `tk_wayne:37d0` withheld both pages. The 36,215 additional candidates account for all other readable indexed pages the conservative policy had withheld. The denominator includes 3,089 readable pages whose JP commands lack an index match. Another 2,853 JP commands are outside the readable-page denominator. One function pair failed decoding and 2,917 function entries were unnamed or data.
- **Independent signals.** On readable equally paginated records that already had a command mapping, a holdout check matched a unique nonzero leading voice key to its EN page independently of ordinal. All 9,482 such anchors agreed with the ordinal. Their positions support voiced-page identity. Similar positions can still conceal a translated clause that was moved, rewritten or dropped. In synthetic data the guards reject a moved voice key, reordered exact anchors, splits and merges. Equal-count inference still accepts an unvoiced clause moved across the boundary.
- **Bilingual checks on seen pages.** Astra previously confirmed the boundary of two complete unvoiced exchanges in the retained live set (four pages). A separate review of the previously displayed first page at `tk_sandy:33aa` supported the fifth inferred live page. The later page was outside review. The conservative live page still reproduced the original receipt digest. The prior #17 bilingual spot check supported seven of eight newly indexed pages and left one reply inconclusive. [Issue #16 receipts and bilingual evidence](../cs3-script-identity/README.md#live-evidence) · [Original #17 spot checks](README.md#retained-evidence-and-semantic-spot-checks)
- **Archived spot check.** Review sampled eight inferred pages across four previously seen scripts, including opening, middle and closing pages in complete archived commands. Seven were compatible in meaning and page scope. In `tk_common:39a4c` page one, English preserved the reaction but omitted two referents from the Japanese. A bounded check found the name references absent from both English pages, so this example shows localized omission rather than confirmed redistribution. The eight JP PC and one-based page locators were `c3030:1052/2`, `c3030:11fe/1`, `t0210:2b530/2`, `t0210:3137e/3`, `t9000:1c88/2`, `tk_common:39a4c/1`, `tk_common:39b32/2` and `tk_common:39c63/2`. This intentionally small sample does not estimate overall semantic accuracy or exclude unobserved boundary drift.

### Execution-synchronized replay

The comparison built windows within one basic block of a function whose normalized control flow matched in both languages. Each window has two independently indexed endpoint commands whose PCs agree with the block alignment. Between them are one to three unindexed repeated-header commands in an otherwise identical stretch of at most 20 instructions, with a narrow set of allowed dialogue and nearby textbox/sleep operations. Both languages must pass the same page guards throughout the window. Branch, call, return and thread instructions prevent building a window across that boundary. A shifted anchor, inserted or omitted instruction or dialogue, or contradictory pagination or voice placement also invalidates the window. This is a test of local continuity in qualified bytecode.

The stateful reader synchronizes at the first displayed page of the left endpoint. It advances within a command on the same preparation generation and advances to the expected next JP command at the next generation after the final JP page. Every transition requires the expected PC and exact displayed span. The resource, function, VM and script-base scope must agree. A dropped preparation, jump, interruption or scope change discards the window. A fresh indexed endpoint can establish a new window. A duplicate receipt contributes no second advance. An older generation clears continuity. This tracks actual prepared and displayed JP occurrences where present in the receipts. The observer does not log every dispatched instruction, call stack or separate thread ownership.

- **Constructed replay.** Eleven installed scenario windows supplied 12 unindexed commands, each with one readable page. Playing the decoded JP PCs and spans in order resolved all 12 and read their selected pages from the installed files. Compiling the same two-ended evidence as stateless metadata gave exactly the same EN PC and span for each. Constructed traces supplied no independent bilingual labels or proof that a player takes those paths.
- **Retained live evidence.** The six receipts show two steps between pages of the same command, one step to the next dialogue command in the same block and two scope changes. The single command step crossed a `WaitForMsg` and `SetChrFace`, which is outside the narrow window whitelist. Each command already had an index match. None of those receipts entered an eligible gap window. The receipts bind the loaded JP header and command bytes to disk as in #16. Full instruction tracing, loaded-resource hashing and runtime behavior under simultaneous preparations remain outside this replay.
- **Drift.** The synthetic checks cover reordered or conflicting anchors, branch and call/return barriers, repeated PCs, missed pages or preparations, resource and function changes, interruption, and split or merged pagination. Swapping two indistinguishable unvoiced EN operands leaves the entire observed JP trace and both endpoints intact. The two methods then select the same slot with the same undetected semantic error. Reaching the right anchor proves the observed JP path through the window. It supplies no new evidence about the content of those EN slots.

## Recommendation

Keep the conservative page result as the strongest available correspondence. If a local CS3 provider is separately authorized, prefer a labeled equal-count fallback for practical coverage of ordinary dialogue. Use it only for qualified installed resource pairs and exact current display spans. Treat possible redistribution as an explicit limitation of that fallback. A mode that requires verified boundaries should use independently checked page spans. Continue using occurrence state to reject stale displays. The tested sequential reader gives no correspondence gain over the same offline anchors, and it can lose eligible results after a missing event or interruption. Leave bracketed gaps out of the default policy given their small incremental scope and lack of independent labels. TITDB remains the initial provider under the approved architecture. [Translation architecture](../../../ARCHITECTURE.md#9-translation-subsystem)

## Reproduction

Use the pinned environment and conservative index from the [original #17 reproduction](README.md#reproduction). Under the existing environment, the corpus comparison takes about half a minute. From the repository root:

```powershell
$env:PYTHONPATH = (Resolve-Path .local/i16-falcom/Decompiler2).Path
$game = 'C:/Program Files (x86)/Steam/steamapps/common/The Legend of Heroes Trails of Cold Steel III'
$probe = 'docs/investigations/cs3-correspondence'
.\.local\i16-env\Scripts\python.exe "$probe/followup_checks.py" -v
.\.local\i16-env\Scripts\python.exe "$probe/replay_followup.py" $game .local/i17-index-complete.json.gz `
    --live .local/i16-live.jsonl --specimens .local/cs3-specimens
```

Omit the two private evidence arguments for the installed-resource census and constructed replay only. Use the path to your existing index from #17. The follow-up reads the old index and installed `.dat` resources. It creates no new index or dialogue files. Validation passed 13 follow-up synthetic checks, 14 original #17 checks, five #16 checks, 69 Python tests and 81 Node tests.
