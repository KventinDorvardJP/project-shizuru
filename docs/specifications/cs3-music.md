# Optional Sen3 terminal music detection

[Issue #75](https://github.com/KventinDorvardJP/project-shizuru/issues/75) adds a read-only music observer for Japanese Steam CS3 (991270, build 16668702, v1.0.7, Windows x64). It starts only on explicit request. [Launch options](../../README.md#optional-sen3-music-detection) · [Accepted #74 evidence](https://github.com/KventinDorvardJP/project-shizuru/issues/74#issuecomment-7939682510)

## Prepare the lookup

Use the [project Python](../../README.md#building-and-running) from the repository root. Run as the same ordinary Windows user as the game. No new dependencies, detector process or audio capture are needed.

Preparation requires the owner's **private reviewed #74 export**. The repository alone cannot supply track labels. The default input directory is `.local/i74-research`. To use a copy, pass `--research <directory>` to the command below. Keep these five files together and unchanged.

| Input | Used for |
| --- | --- |
| `identity.json` | Reviewed executable and catalog identities |
| `files.json` | 105 BGM digests and sizes alongside the 90 catalog records |
| `files-to-tracks.csv` | One reviewed assignment per BGM file, including the unresolved case |
| `catalog.json` | Original labels and album order |
| `movie-check.json` | Opening movie identity and the reviewed comparison with the opening cut |

With Shizuru stopped, set the game directory to the actual installation and run the following in PowerShell.

```powershell
$game = 'C:\Program Files (x86)\Steam\steamapps\common\The Legend of Heroes Trails of Cold Steel III'
$image = Join-Path $game 'bin\x64\ed8_3_PC_JP.exe'
.\.venv\Scripts\python.exe -B -m shizuru.engines.phyre.sen3.sen3_music_lookup --image $image
```

Expect `Prepared 106 Sen3 music entries.` The command verifies the executable, the installed BGM inventory, all 105 BGM files and the opening movie against the reviewed evidence. It checks the 93 assignments to 86 distinct Sen3 positions and their original labels before replacing `.local/sen3-ost.json`. A failed check leaves the prior lookup in place. The version 1 lookup contains the installation path, input digests, file identities and timestamps, original and display labels, track keys, source variants and a checksum for accidental corruption. Keep it and the logs private. Neither the game nor the original catalog is modified.

To check the runtime lookup independently, use the same `$image` in this read-only count check.

```powershell
.\.venv\Scripts\python.exe -B -c "from pathlib import Path; import sys; from shizuru.engines.phyre.sen3.sen3_music_lookup import load_lookup; rows = load_lookup(Path(sys.argv[1])); print(len(rows), sum(e.title is not None for e in rows.values()))" $image
```

Expect **106 entries and 105 titles**. If the count is zero, check the path and rerun preparation against the reviewed files. Restart Shizuru after replacing the lookup. If the digests differ, leave music detection off until the changed files are reviewed. Without usable metadata the observer reports unknown and reading continues.

## What a terminal line means

- `sen3: OST streaming candidate [bgm-read]` identifies a loose music source. `[movie-read]` identifies reads from the verified opening container. The stable file ID distinguishes edits, sections and mixes even where the track key and title agree. Track keys are scoped to the selected game.
- `sen3: OST unknown` clears the last candidate. An initial unknown is normal while the first samples arrive. Repeated observations of the same state stay quiet. A source can be announced again after clearing.
- `sen3: OST unavailable` reports a failed observer. Check that the verified Japanese game and Shizuru are running under the same user. An unsupported or inaccessible Windows query can prevent observation. The observer never requests elevation.
- Always wait for **`sen3: ready`** for dialogue checks. Music diagnostics travel on standard error, separately from the dialogue stream and the overlay event protocol. The existing private overlay log can contain these lines and their titles.

The [#74 inventory](https://github.com/KventinDorvardJP/project-shizuru/issues/74#issuecomment-7938452467) maps 93 files to 86 Sen3 catalog positions. Eleven other files have support for a title or passage from an earlier release. `ed8311` and `ed8468` use their source IDs and supported titles without an edition label. The [#75 comparison](https://github.com/KventinDorvardJP/project-shizuru/issues/75#issuecomment-7991054782) found partial Super Arrange matches. `ed8606` has only a diagnostic ID. The opening is an additional source. Other movies have no supported title.

## Evidence and limits

The [Sen3 adapter](../../shizuru/engines/phyre/sen3/sen3_music.py) uses the verified executable's installation. The [Windows reader](../../shizuru/engines/phyre/sen3/sen3_music_windows.py) pins the process, checks its image path and creation time, and closes each local handle duplicate after querying it. It neither seeks nor reads audio through the game's handles. The lookup checks the installation and file stamps once per attachment. Each observed source must still match its reviewed path, stamp and open file identity. As with other local indexes, this assumes trusted inputs and ordinary filesystem change metadata.

The reader waits 250 ms between scans. Two forward steps on **one continuous cursor** are needed to announce a source. An open file, one read or progress split between two movie handles cannot qualify. Fresh progress renews the candidate. Stationary or backward movement can retain a qualified candidate only through its existing expiry. A missing cursor, conflicting source, unsupported movie, incomplete scan or scan taking a full polling interval discards the affected evidence. A distinct stationary file can be a preload or part of a fade, so the adapter withholds the title during that overlap.

In the [#74 samples](https://github.com/KventinDorvardJP/project-shizuru/issues/74#issuecomment-7939018551), BGM usually advanced once per second. Forward steps could be two seconds apart around a loop. The **2.5 s** validity interval allows a poll of uncertainty at either end. This covers the observed loop but expires during the recorded 6.75 s movie stall. The clock measures file activity. Buffering, focus changes, short transitions, volume, muted output and unobserved sources can separate that activity from what the owner hears. A close or timeout cannot prove a stop or silence.

## Adding another provider

An adapter can implement `observe_music(context, cancel)` as an iterator. See the [shared types and observer](../../shizuru/music.py) and [synthetic provider tests](../../tests/test_music.py). Games with no provider do no music work. Rewrite+ has no music provider.

1. Use the accepted game and build, PID, image, attachment generation and pre-verification timestamp in `MusicContext`. Bind observations to that process and release resources on cancellation or iterator close.
2. Yield `Observation` values with that generation, an increasing sequence, monotonic observation and expiry times, state, game-scoped source and evidence. Track key, variant and display title are optional. Keep source interpretation, qualification and any metadata lookup in the adapter.
3. Resolve conflicting signals to `unknown`. Use `candidate` for fresh streaming evidence. Reserve `stopped` with evidence `stop` for a provider that can positively establish it. Sen3 has no such signal. Keep diagnostics safe to print.
4. Test transitions, delayed observations, failure, cancellation and a second attachment using the same PID. The host rejects obsolete generations and out-of-order events. It renews the same source, track and variant without reprinting the title.

One reader and one expiry watcher run independently of hook readiness, dialogue processing, OCR and specimen acknowledgements. There is no music event queue. The watcher checks expiry and cancellation every 100 ms. Detach cancels before the specimen drain, then allows up to 250 ms total to join both threads after cleanup. A blocked native read can outlive that wait. The host suppresses its late results and skips a new observer while the previous one is still closing. No game hooks, second-game implementation or changes to the overlay display are required.
