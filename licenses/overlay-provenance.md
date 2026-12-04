# Diagnostic overlay code provenance

The owner authorized adapting their code for Shizuru in [issue #6](https://github.com/KventinDorvardJP/project-shizuru/issues/6). The local reference checkouts had no repository-level license notice. The adaptation used these owner-authored paths:

- Rewrite Reader at `4a2414d2cf3eccd11c38e61fb62bc65340289b7f`, for the offscreen bitmap path in `src/main.cjs`, the physical Win32 geometry tracker in `native/Program.cs`, and the layered presenter in `native/LayeredOverlay.cs`.
- kiseki-texthooker at `7c44ddbef8318fa68909c3804267dd7bbbf3b6ea`, for `lookup/launch.cjs`, the offscreen frame pipe in `lookup/main.cjs`, and the physical client and foreground checks in `windows/GameOverlay.cs`.

Electron is installed from its pinned npm package. Electron’s MIT notice and its Chromium and third-party distribution notices remain in the runtime distribution as `LICENSE` and `LICENSES.chromium.html`. The npm lockfile identifies the installed package dependencies and their declared licenses. The .NET Windows Desktop runtime is installed separately. Frida and the existing Agent-script MIT attribution belong to the independent capture backend. No reference applications, runtime binaries, browser extensions, dictionaries, profiles, OCR workers, or game assets are bundled.
