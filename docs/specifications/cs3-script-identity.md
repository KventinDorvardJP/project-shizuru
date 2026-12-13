# CS3 native script execution identity

Issue #19 adds optional Japanese execution metadata to the existing CS3 displayed-page occurrence. The supported executable is Japanese Steam build 16668702 with the SHA-256 recorded in `shizuru/sen3.py`. [Issue #19](https://github.com/KventinDorvardJP/project-shizuru/issues/19) · [Approved localization decision](../decisions/2026-12-09-cs3-official-localization.md)

## Occurrence contract

Python's CS3 active-page diagnostics key each occurrence by `session_id` and `page_id`. A `pending` active-page event can include `script_identity` immediately. If ownership is still unverified, a later `script-identity` event can supply it under the same IDs. `script_identity_status` describes the outcome. The `script_identity` object is present only after qualification. Positioning and OCR may update independently over the same occurrence.

| Field | Meaning |
| --- | --- |
| `executable_sha256` | SHA-256 of the fingerprinted Japanese executable. |
| `family`, `filename` | Unique matching installed Japanese resource under `data/scripts/<family>/dat/<filename>`, including the `.dat` extension. |
| `resource_sha256`, `resource_size` | SHA-256 and exact byte length of the entire loaded Japanese resource, also matched against the attachment's disk catalog. |
| `pc`, `opcode` | Zero-based byte offset of the executed opcode in the resource and its numeric byte value (`0x22` or `0x24`). |
| `page_start`, `page_end` | Half-open byte span relative to the start of the text operand, at `pc + 3` for `0x22` and `pc + 7` for `0x24`. It includes the terminating boundary and excludes the preceding `0x03` continuation separator. It describes the original encoded bytes, including any controls. |
| `page_boundary` | Final byte of that span (`0x00`, `0x02` or `0x03` as handled by the production capture decoder). |

A continuation gets a fresh page ID and span. A fresh preparation can reuse the PC, textbox, bytes or printed text. None of those fields serves as the occurrence key. Replacement, the matching textbox's observed native close/reset and detachment retire the old identity. As with positioning results, the host rejects updates for an older or retired page ID. For a future indexed lookup, recheck the current page key before using a result and require the expected resource digests and exact PC and span from the index.

