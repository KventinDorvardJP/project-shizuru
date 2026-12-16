# CS3 quest reading and dictionary scrolling

**16 December 2026 · [#59](https://github.com/KventinDorvardJP/project-shizuru/issues/59) · [Runtime and tests at b127bec](https://github.com/KventinDorvardJP/project-shizuru/commit/b127bec3be340049bb97da7294b70c1e06ddd4ae)**

The [accepted research](README.md) led to two Sen3 draw observers, one foreground quest occurrence and a separate [local name reader](../../specifications/cs3-local-official-english.md#quest-names). The right notebook page, envelope names and open request use [grouped native lookup](../../specifications/cs3-positioning-contract.md#quests). One top-center name follows the selected quest even while the user looks up a different row. The existing dialogue index and launcher presets are unchanged.

The owner [amended wheel behavior](https://github.com/KventinDorvardJP/project-shizuru/issues/59#issuecomment-7772311864) after the first run. With CS3 mouse lookup enabled, hold Shift and scroll anywhere in the active game client as soon as a result appears. Release Shift to return the wheel to CS3. Rewrite+ retains its popup-only control. [Input contract](../../specifications/cs3-positioning-contract.md#opt-in-mouse-lookup)

## Live evidence

The owner operated Japanese Steam build 16668702 at 1920 × 1080 borderless on Windows. Kagari launched Shizuru, checked the terminal capture acknowledgement, quest and mouse readiness, JMdict and all four providers, and monitored both sessions. Both detached with exit code 0 and left the game running. The owner reported that the tested behavior worked in each session.

The runtime sources were frozen for each run and compared with the corresponding commit. The local launch added timing around the existing callbacks and traced display, dictionary and presenter events. For physical reproduction, use the [documented setup](../../../README.md#quest-lookup-and-official-names), rebuild the presenter and wait for `sen3: ready` before selecting a fresh quest. Both live runs used the following options, with character boundaries and status enabled and the collector off.

```powershell
npm.cmd --prefix overlay start -- --full-client --indices --yomitan --mouse-lookup --hybrid-ocr --official-english --official-index .local/i42/reading.json.gz --log
```

### First pass

The [first build](https://github.com/KventinDorvardJP/project-shizuru/commit/b167cd869a9742bd7c555ba13c976c91d7155597) required the pointer over the popup. Each of the 17 displays supplied a complete map and one matching English bitmap to the presenter. Revisited selections count separately.

| View | Displays | Cells | Mouse results | Keyboard results |
| --- | ---: | ---: | ---: | ---: |
| Envelope | 8 | 216 | 9 | 0 |
| Open sheet including envelope | 4 | 477 | 23 | 10 |
| Notebook | 5 | 530 | 12 | 0 |
| **Total** | **17** | **1,223** | **44** | **10** |

Kagari compared 69 blocks against installed Japanese, measured rows and independently computed font advances. The badge shortened one last cell by less than one game unit. The 54 visible responses matched the request, current field, character and query prefix. Two came from unhighlighted rows and eleven from prose after a gap. All four highlights, open requests and returns agreed with keyed English source spans. Selection changes and Back retired the previous occurrence. Focus loss cleared both visible layers.

### Amended pass

The existing notebook selection at attachment produced a title-only candidate without verified preparation. The viewport suppressed it. Reselecting produced two complete blocks, 101 cells, one matching subtitle and seven mouse results. All **14 wheel events** on two requests matched the same request and direction through the presenter and article scroller. Pointer samples were inside the selected character and outside the popup throughout. The first article moved from 0 to 144 pixels and back, the second from 0 to 192 and back. Focus loss cleared both layers again.

### Sustained cost

Kagari measured elapsed time inside the quest callbacks with the capture clock, summed per FieldMap pass. The table uses foreground periods excluding viewport boundaries, with changes and retirements counted separately. Timing includes wrapper overhead and excludes Frida entry overhead, the rest of the game and asynchronous presentation. Pass intervals measure draw cadence. They cannot establish GPU presentation time or the cost relative to an uninstrumented game.

| First pass group | Passes | Median callback total | 95th percentile | Median pass interval |
| --- | ---: | ---: | ---: | ---: |
| Stable envelope | 1,863 | 0.166 ms | 0.269 ms | 16.66 ms |
| Stable sheet | 5,513 | 0.281 ms | 0.423 ms | 16.65 ms |
| Stable notebook | 4,811 | 0.210 ms | 0.302 ms | 16.66 ms |
| Changes and retirements | 26 | 1.250 ms | 2.346 ms | 18.23 ms |

The amended pass recorded 920 stable foreground notebook passes with a 0.209 ms median and 0.304 ms 95th percentile. Neither run established sustained cost under rapid continuous navigation.

## Replay and limits

- **Data.** An independent boundary scan matched all 114 installed Japanese/English name pairs and English spans. Across 12,996 key/text combinations only the 118 exact matches passed, including duplicate strings. The parser rejected 82 damaged inputs. Fingerprint and changed-file checks suppressed results. The SHA-256 of the prepared v2 index remained unchanged.
- **Mapping.** Reconstructing the 27 private #58 displays exercised 104 blocks and 2,153 cells. Both keyboard directions, every cell center and delayed replies were checked. A separate synthetic run through the production observer and mapper covered 404 possible notebook windows and 72 sheets, including a 99-byte line. The slot order in that stress test is a model. The [observer fixtures](../../../tests/sen3-quest.test.cjs) also cover reused pointers, clipping, modals, direct tab and menu exits, failed installation and missed draws.
- **Presentation.** The offscreen production Electron path with installed GSM Yomitan 26.10.12.0 and JMdict drew 27 matching top-center names and returned 16 targeted quest results and one ordinary result. Simulated input scrolled a quest article and an ordinary article both ways at both limits. The native fixture checks input eligibility, clicks, pass-through, focus, release and teardown with a simulated client.
- **Live limits.** The amended physical wheel trace covers notebook text. Ordinary dialogue scrolling, both limits, keyboard attribution on list and notebook, direct exits, clipping and long rows have controlled checks only in #59. Notebook scrolling was observed in [#58](README.md#teachers-notebook) and replayed here. Arbitrary later occlusion and complete game coverage remain unqualified. No quest OCR is claimed.
- **Outside scope.** In session `452940e6dae64c9eb33890e2cbe19d07`, ordinary Pages 3, 4, 6, 15, 16, 19, 20, 21, 22 and 24 reported unsupported controls. Page 24 after the envelope also reported an execution conflict, consistent with the [separate #58 observation](README.md#separate-observation-after-leaving-the-envelope). Seventeen ordinary pages and five Active Voice lines returned English. These outcomes are separate from the quest counts.

## Repeatable checks

Use the repository virtual environment, Node 24, Electron 44.10.1 and .NET 10 on Windows. Set `$game` to the installation directory. Private traces and game data remain local. The [historical replay settings](../cs3-native-recovery/README.md#reproduction-and-review) require matching local evidence. Three older archive tests lacked their original inputs here.

```powershell
.\.venv\Scripts\python.exe -B docs/investigations/cs3-quests/check_quests.py $game
.\.venv\Scripts\python.exe -B -m unittest discover -s tests
node --test (Get-ChildItem -LiteralPath tests -Filter '*.test.cjs' -File).FullName
dotnet build overlay/native -c Release --no-restore
dotnet run --file tests/rewrite-presenter.cs
pwsh -NoProfile -File tests/shizuru-launcher.test.ps1
node tests/overlay-subtitle-layers.cjs wheel
node tests/overlay-renderer.cjs
node tests/overlay-resize.cjs
```

Other subtitle fixture selectors exercised were `p-prefix`, `prefix-composition`, `rewrite`, `rewrite-only` and `rewrite-no-subs`. The local probes, measurements and replay with installed dictionary data require equivalent instrumentation to repeat.
