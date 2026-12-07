// Adapted from PC_Steam_Sen_no_Kiseki_III.js at e65473c7b616749924aa0a9af0bcaeb244f35361:
// https://github.com/KventinDorvardJP/agent-scripts/blob/e65473c7b616749924aa0a9af0bcaeb244f35361/PC_Steam_Sen_no_Kiseki_III.js
// Tom (tomrock645), readString based on Koukdw's version, modified by Kventin Dorvard.
// MIT license and copyright notice in licenses/agent-scripts-MIT.txt.
"use strict";

const BUFFER_LIMIT = 4096;
const VOICE_CONTROL = 0x11;
const VOICE_OPERAND_SIZE = 4;
const PRESENTATION_TOKEN = /#(?:([EMB])_([A-Za-z0-9])|E\[([0-9]+)\]|([0-9]*)K|(k))(?![A-Za-z0-9_])/y;
const CAPTURE_COMMAND = /#[0-9]+R[^#]+#|^(?:#E\[I\]|#4S)(?![A-Za-z0-9_[\]])|(?<=[^\x00-\x7f\s])#(?:18|1000)W(?![A-Za-z0-9_[\]])/gu;
const MA_PREFIX = /^([ \t\r\n]*)#M_A(?![A-Za-z0-9_])/;
const PREPARE = "e8 ?? ?? ?? ?? eb ?? ?? 8d 05 ?? ?? ?? ?? ba 00 04 00 00 ?? 8d 4c ?? 30 e8 ?? ?? ?? ?? ?? 0f";
// Agent's first system-message site calls the same textbox preparation function.
const SYSTEM_PREPARE = "e8 ?? ?? ?? ?? ?? 8b 7c ?? ?? 2b";
const DISPLAY = "0f b6 0e 80 f9 20 0f 83 ?? ?? ?? ?? 0f b6 c1 48 ff c6 83 f8 16";

function leadingPresentation(text) {
    const tokens = [];
    PRESENTATION_TOKEN.lastIndex = 0;
    for (let match; (match = PRESENTATION_TOKEN.exec(text)) !== null;) {
        const [, formatted, argument, bracket, number, lowercase] = match;
        const family = formatted ?? lowercase ?? (bracket !== undefined ? "E[]" : "K");
        const value = argument ?? bracket ?? number ?? "";
        // These leading tokens are ASCII, so their spans also index page bytes.
        tokens.push({ family, value, start: match.index, end: PRESENTATION_TOKEN.lastIndex });
    }
    return tokens;
}

function expressionMotionBalloon(tokens) {
    if (tokens.length !== 3) return null;
    const [expression, motion, balloon] = tokens;
    if (expression.family !== "E" || motion.family !== "M" ||
        balloon.family !== "B" || balloon.value !== "0") return null;
    return { expression: expression.value, motion: motion.value };
}

function presentationPolicy(tokens, boundary) {
    const format = expressionMotionBalloon(tokens);
    if (format) {
        const { expression, motion } = format;
        // Preserve the two #7 policies at their existing boundaries. The new
        // presentation policies qualify only through the observed 0x02.
        const legacyMotionA = expression === "2" && motion === "A";
        const measured = motion === "0" && (expression === "0" || (expression === "2" && boundary === 0x02));
        return legacyMotionA || measured ? { family: "E/M/B", entry: "separator", measuredAdvances: measured } : null;
    }
    if (tokens.length !== 1 || boundary !== 0x02) return null;
    const [{ family, value }] = tokens;
    if (family === "E[]" && value === "5") return { family, entry: "separator", measuredAdvances: true };
    if (family === "K" && value === "3") return { family, entry: "exact-start", measuredAdvances: true };
    return null;
}

