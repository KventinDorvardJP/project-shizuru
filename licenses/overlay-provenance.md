# Diagnostic overlay code provenance

The owner authorized adapting their code for Shizuru in [issue #6](https://github.com/KventinDorvardJP/project-shizuru/issues/6). The local reference checkouts had no repository-level license notice. The adaptation used these owner-authored paths:

- Rewrite Reader at `4a2414d2cf3eccd11c38e61fb62bc65340289b7f`, for the offscreen bitmap path in `src/main.cjs`, the physical Win32 geometry tracker in `native/Program.cs`, and the layered presenter in `native/LayeredOverlay.cs`.
- kiseki-texthooker at `7c44ddbef8318fa68909c3804267dd7bbbf3b6ea`, for `lookup/launch.cjs`, the offscreen frame pipe in `lookup/main.cjs`, and the physical client and foreground checks in `windows/GameOverlay.cs`.

Electron is installed from its pinned npm package. Electron’s MIT notice and its Chromium and third-party distribution notices remain in the runtime distribution as `LICENSE` and `LICENSES.chromium.html`. The npm lockfile identifies the installed package dependencies and their declared licenses. The .NET Windows Desktop runtime is installed separately. Frida and the existing Agent-script MIT attribution belong to the independent capture backend. No reference applications, runtime binaries, browser extensions, dictionaries, profiles, OCR workers, or game assets are bundled.

## Issue #9 lookup trial

The owner authorized reuse in [issue #9](https://github.com/KventinDorvardJP/project-shizuru/issues/9). Shizuru adapts the invisible DOM range and popup scroll target from `lookup/surface.js` and `lookup/main.cjs` in kiseki-texthooker at `7c44ddbef8318fa68909c3804267dd7bbbf3b6ea`. The dictionary setup follows `lookup/dictionaries.cjs`. The popup observer follows `src/yomitan-popup.cjs` in Rewrite Reader at `4a2414d2cf3eccd11c38e61fb62bc65340289b7f`. Neither reference checkout had a repository-level license notice.

The locally supplied Yomitan distribution is version `26.10.12.0` from GameSentenceMiner revision `bb62e5b799ce0b02662d3b92964bc6d784916945`. The GSM repository carries GPL-3.0 and its Yomitan frontend files carry the Yomitan GPL-3.0-or-later notices. Shizuru loads it as a separate unpacked extension and retains the supplied files and notices in their original location. The English JMdict archive has its own CC BY-SA 4.0 license and is imported from a local file into Shizuru’s own persistent partition. [GSM license](https://github.com/bpwhelan/GameSentenceMiner/blob/bb62e5b799ce0b02662d3b92964bc6d784916945/LICENSE) [JMdict attribution](https://github.com/yomidevs/jmdict-yomitan)

## Issue #50 Rewrite+ lookup

The [Rewrite+ assignment](https://github.com/KventinDorvardJP/project-shizuru/issues/50) authorizes reuse of the owner's working interaction code. The presenter adapts popup-only wheel handling from Rewrite Reader at `4a2414d2cf3eccd11c38e61fb62bc65340289b7f`, specifically `native/PopupWheel.cs` and `native/Program.cs`. Hover timing and retaining the result between the word and the popup follow `src/surface.js` and `src/main.cjs` in the same checkout. The extension and dictionary setup above is unchanged.

## Issue #13 OCR fallback

The owner authorized adapting `windows/lookup-ocr.ps1`, `lookup/geometry.cjs` and the corresponding geometry tests from kiseki-texthooker at `7c44ddbef8318fa68909c3804267dd7bbbf3b6ea`. Shizuru follows its Japanese Windows OCR setup, text normalization, row anchoring, duplicate rejection and body-versus-ruby height comparison. Shizuru's C++ helper adapts the Windows Graphics Capture, physical crop, compositor clock and OCR word serialization from the in-repository issue #10 `frame-clock.cpp`, `read-image-words.cpp` and `check-image-cells.py` probes. The built helper lives in `.local/` and uses the locally installed Windows components. [Assignment](https://github.com/KventinDorvardJP/project-shizuru/issues/13)
