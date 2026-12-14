# CS3 native mapping after #30

**Propose a measured body path for three leading presentation commands after a verified page separator.** The current decoder rejects 103 retained occurrences with this framing. On 86, one invocation records the entire prefix and supplies the operands to reconstruct every captured body cell. Of those 86, 78 received OCR cells during play. The same rule handles voiced and unvoiced pages without changing the captured index of the first body character. Implementation is feasible within the boundary below. Physical targeting and the number of future pages that would benefit remain open. [Issue #31](https://github.com/KventinDorvardJP/project-shizuru/issues/31)

## Comparison cohort

Checked Windows x64, Node 24.22.2 and CPython 3.12.10 against production revision `c1666e4be12d7e993b992345d8d992902cf0b1bf`. All nine recording sessions match #27's session counts, schemas and observer bundles for Japanese Steam build 16668702. The rolling store supplied 492 distinct full session/record keys (18 v1, 474 v2), comprising 491 final versions and one checkpoint. The Chapter 2 manifest, log and all 329 metadata digests match their #27 receipts in both locations. All 304 snapshot image pairs match the recorded sizes. The rolling store still has 441 sidecars. This comparison uses native metadata and reuses #27's image verification. Repeated dialogue in different occurrences counts separately. [Inventory, recording revisions and session/page joins](cs3-native-mapping-family.md#what-survives)

The production decoder reproduced all 492 captures. The table crosses the **last recorded qualified-native decision** with today's ordinary or verified prepared source path. All admitted rows in this cohort also pass the static line-count, empty-line and distinct-line checks. Runtime binding, complete geometry and publication are separate checks. [Decoder](../../shizuru/engines/phyre/sen3/sen3.js) · [Sampler](../../shizuru/engines/phyre/sen3/sen3_active.js)

| Recording-time outcome | Admitted now | Rejected now | Total |
| --- | ---: | ---: | ---: |
| Source rejection, zero visits | 76 | 287 | 363 |
| Sampling exhausted | 9 | 0 | 9 |
| No terminal native decision | 92 | 0 | 92 |
| Sampled | 28 | 0 | 28 |
| **Distinct occurrences** | **205** | **287** | **492** |

Of the 76 additions, 18 are #28 sole `#4K` pages. Its accepted rule needs no extra prefix callback, and the VM emitted 52 complete run sets across those 18. The other 58 are #30 forms. For 37, a recorded prefix and reconstructed body agree within a pass. Another 17 have complete rows but lack a prefix observation in that pass. Four lack a complete terminal body. All 58 stay in the comparison. The nine-page #30 live check identified none of the new forms. [#28 qualification](cs3-exact-start-k4-qualification.md) · [#30 acceptance and live limit](cs3-exact-start-k-prefix-qualification.md)

The nine sessions observed 605 pages. Retention favored failures, and Chapter 2 alone lacks 55 sampled-success packets. The eight legacy renderer packets remain available in a different format, outside this v1/v2 denominator. The older held layouts lack fresh preparation proof, and the legacy command replay infers wrapper counts. Collection-off logs from #26 and #30 add no packets. Sampling windows, capped draws and missing successes preclude a gameplay coverage rate. [Specimen limits](../specifications/cs3-native-specimens.md#operational-limits) · [Legacy shadow comparisons](cs3-shadow-mapper-validation.md)

## Remaining mechanisms, in priority order

The table assigns each of the remaining **388** occurrences once, after setting aside the 28 historical successes and 76 accepted K additions. A prefix candidate must match the complete source framing and captured body. For the two leading groups we compared all retained invocations independently. A supported occurrence needs a complete ordered cursor sequence before the first wrapper, current typed owner at both ends, matching source, and one consistent measured layout across the comparable passes. A missing transition yields at most row evidence. Lower-ranked rows identify the earliest evidenced obstacle or the specific unanswered question.

| Priority and mechanism | Occurrences | Evidence and blocker |
| --- | ---: | --- |
| 1. Separator-entry source policy, omitted E/M/B prefix | 103 rejected | **86** support prefix and rows, 16 support rows only, one stopped at partial reveal. The 86 span seven recording sessions. Capture already starts at body scalar zero. The work is to verify two distinct entry cursors and consume the bounded prefix under the current owner. |
| 2. Retained printable prefix, captured-index projection | 94 admitted sole unvoiced `#1P`/`#2P`; 25 rejected sole voiced P | Of the 94, **64** support a consistent projected body, 24 have rows only, and six have conflicting layouts. Seven exhausted sampling and 87 have no terminal decision. In the voiced group (values 1, 2, 4, 7), **18** support prefix and rows, five have rows only, two lack a terminal body. A normal native publisher would need to preserve capture, omit three proven invisible scalars from lookup, remap cells, and withhold conflicts. OCR receipts accompanied 52 and 14 of the respective supported subsets. |
| 3. Other prefix and entry compositions | 123 rejected | 75 start with expression commands outside the clean triple and 48 have other controls or entries. Of these, 46 and 44 respectively retain a printable hash in capture. Typed current terminal endpoints exist on 75 and 43. Their consumption, body projection and route accounting have yet to be established together. This count supports no single extension. |
| 4. Size, wait or ruby with possible segmentation or partial reveal | 12 rejected | Seven retained a typed current terminal draw. Four of the 12 show a command flush at `0x303c70`. Two show partial reveal without a terminal pass. A body plan would need complete segment roles, spans, seams and final reveal. No new complete role rule was established. |
| 5. Different textbox ownership on leading binary color | 24 rejected | All 24 retained a terminal pass, but none supplied a typed current owner at both ends. On p153 both observations explicitly identify an untyped, non-current object. Source-policy expansion alone cannot provide a safe lifetime. The missing observation is a qualified owner that binds and retires this surface. |
| Other admitted cases | 7 | Five lack a native decision and two exhausted. Six retain printable commands. Five have a terminal pass with typed current endpoints. On `dc5e3e63` p4 there are no retained invocations; on Chapter 2 p163 the sampler exhausted and the terminal owner fails. No shared recovery rule was established. |

The runner-up illustrates the cost of treating admission as recovery. On Chapter 2 p227, the current production VM emits zero runs from five eligible passes. In pass 157965, dispatch skips offsets 0–2 and two anchored rows reconstruct 16 body cells. They address capture indices 3–7 and 9–19, with the newline at 8. P87 had no terminal decision, yet pass 57985 supplies the corresponding transition and 20 body cells after a retained `#2P`. On p178, three complete rows-only comparisons disagree on geometry. A byte-for-byte copy of the K indexing rule would misaddress p227. The projection contract already specifies how keyboard and mouse lookup consume captured scalar indices. [#29 counterexamples](cs3-exact-start-prefix-correspondence.md) · [Lookup projection](../specifications/cs3-positioning-contract.md#lookup-projection)

## Proposed next assignment

**Extend the normal measured sampler to verified separator + optional qualified voice + E/M/B + ordinary body.** Require the same preparation's `03`, followed optionally by `11` with nonzero little-endian low word and zero high word. Require exactly one expression, one decimal motion and `#B_0` in that order. Limit additions to the observed combinations below. Each entry has at least one occurrence with prefix and complete rows. Each motion value is a separate pairing. Existing accepted policies keep their own checks. [Control-family evidence](cs3-control-family-coverage.md#production-replay-checkpoint-c2)

| Expression | New unvoiced motion values | New voiced motion values |
| --- | --- | --- |
| `#E_0` | 2 | 0 |
| `#E_2` | 2, 4 | — |
| `#E_4` | 0 | 0, 4 |
| `#E_8` | 0, 4 | 0, 2, 4 |
| `#E[1]` | 0 | 0, 2, 4 |
| `#E[3]` | 0, 2 | 4 |
| `#E[5]` | 0, 4 | — |
| `#E[9]` | 0, 4 | 0, 2 |

1. At display, verify the decoded page starts **one byte after** the saved separator. At a subsequent mode-3 parser entry, require the effective source and current typed textbox to point **at** that separator. Compare the full prepared slice. Check enabled dispatch at the separator, the optional voice, each command and the first body byte before the first wrapper. Bind a fresh pass even when the initial display frame is missing. The current K-only display equality check cannot be reused verbatim.
2. Use distinct, nonblank ordinary rows with binary `01` breaks and final `02`. The remaining bytes must equal the captured body. Pair every wrapper with its guarded body draw in order on the same stack. Check saved cursor, newline/terminal route, exact scratch bytes, font keys, glyph count/sentinel, transform and measured advances. Preserve captured scalar zero and newline gaps. Exclude additional commands, retained markup, altered entry, alternate owners, segmentation and incomplete reveal.
3. Recheck source, owner and command state through the invocation. Withhold buffered geometry on a later failed or in-flight pass, reject conflicting layouts and require a fresh consistent pass for recovery. Check the current occurrence, generation and viewport before publication. Retire on replacement, close/reset, binding loss, focus/viewport invalidation or shutdown. Exercise the ordinary native lookup route with shadow and specimens off. For a separately assigned natural-play qualification, verify native-attributed cells, intended keyboard and physical mouse targets, and clearing on an encountered new form. OCR and official English have independent outcomes. [Publication and lookup contract](../specifications/cs3-positioning-contract.md)

Acceptance fixtures should reject a separator from an earlier preparation, a mutated voice operand, reordered commands, a letter-valued motion, an extra inline command, a missing transition and a later owner change. Assert the actual source decision on excluded forms.

## Replay evidence and limits

All page IDs here belong to Chapter 2 session `b9b6c97688e34a6fb841ff68dae63f2f`, recorded at `d05b07e` with bundle prefix `9cd814231901`. The production VM directly reports source rejection for p42, p59, p185 and p368 at display. Its accepted unvoiced separator control p343 emits three bound 30-character run sets. Those five packets preserve the display cursor without the display invocation ID. The fixture models an unreadable initial stack so only a later recorded parser pass can establish binding.

| Regression | Recorded callbacks and proposed-rule reconstruction |
| --- | --- |
| Voiced p42 and unvoiced p185 | P42 pass 27533 records offsets 0, 1, 6, 10, 14, 18. One wrapper and one guarded terminal draw among six visits reconstruct 17 cells. P185 pass 128393 records 0, 1, 6, 10, 14 for bracket expression 5, motion 4. Two wrappers and two guarded draws among four visits reconstruct 28 cells. |
| Missing transitions on p59 and partial reveal on p368 | On p59 two passes each reconstruct 40 cells but record only dispatch 0. Earlier empty passes contain the transitions. Joining those passes would create a false positive. P368 has a partial flush and no retained complete body. |
| Admission and lifetime controls | Keep p343, ordinary p346 and accepted K p26/p351. P90 succeeds in one #30 VM pass. P198 emits zero with recorded dispatches and succeeds in three terminal passes only when a missing callback is supplied. P93 has two capped passes. P151 has a partial reveal, p153 a wrong owner, and p371 only unfinished invocations before replacement. |

The archive records dispatch order and flags, wrapper visits, endpoint ownership and draw operands. The comparison reconstructs spans and metrics per invocation. It checks saved command-owner pointers at the observed prefix and draws. The VM models code signatures, process memory, scheduling, scratch termination, wrapper-time state and publication conditions. Neither method observes all changes between windows or establishes physical targeting. The installed reader separately confirmed the prepared bytes on 18 of #29's 19 representative pages, including p42, p227 and p343. P153 lacks a qualified script identity. Shadow geometry stays diagnostic, and deferred subtitle placement supplies no character-target evidence. [Renderer reference](cs3-renderer-research/technical-reference.md) · [#30 VM prerequisites](cs3-exact-start-k-prefix-qualification.md#offline-production-path-replay)

## Reproduce offline

Run from the repository root with the reconciled rolling store. Add `--details` for one row per occurrence or repeat `--case` for individual invocation receipts. The helper prints only identifiers, verified prefix spellings and counts.

```powershell
$env:PYTHONPATH = '.'
$research = 'docs/investigations/cs3-renderer-research'
.venv/Scripts/python.exe "$research/rank-mechanisms.py" .local/cs3-specimens --case b9b6c976:42 --case b9b6c976:59 --case b9b6c976:185 --case b9b6c976:227 --case b9b6c976:368
$game = 'C:/Program Files (x86)/Steam/steamapps/common/The Legend of Heroes Trails of Cold Steel III'
.venv/Scripts/python.exe "$research/body_correspondence.py" .local/i21-chapter2-evidence $game
$env:SHIZURU_K4_SPECIMENS = '.local/cs3-specimens'
$env:SHIZURU_K_PREFIX_SPECIMENS = '.local/i21-chapter2-evidence/specimens'
node --test tests/sen3-k4.test.cjs tests/sen3.test.cjs tests/sen3-shadow.test.cjs
.venv/Scripts/python.exe -m unittest discover -s tests -p 'test_sen3_positioning.py'
.venv/Scripts/python.exe -m unittest discover -s tests -p 'test_sen3_specimens.py'
```

All 65 Node tests and 18 Python tests passed. Six independent in-memory changes to p42 checked missing dispatches, missing command-owner bytes, a wrong offset, lost exit ownership, a missing wrapper and a changed separator. The missing dispatches retained only the row comparison. Each other change withheld the proposed correspondence or the source plan. The assessment used existing evidence only. The extension and any new observation require separate authorization.
