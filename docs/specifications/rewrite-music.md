# Rewrite+ terminal BGM identification

[Issue #79](https://github.com/KventinDorvardJP/project-shizuru/issues/79) supports the [Japanese PC 1.1.101.0 build](../investigations/rewrite-capture.md) on Windows with the existing x64 Python environment. Detection is off by default. The [launcher](../../README.md#optional-rewrite-bgm-announcements) uses the same overlay, dictionary and subtitle settings as ordinary play. Music appears only in the terminal and its private diagnostic log.

## Prepare the lookup

Run from the repository root with Shizuru stopped. Substitute the installed Japanese executable path. The first command below prepares **ID-only** announcements from the local installation.

```powershell
$image = 'C:\Games\Key\Rewrite_PLUS\SiglusEngine.exe'
.\.venv\Scripts\python.exe -B -m shizuru.engines.siglus.rewrite.music_files --image $image
```

For **menu titles**, use the following command instead, with the same `$image`. It requires the private UTF-8 tab-separated transcription reviewed in [#77](https://github.com/KventinDorvardJP/project-shizuru/issues/77#issuecomment-8034827120) with columns `id` and `menu_title`. The repository contains only a digest of the reviewed mapping.

```powershell
.\.venv\Scripts\python.exe -B -m shizuru.engines.siglus.rewrite.music_files --image $image --labels .local\i77-astra\manual.tsv
```

Expect **57 IDs** and either **0 or 56 labels**. `rewrite:BGM051` has no reviewed label. The [preparation command](../../shizuru/engines/siglus/rewrite/music_files.py) checks the executable, the 57 BGM file identities and lengths, and the 189 reviewed single-stream Theora movies. It verifies content hashes against the reviewed sets before replacing `.local/rewrite-ost.json` atomically. It leaves game files unchanged. Keep the lookup, TSV and logs private.

Repeat preparation after moving the game or replacing files. Shizuru checks the path and installation stamps on attachment and checks the identity of relevant open files on each scan. This relies on trusted local storage and ordinary file change metadata. It avoids hashing the media during play.

## Read the terminal

Run `shizuru -rewrite -ost-terminal` and wait for `rewrite: ready`. A page already visible at attachment needs a fresh advance for dialogue capture. BGM already in progress can qualify without an advance.

| Terminal output | Meaning |
| --- | --- |
| `rewrite: OST streaming candidate [native-position] rewrite:BGM016` | The engine advanced the selected BGM. A reviewed menu label follows when available. The ID identifies a game source. |
| `rewrite: OST unknown` | There is no current qualified candidate. This is normal during initial sampling, fades and movies. It does not establish silence. |
| `rewrite: OST unknown` mentioning preparation | Check the installation and repeat preparation, then restart Shizuru. |
| `rewrite: OST unavailable` | A music-only check failed. Verify that the game and Shizuru run as the same ordinary Windows user. Dialogue, lookup and subtitles can continue. |

A repeated sample or an ordinary loop stays quiet. After a clear, fresh progress can announce the same ID again. Press **Ctrl+C** to detach. The visual `-ost` switch is unsupported for Rewrite+.

## Evidence and lifecycle

1. The [capture host](../../shizuru/capture.py) verifies a single process, image digest and path. Harvest festa! has the same filename and a different digest. The [shared observer](../../shizuru/music.py) starts the native provider only after the dialogue script acknowledges the mapped build. It supplies a fresh generation and a script factory bound to that attachment. No second game attachment is needed.
2. The [read-only script](../../shizuru/engines/siglus/rewrite/music.js) verifies the PID, architecture and mapped BGM instructions. It samples the controller, registration table and both slots without calling game functions or intercepting playback commands. It rechecks selection and ownership after following the buffer and decoder pointers. A changed registration or buffer requires a new baseline.
3. The [adapter](../../shizuru/engines/siglus/rewrite/music.py) requires a unique matching cue and file stem, a supported registration, a consistent decoder format and span, a started buffer with positive gain stages and no competing slot. A request, name, preparation or setup result cannot qualify a source. The [reviewed table](https://github.com/KventinDorvardJP/project-shizuru/issues/78#issuecomment-8035278361) had 59 populated rows. Two lacked installed files.
4. The controller and buffer are sampled roughly every 250 ms. The media position and ring cursor must advance by the same positive byte count across adjacent coherent samples. Both derive from the same play cursor. The ring wraps at its own capacity. A looping source can wrap from its end to the **registered repeat point**, which is nonzero for 46 of the 57 installed sources.
5. The [Windows reader](../../shizuru/music_windows.py) pins the image path and creation time. It checks relevant file handles without seeking or reading audio. An absent BGM handle can coexist with valid native progress. Multiple handles for BGM, a conflicting file, an incomplete scan, a named movie or an unrecognized movie withhold the candidate. A visual-only file exemption requires the reviewed path, stamp and open file identity. A parked BGM file can never restore a candidate.
6. Stalls, pauses, fades, unsupported states and conflicts clear to unknown. A poll taking a full interval cannot qualify. Evidence expires after two polling intervals without renewal. The observer rejects stale generations and sequences, cancels on shutdown and suppresses late results across reattachment.

## Validation limits

The [paired mid-track run](https://github.com/KventinDorvardJP/project-shizuru/issues/78#issuecomment-8035441690) and [owner-assisted comparison](https://github.com/KventinDorvardJP/project-shizuru/issues/78#issuecomment-8035710327) are research baselines. In the latter, each observed BGM qualified about 0.251 seconds after the first sample of that source. The clock starts at sampled evidence. Polling can miss a short change, and native progress cannot establish audible onset, output volume, movie song identity or a commercial release.

Run the public checks from the repository root. They use synthetic inputs and local test handles. The paired traces, installed files and owner interaction are separate evidence.

```powershell
.\.venv\Scripts\python.exe -B -m unittest tests.test_rewrite_music tests.test_rewrite_music_files tests.test_music tests.test_capture tests.test_rewrite_capture tests.test_rewrite_overlay tests.test_sen3_music tests.test_sen3_music_lookup
node --test tests/rewrite-music.test.cjs tests/rewrite.test.cjs tests/rewrite-positioning.test.cjs tests/rewrite-overlay.test.cjs tests/overlay-music.test.cjs
pwsh -NoProfile -File tests/shizuru-launcher.test.ps1
node tests/overlay-subtitle-layers.cjs rewrite --ost-terminal
```
