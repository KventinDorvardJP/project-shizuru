# Rewrite+ OST release and presentation review

Kagari and Astra, 2026-12-25. [Issue #80](https://github.com/KventinDorvardJP/project-shizuru/issues/80) began on `cfb7345ae89dfcecfae7c91bb7119256bcfe493e`, following [#79 acceptance](https://github.com/KventinDorvardJP/project-shizuru/issues/79#issuecomment-8049651467). See the [setup and behavior specification](../specifications/rewrite-music.md) for commands and the issue for the integrated revision and test results.

**Result.** The reviewed private lookup names all 57 installed BGM sources using 56 menu titles. One soundtrack cover is supported for 56 sources. BGM051 has title evidence only. No source depends on a remote request during play.

## Evidence and release selection

On the supported Japanese PC build 1.1.101.0, compare the [#77 inventory](https://github.com/KventinDorvardJP/project-shizuru/issues/77#issuecomment-8034827120) with the executable, 57 Ogg files and both sets of 56 music menu images. Join by numeric stem. Compare the transcription against both sets, retaining original punctuation, spaces and credits separately from release spellings. Check final granules at 44,100 frames/s against #79 and the cue, stem and repeat in the three [#78 registration samples](https://github.com/KventinDorvardJP/project-shizuru/issues/78#issuecomment-8035278361). The installed sets agree. None of the Ogg files has a Vorbis user field. Registered rows 058 and 059 have no corresponding installed BGM asset.

The [Key Sounds Label catalogue](https://key.soundslabel.com/dg_all.html) distinguishes the game soundtrack from arrangements and the TV score. Its [2011 three-disc release](https://key.soundslabel.com/ksl_html/ksl0073/ksl0073.html), KSLA-0073 through KSLA-0075, has 22, 23 and 18 tracks. The [licensed Steam listing](https://store.steampowered.com/app/1856580/Rewrite_Original_Soundtrack/?l=japanese) connects this program to Rewrite+ and supplies durations. Compare the ordered listings, version marks, menu credits and game lengths with the [distributor credits](https://linkco.re/FR8NMCQ0?lang=ja). These listings describe the same release.

The private crosswalk assigns **20, 22 and 14 distinct positions** respectively. The unused continuous ordinals are 1, 22, 23, 52 and 53 (full versions), plus 62 and 63 (bonuses). Whole runs agree, including 004–010 at disc 1 tracks 7–13, 022–028 at disc 2 tracks 12–18 and 042–045 at disc 3 tracks 2–5. All eight menu vocal credits agree. The cover identifies the soundtrack carrying that work and version family. Exact mastering and edit parity remain unverified.

### Exceptions by ID

- **031.** The Japanese distributor lists another title in the composer field at ordinal 41. The [English credit](https://linkco.re/FR8NMCQ0?lang=en) agrees with the installed information panel. Title, position and duration also support the match.
- **040, 042, 047, 056, 057.** Preserve the menu's version labels and instrumental punctuation. Keep related variants distinct.
- **046, 054, 048, 050, 055**, in that order, fit disc 3 tracks 12–16. Each is within three seconds of its game-size duration. The corresponding full versions run substantially longer.
- **001, 004, 009, 019, 039.** First-pass lengths differ from release times by over a minute. Loop points and different edits can affect duration. Duration alone cannot identify a version.

### BGM051

Both menu families omit 051. Its registration names the stem only. Its file lasts 253.160 s and has a repeat at frame 236,730 (5.368 s). BGM055 lasts 248.853 s and has a zero repeat. The files have different contents and endings.

1. Astra compared 051 with every other installed cue. Bin encoded packet byte counts by packet end time, discard endpoint bins, subtract totals one second earlier and compare overlapping bins by Pearson correlation at offsets within ±3 s. I reran the comparison. At 250 ms and 100 ms respectively, 055 ranked first at zero lag (0.9656 and 0.9419). The next best scores were 0.1737 and 0.1284.
2. I independently compared the installed stereo samples in memory with FFmpeg and NumPy. At zero offset over the shorter file, the cosine similarity of the interleaved samples was 0.998701. Of 248 whole seconds, 245 exceeded 0.99 individually. Controls 050, 052 and 053 each had absolute similarity below 0.003. This used the owner's existing files, with no external audio, playback or recording.

This supports the [same title as 055](https://github.com/KventinDorvardJP/project-shizuru/issues/80#issuecomment-8049965765). Use that title only when the reviewed menu label is available. Keep 051's original menu field empty and its ID distinct. The extra 4.307 s, different repeat and lack of a menu credit leave its edition unresolved. Withhold album, credit and artwork.

## Artwork and validation

The label page shows a rectangular promotional jacket. I compared the square [Apple Music album image](https://music.apple.com/us/album/rewrite-original-soundtrack/848264194) against the same release and verified the JPEG at 600 × 600 and 66,863 bytes. The [manifest](../../shizuru/engines/siglus/rewrite/releases.json) pins the image by SHA-256. The private release map, full crosswalk, titles, images, traces and logs stay outside Git. Offline preparation reused the image and preserved both prior lookups and all seven Sen3 cover files.

Tests used Windows x64, project Python 3.12.10, Frida 17.30.1, Node 24.22.2, Electron 44.10.1, .NET SDK 10.0.402 and PowerShell 7.6.9. The local comparison used FFmpeg 9.0.2 and NumPy 2.5.5.

- **Replay.** Feed the retained native and file observations, including their sample durations, through the production poll and announcement paths. All 1,901 decisions matched #78, including 351 movie vetoes. The two traces produced one and three card starts. Neither loop started a duplicate.
- **Rendering.** Synthetic transitions covered 57 sources and the two unsupported rows. All titles fit at 1280 × 720 and 1600 × 900 in a network-blocked renderer. The [public fixtures](../specifications/rewrite-music.md#validation-limits) cover collision, freshness, timeouts, damage, input priority and cleanup.
- **Installed presenter.** On an inactive Windows desktop, the first 120-DPI window initially measured 300 × 300. [The correction](https://github.com/KventinDorvardJP/project-shizuru/issues/80#issuecomment-8050119559) checks dimensions before showing and retries once while hidden. With the installed Release assembly and card pixels, the first windows measured 400 × 108 at 96 DPI and 496 × 128 at 120 DPI. A DPI-unaware 1280 × 720 client scaled to 1600 × 900. A native 1600 × 900 client remained unsupported.
- **Physical limit.** Test windows can establish bounds and styles. Only an owner-assisted foreground check can establish perceived timing and input behavior in the game.

## Dialogue and English coexistence

In the [initial foreground check](https://github.com/KventinDorvardJP/project-shizuru/issues/80#issuecomment-8050543551) at [`556a77d`](https://github.com/KventinDorvardJP/project-shizuru/commit/556a77d4db13f39e25f88b12ea7ea3afaab3bb14), Shizuru submitted one 400 × 108 card with artwork per source for 016, 010, 034 and 014. The owner reported a short card after the opening. Two fresh pages produced two visible lookup results on the first and an English match on the second. The session detached normally. The log did not establish physical artwork visibility, popup scrolling or exact screen duration.

| Sequence | Timing from the private log | Placement consequence in the initial build |
| --- | --- | --- |
| 034 followed by a Japanese page | The new page began 762 ms after card submission. The qualified map followed 1,522 ms later. | The card yielded to unknown text bounds. It stayed hidden even after safe placement became possible. The English provider withheld this page for an unsupported boundary. |
| 014 followed by English | The first submission had 2,653 ms left. English became available 783 ms later. | Requesting a new subtitle measurement could dismiss the existing card before English pixels arrived. |

Both windows already existed separately. The shared placement check treated temporary missing geometry like a final dismissal. I reproduced both event orders in isolated Electron with synthetic text, continuing 500 ms evidence leases and the usual gameplay settings. The first case left the card hidden after measurement. The second sent a clear before the English frame.

The [first correction at `d9065ea`](https://github.com/KventinDorvardJP/project-shizuru/issues/80#issuecomment-8050823965) distinguished those cases. A waiting Japanese page temporarily hid the card until a safe map arrived. English layout could move a card down before its own pixels reached the presenter. The original deadline still included the wait.

I repeated the two event orders at both display scales. The first reused the same token and artwork after the map became valid. In the second, short and wrapped subtitles reached the presenter after the card moved, without a card clear or a second submission. Delaying the bounds message by 350 ms forced placement from the actual subtitle pixels. Both variants kept the original five-second deadline.

For a separate Windows check on that build, I passed the offscreen bitmaps through two real layered windows from the installed Release assembly on an inactive desktop. The wrapped English fixture ended at pixel row 134 at 1280 × 720 and 167 at 1600 × 900. The card began at rows 143 and 176 respectively. No nontransparent subtitle pixel fell inside the card. Its opacity changes and concealment left the English window visible at the same bounds.

## Stacking and music expiry

In the [second owner-assisted check](https://github.com/KventinDorvardJP/project-shizuru/issues/80#issuecomment-8050929214) at `d9065ea`, both 034 and 014 resumed after the Japanese map became available. The original deadlines had 2.702 s and 2.660 s left. The owner still saw the card interrupted and requested that music appear above English.

**Stacking.** The [current design](../specifications/rewrite-music.md#card-behavior) keeps music in its corner over English. A long subtitle can remain partly obscured until the card fades. The two layers retain independent lifetimes. The [Windows fixture](../../tests/overlay-music-presenter.cs) checks both arrival orders, repeated presentation, movement, fading, withdrawal, click-through and focus. I separately tested the installed assembly with wrapped English and card bitmaps rendered in Electron. At 1280 × 720 and 1600 × 900 respectively the two bitmaps had 16,449 and 24,056 nontransparent pixels in common. In both cases Windows placed the card immediately above English. Concealing the card left English visible.

**Timing.** The 014 observer reported expiry 139 ms before the English result. It reacquired the same source 254 ms after expiry without starting a new card. English lookup took 794 ms. The live log alone cannot attribute this expiry to a particular call.

I [replayed the verified English result](https://github.com/KventinDorvardJP/project-shizuru/issues/80#issuecomment-8050997116) with the decoded scene pair evicted between requests. The production scan of 35 file handles took 1.4–1.8 ms in ten initial checks. During three cold lookups, nine scans took 70.5–236.9 ms. Next I used one passive attachment with the production observer, alternating the CPython thread switch interval in four phases of three uncached lookups each. I checked that every lookup returned the same source and timed native reads, file checks and the full poll. The game received no input.

| Switch interval | Phase order | Overlapping polls | Longest poll | Expiries |
| --- | --- | --- | --- | --- |
| 5 ms | First and fourth | 16 | 266 ms | 1 |
| 1 ms | Second and third | 19 | 78 ms | 0 |

The slower poll included 250 ms in the file check. Three-lookup batches took 2.219–2.234 s at 5 ms and 2.312–2.672 s at 1 ms. More frequent switching can cost lookup time. The dedicated Rewrite+ backend caps the interval at 1 ms only for cards with English. It restores the original setting when capture ends. The 250 ms observation budget, file checks and 500 ms evidence lifetime are unchanged.

In a separate check of the updated backend, nine cold lookups overlapped 28 polls with zero expiries. The backend restored 5 ms, detached normally and left no music or map expiry threads. A [repeat on the published build](https://github.com/KventinDorvardJP/project-shizuru/issues/80#issuecomment-8051204282) had 27 overlapping polls of 31–78 ms and no expiries. These bounded runs cannot rule out timeouts under other loads.

## Foreground retest

On 2026-12-25 I ran [`6035819`](https://github.com/KventinDorvardJP/project-shizuru/commit/6035819e457ddb805fc0af80e4d8fff92ae711de) through the production launcher with the `shizuru -rewrite -ost` options and private logging. The owner operated the Japanese game in a 1280 × 720 window. The terminal reported `rewrite: ready` 12.068 seconds after log open. BGM016 qualified in the background. In the foreground the presenter received three 400 × 108 cards with artwork supplied, for 010, 034 and 014 in order.

| After the opening | Time left when the Japanese map became available | Official English |
| --- | --- | --- |
| 034, page 1 | 2.637 s | Withheld because the page boundary was unsupported |
| 014, page 2 | 2.479 s | Available after an 847 ms lookup, with 1.632 s left before the card deadline |

Both cards resumed with their original sequence, offset and deadline. There was no music expiry or duplicate announcement during the second lookup. The owner reported that the overlap looked fine. These timings measure submissions and deadlines. The card can still disappear briefly while Japanese text positions are unknown. The run ended 82 seconds after readiness with two pages, one paired attachment and detachment and exit code 0. The game stayed open.

The first owner run on `556a77d` logged two visible dictionary popups with bounds. The final run had no Shift lookup or wheel events. I separately combined the [Electron fixture’s](../../tests/overlay-subtitle-layers.cjs) local scrollable extension with its Rewrite+ OST case in a private test copy. With Shift held, a synthetic track change and English on screen, six wheel inputs through the production popup handler produced scroll positions of 48, 96, 96, 48, 0 and 0 pixels. The subtitle stayed in place and the card yielded to lookup. Physical scrolling remains unconfirmed.
