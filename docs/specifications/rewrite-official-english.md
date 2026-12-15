# Rewrite+ official English in the overlay

[Run the overlay](../../README.md#rewrite-english-subtitles) · [PowerShell presets](../../README.md#everyday-powershell-launcher) · [#54 verification and measurements](../investigations/rewrite-index/README.md) · [Issue #52](https://github.com/KventinDorvardJP/project-shizuru/issues/52) · [Accepted research and preview](https://github.com/KventinDorvardJP/project-shizuru/issues/51#issuecomment-7702713798)

Use one Japanese Rewrite+ process in the tested 1280 × 720 game window, current font and full client. [Display scaling](../../README.md#rewrite-display-scaling) can give that window a 1600 × 900 physical client. The subtitle layer uses the measured physical client and has its own top-center placement and uncertainty cue. The normal overlay can show English with or without Yomitan. The console, Python border diagnostic and [standalone preview](../investigations/rewrite-english/PREVIEW.md) remain separate launch modes.

## Supported files

The [verified installation](../investigations/rewrite-english/README.md#evidence-and-resources) has these three files in the same directory. The English archive matches the installed Steam build 9931954. The English executable is never started.

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| `SiglusEngine.exe` 1.1.101.0, PE32 i386 | 6,003,200 | `739153681fbb0bc1d98f8a41f4e4ee94b35b01c4f61f47b99ba9bbd97ccc5570` |
| `Scene.pck` | 17,338,693 | `39a1d29a48f9d27035e760d5a49c27013d072da9082441589f0a18670334979b` |
| `SceneEN.pck` | 22,602,718 | `b176d779587c21fd661127b8223387f5a31217bb6a1f005b71108e8c1ea203ec` |

Use the [project Python environment](../../README.md#building-and-running) and [overlay installation](../../README.md#rewrite-yomitan-lookup). For English, run these once at the repository root, including when upgrading the #50 presenter.

```powershell
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: --require-hashes -r requirements-rewrite.txt
npm.cmd --prefix overlay run build:native
```

The [optional requirements file](../../requirements-rewrite.txt) pins the pure Python [siglus-ssu 0.5.10 wheel](https://pypi.org/project/siglus-ssu/0.5.10/) by SHA-256. Use CPython 3.12 x64 and reader profile 0. The wheel's METADATA and [license](https://github.com/Jirehlov/SiglusSceneScriptUtility/blob/73f0e8a561613ee03ef16e0bcff3909af95998f8/LICENSE) specify Unlicense or 0BSD for the code and Unicode-3.0 for the character data. Keep its notices with the installed distribution. Shizuru imports version-specific library functions, uses only silent embedded-key decoding and ships no wheel, third-party source, extracted scripts or keys. No launch-time download, research import path or persistent bilingual index is used.

## Lookup and fallback

Run the [one-time local build](../../README.md#rewrite-english-subtitles) with the pinned reader and Python's SQLite under the Windows account used for gameplay. The [generator](../../shizuru/engines/siglus/rewrite/english_index.py) disassembles each uniquely paired scene once, applies both #52 policies and records outcomes, including abstentions. It adds [qualified direct voices](../investigations/rewrite-index/README.md#voiced-qualification) only to evaluation results where both policies lacked a structural match. Each locator includes the scene, instruction PC, string ID, read flag, line, pool offset and length in UTF-16 units. Only full literals are supported. The file contains no dialogue. Preparation checks the completed temporary database, installation and generator before replacing `.local/rewrite/english.sqlite`. A failed build leaves the previous file in place.

Only use your own local build. Schema and application IDs, normalized generator source digest, pinned reader and profile, executable and package fingerprints, database integrity, foreign keys and a checksum over ordered metadata detect incompatible builds and accidental changes. Anyone able to rewrite the database could also recompute its checksum. Original archive fingerprints cannot authenticate arbitrary correspondence decisions. Keep the index, reviews and inspection output private.

The [provider](../../shizuru/engines/siglus/rewrite/english_provider.py) verifies the original files before selecting a backend. The private `translation-page` event identifies the path.

| `backend` | Behavior |
| --- | --- |
| `sqlite` | Read the policy outcome by JP scene and PC. Check the observed identity and full body, scene pairing, both decoded digests and original instruction and string spans before publishing. Empty, ambiguous or unsupported matches stay unavailable. |
| `fallback` | A missing, incompatible, damaged or inaccessible index selects the [#52 reader](../../shizuru/engines/siglus/rewrite/english.py) for this attachment. See `fallback_reason`. For `index-unreadable`, check file access under the launcher account. Rebuild offline and restart Shizuru to use the index again. |
| `correction` | A reviewed key takes precedence, including during fallback. Recheck the bound source and target against the original packages. Withholding and conflicting evidence are final. |

Changing an archive, losing native identity or disagreeing with a decoded source suppresses English. Restart after correcting setup. Capture and Yomitan remain independent. There is no network or automatic rebuild.

## Reviewed corrections

Use the private log's `source.japanese` and `source.english`. Take the five integers in order from `scene`, `pc`, `string_id`, `string_offset`, `units`. The offset is the start in the string pool. Keep the log local. The following **read-only** example inspects a retained #52 result. It prints original game text, the reference decision and the active decision.

```powershell
$python = '.\.venv\Scripts\python.exe'
$game = 'C:\Games\Key\Rewrite_PLUS'
$tool = 'shizuru.engines.siglus.rewrite.english_corrections'
& $python -m $tool inspect $game --jp 69 1199156 10107 91870 33
```

For a review, use the policy from the log. Direct commands default to strict. Supply `--policy record-candidate` for the personal presets. Inspect a proposed English locator with `--en` and verify the corresponding source independently. A surprising translation alone is no reason to change a link. Never guess a nearby PC or combine spans.

For a **confirmed** issue, set `$jp`, `$previous` and, for replacement only, `$replacement` to five-integer arrays from the reviewed locators. Set `$method`, `$reason` and `$reviewer` to brief review details without dialogue. Choose a single action. The example inspection above has no known error.

```powershell
$review = @('--review-method', $method, '--reason', $reason, '--reviewer', $reviewer)
& $python -m $tool withhold $game --policy record-candidate --jp @jp --previous-en @previous @review
# Or, for one independently verified replacement
& $python -m $tool replace $game --policy record-candidate --jp @jp --previous-en @previous --replacement-en @replacement @review
```

The [review tool](../../shizuru/engines/siglus/rewrite/english_corrections.py) writes `.local/rewrite/corrections.json` separately. It binds the decision to the original method, both archive fingerprints, exact locators, scene and literal digests and review details. A replacement requires an unclaimed original literal in the paired scene with the same supported page context. It preserves policy eligibility and uncertainty. Duplicate or conflicting reviews cannot be stacked. No text field can replace the official literal.

For a `voiced-candidate`, only withholding is supported. Use `--policy record-candidate` with the working index and supply the exact active English locator. The voice is unique in the English scene, so there is no second target with the same voice. Strict mode and the #52 fallback already withhold these keys.

Stop Shizuru before editing, keep a private backup and restart to load the new snapshot. To undo a review, remove just that entry from the `corrections` array or restore the backup. Rebuilding the index never removes reviews. A malformed or unreadable review file blocks English setup. A binding conflict withholds that key. Check the file and re-review the original evidence before retrying. If a writer was interrupted, confirm no other review command is running before removing an abandoned `corrections.lock`.

## Selection and meaning

The Electron option `--official-english` enables the output. On Rewrite+ the default is `--rewrite-policy strict`. Both personal presets explicitly select `--rewrite-policy record-candidate`. Omit `--yomitan` for subtitles alone. With `-nosubs` the launcher omits both English options and the backend omits the identity script, worker, permit and package reader. Neither the CS3 index nor its markup or placement rules apply to Rewrite+.

| Method in the private log | Evidence | Strict | Record-candidate |
| --- | --- | --- | --- |
| `exact-structure` | Equal code, labels and statement shapes with the single-literal script boundary | Show | Show |
| `unique-voice` | Aligned interval with a unique matching voice and supported script boundary | Show | Show |
| `anchored-structure` | Inferred position inside a matching interval with supported script boundary | Show with ? | Show with ? |
| `record-only` | Unique matching voice and speaker with an unresolved matching prior helper | Withhold | Show with ? |
| `narration-candidate` | Unvoiced, unnamed literal with one of the [two observed helper forms](https://github.com/KventinDorvardJP/project-shizuru/issues/52#issuecomment-7703295239), matching operands, surrounding structure and following wait | Withhold | Show with ? |
| `voiced-candidate` | Indexed only. One matching unique voice, speaker and literal between waits, with [matching compiled intervals between strict results](../investigations/rewrite-index/README.md#voiced-qualification) | Withhold | Show with ? |
| Unavailable | Missing, incompatible or contradictory evidence | Withhold | Withhold |

The [owner requested a clean subtitle](https://github.com/KventinDorvardJP/project-shizuru/issues/52#issuecomment-7703089982). The amber question mark is outside the English text. Diagnostic status and private logs carry the page and method. A popup can temporarily hide the status method. The top-center layer wraps plain text, reduces type size on overflow and warns if the body still clips. It keeps the official literal, including omissions, rewrites or mistranslations. **No method proves English renderer pagination.** The candidate may be longer or shorter than an English runtime page. The explicit exceptions apply only to this provider and never authorize appending neighbouring records.

## Identity, work and retirement

1. The [capture host](../../shizuru/capture.py) verifies the process image and creates a fresh attachment. The [reader](../../shizuru/engines/siglus/rewrite/english.py) checks file sizes and SHA-256, snapshots the compressed pair read-only and checks installation metadata again after lookup. Restart Shizuru after replacing files. A missing or incompatible dependency or package reports a setup diagnostic and leaves the Japanese path available.
2. The [identity observer](../../shizuru/engines/siglus/rewrite/identity.js) runs inside the existing capture script. At renderer entry it checks the fresh caller, staged scene and flag, VM, decoded vector and descriptor, executed text instruction and literal push, line, string ID and span. It keeps small storage and operand snapshots. Partial consumption, append and continuation calls cannot qualify. After consumption, deferred callbacks verify the prefix and hash the active scene in 64 KiB chunks, yielding between chunks. Writable storage is hashed afresh per occurrence, even at a reused address. The observer rechecks storage before and after hashing and at collection. It checks dispatcher context at entry and the qualified wait, since another task can run between collections.
3. Only a fully revealed [native map](../investigations/rewrite-positioning.md) can submit the matching occurrence. The [background worker](../../shizuru/translation.py) keeps the latest pending request. A fresh digest can qualify a pending map on renewal. Identical renewals extend the 300 ms presentation lease without resubmitting. The provider verifies the decoded Japanese digest, instruction and complete captured literal. It retains at most one scene pair, decoded for indexed lookup or disassembled for [reference alignment](../investigations/rewrite-english/README.md#match-rules-and-candidate-counts). It reads the one linked English literal at its own instruction and span. Equal offsets, flags, counts and text alone cannot select a result. The worker releases its own read-only handle after in-flight work when an attachment changes or ends.
4. [The adapter](../../shizuru/engines/siglus/rewrite/subtitles.py) sends `official-en` results from `rewrite-local` over the existing private overlay pipe. Metadata includes attachment, occurrence, viewport epoch, method, policy, storage generation, both resource and scene digests, PCs and literal spans. The Electron log omits English text. Full logs still contain Japanese dialogue and dictionary queries and must stay private.
5. The [presenter](../../overlay/native/Program.cs) checks the current map, viewport and a four-byte attachment-local shared page number. The host clears this number independently of the bitmap pipe. A frame queued before retirement must pass the permit check after receipt and again during presentation. Replacement, native hide/reset, menu transition, lost evidence, expiry, focus/viewport loss, detach or shutdown retire English. Loss of English alone leaves an eligible Japanese map usable. After a retired map, advance to a fresh page.

## #52 checks and limits

### Owner-operated Japanese game

On 2026-12-14 Kagari ran the normal launcher through a private wrapper that redirected output and signalled host-only shutdown. All three sessions used the same supported Japanese process, 720p window, native indices, status, Yomitan and private logs. Each started after checking for other overlay sessions. The terminal acknowledged hook readiness before play. The owner operated Rewrite+. The three runs exited 0, the presenters exited, and the Japanese process remained responsive with the original three file digests.

| Revision and mode | Observations from local logs |
| --- | --- |
| [`90a5807`](https://github.com/KventinDorvardJP/project-shizuru/commit/90a580760853f9686fbd3748844bb275c5cbff1b), evaluation | Seven maps, 133 cells. Page 1 withheld English on a storage check. Six record-only results followed. Both popup queries matched the selected Japanese suffix, including page 7 with two rows and an English result. Three native invalidations, three viewport retirements and one session end. |
| `90a5807`, English disabled | Two maps, 23 cells, two matching popup queries. No translation events. |
| [`3f506db`](https://github.com/KventinDorvardJP/project-shizuru/commit/3f506db9b3e82eb7f87b492414c88c9dfbc0e66d), evaluation after removing the header and separating dispatcher checks | Twelve maps, 191 cells. Six record-only and four inferred results. Two narration pages withheld on unsupported boundaries. Eleven native invalidations and one focus loss. No storage rejection in this sample. |

The owner confirmed combined lookup and English, then lookup without English, and flagged the missing narration in the third run. The first storage rejection did not identify a specific changed field. The correction separates temporary task switches from changed storage and distinguishes future failure stages. A synthetic switch passed while a conflicting collector and changed storage still failed. The cause of the first rejection remains unconfirmed.

For the 16 emitted candidates, Kagari reconstructed the recorded Japanese instructions and bodies and checked the reported English PCs against the independent #51 resolver and the returned literals against the encoded archive spans. This verifies record retrieval by replay. It cannot verify every displayed pixel, the extent of English overflow or the owner's inspection of each frame. Popup wheel scrolling alongside English was checked with real JMdict and simulated input. Separate physical hide, Save and wheel checks were not confirmed in these runs.

### Timing and boundaries

Windows x64, CPython 3.12.10, Frida 17.30.1 and Electron 44.10.1. In the two English sessions the reader opened in 294 and 144 ms. For the 18 timed requests, renderer entry and the first qualifying collection recheck each measured 0–1 ms at millisecond resolution. Deferred hashing took 5–13 ms including scheduling. The observed Japanese scene was 2,175,550 bytes. Initial lookup including parsing the scene pair took 2.11 and 2.32 s. The other 16 lookups took 0.136–0.383 ms, median 0.178 ms. These measurements cover individual components on one passage. They do not measure frame times or predict latency elsewhere. A page advanced during cold parsing can retire before English arrives.

The [original ten samples](../investigations/rewrite-english/README.md#live-evidence-and-limits) replayed in reverse returned two unique-voice and two inferred literals in strict mode, plus six voice-linked records in evaluation. The six prior calls targeted label 17 of the same named helper scene, JP 114 → EN 118. The two programs there have equal code, labels and statement shapes. The range from label 17 to 18 contains no direct text but has branches and 23 nested far calls. Label 2 also calls other code. Downstream operations include display and close commands. A following wait does not resolve these effects. No case was promoted to strict.

The [narration amendment](https://github.com/KventinDorvardJP/project-shizuru/issues/52#issuecomment-7703295239) was checked after the third run. Pages 3 and 12 each matched one literal in JP scene 69 within the observed sequence. The unavailable events lacked PCs, so these positions are retrospective. JP 1208042 → EN scene 73 PC 1208428 used label 17. JP 1210102 → EN 1210488 used label 2. Each side has a preceding wait, a matching direct helper call with the same operands, one unnamed and unvoiced literal and one same-line wait. The reader accepts only the named helper pair JP 114 → EN 118. Label 17 takes a scene string and six integers. Label 2 takes a scene string, two integers and a string. All argument fingerprints must match.

Both reconstructed bodies and synthetic map renewals passed through the real host, background provider and shared page permit. Evaluation returned exactly the two English spans. Strict returned neither. Neither was observed live after the amendment.

Both modes withheld the [edited intervals](../investigations/rewrite-english/README.md#why-the-reader-abstains) at Japanese scene 69 PCs 25150, 25233 and 523214, and scene 20 PCs 169502, 169585, 169668 and 169751. The last four are on line 1687 within a 25-vs-25 text interval with 21 vs 22 waits. Equal counts cannot qualify that edit. These focused checks give no route-wide coverage estimate.

### Repeatable checks

From the repository root with the overlay dependencies installed, run the following focused fixtures. The presenter test revokes a real shared page number while a frame is half read, with simulated Windows presentation. The Electron fixtures use isolated profiles and synthetic game events. The launcher fixture uses a copied script and a substitute npm command, without starting either game.

```powershell
.\.venv\Scripts\python.exe -B -m unittest tests.test_rewrite_capture tests.test_rewrite_diagnostics tests.test_rewrite_overlay tests.test_rewrite_english tests.test_translation tests.test_overlay_backend tests.test_battle_backend
node --test tests/rewrite.test.cjs tests/rewrite-positioning.test.cjs tests/rewrite-overlay.test.cjs tests/overlay.test.cjs tests/lookup.test.cjs tests/diagnostic-log.test.cjs
dotnet run --file tests/rewrite-presenter.cs
node tests/overlay-renderer.cjs
node tests/overlay-subtitle-layers.cjs rewrite
node tests/overlay-subtitle-layers.cjs rewrite-only
node tests/overlay-subtitle-layers.cjs rewrite-no-subs
node tests/overlay-subtitle-layers.cjs
node tests/overlay-subtitle-layers.cjs prefix-composition
pwsh -NoProfile -File tests/shizuru-launcher.test.ps1
```

For a private live recheck, use `shizuru -rewrite -debug`, then `shizuru -rewrite -debug -nosubs` separately. Wait for `rewrite: ready` each time. Try a fresh page, Shift-hover, wheel over a result, release, advance and switch away. Confirm replacement and clearing. Check `translation-provider.open_ms`, `translation-page.timing` and the corresponding `rewrite-map` entries in the private log. No CS3 archive preparation or live CS3 session is needed for these checks.
