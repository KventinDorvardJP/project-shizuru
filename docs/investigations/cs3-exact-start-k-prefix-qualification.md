# CS3 exact-start K prefix mapping (#30)

The owner accepted the implementation at `c1666e4` after Kagari’s technical review and closed #30. The nine-page check identified none of the four additions, so physical targeting, keyboard/mouse lookup and retirement on a new form remain unqualified. The review also records a nonblocking malformed-source fixture weakness. An empty sampling window can satisfy the fixture’s zero-visit assertion. The inspected source policy excludes those malformed forms. [Technical review](https://github.com/KventinDorvardJP/project-shizuru/issues/30#issuecomment-7589878218) · [Owner acceptance](https://github.com/KventinDorvardJP/project-shizuru/issues/30#issuecomment-7590014537)

The normal measured sampler now supports unvoiced bare `#K`, `#1K`, `#2K` and a qualified leading binary voice instruction followed by bare `#K`. It plans the body start from the prepared bytes and verifies the initial dispatch sequence in the same mode-3 invocation as the authored row draws. The existing `#4K` wrapper and draw checks serve both paths. `#4K` keeps its original observation requirement, and `#3K` uses its existing route. [Assignment](https://github.com/KventinDorvardJP/project-shizuru/issues/30) · [Accepted research](https://github.com/KventinDorvardJP/project-shizuru/issues/29#issuecomment-7589016560) · [Positioning contract](../specifications/cs3-positioning-contract.md)

The existing display callback checks at most two additional dispatches per relevant invocation. The sampler retains five windows of up to 400 ms, a limit of 128 each for entries, wrappers and draws per window, and the existing early exit at a complete boundary. Failed and in-flight passes withhold buffered geometry. Publication and retirement use the existing page and viewport gates.

## Offline production-path replay

Baseline `cdc8966cdbc486f13a3cdcf6a108cab8748e8cff`, Windows x64, Node 24.22.2, Python 3.12.10 and Japanese Steam CS3 build 16668702. The VM executes the production decoder, display/parser/wrapper hooks and guarded metric reader with shadow and specimen collection off. Each retained invocation runs in its own modeled sampling window.

- **Recorded inputs.** The archived packets supply preparation and active source bytes, dispatch cursors, order and command flags, typed binding observations, wrapper and draw operands, glyph IDs, sentinel state, keys and metric records. The Chapter 2 run supplies only retained dispatches. The older #28 replay retains its first-cursor fallback where no dispatch was recorded.
- **Reconstruction.** The VM reconstructs process memory and emits runs from the saved cursor, scratch bytes and font records. It supplies the verified code signatures and stack readability, individual caller slots inferred from the binding receipt, saved entry command owner, scratch terminators and wrapper-time command state carried from the preceding observation. Scheduling, publication-time ownership and changes between observations are modeled. The replay shows per-invocation correspondence under those prerequisites. It cannot measure live publication rates or physical alignment.

| Chapter 2 occurrence in session `b9b6c97688e34a6fb841ff68dae63f2f` | Runs emitted using retained dispatches |
| --- | ---: |
| Voiced bare `#K`, p90 and p97 | 1/5 invocations each |
| Unvoiced `#1K`, p200 and p201 | 1/5 each |
| Unvoiced `#2K`, p205 | 1/5 |
| Unvoiced bare `#K`, p369 and p370 | 1/5 each |
| `#2K`, p198, missing the second dispatch in three terminal passes | 0/5 |
| Voiced bare `#K`, p93, two capped passes and one incomplete body pass | 0/5 |
| Partial reveal p151, non-current owner p153, captured `#1P` p227 | 0/4, 0/4, 0/5 |
| `#4K` p26, ordinary p346, `#3K` p351 | 3/5 each |

Separately adding the expected second dispatch to the three terminal p198 records let the VM emit their 13-character runs. The archive leaves that transition unobserved. P93's incomplete draw evidence supplies no complete body. The older #28 control replay emitted runs from 52/108 retained `#4K` invocations across 18 pages and 15/30 retained `#3K` invocations across five pages.

Modeled regressions cover command state, missing and reordered prefix observations, malformed operands, wrong frames, owner or source changes, incomplete and conflicting geometry, fresh recovery, and delayed callbacks across retirement. Host tests verify capture scalar zero and newline gaps through native publication. Overlay regressions cover keyboard and mouse targeting, native and OCR selection, stale results, and official-English presentation.

```powershell
$env:SHIZURU_K4_SPECIMENS = '.local/cs3-specimens'
$env:SHIZURU_K_PREFIX_SPECIMENS = '.local/i21-chapter2-evidence/specimens'
node --test tests/*.test.cjs
.venv/Scripts/python.exe -m unittest discover -s tests
node tests/overlay-subtitle-layers.cjs
```

108 Node tests and 98 Python tests passed. The Electron frame fixture passed, including English continuity through lookup and retirement after placement, page and focus changes.

## Bounded live check

The owner advanced nine naturally available pages in session `82be21499d0e4490a7385797e5071943` on the qualified Japanese build at 1920 × 1080 borderless after terminal `sen3: ready`. Character borders and the persistent status panel were enabled. Collection was off. The pre-commit live build preceded one fail-closed guard for an unreadable parser entry. The final Node suite includes that guard and its regression.

```powershell
npm.cmd --prefix overlay start -- --full-client --indices --yomitan --mouse-lookup --hybrid-ocr --official-english --official-index .local/i20-index.json.gz --log
```

The private log recorded dismissal-bound native cells on p1, p3, p6 and p8, and bound Windows OCR cells on p2, p4, p5, p7 and p9 after native admission failed on unsupported controls. Native-attributed mouse selections and Yomitan popups occurred on p1 and p3. Windows OCR-attributed popups occurred on p2, p7 and p9. The local official-English provider returned the indexed page for all nine. The log recorded zero retained cells on replacement and close, including replacement of p1 and close of p3. The overlay wrote its exit-0 summary and CS3 stayed running. The interrupted npm wrapper returned 1.

The live diagnostics identified none of the four added forms. Physical targeting, keyboard navigation and clearing on a newly supported form remain to be confirmed. General coverage and frame pacing remain unmeasured.
