# Installed page search for [#64](https://github.com/KventinDorvardJP/project-shizuru/issues/64)

Offline self-query establishes that recovering a Steam page from noisy fragments is feasible for a subset of this corpus. It cannot establish PS5 parity, a live script identity, video accuracy or display readiness. The probe used no recording, native occurrence data, external service or scene sequence.

## Reproduce

Run from the repository root with the [qualified Steam installation and v2 index](../../specifications/cs3-local-official-english.md). Omit the environment variable to run just the four synthetic tests. The optional fifth test prints aggregate counts and processing times only.

~~~powershell
$env:CS3_VIDEO_GAME = 'C:/Program Files (x86)/Steam/steamapps/common/The Legend of Heroes Trails of Cold Steel III'
.\.venv\Scripts\python.exe -B -m unittest discover -s docs/investigations/cs3-video -p test_retrieval.py -v
~~~

The baseline was a8918feb3f613248496a4ab3a44d8a576d5c6ee8 plus the adjacent [probe](retrieval.py) and [checks](test_retrieval.py). All five passed on Windows 11 x64, Core i7-13700H, CPython 3.12.10, Japanese Steam build 16668702.

## Method

Search(game, index) opens the existing official reader and checks every installed Japanese snapshot against its size and SHA-256. The reader validates the executable and trusted metadata manifest. The probe uses the reader’s internal command table and narrow page parser. Each page carries the resource, instruction address, original operand span and fingerprints. The in-memory search projection retains original glyphs, authored line breaks and ruby bases. Removal of printable controls is modeled on the game adapter and subtitle renderer. Unknown residual markup, blank lines and unsupported byte forms limit coverage.

Of 50,408 indexed commands, 896 failed narrow Japanese parsing. The rest yielded 72,554 Japanese pages and 72,552 English mappings. After withholding 288 projections, 72,266 Japanese pages remained searchable. Withheld projections and 3,190 further possible pages from a byte-pattern scan outside successfully parsed commands can veto a result. These shapes lack proven instruction boundaries. They may reject valid pages or miss competitors. Other resources, builds and unsupported forms can still contain indistinguishable text.

Pass stable body rows in reading order to match(rows). For comparison only, fold with NFKC and retain letters and numbers. Require Japanese and at least six tokens. Vote by overlapping trigrams, allowing one edit per six query tokens. Each edit can damage at most three windows, so all candidates meeting that lower bound undergo a substring edit-distance check until rejection. A second plausible source, including a fragment of a longer page, vetoes publication. The sole candidate must pass whole-row edit checks, row count, lexical ends and prefix and terminal guards. These are conservative experimental choices. Dropped punctuation, misplaced ruby and reflow can cost recall. Noisy partial reveals can still resemble full pages. Use a separate visual stability and freshness gate. Never present the diagnostic candidates(rows) list.

Only after Japanese selection does english(page) request that installed span from the existing reader. It preserves official wording, method and provenance or withholds. Equal-count inference remains vulnerable to pagination drift. Restart after installation or index changes.

## Self-query results

Every 37th projected page starting at zero, in index order, gave 1,954 inputs including 155 short pages. This systematic sample reuses its own source labels. Substitutions replace an alphanumeric midpoint with a different fixed kanji.

| Query | Inputs | Same source | Wrong source | Withheld |
| --- | ---: | ---: | ---: | ---: |
| Original projected rows | 1,954 | 1,424 | 0 | 530 |
| One midpoint substitution | 1,651 | 977 | 0 | 674 |
| Remove final 1, 2 or 3 code points | 5,862 | 0 | 0 | 5,862 |
| Drop final row of a multiline page | 1,348 | 0 | 0 | 1,348 |

The 1,424 original-row hits returned 597 conservative and 827 inferred English results. These counts measure availability. Separate [previously reviewed examples](../cs3-correspondence/production.md) reproduced the first-page omission’s inferred English span and withheld English for both recovered Japanese pages of a two-to-one split. A synthetic continuation selected its own official rewrite.

One build took 2.178 s. Across 1,954 original-row calls including abstentions, median match time was 0.271 ms and nearest-rank p95 was 1.042 ms. The timer covered synchronous Japanese search only, without dedicated warm-up. Other test calls interleaved between samples. This excludes OCR, queueing, English lookup, targeting and all capture and presentation costs.
