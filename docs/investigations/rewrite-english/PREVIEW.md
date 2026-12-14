# Experimental English preview for Rewrite+

[Owner-authorized #51 amendment](https://github.com/KventinDorvardJP/project-shizuru/issues/51#issuecomment-7701752368) · [Research and supported files](README.md#evidence-and-resources) · [Strict comparison](offline.py)

This standalone experiment displays an English candidate at the top of the game while the Japanese text remains visible below. **A candidate can contain more or less than the English game would display.** The preview shows only the linked record. The header flags cases where even the script page boundary is uncertain.

## Run it

1. Open the supported Japanese Rewrite+ installation as usual. Use one instance and the tested 1280 × 720 window entirely on one monitor. Close other capture sessions first. This command runs on its own without Yomitan.
2. In PowerShell at the repository root, run the following command. The existing project environment, presenter and private research reader are already set up on the tested machine.

```powershell
.\.venv\Scripts\python.exe -B docs\investigations\rewrite-english\run_preview.py
```

3. Wait for `rewrite: ready`. A no-target or background message is normal while the terminal has focus. Switch to the game, then advance to a **fresh page**. Wait for the Japanese text to finish appearing. The first lookup in a scene can take a few more seconds.
4. Compare the English with the Japanese. For a problem, note the page number such as `p4`, label and whether the candidate was missing, extra, mismatched or unavailable. No need to share dialogue. Page numbers restart with each launch.
5. To stop, focus that PowerShell terminal and press **Q**. Ctrl+C is also handled. The game stays open. A new launch is needed after a game restart.

The panel is click-through. The panel clears on a new submission, a native hide event, map expiry, focus loss or detach. Returning to a held page does not restore the old candidate. Advance again. A page without a complete eligible Japanese map gets no panel.

| Header after EXPERIMENTAL and the page number | Interpretation |
| --- | --- |
| EXACT STRUCTURE | Matching bytecode, control structure and supported script page. |
| UNIQUE VOICE | A unique matching voice cue in an aligned interval with supported script boundaries. |
| INFERRED | Position inside a structurally matching interval. Matching structure can miss a content shift. |
| RECORD ONLY — PAGE UNVERIFIED | Unique voice and speaker agree, but an earlier helper call could affect pagination. The preview shows exactly the linked literal. Strict lookup still withholds it. |
| UNAVAILABLE | A complete Japanese map was observed, but the identity, literal or English correspondence did not qualify. No English is substituted. |

No label establishes English renderer pagination. The bitmap wraps the original literal for the available space. An exceptionally long candidate that cannot fit even at reduced type size has a visible clipping notice.

## Setup on another checkout

Follow the [project Python setup](../../../README.md#building-and-running), [native presenter build](../../../README.md#rewrite-yomitan-lookup) and [private reader setup](README.md#reproduce-privately). Only the built presenter is needed from the overlay setup. The preview uses the unpacked `siglus-ssu` 0.5.10 pure Python wheel in `.local/issue51/kotarou/tool`. Keep the two qualified archives beside the Japanese executable with the exact tested filenames. No download, package installation or preset change occurs during launch.

## How it works

[The launcher](run_preview.py) sets import paths for this process and watches its own console for Q. [The host](preview.py) reuses [the native identity observer](identity.js), the checked Japanese executable, the original read-only pair and the [native map lifecycle](../../../shizuru/engines/siglus/rewrite/diagnostics.py). It requires the consumed and fully revealed Japanese body to equal the entire identified source literal. Visual wraps do not split the source.

The host asks the strict reader first. Only its specific voice-linked abstention permits the extra lookup. The preview checks the paired scene, exact English instruction, single literal, string ID and UTF-16 length before using it. Missing or conflicting evidence stays unavailable. No semantic scoring or machine translation is involved.

One background worker handles the current scene pair, keeping only the latest pending page. It rechecks the occurrence after lookup and [bitmap rendering](preview_bitmap.py). A separate writer clears the old frame without waiting for a cold parse. The existing native presenter checks the viewport epoch and foreground client. A frame already in transit can briefly race a clear. A terminal frame message confirms a pipe write. Actual visibility requires an observer. Console status includes locators and method labels. Neither dialogue stream is logged by the preview.

## Owner trial on 2026-12-14

**The owner reported that the English looked consistent with the Japanese lines.** No specific mismatch, missing or extra text, or unavailable page was reported. This was a qualitative assessment of one passage. The owner operated the Japanese game throughout.

I ran the command above on [`56f6bd3`](https://github.com/KventinDorvardJP/project-shizuru/commit/56f6bd3852ec7cf5c59828c6dba97d062599f2f4) with the [same verified builds](README.md#evidence-and-resources) and the existing native presenter. After the terminal acknowledged readiness, the game gained focus at 1280 × 720. The host sent 12 successive frames, p1–p12, all **RECORD ONLY — PAGE UNVERIFIED** in Japanese scene 69 paired with English scene 73. None produced an unavailable frame. The first 11 retired on native invalidation and the last retired when the game went into the background. I stopped the host with Q, observed exit code 0 and verified the presenter was gone. The same game process was still responsive. Both archives and the executable retained their original SHA-256 digests.

I checked each of the 12 Japanese and English instruction pairs offline by reconstructing the source identity and body from the Japanese archive. For every pair, the strict reader returned the linked record and withheld the literal. The preview's result matched the independently decoded UTF-16 span of that English record exactly. This checks retrieval from the archives. The host neither reads back the displayed pixels nor verifies how many frames the owner inspected.

### Other checks

- I replayed the [ten earlier Japanese identities](README.md#live-evidence-and-limits) in reverse with reconstructed source bodies and simulated character cells. The preview returned six record-only, two unique-voice and two inferred candidates. All ten matched the English string spans and rendered to 720p bitmaps in memory. The strict reader still returned only four literals. Changing an identity field or the Japanese body one at a time gave 120 unavailable results in 120 attempts.
- The [lookup and lifecycle tests](test_preview.py) cover all methods, speaker conflicts, abstention, strict behavior, slow replacement, expiry, focus loss, hide during rendering and shutdown. [Synthetic bitmap checks](test_preview_bitmap.py) cover both 720p and 1080p, punctuation, wrapping and clipping. The live trial covered only 720p and the record-only label.
- The focused suite passed 17 Python and two Node tests. Use the [private setup](README.md#reproduce-privately), then run the following in PowerShell from the repository root.

```powershell
$env:PYTHONPATH = "$($PWD.Path);$($PWD.Path)\.local\issue51\kotarou\tool"
$d = 'docs/investigations/rewrite-english'
.\.venv\Scripts\python.exe -B -m unittest discover -s $d -p 'test_*.py' -v
node --test "$d/test_identity.cjs"
```

[Lucia and Sol](https://github.com/KventinDorvardJP/project-shizuru/issues/51#issuecomment-7701812629) implemented and tested the host and subtitle bitmap respectively. Kagari integrated the launcher, reviewed their work and performed the checks above. The [settings check](https://github.com/KventinDorvardJP/project-shizuru/issues/51#issuecomment-7701894855) used local session metadata to confirm the requested settings for Lucia (`gpt-6.3-astra`, high), Sol (`gpt-6.2-sol`, high) and Kagari (`gpt-6.3-astra`, Max).

## Recommendation

Keep this preview available for personal evaluation. The owner trial supports record retrieval in the tested passage. It gives no estimate of accuracy across routes, narration or inferred matches. The English game was not run. Before production, qualify the preceding helper's effects, English overflow and continuation boundaries, and the reliability of inferred matches. The [existing performance risk](README.md#recommendation-and-review) remains. Native submission still hashes the active scene and the first host lookup parses the scene pair. No production provider, preset or simultaneous Yomitan integration is included. Issue #51 remains open for the owner's decision.
