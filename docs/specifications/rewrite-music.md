# Rewrite+ BGM identification and OST cards

The [accepted #79 observer](https://github.com/KventinDorvardJP/project-shizuru/issues/79#issuecomment-8049651467) supports the [Japanese PC 1.1.101.0 build](../investigations/rewrite-capture.md) on Windows. [Issue #80](https://github.com/KventinDorvardJP/project-shizuru/issues/80) adds optional visual announcements. The [launcher](../../README.md#optional-rewrite-bgm-announcements) keeps the usual dictionary and subtitle settings. Both music modes are **off by default**.

Use `shizuru -rewrite -ost` for cards and terminal output or `shizuru -rewrite -ost-terminal` for terminal output alone. Focus the game during startup to see the first card. Wait for **`rewrite: ready`** before advancing to a fresh page. Detection can qualify a track already in progress.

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

Expect **57 IDs** and either **0 or 56 menu labels**. The second option supplies 57 named sources through 56 distinct titles. [BGM051 shares a title with BGM055](../investigations/rewrite-ost.md#bgm051) while retaining its own source ID. An existing reviewed #79 lookup needs no conversion. ID-only installations print diagnostics and have no named cards.

The [preparation command](../../shizuru/engines/siglus/rewrite/music_files.py) checks the executable, the 57 BGM file identities and lengths, and the 189 reviewed single-stream Theora movies. It verifies content hashes against the reviewed sets before replacing `.local/rewrite-ost.json` atomically. It leaves game files unchanged. Keep the lookup, TSV and logs private.

Repeat preparation after moving the game or replacing files. Shizuru checks the path and installation stamps on attachment and checks the identity of relevant open files on each scan. This relies on trusted local storage and ordinary file change metadata. It avoids hashing the media during play.

## Prepare offline artwork

Stop Shizuru and use PowerShell 7.2 or later at the repository root. Rebuild the presenter after updating, including from earlier #80 builds. With English enabled, Shizuru checks for `rewriteMusicAboveEnglish`. Older presenters without this capability print the rebuild command and continue with terminal announcements. With `-nosubs`, only the original music layer is required.

```powershell
npm.cmd --prefix overlay run build:native
pwsh -NoProfile -File tools/preload-rewrite-art.ps1
pwsh -NoProfile -File tools/preload-rewrite-art.ps1 -Offline
```

The last command verifies reuse and should report `rewrite-ost - cached`. To use a verified local copy instead of downloading, run `pwsh -NoProfile -File tools/preload-rewrite-art.ps1 -Offline -LocalArtwork .local/i80/digital` with the folder containing `cover.jpg`. The owner’s reviewed JPEG is 600 × 600 and 66,863 bytes. A different encoding of the same picture will fail the digest check.

The optional private `.local/rewrite-releases.json` maps 56 BGM IDs to the release key. The owner’s setup includes it. A fresh checkout needs the reviewed private map alongside the title lookup for covers. The [adapter](../../shizuru/engines/siglus/rewrite/music_files.py) checks a single digest over the assignments and [public release manifest](../../shizuru/engines/siglus/rewrite/releases.json) at card attachment. This check binds each key to its approved album, URL and image hash. No title matching runs during play. To restore a missing map from the private review copy, with Shizuru stopped, run the following.

```powershell
if (-not (Test-Path -LiteralPath .local/rewrite-releases.json)) {
    Copy-Item -LiteralPath .local/i80/reviewed-map.json -Destination .local/rewrite-releases.json
}
.\.venv\Scripts\python.exe -B -c "from shizuru.engines.siglus.rewrite.music_files import load_releases; print(len(load_releases()))"
```

Expect **56**. Zero means the map or manifest is missing, damaged or unreviewed. Restore the reviewed pair or keep using text cards. Keep the private crosswalk, review copies, cache and logs outside Git.

- [Setup](../../tools/preload-rewrite-art.ps1) uses the shared [cover loader](../../tools/preload-ost-art.ps1). It checks the existing file, then optional local copies, then the approved HTTPS image unless `-Offline` is set. It rejects redirects, unexpected content type or encoding, responses over 2 MiB, unpinned bytes, failed image decoding and unsuitable dimensions. The request timeout is 12 seconds.
- Only a verified image can replace `.local/ost-art/rewrite-ost.img`. The name is reserved for Rewrite+. Use `-Refresh` to recheck the source. Failure returns exit code 1 and preserves the previous image. No album set or network access is required to play.
- The #79 lookup and Sen3 files remain separate. To roll back, stop Shizuru, restore the previous code and rebuild its presenter. The previous code ignores the new map and cache entry. Save the previous private lookup first if regenerating it.

## Card behavior

The same observer prints to the terminal and sends ordered, session-bound updates to the overlay. Terminal-only mode skips the card stream, release map and renderer. Neither mode requests images during gameplay.

- The [shared state](../../overlay/music.cjs) starts a **five-second** limit at qualification, including transmission, any wait for space and the **final 250 ms fade**. Only fresh evidence can keep it visible. A loop or renewal leaves the original limit unchanged. A clear followed by the same key within 3.5 seconds stays quiet. An intervening track, a confirmed stop or a longer gap permits a return. The [Windows clock tolerance](cs3-music.md#card-behavior) also applies here.
- Identity follows the BGM ID, including edits with the same title. A title is required. The [release review](../investigations/rewrite-ost.md) supports one cover for 56 sources. BGM051 gets text alone. Missing, corrupt or late artwork also leaves a text card. The image read and decode share a 250 ms budget. An obsolete result cannot replace a later frame.
- The upper-left card uses a 400 × 108 bitmap at 1280 × 720 and a 496 × 128 bitmap for a [validated 1600 × 900 physical presentation](../investigations/rewrite-dpi.md) of the same logical client. A native 1600 × 900 logical client remains unsupported. Moving within a monitor keeps client offsets. A display change retires the old frame.
- English and music use [independent offscreen surfaces](../../overlay/main.cjs) and [native windows](../../overlay/native/LayeredOverlay.cs). At the [owner's request](https://github.com/KventinDorvardJP/project-shizuru/issues/80#issuecomment-8050929214), the music window stays above English, whichever frame arrives first. English cannot move, dismiss or restart the card. Long lines can be partially covered while the card is visible. The subtitle underneath follows its own page lifetime.
- [Placement](../../overlay/rewrite.cjs) protects Japanese text and the diagnostic panel in physical coordinates. In debug mode it reserves space for the optional English status row up front. A card can move within the upper third or yield if it cannot fit. The [presenter](../../overlay/native/MusicCard.cs) checks client bounds, focus, epoch, frame token and both deadlines.
- When cards and English run together, the [dedicated Python backend](../../shizuru/overlay_backend.py) limits the interpreter thread switch interval to 1 ms, preserving shorter settings and restoring the prior interval on exit. This [reduces contention during local lookups](../investigations/rewrite-ost.md#stacking-and-music-expiry). Music still polls every 250 ms and evidence expires after 500 ms.
- A fresh Japanese page can temporarily hide the card until the first valid map for that page. The same card can resume with its existing artwork and remaining time. An invalidated or replaced map, Shift lookup, focus loss, conflicting evidence, expiry or detach can end it early. Closing a popup or returning focus does not restart it.
- A private `music-frame` entry records initial submission. `music-resume` records the same sequence after a temporary interruption. Confirm [physical visibility](../investigations/rewrite-ost.md#dialogue-and-english-coexistence) separately. Never share the private log as a public test report.

## Read the terminal

Both launcher modes produce these lines. A page already visible at attachment needs a fresh advance for dialogue capture.

| Terminal output | Meaning |
| --- | --- |
| `rewrite: OST streaming candidate [native-position] rewrite:BGM016` | The engine advanced the selected BGM. A reviewed menu label follows when available. The ID identifies a game source. |
| `rewrite: OST unknown` | There is no current qualified candidate. This is normal during initial sampling, fades and movies. It does not establish silence. |
| `rewrite: OST unknown` mentioning preparation | Check the installation and repeat preparation, then restart Shizuru. |
| `rewrite: OST unavailable` | A music-only check failed. Verify that the game and Shizuru run as the same ordinary Windows user. Dialogue, lookup and subtitles can continue. |

A repeated sample or an ordinary loop stays quiet. After a clear, fresh progress can print the same ID again even when the short reacquisition rule suppresses another card. Press **Ctrl+C** to detach.

## Evidence and lifecycle

1. The [capture host](../../shizuru/capture.py) verifies a single process, image digest and path. Harvest festa! has the same filename and a different digest. The [shared observer](../../shizuru/music.py) starts the native provider only after the dialogue script acknowledges the mapped build. It supplies a fresh generation and a script factory bound to that attachment. No second game attachment is needed.
2. The [read-only script](../../shizuru/engines/siglus/rewrite/music.js) verifies the PID, architecture and mapped BGM instructions. It samples the controller, registration table and both slots without calling game functions or intercepting playback commands. It rechecks selection and ownership after following the buffer and decoder pointers. A changed registration or buffer requires a new baseline.
3. The [adapter](../../shizuru/engines/siglus/rewrite/music.py) requires a unique matching cue and file stem, a supported registration, a consistent decoder format and span, a started buffer with positive gain stages and no competing slot. A request, name, preparation or setup result cannot qualify a source. The [reviewed table](https://github.com/KventinDorvardJP/project-shizuru/issues/78#issuecomment-8035278361) had 59 populated rows. Two lacked installed files.
4. The controller and buffer are sampled roughly every 250 ms. The media position and ring cursor must advance by the same positive byte count across adjacent coherent samples. Both derive from the same play cursor. The ring wraps at its own capacity. A looping source can wrap from its end to the **registered repeat point**, which is nonzero for 46 of the 57 installed sources.
5. The [Windows reader](../../shizuru/music_windows.py) pins the image path and creation time. It checks relevant file handles without seeking or reading audio. An absent BGM handle can coexist with valid native progress. Multiple handles for BGM, a conflicting file, an incomplete scan, a named movie or an unrecognized movie withhold the candidate. A visual-only file exemption requires the reviewed path, stamp and open file identity. A parked BGM file can never restore a candidate.
6. Stalls, pauses, fades, unsupported states and conflicts clear to unknown. A poll taking a full interval cannot qualify. Evidence expires after two polling intervals without renewal. The observer rejects stale generations and sequences, cancels on shutdown and suppresses late results across reattachment.

## Validation limits

The [paired mid-track run](https://github.com/KventinDorvardJP/project-shizuru/issues/78#issuecomment-8035441690) and [owner-assisted comparison](https://github.com/KventinDorvardJP/project-shizuru/issues/78#issuecomment-8035710327) are research baselines. In the latter, each observed BGM qualified about 0.251 seconds after the first sample of that source. The clock starts at sampled evidence. Polling can miss a short change, and native progress cannot establish audible onset, output volume, movie song identity or a commercial release.

Run the public checks from the repository root. They use synthetic inputs and local test handles. The [layered window check](../../tests/overlay-music-presenter.cs) uses a private Windows desktop and the connected displays. The paired traces, installed files and owner interaction are separate evidence.

```powershell
.\.venv\Scripts\python.exe -B -m unittest tests.test_rewrite_music tests.test_rewrite_music_files tests.test_music tests.test_capture tests.test_rewrite_capture tests.test_rewrite_overlay tests.test_sen3_music tests.test_sen3_music_lookup
node --test tests/rewrite-music.test.cjs tests/rewrite.test.cjs tests/rewrite-positioning.test.cjs tests/rewrite-overlay.test.cjs tests/overlay-music.test.cjs
pwsh -NoProfile -File tests/shizuru-launcher.test.ps1
pwsh -NoProfile -File tests/preload-sen3-art.test.ps1
dotnet run --file tests/rewrite-presenter.cs
dotnet run --file tests/overlay-music-presenter.cs
node tests/overlay-subtitle-layers.cjs rewrite --ost
node tests/overlay-subtitle-layers.cjs rewrite --ost --old-presenter
node tests/overlay-subtitle-layers.cjs rewrite --ost --old-music
node tests/overlay-subtitle-layers.cjs rewrite-no-subs --ost --old-music
node tests/overlay-subtitle-layers.cjs rewrite-no-subs --ost
node tests/overlay-subtitle-layers.cjs rewrite-only --ost
node tests/overlay-subtitle-layers.cjs rewrite --ost-terminal
```