A [first-page ChrTalk walk](cs3-positioning-contract.md#ordinary-continuation-timing) can reach the first ordinary E/M/B continuation before display. While the adapter defers those cursor visits, the first occurrence remains current for binding retries, English and lookup. The continuation acquires its own ID on subsequent admission and must independently qualify its page span. Timing detection works without a script identity. The resource, PC, digest and page checks below still apply to both pages.

## Qualification

1. At the existing `ChrTalk` and generic `Talk` preparation sites (`0x3e0408`, `0x3d96e1`), bind VM base and PC to the opcode, original text operand, typed textbox source and native walker's end pointer. Require the decoder to reach the same record end. The VM script owner must name this same base in its current and successful-load pointer fields (`+0x6b8`, `+0x6c0`). [VM and loader research](../investigations/cs3-script-identity/README.md#from-resource-loading-to-display)
2. The script loader requests a known allocation at `0x3c02c0`. On this build the allocator (`0x5d3f20`) records the source pointer at payload `-0x28`, source line `0x2c2` at `-0x20`, requested size plus alignment at `-0x10`, and the backing pointer at `-0x08`. The script loader requests alignment one. Verify these tags and the corresponding backing pointer, subtract one from the stored length, bound the read to 1 MiB, and check the script header and record extent. Hash the complete loaded byte range. This uses the live allocation and owner fields, so attachment can qualify an already-loaded script.
3. On display, require the body's and draw caller's return addresses, the very same typed textbox and operand pointer, and the effective cursor at the page start or its verified separator. The immediate parser return address can be redirected by the existing diagnostic hooks. The first Japanese capture may precede the body draw, so the existing display callback may retry the current occurrence at up to 16 corresponding page-entry visits. Once bound, recheck the owner, allocation and complete digest, and validate the page delimiter bytes. An intervening close or preparation drops the pending observation.
4. Before attachment, the host builds a read-only attachment catalog of the Japanese `ani`, `battle`, `book`, `minigame`, `scena` and `talk` resource directories. On receipt it requires a unique full-size SHA-256 match in this catalog. The result identifies the installed file by content. The game loader's requested path is outside the observation. A missing or unreadable catalog entry, an ambiguous or unmatched digest, a changed allocation or hash, conflicting execution or textbox evidence, and unsupported paths leave identity unavailable. No native pointers, script bytes or later page text are included in the identity events.

The larger native reads and hashes occur only at preparation and at successful textbox binding. The catalog retains only lengths, digests and names. There is no file access per parser visit. The production adapter uses Frida's bounded `readVolatile` and SHA-256 facilities and the existing Japanese decoder. [Frida JavaScript API](https://frida.re/docs/javascript-api/)

### Embedded green system messages

The [#40 follow-up](https://github.com/KventinDorvardJP/project-shizuru/issues/40#issuecomment-7666340571) adds a separate qualification path for the [exact-start system-color plan](cs3-positioning-contract.md#system-messages-with-leading-color). The original popup checks remain in force for popups. A byte match in the script catalog cannot select an execution. Identical Japanese bytes can have different official English counterparts.

For the system plan at `0x3d96e1`, VM + `0x84` and the instruction at the observed base + PC must both give opcode `0x22`. R15 identifies that instruction. The operand at R15 + 3 must agree with R8 and the external source of the embedded `MsgWindow` at RDI + `0x42870`, vtable RVA `0x7f7e90`. The walker must consume the same record through its final zero. The normal loader and complete resource checks apply.

The display must start at the exact page cursor with the same manager and no known owner conflict. The page starts with `awaiting-textbox`, even when the first guarded owner is available. The popup retry path cannot qualify it. A fresh mode-3 parser invocation must bind the same window and source. The saved owner, manager and command owner and the restored owner must agree. A geometry miss cannot bypass ownership checks at the next observed prefix dispatch. Return from the current bound invocation permits a single late update after rechecking the allocation, full digest and exact slice through `02`. A successful glyph draw and dictionary OCR are independent of identity.

The system lifetime retires pending and published work on close, reset, binding loss, replacement and detachment. The host and overlay discard stale updates using the same session, page and viewport rules as ordinary dialogue. [Execution evidence and tests](../investigations/cs3-system-english/README.md)

## Validation on 2026-12-09

Windows 11 x64, Python 3.12.10, Frida 17.30.1 and the fingerprinted Japanese Steam executable. The owner advanced naturally available dialogue at 1920 × 1080 borderless with the Yomitan and Windows OCR overlay. There was no historical replay.

- **Japanese and identity.** Fourteen captured displays qualified from seven `ChrTalk` PCs in `scena/t0210.dat`. Every receipt matched one complete 571,201-byte Japanese file out of 1,253 cataloged resources. The offline #16 reader independently confirmed all PCs at decoded dialogue instructions and all 14 page spans. This included four pages at one PC. The first two displays at `0x30f72` had spans `[0, 67)` and `[68, 176)`. [Independent reader setup](../investigations/cs3-script-identity/README.md#reproduction)
- **Existing behavior.** Four displays produced dismissal-bound native positioning. Windows OCR localized 24 character cells on a page with a native positioning failure. Yomitan returned dictionary results from that page, the owner confirmed the popup, and it cleared as dialogue advanced. Six native closes retired pages. The overlay shut down with exit code 0 and the game remained responsive.
- **Fixtures.** The regression suites cover repetition at the same and different PCs, generic `Talk`, continuation, competing preparations, missing ownership, delayed binding, a resource change outside the command, duplicate and incomplete catalogs, stale results, native close and detach. Repeated execution, generic `Talk` qualification and competing textboxes were exercised synthetically in this assignment.

Use `python -m shizuru --native-positioning` for a new receipt or the existing overlay with `--full-client --gameplay --yomitan --ocr --log` to check lookup. Keep local logs private. Compare the reported size and SHA-256 to the installed `data/scripts/<family>/dat/<filename>`, then inspect the decoded instruction at `pc` and the page boundaries using the #16 reader. The fixture suites run with `python -m unittest discover -s tests` and `node --test (Get-ChildItem tests -Filter *.test.cjs).FullName` in PowerShell.

Live qualification covered one scenario file and `0x24` dialogue. Other native execution contexts, simultaneous textboxes and frame pacing remain unqualified. The catalog represents the installation at attachment, so later disk edits require a fresh catalog to establish current agreement. The two complete memory snapshots establish agreement at preparation and display. This feature supplies the Japanese lookup inputs for the later localization provider.
