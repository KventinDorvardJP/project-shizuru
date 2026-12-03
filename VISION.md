# Project Shizuru — Vision

## 1. Project overview

Project Shizuru is a unified desktop application designed to facilitate Japanese-language immersion while playing PC games, particularly visual novels and the Kiseki (Trails) series.

The application is named after Shizuru from Rewrite, following the naming convention established by Project Akane.

Shizuru aims to integrate language-learning assistance directly into the gaming experience without requiring the user to repeatedly switch between applications, manually extract dialogue or interrupt gameplay.

Its three primary functions are:

- Independent game-specific text extraction.
- Direct in-game dictionary lookup through Yomitan.
- Official English translation retrieval through an extensible translation subsystem, initially supporting Trails in the Database (TITDB).

Additional functionality includes reading statistics, dialogue history, a game library and game-specific configuration.

## 2. Motivation

Project Shizuru originates from two existing applications:

### Rewrite Reader

Rewrite Reader provides Japanese dialogue extraction, an external overlay aligned with the game's dialogue, Yomitan dictionary lookup and reading statistics.

Its primary achievement is making dictionary lookup feel like a native game feature rather than a separate reading activity.

### kiseki-texthooker

kiseki-texthooker provides Japanese dialogue extraction through Agent or OCR, Yomitan integration and official English translation retrieval through TITDB.

Its contextual dialogue-matching system allows ambiguous dialogue searches to be resolved using information obtained from previous successful matches.

Its experimental in-game dictionary lookup is unusable for the owner in Cold Steel III because of character-position mapping and multiline dialogue limitations. External browser lookup works.

### Why a new application?

Both applications contain useful functionality and share substantial portions of their underlying infrastructure.

However, their existing foundations limit further development, particularly when additional information must be obtained directly from the game.

Shizuru will establish its own game-specific capture subsystem.

Proven algorithms and components from both applications should be reused or adapted where appropriate.

The existing applications will remain functional alternatives until Shizuru can reliably replace them.

## 3. Intended user experience

The user should be able to launch Shizuru, select or automatically detect a supported game, and begin playing normally.

During gameplay:

- Japanese dialogue is extracted automatically.
- Reading statistics are collected passively.
- The user can invoke Yomitan directly over Japanese text displayed inside the game.
- Official English translations are available on demand when a suitable translation provider and corresponding localization database are available for the selected game.
- Previously encountered dialogue can be accessed through dialogue history.

The application should remain unobtrusive during normal gameplay.

Language assistance should be available when needed without becoming a mandatory intermediate step between the user and the game.

The game itself should remain the primary reading environment.

## 4. Independent text extraction

Shizuru will own its game-specific capture path and operate independently of Agent. Frida is the initial preferred technology. Other mechanisms, including LunaHook or Textractor, may be evaluated for future games based on feasibility and licensing.

Independent text hooking should provide greater control over the information extracted from supported games.

Depending on the capabilities of each game, this information may include:

- Exact Japanese dialogue.
- Speaker information.
- Script filenames or identifiers.
- Script execution context.
- Dialogue box geometry.
- Individual character or glyph positions.
- Other useful game-specific metadata.

Basic dialogue extraction must remain functional even when additional metadata is unavailable.

OCR may remain available as a supplementary or fallback capture method.

## 5. Direct in-game dictionary lookup

One of Shizuru's central objectives is to preserve and extend the immersive dictionary lookup experience established by Rewrite Reader.

The user should be able to hover over Japanese dialogue displayed inside the game and invoke Yomitan without moving to a separate text window.

Dictionary lookup should support:

- Accurate character selection.
- Single-line and multiline dialogue.
- Dynamically positioned dialogue boxes where applicable.
- Supported game resolutions and window configurations.
- Correct association between displayed characters and extracted Japanese text.

Where technically feasible, character positions should be obtained directly from the game's text-layout or rendering systems.

This is a preferred direction, not an established technical capability.

Calibrated overlays, OCR-based positioning and other suitable mapping techniques may be retained where native position extraction is unavailable.

