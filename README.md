# Project Shizuru

Project Shizuru is a desktop application for Japanese-language immersion while playing PC games, particularly visual novels and the Kiseki (Trails) series.

Named after Shizuru from Rewrite, the project aims to integrate language assistance directly into the gaming experience.

## Planned features

- Independent game-specific Japanese dialogue extraction.
- Direct in-game dictionary lookup through Yomitan.
- Extensible official English translation retrieval, initially supporting Trails in the Database (TITDB).
- Passive reading statistics.
- Dialogue history.
- Game library and game-specific configuration.
- Modular support for additional Japanese games.

## Project status

**Early development — Cold Steel III console capture prototype.**

The next Cold Steel III priority after reliable standalone capture is in-game Yomitan lookup.

See `STATUS.md` for current development progress.

## Initial target games

| Game | Status |
|---|---|
| 英雄伝説 閃の軌跡III (Trails of Cold Steel III) | Phase 1A console prototype |
| Rewrite+ | Planned after Cold Steel III is useful for everyday play |

Additional games will be supported as development progresses.

## Background

Shizuru builds upon the experience and existing functionality of two applications:

- **[Rewrite Reader](https://github.com/KventinDorvardJP/rewrite-reader)** — Immersive in-game dictionary lookup and reading statistics.
- **[kiseki-texthooker](https://github.com/KventinDorvardJP/kiseki-texthooker)** — Japanese dialogue extraction, Yomitan integration and official English translation retrieval.

Shizuru aims to unify their functionality around independent game-specific capture while preserving proven components and algorithms. The initial prototype uses Frida.

## Documentation

| Document | Description |
|---|---|
| [AGENTS.md](AGENTS.md) | Development instructions and working principles |
| [VISION.md](VISION.md) | Project vision and product requirements |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Architectural direction and technical decisions |
| [ROADMAP.md](ROADMAP.md) | Development phases and milestones |
| [STATUS.md](STATUS.md) | Current development progress |

## Technology and references

- [Frida](https://github.com/frida/frida)
- [Agent](https://github.com/0xDC00/agent)
- [Agent game scripts](https://github.com/0xDC00/scripts)
- [Yomitan](https://github.com/yomidevs/yomitan)
- [Trails in the Database](https://trailsinthedatabase.com/)
- [tomoyo](https://github.com/46daishi/tomoyo)

The final technology stack has not yet been selected.

## Building and running

From the repository root in PowerShell, with x64 CPython 3.12 installed:

```powershell
py -3.12-64 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: --require-hashes -r requirements.txt
.\.venv\Scripts\python.exe -m shizuru
```

If the Python launcher is unavailable, use the full path to your x64 Python 3.12 executable for the first command.

Start the Japanese Steam executable `ed8_3_PC_JP.exe` for app 991270, build 16668702, version 1.0.7. Keep Agent closed. Wait for the ready message and start a fresh conversation. Japanese dialogue goes to standard output in UTF-8. The terminal separates textboxes with a blank line and prints diagnostics to standard error.

Press Ctrl+C to detach. Run the same command again to reattach to the running game. If the game exits normally while capture is running, Shizuru waits for a new instance. An unsupported executable, multiple Japanese instances or a failed hook check stops capture with a diagnostic.

Run the host tests with the project Python and the decoder fixtures with Node.js:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
node --test tests/sen3.test.cjs
```

See [STATUS.md](STATUS.md) for validation coverage. The adapted adapter is distributed with its [MIT notice](licenses/agent-scripts-MIT.txt).

### Automatic native positioning diagnostic

Run this on the same supported Japanese build and start a fresh conversation after the ready message. At the 4/23 field exercise camp, fully reveal Jessica’s first textbox and hold it for about seven seconds. Advance to the second page, then repeat the conversation to see separate page IDs for the identical first page.

```powershell
.\.venv\Scripts\python.exe -m shizuru --native-positioning
```

The capture command still writes dialogue to stdout. Stderr includes JSON lines with a session ID, page ID, decoded text, state, and any native cells. Indices are zero-based Unicode code points. Authored newlines have no cells. Keep each sampled result tied to its session and page ID, and discard it when that page is invalidated or capture ends. Visibility is unverified and a result can outlive the on-screen textbox. The diagnostic covers ordinary, fully revealed, fixed-advance body draws with one run per authored line. See [the live checks and limits](docs/investigations/cs3-native-character-positioning.md#automatic-association-issue-5).

### One-shot native positioning diagnostic

On the supported build, fully reveal Jessica’s first textbox at the 4/23 field exercise camp and leave it visible. Save its exact decoded text locally as UTF-8 with one authored line per row. You can capture the text with the usual Shizuru command, then detach with Ctrl+C before taking the sample.

```powershell
.\.venv\Scripts\python.exe -m shizuru.sen3_sample .local\page.txt
```

The diagnostic writes one JSON result containing native rectangles indexed by zero-based Unicode code point in the supplied page. Authored newlines have no cells. It requires distinct lines and exact full-line matches from consecutive body draws in page order. Sampling stops after 128 visits or 400 ms and detaches. The diagnostic is scoped to a fully revealed ordinary textbox with one fixed-advance run per authored line.
