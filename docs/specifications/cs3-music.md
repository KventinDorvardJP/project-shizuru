# Optional Sen3 music detection and OST cards

The [#75 read-only observer](https://github.com/KventinDorvardJP/project-shizuru/issues/75) supports Japanese Steam CS3 (991270, build 16668702, v1.0.7, Windows x64). [Issue #76](https://github.com/KventinDorvardJP/project-shizuru/issues/76) adds a five-second card and identifies the pre-opening. Both the observer and cards are off by default. [Launch options](../../README.md#optional-sen3-music-detection) · [Accepted #74 evidence](https://github.com/KventinDorvardJP/project-shizuru/issues/74#issuecomment-7939682510)

## Prepare the lookup

Use the [project Python](../../README.md#building-and-running) from the repository root. Run as the same ordinary Windows user as the game. No new dependencies, detector process or audio capture are needed.

Preparation requires the owner's **private reviewed #74 export**. The repository alone cannot supply track labels. The default input directory is `.local/i74-research`. To use a copy, pass `--research <directory>` to the command below. Keep these five files together and unchanged.

| Input | Used for |
| --- | --- |
| `identity.json` | Reviewed executable and catalog identities |
| `files.json` | 105 BGM digests and sizes alongside the 90 catalog records |
| `files-to-tracks.csv` | One reviewed assignment per BGM file, including the unresolved case |
| `catalog.json` | Original labels and album order |
| `movie-check.json` | Separate opening and pre-opening identities and comparisons with the catalog cuts |

Stop Shizuru. If upgrading, keep a private copy of `.local/sen3-ost.json` for rollback. Set the game directory to the actual installation and run the following in PowerShell.

```powershell
$game = 'C:\Program Files (x86)\Steam\steamapps\common\The Legend of Heroes Trails of Cold Steel III'
$image = Join-Path $game 'bin\x64\ed8_3_PC_JP.exe'
.\.venv\Scripts\python.exe -B -m shizuru.engines.phyre.sen3.sen3_music_lookup --image $image
```

Expect `Prepared 107 Sen3 music entries.` Preparation verifies the executable, the inventory and digests of all 105 BGM files, both movies and the reviewed pre-opening comparison. It checks the 93 assignments to 86 distinct Sen3 positions and their original labels before atomically replacing `.local/sen3-ost.json`. A failed check leaves the prior lookup in place. The version 2 lookup contains the installation path, input digests, file identities and timestamps, original and display labels, track keys, source variants and a checksum for accidental corruption. Keep it and the logs private. Neither the game nor the original catalog is modified.

To check the runtime lookup independently, use the same `$image` in this read-only count check.

```powershell
.\.venv\Scripts\python.exe -B -c "from pathlib import Path; import sys; from shizuru.engines.phyre.sen3.sen3_music_lookup import load_lookup; rows = load_lookup(Path(sys.argv[1])); print(len(rows), sum(e.title is not None for e in rows.values()))" $image
```

Expect **107 entries and 106 titles**. A version 1 lookup still works with its previous **106 entries and 105 titles**, excluding the pre-opening. To roll back, restore the saved file with Shizuru stopped. Restart after any replacement. If the count is zero, check the path and rerun preparation against the reviewed files. If the digests differ, leave music detection off until the changed files are reviewed. Without usable metadata the observer reports unknown and reading continues.

## Preload the covers

For cards, rebuild the Windows presenter once after updating Shizuru. Run setup in PowerShell 7.2 or later on Windows, from the repository root.

```powershell
npm.cmd --prefix overlay run build:native
pwsh -NoProfile -File tools/preload-sen3-art.ps1
```

If you already have album folders, append `-LocalArtwork "D:\Music\Soundtracks"` with the actual folder. The search checks up to 64 files named `cover.jpg` within four directory levels and 2,048 entries. A local image qualifies by its reviewed digest. No detector installation or account is required.

The [setup script](../../tools/preload-sen3-art.ps1) reuses verified files in the ignored `.local/ost-art/` cache, then tries approved local copies, then makes at most one HTTPS image request per missing or damaged release. Only the public image URLs in the [Sen3 release manifest](../../shizuru/engines/phyre/sen3/sen3_releases.json) are requested. No game files, track names, logs or local paths are sent. Requests have a 12-second timeout and 2 MiB limit. Redirects, unexpected status, media type or encoding, unreviewed bytes, failed decoding and unsuitable dimensions are rejected. A successful write replaces one file atomically.

Rerun the same command to fill gaps. `-Refresh` rechecks sources even for cached releases. Failed updates preserve existing files, report the affected releases and return exit code 1. If Falcom replaces an image, review the new release art before changing its pin. The card works offline from the first launch, including when setup was skipped. Missing, unreadable, damaged or late images leave a text-only card. Keep all covers local.

### Reviewed releases

Counts are installed sources, including distinct edits of a track. The [#74 crosswalk](https://github.com/KventinDorvardJP/project-shizuru/issues/74#issuecomment-7938452467) supplies album positions. Card labels use the original language and reviewed spelling. The adapter retains the catalog labels separately.

| Release | Evidence for artwork | Sources |
| --- | --- | ---: |
| [Sen III upper volume](https://www.falcom.co.jp/music-data/sen3ost_1) | Discs 1–2, including the two movie cuts | 46 |
| [Sen III lower volume](https://www.falcom.co.jp/music-data/sen3ost_2) | Discs 3–4 in the four-disc sequence | 49 |
| [Sen I](https://www.falcom.co.jp/music-data/sen-ost) | 3.18, 2.13, 2.01, 3.20 | 4 |
| [Sen II](https://www.falcom.co.jp/music-data/sen2-ost) | 1.28, 2.02, 2.10 | 3 |
| [Azure](https://www.falcom.co.jp/music-data/ao-ost) | 2.22 | 1 |
| [Zero](https://www.falcom.co.jp/music-data/zero-ost) | 2.03 | 1 |
| [Sen I Super Arrange](https://www.falcom.co.jp/music-data/sen-sav) | 1.09, `ed8468`. [Official cover source](https://www.falcom.co.jp/sen/product/music.html) | 1 |

These seven releases cover **105 of 107 sources**. The [#75 edition comparison](https://github.com/KventinDorvardJP/project-shizuru/issues/75#issuecomment-7991054782) found five agreeing blocks over a 25.535-second overlap for `ed8468`. The release identifies a supported passage. Full mix equivalence remains unverified. The shorter 10.434-second overlap for `ed8311` leaves the edition uncertain, so the card shows just the title. Both retain their original source keys. `ed8606` has only a terminal diagnostic ID and no card.

## Card behavior

Use `shizuru -sen3 -ost` or the overlay's `--ost` for cards and terminal announcements. Choose `-ost-terminal` or `--ost-terminal` instead for the terminal alone. An older presenter without card support prompts a rebuild and leaves terminal announcements available. Console capture with `.\.venv\Scripts\python.exe -m shizuru --ost` has no visual component.

- A first qualified track or a change of track can show a small, click-through **streaming candidate** near the upper left. The maximum is **five seconds from the qualifying observation**, including the final 250 ms fade. Renewals and loops never restart that clock.
- The [Python observer and Electron can disagree slightly on time](https://github.com/KventinDorvardJP/project-shizuru/issues/76#issuecomment-8033919776). On the tested Windows Python 3.12 host the clock resolution is 15.625 ms. For a timestamp up to one tick ahead (16 ms rounded up), the overlay uses receipt time and brings expiry forward by the same amount. A larger lead, an expired observation or a nonpositive validity interval clears the candidate. Time spent in transit still counts against the display limit.
- Conflict, expiry, unknown, detach and loss of focus hide the card immediately. A return of the same key within 3.5 seconds of losing evidence stays quiet. This covers the [1.5–2.3 second BGM gaps](https://github.com/KventinDorvardJP/project-shizuru/issues/75#issuecomment-7992314139) and a [three-second movie gap](https://github.com/KventinDorvardJP/project-shizuru/issues/76#issuecomment-8032807150) with one poll of allowance at each end. A different qualified track between two occurrences permits the original to appear again.
- Reading takes priority. At 1080p and windowed 720p the card can move below protected text or disappear when clearance is unknown. Shift lookup and OCR can dismiss it. The failure notice, Left Ctrl tracker and diagnostic status retain their own space. The music layer has no input controls.
- The [Backstory menu heading](https://github.com/KventinDorvardJP/project-shizuru/issues/76#issuecomment-8033673510) can stay in the capture state after a return to the title. The Sen3 adapter marks its exact first unbound, empty native result for card placement only. A new track may use the corner without reviving a concealed card. Ordinary unsupported text still blocks placement when its bounds are unknown. Reading, subtitle measurements and lookup retain priority.
- The [overlay](../../overlay/music.cjs) rejects old sessions and sequences and checks sample age. Only verified bytes reach the local renderer. A cover has up to 250 ms to arrive and cannot replace a newer track. A viewport change invalidates the old bitmap. The [presenter](../../overlay/native/MusicCard.cs) checks epoch, frame token, foreground and deadlines, including while the renderer is busy. A private `music-frame` log entry records submission, which alone cannot establish visibility.

## What a terminal line means

- `sen3: OST streaming candidate [bgm-read]` identifies a loose music source. `[movie-read]` identifies reads from the verified opening or pre-opening container. The stable file ID distinguishes edits, sections and mixes even where the track key and title agree. Track keys are scoped to the selected game.
- `sen3: OST unknown` clears the last candidate. An initial unknown is normal while the first samples arrive. Repeated observations of the same state stay quiet. A source can be announced again after clearing.
- `sen3: OST unavailable` reports a failed observer. Check that the verified Japanese game and Shizuru are running under the same user. An unsupported or inaccessible Windows query can prevent observation. The observer never requests elevation.
- Always wait for **`sen3: ready`** for dialogue checks. Music diagnostics travel on standard error, separately from the dialogue stream and the overlay event protocol. The existing private overlay log can contain these lines and their titles.

The verified `ed83_pre` corresponds to [*Spiral of Erebos -Pre Opening Size-*](https://www.falcom.co.jp/music-data/sen3ost_1), track 1.01. Its original tag spells `PreOpening` without a space. [The installed comparison](https://github.com/KventinDorvardJP/project-shizuru/issues/76#issuecomment-8032807150) distinguishes it from the full version at 4.14. The opening `ed83_op` retains 1.02. Other movie containers remain unsupported.

## Evidence and limits

The [Sen3 adapter](../../shizuru/engines/phyre/sen3/sen3_music.py) uses the verified executable's installation. The [Windows reader](../../shizuru/music_windows.py) pins the process, checks its image path and creation time, and closes each local handle duplicate after querying it. It neither seeks nor reads audio through the game's handles. The lookup checks the installation and file stamps once per attachment. Each observed source must still match its reviewed path, stamp and open file identity. As with other local indexes, this assumes trusted inputs and ordinary filesystem change metadata.

The reader waits 250 ms between scans. Two forward steps on **one continuous cursor** are needed to announce a source. An open file, one read or progress split between two movie handles cannot qualify. Fresh progress renews the candidate. Stationary or backward movement can retain a qualified candidate only through its existing expiry. A missing cursor, conflicting source, unsupported movie, incomplete scan or scan taking a full polling interval discards the affected evidence. A distinct stationary file can be a preload or part of a fade, so the adapter withholds the title during that overlap.

In the [#74 samples](https://github.com/KventinDorvardJP/project-shizuru/issues/74#issuecomment-7939018551), BGM usually advanced once per second. Forward steps could be two seconds apart around a loop. The **2.5 s** validity interval allows a poll of uncertainty at either end. This covers the observed loop but expires during the recorded 6.75 s movie stall. The clock measures file activity. Buffering, focus changes, short transitions, volume, muted output and unobserved sources can separate that activity from what the owner hears. A close or timeout cannot prove a stop or silence.

## Adding another provider

An adapter can implement `observe_music(context, cancel)` as an iterator. See the [shared types and observer](../../shizuru/music.py), [synthetic provider tests](../../tests/test_music.py) and [Rewrite+ native provider](rewrite-music.md). Games with no provider do no music work.

1. Use the accepted game and build, PID, image, attachment generation and pre-verification timestamp in `MusicContext`. Bind observations to that process and release resources on cancellation or iterator close.
2. Yield `Observation` values with that generation, an increasing sequence, monotonic observation and expiry times, state, game-scoped source and evidence. Track key, variant and display title are optional. Keep source interpretation, qualification and any metadata lookup in the adapter.
3. Resolve conflicting signals to `unknown`. Use `candidate` for fresh streaming evidence. Reserve `stopped` with evidence `stop` for a provider that can positively establish it. Sen3 has no such signal. Keep diagnostics safe to print.
4. For a card-capable attachment, `context.cards` allows optional album, cover key and approved content digests. Keep release decisions in the adapter. The [overlay backend](../../shizuru/overlay_backend.py) sends changes, renewed deadlines and clears from that same observer as ordered `music` records bound to the current session. It preserves observation age across the process boundary. Terminal-only mode skips this work.
5. Test transitions, delayed observations, failure, cancellation and a second attachment using the same PID. The host rejects obsolete generations and out-of-order events. It renews the same source, track and variant without reprinting the title.

Sen3 starts independently of hook readiness. One reader and one expiry watcher run independently of dialogue processing, OCR and specimen acknowledgements. There is no music event queue. The watcher checks expiry and cancellation every 100 ms. Detach cancels before the specimen drain, then allows up to 250 ms total to join both threads after cleanup. A blocked native read can outlive that wait. The host suppresses its late results and skips a new observer while the previous one is still closing.