The primary requirement is reliable dictionary interaction, rather than the use of any particular positioning technique.

Yomitan should remain the dictionary interface. Shizuru is not intended to develop a replacement dictionary system.

## 6. English translation retrieval

### 6.1. General translation subsystem

Shizuru should provide a reusable translation subsystem capable of retrieving corresponding English dialogue from suitable localization databases.

Translation retrieval is a general application capability and should not be restricted to the Kiseki series or tied exclusively to TITDB.

The subsystem should support game-specific translation providers while exposing consistent translation functionality to the rest of the application.

Potential translation sources include:

- Remote localization databases.
- Local localization databases.
- Other suitable sources of official English translations.

Translation availability depends on the selected game and the existence of a compatible provider and localization database.

For games without a suitable translation source, translation functionality should remain inactive without affecting text extraction, dictionary lookup, reading statistics or other application features.

Supporting translation retrieval for every game does not require providing a translation database for every game.

### 6.2. TITDB integration

Trails in the Database will be the initial translation provider for supported Kiseki games.

Shizuru should preserve and improve the contextual matching capabilities already established in kiseki-texthooker.

The TITDB provider should:

- Retrieve the official English translation corresponding to extracted Japanese dialogue.
- Resolve ambiguous matches using available contextual information.
- Utilize game-provided script identifiers when available and reliable.
- Remain functional when additional script metadata is unavailable.

The objective is to improve translation-matching accuracy through better information obtained from the game, rather than unnecessarily replace the existing matching algorithm.

TITDB-specific behavior should remain within its provider and should not become a mandatory dependency of the shared translation subsystem.

### 6.3. Local localization databases

Shizuru should accommodate locally stored localization databases as a potential alternative to remote translation sources.

For example, a localization database for Rewrite+ could potentially be constructed using dialogue extracted from its official Japanese and English releases.

Once an appropriate database and matching implementation are available, Shizuru should be capable of retrieving the corresponding official English dialogue through the same general translation functionality used by other supported games.

The availability and structure of such localization data must be investigated separately for each relevant game.

The project does not initially require:

- Extracting localization resources from English game releases.
- Constructing local bilingual dialogue databases.
- Developing automated localization extraction tools.
- Providing official English translation retrieval for every supported game.

Creating a local Rewrite+ localization database is a potential future task of substantially lower priority than establishing Shizuru's core functionality.

The application architecture should accommodate this possibility without making its implementation a prerequisite for initial development.

### 6.4. Translation priorities

The initial translation implementation should prioritize integrating the existing TITDB functionality through a reusable translation subsystem.

Additional providers and localization databases may be developed independently as needed.

The exact provider interfaces, dialogue-matching mechanisms and database formats will be determined through architectural planning and technical investigation.

## 7. Reading statistics

Shizuru should provide passive reading statistics inspired by Rewrite Reader and tomoyo.

The purpose of reading statistics is to help the user understand their Japanese-language reading activity over time without interfering with gameplay.

Potential statistics include:

- Total Japanese characters read.
- Dialogue and sentence counts.
- Reading time.
- Reading speed.
- Per-game statistics.
- Daily, weekly, monthly and lifetime statistics.
- Reading session history.
- Dictionary lookup statistics.

Additional functionality may include idle detection, optional reading goals and game completion tracking.

Statistics should be collected automatically wherever practical.

The user should not need to manually trigger OCR, acknowledge every dialogue line or perform other unnecessary actions solely to increase reading counters.

Statistics should reflect what the application can reliably observe. Incomplete capture methods must not be assumed to represent complete reading activity.

## 8. Game library and configuration

Shizuru should eventually provide a unified interface for managing supported games.

Potential functionality includes:

- Game selection and detection.
- Individual game profiles.
- Game-specific capture settings.
- Overlay configuration.
- Translation provider configuration.
- Reading history.
- Per-game statistics.
- Game completion status.

Games should be identified individually rather than exclusively by franchise or broad category.