function rubySourcePlan(tokens, text, body, separator) {
    const exactStart = tokens.length === 1 && tokens[0].family === "k";
    const format = expressionMotionBalloon(tokens);
    if (!exactStart && (!separator || format?.expression !== "6" || format.motion !== "0")) return null;
    const match = /^([^#\n]+)#([46])R([^#\n]+)#([^#\n]+)\n([^#\n]+)$/u.exec(text);
    if (!match) return null;
    const [, before, units, ruby, after, final] = match;
    if (units !== (exactStart ? "6" : "4") || before + after + "\n" + final !== body) return null;
    const leading = Array.from(before);
    const baseCount = Number(units) / 2;
    // C1 established only multibyte base glyphs of native width class two.
    // The draw sampler must confirm the class of each glyph in this suffix.
    if (leading.length < baseCount || leading.slice(-baseCount).some(char => char.codePointAt(0) < 0x80)) return null;
    return { exactStart, slots: [
        { role: "body-before-ruby", text: before, charIndex: 0, baseCount },
        { role: "ruby", text: ruby },
        { role: "body-after-ruby", text: after, charIndex: leading.length },
        { role: "body-final", text: final, charIndex: leading.length + Array.from(after).length + 1 },
    ] };
}

function preparedTextMatches(bytes, start, text) {
    // Check the same snapshot used for binding, including the body projection.
    // Decode the snapshot without rereading native memory or normalizing UTF-8.
    const bodyBytes = bytes.subarray(start, -1);
    if (bodyBytes.some(byte => byte < 0x20 && byte !== 0x01)) return false;
    const encoded = Array.from(bodyBytes, byte =>
        "%" + (byte === 0x01 ? 0x0a : byte).toString(16).padStart(2, "0")).join("");
    return decodeURIComponent(encoded) === text;
}

function matchesLeadingVoice(bytes, start, body) {
    const key = bytes[start + 1] | (bytes[start + 2] << 8);
    return bytes[start] === VOICE_CONTROL && key !== 0 && bytes[start + 3] === 0 && bytes[start + 4] === 0 &&
        preparedTextMatches(bytes, start + 1 + VOICE_OPERAND_SIZE, body);
}

function cleanDialogue(text) {
    // Keep the existing rules for ruby, numeric presentation and literal breaks.
    return text.replace(/#[0-9]+R[^#]+#/g, "")
        .replace(/#(?:E\[[0-9]+\]|(?:k|[0-9]*[KU]|[EMB]_[0-9]+)(?![A-Za-z0-9_]))/g, "")
        .replace(/\\n/g, "\n");
}

function decodePages(address, shadow = false, trace = null) {
    const pages = [];
    let start = 0;
    let offset = 0;
    let text = "";
    let projected = "";
    let lineStart = 0;
    let sourceControl = null;
    let separator = null;

    function readByte(index) {
        const byte = address.add(index).readU8();
        if (trace) trace.frontier = index + 1;
        return byte;
    }

    function finishPage(boundary) {
        const captureOnly = projected !== text;
        const cleaned = cleanDialogue(projected);
        // A capture-only command cannot expose a new legacy #M_A prefix.
        const removedMaPrefix = MA_PREFIX.test(captureOnly ? cleanDialogue(text) : cleaned);
        const body = removedMaPrefix ? cleaned.replace(MA_PREFIX, "$1") : cleaned;
        if (body.trim()) {
            const ordinary = sourceControl === null && !captureOnly;
            const page = {
                start: address.add(start), end: address.add(offset), text: body, sent: false,
                ordinary: !removedMaPrefix && ordinary && (text === body || text === "#k" + body),
                ...(captureOnly ? { geometryDetail: "renderer correspondence for capture-only controls is unverified" }
                    : removedMaPrefix ? { geometryDetail: "renderer correspondence for #M_A pages is unverified" } : {}),
            };
            if (typeof SHIZURU_OCR !== "undefined" && SHIZURU_OCR) {
                try {
                    const cursor = separator ?? page.start;
                    const size = offset - start + 1 + Number(separator !== null);
                    const bytes = new Uint8Array(cursor.readByteArray(size));
                    if (bytes.at(-1) === boundary && (separator === null || bytes[0] === 0x03)) {
                        page.lifecycleEntry = { cursor, bytes };
                    }
                } catch (_) {
                    // Lookup needs a readable preparation snapshot. Capture can still proceed.
                }
            }
            if (trace) page.sourceSpan = { start, end: offset + 1, boundary, sourceControl,
                separator: separator === null ? null : start - 1 };
            if (shadow) {
                try {
                    page.shadowEntries = snapshotShadowEntry(page, separator, boundary);
                } catch (_) {
                    // Optional source evidence must never prevent text capture.
                    page.shadowEntries = null;
                }
            }
            const tokens = ordinary && text.startsWith("#") ? leadingPresentation(text) : [];
            const sourceBody = text.slice(tokens.at(-1)?.end ?? 0);
            const ruby = tokens.length && boundary === 0x02 ? rubySourcePlan(tokens, sourceBody, body, separator) : null;
            const entry = separator === null ? "exact-start" : "separator";
            const policy = sourceBody === body && !body.includes("#") ? presentationPolicy(tokens, boundary) : null;
            const presentation = policy?.entry === entry ? policy : null;
            const leadingVoice = !captureOnly && sourceControl === "leading-voice" && boundary === 0x02 &&
                text === body && !body.includes("#");
            const trailingEmptyLine = page.ordinary && tokens.length === 1 && tokens[0].family === "k" &&
                entry === "exact-start" && boundary === 0x02 && sourceBody === body && !body.includes("#") &&
                body.endsWith("\n") && body.indexOf("\n") === body.length - 1;
            if (ruby || presentation || leadingVoice || trailingEmptyLine) {
                // Copy the bytes proven by this preparation, including the delimiter
                // when the parser starts there. Never search backward from the body.
                const fromSeparator = entry === "separator" && !ruby?.exactStart;
                const cursor = fromSeparator ? separator : page.start;
                const size = offset - start + 1 + Number(fromSeparator);
                try {
                    const bytes = new Uint8Array(cursor.readByteArray(size));
                    if (bytes.length === size && (!fromSeparator || bytes[0] === 0x03) &&
                        bytes[size - 1] === boundary && (!trailingEmptyLine || bytes[size - 2] === 0x01) &&
                        (leadingVoice ? matchesLeadingVoice(bytes, Number(fromSeparator), body)
                            : preparedTextMatches(bytes, Number(fromSeparator), text))) {
                        page.preparedEntry = { cursor, bytes, measuredAdvances: leadingVoice || trailingEmptyLine ||
                            presentation?.measuredAdvances === true };
                        if (trailingEmptyLine) page.preparedEntry.trailingEmptyLine = true;
                        if (leadingVoice) page.preparedEntry.voiceEntry = entry;
                        if (presentation) page.preparedEntry.presentation = { family: presentation.family, entry };
                        if (ruby) page.rubyPlan = ruby.slots;
                        delete page.geometryDetail;
                    }
                } catch (_) {
                    page.geometryDetail = "could not verify the prepared page entry";
                }
            }
            pages.push(page);
        }
    }

    while (offset < BUFFER_LIMIT) {
        const byte = readByte(offset);
        if (byte >= 0x20) {
            const run = offset++;
            while (offset < BUFFER_LIMIT && readByte(offset) >= 0x20) {
                offset++;
            }
            if (offset < BUFFER_LIMIT) {
                const literal = address.add(run).readUtf8String(offset - run);
                text += literal;
                // Match within one contiguous source run. Only 0x01 can start
                // a new authored line, and a leading voice operand is skipped whole.
                projected += literal.replace(CAPTURE_COMMAND, command => {
                    if (command === "#E[I]" && run === start) return "";
                    if (command === "#4S" && run === lineStart) return "";
                    if (command === "#18W" || command === "#1000W") return "";
                    return command;
                });
            }
            continue;
        }
        switch (byte) {
            case 0:
                finishPage(byte);
                return pages;
            case 0x01:
                text += "\n";
                projected += "\n";
                lineStart = ++offset;
                break;
            case 0x02:
            case 0x03:
                finishPage(byte);
                separator = byte === 0x03 ? address.add(offset) : null;
                start = ++offset;
                lineStart = start;
                text = "";
                projected = "";
                sourceControl = null;
                break;
            case 0x04:
            case 0x06:
            case 0x07:
            case 0x08:
            case 0x0b:
            case 0x0c:
            case 0x10:
            case 0x18:
            case 0x19:
                sourceControl = "unsupported";
                offset++;
                break;
            case 0x0e:
                sourceControl = "unsupported";
                offset += 3;
                break;
            case VOICE_CONTROL:
                sourceControl = offset === start ? "leading-voice" : "unsupported";
                offset += 1 + VOICE_OPERAND_SIZE;
                if (sourceControl === "leading-voice") lineStart = offset;
                break;
            default:
                throw new Error(`unknown control 0x${byte.toString(16).padStart(2, "0")} at byte ${offset}`);
        }
    }
    throw new Error(`dialogue has no terminator within ${BUFFER_LIMIT} bytes`);
}

function takeDisplayedPage(pages, address) {
    for (const page of pages) {
        if (!page.sent && address.compare(page.start) >= 0 && address.compare(page.end) < 0) {
            page.sent = true;
            return page;
        }
    }
    return null;
}

function findHook(ranges, label, signature, scan) {
    const matches = ranges.flatMap(range => scan(range.base, range.size, signature));
    if (matches.length !== 1) {
        throw new Error(`${label} signature: expected exactly one executable-memory match, found ${matches.length}`);
    }
    return matches[0].address;
}

function installHooks() {
    const image = Process.mainModule;
    if (Process.arch !== "x64" || image.name.toLowerCase() !== "ed8_3_pc_jp.exe") {
        throw new Error("expected the x64 Japanese Cold Steel III executable");
    }
    const ranges = image.enumerateRanges("--x");
    const prepare = findHook(ranges, "dialogue preparation", PREPARE, Memory.scanSync);
    const systemPrepare = findHook(ranges, "system textbox preparation", SYSTEM_PREPARE, Memory.scanSync);
    const display = findHook(ranges, "textbox display", DISPLAY, Memory.scanSync);

    let pages = [];
    let pageId = 0;
    const positioning = typeof createActiveSampler === "function" ? createActiveSampler(image) : null;
    const specimens = positioning?.specimens;
    function collectPages() {
        positioning?.clear();
        const preparation = specimens?.prepare(this.context.r8, this.context.rip, this.threadId);
        pages = [];
        let failure = null;
        try {
            pages = decodePages(this.context.r8, typeof SHIZURU_NATIVE_SHADOW !== "undefined" && SHIZURU_NATIVE_SHADOW,
                preparation);
        } catch (error) {
            failure = error.message;
            send({ type: "decode-error", detail: failure });
        } finally {
            specimens?.decoded(preparation, pages, failure);
        }
    }

    const listeners = [];
    try {
        listeners.push(Interceptor.attach(prepare, collectPages));
        listeners.push(Interceptor.attach(systemPrepare, collectPages));
        listeners.push(Interceptor.attach(display, function () {
            const cursor = this.context.rsi;
            positioning?.observeCursor(this.threadId, this.context);
            const page = takeDisplayedPage(pages, cursor);
            if (page !== null) {
                positioning?.replaceShadow();
                const id = ++pageId;
                const capturedNs = positioning?.captureTime();
                send({ type: "dialogue", game: "sen3", text: page.text, pageId: id,
                    ...(capturedNs === undefined ? {} : { capturedNs }) });
                specimens?.display(id, page, this.context, capturedNs, this.threadId);
                positioning?.showPage(id, page, this.context);
            }
            specimens?.cursor(this.threadId, this.context);
        }));
        Interceptor.flush();
    } catch (error) {
        positioning?.detach();
        for (const listener of listeners) listener.detach();
        throw error;
    }
    send({ type: "ready" });
}

if (typeof module !== "undefined" && module.exports) {
    module.exports = { decodePages, takeDisplayedPage, findHook };
} else {
    installHooks();
}
