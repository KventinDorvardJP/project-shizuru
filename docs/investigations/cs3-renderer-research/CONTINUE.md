# Resume issue #10

Start with the [research record](README.md) and [assignment](https://github.com/KventinDorvardJP/project-shizuru/issues/10). The three original gameplay logs and build were independently qualified. The public record contains their fingerprints and aggregate counts. No live validation of the new hypotheses at this checkpoint.

Two offline leads on this build are the parser's source cursor and its distinct body and ruby scratch buffers, and the reverse lookup from a drawn glyph ID to a Unicode key in the active font. Trace the mode-3 ordinary append at RVA `0x30482a`, the two buffers at parser RBP + `0x190` and + `0x290`, and the font lookup loop at `0x29d620`. The installed Japanese `data/fonts/font_48.itf` has plausible key/offset pairs at file offset `0x40`. Test those leads independently and record the limits of each.

All experiments are research-only. A held textbox may allow bounded passive observation using the existing approved sites. Leave the game as found and keep raw logs, binary data, dialogue and disassembly local. Publish scoped checkpoints and leave the issue open.