Each game may have different technical requirements and configuration options.

Where games share the same engine or relevant technical characteristics, they should be able to reuse compatible hooking, rendering and dialogue-processing implementations.

Game profiles should accommodate the availability or absence of optional translation providers and localization databases.

## 9. Initial game support

英雄伝説 閃の軌跡III (Trails of Cold Steel III) comes first. After standalone capture, prioritize reliable in-game Yomitan lookup, then TITDB, a practical interface and reading statistics, and replacement of kiseki-texthooker. Rewrite Reader already meets the owner's current needs. Rewrite+ remains planned after Cold Steel III is useful for everyday play.

These games represent the two primary use cases established by the existing applications:

- Japanese visual novels.
- Japanese role-playing games with more complex dialogue presentation and optional official translation retrieval.

Initial support for Rewrite+ does not require an English localization database.

Initial translation support for Cold Steel III will use TITDB.

Shizuru should be designed to support additional games as the project owner progresses through their Japanese game library.

Supporting another game should primarily require the development or configuration of appropriate game-specific adapters rather than changes to the entire application.

Universal compatibility with arbitrary games is not an initial requirement.

## 10. Product design principles

### Immersion

The application should complement the game rather than replace it as the primary reading environment.

### Reliability

Accurate text extraction, dictionary lookup and translation matching take priority over premature performance optimization.

### Independence

Core text extraction should not require Agent to run as a separate application.

### Modularity

Game-specific behavior should remain separate from shared application functionality.

### Extensibility

Additional games, translation providers and optional features should be supported without unnecessary changes to existing functionality.

### Practicality

Existing proven components should be reused where appropriate. Technical decisions should be based on actual requirements rather than preferences for particular technologies.

### Low operating cost

The application should avoid unnecessary paid APIs, recurring costs and external service dependencies.

## 11. Scope boundaries

Project Shizuru is not intended to become:

- A replacement for Frida.
- A replacement for Yomitan.
- A replacement for TITDB.
- A universal text hooker supporting every game without game-specific investigation or configuration.
- A standalone Japanese dictionary application.
- A comprehensive collection of localization databases for all supported games.

The project should not pursue additional functionality merely because it is technically possible.

New features should contribute to the application's primary purpose of facilitating Japanese-language immersion during gameplay.

## 12. Long-term success criteria

Project Shizuru will have achieved its primary objectives when it can reliably:

- Extract Japanese dialogue from supported games independently of Agent.
- Provide direct in-game Yomitan dictionary lookup.
- Retrieve accurate official English translations when compatible translation providers and localization databases are available.
- Support TITDB as the translation provider for supported Kiseki games.
- Accommodate additional translation providers without requiring redesign of the shared application.
- Operate normally for games without translation providers.
- Collect useful reading statistics automatically.
- Maintain game-specific settings and dialogue history.
- Support additional games through modular extensions.
- Replace the everyday functionality of Rewrite Reader and kiseki-texthooker without significant regressions.

These objectives describe the intended mature application rather than the requirements of the first development milestone.

Technical architecture, development milestones and implementation status are maintained separately in `ARCHITECTURE.md`, `ROADMAP.md` and `STATUS.md`.

## 13. Reference projects

Existing internal applications:

- Rewrite Reader (https://github.com/KventinDorvardJP/rewrite-reader)
- kiseki-texthooker (https://github.com/KventinDorvardJP/kiseki-texthooker)

External technical and functional references:

- Frida — https://github.com/frida/frida
- Frida Rust bindings — https://github.com/frida/frida-rust
- Agent — https://github.com/0xDC00/agent
- Agent game scripts — https://github.com/0xDC00/scripts
- Yomitan — https://github.com/yomidevs/yomitan
- Trails in the Database — https://trailsinthedatabase.com/
- TITDB source code — https://github.com/the-database/trails-in-the-database
- tomoyo — https://github.com/46daishi/tomoyo

External projects may serve as technical references or sources of reusable functionality, subject to their respective licenses.
