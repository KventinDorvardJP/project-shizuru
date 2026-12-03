# Project Shizuru

Project Shizuru is a desktop application for Japanese-language immersion while playing PC games, particularly visual novels and the Kiseki (Trails) series.

Named after Shizuru from Rewrite, the project aims to integrate language assistance directly into the gaming experience.

## Planned features

- Independent Frida-based Japanese dialogue extraction.
- Direct in-game dictionary lookup through Yomitan.
- Extensible official English translation retrieval, initially supporting Trails in the Database (TITDB).
- Passive reading statistics.
- Dialogue history.
- Game library and game-specific configuration.
- Modular support for additional Japanese games.

## Project status

**Early development — architectural planning and technical preparation.**

Shizuru is currently establishing the foundations of its independent text-hooking subsystem.

No usable application release is available yet.

See `STATUS.md` for current development progress.

## Initial target games

| Game | Status |
|---|---|
| Rewrite+ | Planned |
| 英雄伝説 閃の軌跡III (Trails of Cold Steel III) | Planned |

Additional games will be supported as development progresses.

## Background

Shizuru builds upon the experience and existing functionality of two applications:

- **[Rewrite Reader](https://github.com/KventinDorvardJP/rewrite-reader)** — Immersive in-game dictionary lookup and reading statistics.
- **[kiseki-texthooker](https://github.com/KventinDorvardJP/kiseki-texthooker)** — Japanese dialogue extraction, Yomitan integration and official English translation retrieval.

Shizuru aims to unify their functionality around a new, independent Frida-based foundation while preserving proven components and algorithms.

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

Build, installation and usage instructions will be added once a working prototype becomes available.