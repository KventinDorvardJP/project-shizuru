# Rewrite+ private SQLite lookup and voiced qualification

[Issue #54](https://github.com/KventinDorvardJP/project-shizuru/issues/54) · [Setup](../../../README.md#rewrite-english-subtitles) · [Provider and reviews](../../specifications/rewrite-official-english.md) · [Accepted #53 study](../rewrite-alignment/README.md)

## Database parity

At [checkpoint A](https://github.com/KventinDorvardJP/project-shizuru/commit/9a4efa6998347624fb0e743b9cda031e9618803d) I used the [specified executable and archives](../../specifications/rewrite-official-english.md#supported-files) on Windows x64, CPython 3.12.10, SQLite 3.49.1 and siglus-ssu 0.5.10 profile 0. I rechecked all three file sizes and SHA-256 digests and the Japanese executable version. The [original #52 reader](../../../shizuru/engines/siglus/rewrite/english.py) and the [#53 comparison](../rewrite-alignment/study.py) remain independently usable.

The [census](verify.py) enumerates the original archives independently of SQLite. It models one fully consumed occurrence per nonempty JP command, including four over the identity length limit. Both reference policies share the disassembled pair and policy-independent alignment. Each production reader starts separately and uses its own cache. The comparison requires the SQLite path and equality of the entire output after removing the added backend field, including abstention reason, method, exact text, resource and scene fingerprints, instruction and literal locators, helper, policy and storage generation.

Across 159 unique name pairs, 101,556 Japanese commands and 101,344 English commands, **101,125 nonempty modeled inputs per policy matched exactly**. There were 431 separate empty commands. The comparison retained all 464 results lost by the separate #53 aligner. Numbers below count Japanese commands in the paired corpus, including alternative paths. Frequency in play, correspondence accuracy and English runtime pagination remain unknown.

| Result | A | B |
| --- | ---: | ---: |
| Strict exact structure | 265 | 265 |
| Strict unique voice | 10,722 | 10,722 |
| Strict inferred position | 43,617 | 43,617 |
| **Strict total** | **54,604** | **54,604** |
| Additional record only | 18,075 | 18,075 |
| Additional narration | 2,751 | 2,751 |
| Additional voiced candidate | 0 | 42 |
| **Evaluation total** | **75,430** | **75,472** |

At [checkpoint B](https://github.com/KventinDorvardJP/project-shizuru/commit/fc45a3644f56effffa237bb2b8098746f8d5f7c7), the repeat comparison on the installed index found exactly 42 changes, all from `no-matching-structure` in evaluation. Every other decision and the entire strict policy matched #52. I compared each changed result with the one-to-one ordered-voice proposal and the complete original English literal. The production comparison and independent audit produced the same SHA-256 over sorted decimal JP scene, JP PC, EN scene and EN PC tuples, space separated with one LF per tuple. The digest `774595ac9bbc2b2b15121e6447b84b713f911fbe41edd6f2bf7ebed729df661f` is only a verification reference. The generator derives the links without a list of known answers.

## Preparation and component timing

Both private files measured **9,908,224 bytes**. The A command took 42.92 s. A second build took 59.66 s concurrently with the census and the gameplay account build took 42.46 s. The B generator took 52.05 s on its own. The B command under the gameplay account and a separate test build ran concurrently in 59.27 and 59.67 s. All three builds of each revision produced the same SHA-256 for that revision.

| Build | File SHA-256 |
| --- | --- |
| A | `426b9b625308a0f4449abffa190f74be278456e35ba1b2b78d7999f5020cc870` |
| B | `bb6666014391a2dd970d128e64ef40e9976a9d76c8a70736407c24c2994d486a` |

Each comparison used three fresh pairs of readers with the same 12 scene 69 controls as #53, repeated ten times in order. Open includes file verification and, for SQLite, full integrity, foreign key and metadata checksum checks. The first request starts with an empty scene cache. The warm number is the median of the other 119 requests in each run. OS file caches were left intact.

| Reader | Open (ms) | First request (ms) | Warm median (ms) |
| --- | ---: | ---: | ---: |
| #52 alongside A | 56–77 | 2,139–3,693 | 0.042–0.051 |
| Indexed A | 273–362 | 861–1,309 | 0.178–0.418 |
| #52 alongside B | 54–74 | 2,091–2,408 | 0.043–0.100 |
| Indexed B | 280–292 | 971–1,078 | 0.135–0.348 |

Index validation increases setup time. Skipping disassembly and alignment reduces first lookup time in this scene. Warm lookups cost more with the extra SQLite and file checks. These are reader measurements. A page can retire before decoding finishes, and time to a visible frame depends on capture, reveal and presentation too.

## Voiced qualification

The [independent audit](voices.py) starts from the accepted research SQLite file and replays the actual reference policies on candidate scenes. Of 10,957 additional one-to-one proposals, 2,815 had valid modeled identity and matching single-literal contexts. All 509 direct voices within those 2,815 came from ordered-voice proposals in 58 pairs. They had matching unique direct voice numbers, both arguments, nonempty speaker, exact own-side literal and advance in active source. The pinned lexer removes comments before the source check. No literal or meaning is compared across languages.

The [production generator](../../../shizuru/engines/siglus/rewrite/english_index.py) derives new links from the original programs. It imports no research files and runs no alignment during ordinary indexed lookup. The [predicate](../../../shizuru/engines/siglus/rewrite/english_voice.py) requires all of the following.

1. Both #52 policies lack a structural match. Neither endpoint is already claimed. The complete recognized voice argument streams agree in order, with no unidentified voice call. The first argument occurs exactly once per scene on both sides.
2. Both sides have a direct advance wait, then one authored line containing the matching voice call, speaker, one directly addressed literal and a final wait. No preceding helper, branch or entry is allowed in this local sequence. The complete Japanese identity and both supported page contexts must qualify.
3. The previous and next strict correspondences surround the two locators in the same order. From the earlier strict text through the later strict wait, no branch transfer or entry intervenes. The candidate occupies the same statement position from both ends. Statement shapes, operands, speaker, voice, text counts and grouping by authored line agree. Physical line spacing may differ.

| First reason for withholding | JP commands |
| --- | ---: |
| Missing a strict result on one side | 14 |
| Entry or transfer in the interval | 258 |
| Different statement rank | 32 |
| Other changed structure or grouping | 163 |
| **Withheld** | **467** |

All 42 remaining links in 24 pairs preserve the layout of active source lines after removing comments and blanks and marking each text-bearing line once. All differ in physical line spacing. In 27, the English PC differs from the Japanese PC. Seventeen intervals have matching far calls elsewhere, outside the candidate's wait-to-wait span. The runtime returns one original literal marked `voiced-candidate` with an amber **?**, only with a usable index in record-candidate mode. The fallback and strict policies remain at A.

The [voiced swap fixture](test_voices.py) exchanges two localized strings while keeping speakers, voice arguments, program and authored line structure intact. The evidence checks still pass for the wrong constructed text. This extends the [#53 hidden swap control](../rewrite-alignment/test_study.py). Neither evidence set proves route-wide accuracy.

I independently checked the proposed set against both decoded scenes, original active source, unclaimed locators and the two actual strict flanks. I also inspected contrasting intervals, including the following cases.

| JP scene and PC | Corroboration or reason to abstain |
| --- | --- |
| 14 / 149301 → 18 / 149180 | Matching 10-statement interval, four statements from either strict text. The endpoint line distances are three and two. |
| 27 / 13959 → 31 / 13895 | Matching 71-statement interval. A far call elsewhere survives unchanged. The candidate itself follows a wait directly. |
| 69 / 78637 → 73 / 78554 | Shifted locator. Both sides have ranks four and seven. |
| 69 / 25025 and 72 / 81604 | Five vs four text commands with equal wait counts in the first interval, nine vs eight text commands in the second. Both voices are withheld. |
| 69 / 90370 | Equal 32-statement intervals with 11 waits each, but a command operand differs. |
| 69 / 166413 and 31 / 83493 | Flow entries and jumps interrupt both intervals. The latter even passes a narrower neighboring-voice check. |
| 69 / 1481598 | No following strict result. |
| 17 / 129809 and 85 / 129128 | Altered command counts despite equal numbers of waits. The first also has a conditional transfer. |

## Owner-assisted check

At A the hooks and English provider acknowledged readiness in two normal debug sessions with the same Japanese process, one attachment per session. I used the same flags as `shizuru -rewrite -debug` with private log redirection and a host-only stop signal. The owner operated the game. The first 125% display measured 1280 × 720 in the game window's own DPI context and 1600 × 900 in the presenter's physical coordinates. The presenter correctly suppressed mapping there. The 720p observations below start after the presenter reported a 1280 × 720 client.

- **Fallback.** My initial sandbox-owned index could not be opened by the gameplay account. The private log reported fallback and I reproduced SQLite CANTOPEN under that account. Two mapped pages, 43 cells, one matching Shift-hover query, one unsupported boundary and one inferred result. Native advance and a viewport change retired the maps.
- **Indexed.** Rebuilding under the gameplay account preserved the exact checksum and resolved access. Three maps, 58 cells, two matching popup queries including one alongside English. The first mapped page again withheld English. The next two used SQLite for an inferred result and a record-only result. I verified the Japanese bodies and both source locators against #52 and the original English spans. Lookup times were 5.68, 0.50 and 0.54 ms in scene 8, with 324 ms for provider setup. Two native advances and a viewport change retired maps. Both hosts exited 0 and the game stayed responsive.

The owner confirmed mapping and dictionary access on the first missing subtitle and saw the amber question mark. The unavailable events lacked source PCs. I reconstructed the first body uniquely within the following page's scene 8 at PC 569. A display command before the voice falls outside the supported preceding boundary on both sides. This is a retrospective location, outside the 509. I did not claim physical clearing from log events, seek a new voiced case in play or repeat live disablement. The indexed B cases have offline evidence.

## Replay and failure controls

The private replay used ten retained #51 identities with reconstructed bodies, sixteen #52 emitted sources with captured bodies, and the two retrospectively identified narration positions. I checked raw instruction, flag, string-pool location and UTF-16 decoding against the original bytes. Each policy rejected 120 single-field identity changes. In JP scene 69 identical bodies at PCs 149955 and 145556 still lead to different English records. PCs 1186902 and 1190192 remain distinct. Both policies withhold the seven [edited controls](../../specifications/rewrite-official-english.md#timing-and-boundaries).

With synthetic 720p map renewals I checked the real host, worker and shared presentation permit. Evaluation returned both narration records and the B voice at 69 / 78637. Strict returned none. The permit cleared on each retirement. I used a byte-identical private test index for B, with no player reviews. The two isolated Electron fixtures used simulated backend events for combined lookup and `-nosubs`.

Synthetic storage, provider and correction tests cover failed publication, valid-looking edits, missing and corrupt files, provenance changes, incompatible archives, conflicting evidence, policy isolation, correction precedence across rebuild and fallback, retirement, thread-owned release and disablement. No real correction was written. The generation fingerprint includes the voiced predicate. I also opened the real A file under B. Both requests reported `index-stale` and matched #52 fallback, with a unique voice for 69 / 1199156 and no match for 69 / 78637. A reviewed B suppression requires one verified indexed result and cannot cause a second lookup on failure.

## Review and limits

Kagari integrated and checked the generator, actual provider, lifecycle, original inputs, full comparisons, receipt replay and owner-assisted sessions. Sol implemented storage and the separate review tool in two sessions. Lucia implemented provider integration, worker release and the voiced predicate and cue. Kotarou delivered the independent voiced audit, adversarial fixtures and a separate nine-case inspection. See [A assignments](https://github.com/KventinDorvardJP/project-shizuru/issues/54#issuecomment-7719062791), [A verification](https://github.com/KventinDorvardJP/project-shizuru/issues/54#issuecomment-7719310521), [B research](https://github.com/KventinDorvardJP/project-shizuru/issues/54#issuecomment-7719314983) and [the field check and B decision](https://github.com/KventinDorvardJP/project-shizuru/issues/54#issuecomment-7719534431).

No P0 or unresolved P1 finding. The P1 account access problem was resolved by preparing the index under the launcher's account. The P3 diagnostic now identifies SQLite CANTOPEN as `index-unreadable`. P2 limits remain for cold decoding, local trust, hidden edits and unverified English page boundaries. Use a locally generated index and retain the uncertainty cue. The remaining #53 hypotheses stay outside production.

## Reproduce

Use the [one-time preparation command](../../../README.md#rewrite-english-subtitles) and the [#53 full study](../rewrite-alignment/README.md#reproduce-privately) for the independent audit. Only the audit requires the #53 database. The production workflow uses the adapter and the installed files alone. To repeat A exactly, use its linked revision and build its index separately.

```powershell
$python = '.\.venv\Scripts\python.exe'
$game = 'C:\Games\Key\Rewrite_PLUS'
$env:PYTHONPATH = "$PWD;$PWD\docs\investigations\rewrite-alignment"
& $python -B docs/investigations/rewrite-index/voices.py $game
& $python -B docs/investigations/rewrite-index/verify.py $game
& $python -B docs/investigations/rewrite-index/verify.py $game --timing
& $python -B -m unittest discover -s docs/investigations/rewrite-index
& $python -B -m unittest discover -s docs/investigations/rewrite-alignment -p 'test_study.py'
& $python -B -m unittest tests.test_rewrite_index tests.test_rewrite_provider tests.test_rewrite_corrections tests.test_rewrite_voice tests.test_rewrite_english tests.test_rewrite_overlay tests.test_rewrite_capture tests.test_rewrite_diagnostics tests.test_translation tests.test_overlay_backend tests.test_battle_backend
node --test tests/rewrite.test.cjs tests/rewrite-positioning.test.cjs tests/rewrite-overlay.test.cjs tests/diagnostic-log.test.cjs
node tests/overlay-subtitle-layers.cjs rewrite
node tests/overlay-subtitle-layers.cjs rewrite-no-subs
pwsh -NoProfile -File tests/shizuru-launcher.test.ps1
```
