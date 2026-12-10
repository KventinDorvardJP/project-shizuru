# Exact-start `#4K` native mapping (#28)

The normal measured sampler now accepts the sole leading `#4K` at the exact prepared and displayed entry, with no voice, no preceding separator, distinct nonempty authored rows and the binary `02` boundary. Capture still removes the prefix. The normal host mapper supplies `native-qualified` positions and skips the authored newline indices. [Assignment](https://github.com/KventinDorvardJP/project-shizuru/issues/28) · [Accepted evidence](cs3-native-mapping-family.md) · [Positioning contract](../specifications/cs3-positioning-contract.md)

## Runtime checks and cost

The measured sampler compares the parser's effective source with the preparation, checks the saved parser frame and current typed owner, and verifies that commands are enabled at entry, during the body routes and at exit. Each wrapper must pair in order with one guarded draw on the same stack. The saved source cursor anchors the exact body bytes to each authored newline or the terminal boundary. Glyph keys, count, sentinel, transforms and measured metrics use the existing draw reader. The sampler checks the source and owner again at publication and uses the existing lookup binding poll where available or a 75 ms poll for native-only use.

For this family the sampler adds one wrapper hook within the existing five windows of up to 400 ms each. Each window retains the 128-draw cap and separately caps parser entries and wrapper visits at 128. At or above 64 draw visits it can finish at a completed qualifying parser boundary with no relevant invocation pending. A hard cutoff with a relevant invocation pending withholds the candidate. A later failed pass clears a candidate, a fresh consistent complete pass can recover it, and conflicting complete layouts stop the occurrence. Normal capture and retirement use the existing occurrence and viewport gates. General frame pacing and coverage remain unmeasured.

## Offline validation

Baseline `c49fa5831b4c81364bb0a9f12cd26f0b5156a98e`, Windows x64, Node 24.22.2, Python 3.12.10 and Japanese Steam CS3 build 16668702. The installed executable's parser prologue confirms that it saves entry RBX in the textbox owner slot. The replay feeds private packet operands to the production decoder, hooks and metric reader in a sparse VM memory model. It retains recorded source bytes, wrapper/draw order, stack operands, glyphs, metrics and recorded command values. It models the native callback schedule as one window per retained invocation. It reconstructs code signatures, first cursor on later passes, the caller and owner registers from recorded bindings, stack readability and the scratch terminator. The tests for races, changes during sampling and window cutoffs explicitly model these transitions.

| Family | Retained pages | Invocations exercised | Runs emitted by the sampler |
| --- | ---: | ---: | ---: |
| Sole exact-start `#4K` | 18 | 108 | 52 |
| Qualified exact-start `#3K` | 5 | 30 | 15 |

All 23 retained sources entered the sampler. The other 56 `#4K` invocations consisted of 54 with no draw and two in flight at cutoff. Of the no-draw passes, 36 supplied no matching invocation and 18 failed complete invocation checks. The other 15 `#3K` invocations had no draw. Synthetic source cases rejected voice, separators, inline and mixed controls, malformed prefixes and unsupported rows. Other regressions cover source and owner changes, command state, wrapper and draw accounting, glyph keys, sentinel and transforms, hard cutoff, fresh recovery, conflicting layouts, native scalar indices and retirement. The existing overlay regressions exercise keyboard and mouse selection, OCR fallback, subtitle continuity and viewport/session retirement.

```powershell
$env:SHIZURU_K4_SPECIMENS = '.local/cs3-specimens'
node --test tests/*.test.cjs
.venv/Scripts/python.exe -m unittest discover -s tests
```

All 103 Node tests and 98 Python tests passed. In the subsequent live check at `67e7c0d`, session `ae9e5e86` p26 published 24 bound native cells and supplied native-attributed Yomitan results. The owner confirmed mouse and keyboard targeting and clearing on replacement, and accepted the bounded family. The original archive, captures and logs stay private. [Live qualification](https://github.com/KventinDorvardJP/project-shizuru/issues/28#issuecomment-7587762365) · [Owner acceptance](https://github.com/KventinDorvardJP/project-shizuru/issues/28#issuecomment-7588140710)
