// Adapted from PC_Steam_Sen_no_Kiseki_III.js at e65473c7b616749924aa0a9af0bcaeb244f35361:
// https://github.com/KventinDorvardJP/agent-scripts/blob/e65473c7b616749924aa0a9af0bcaeb244f35361/PC_Steam_Sen_no_Kiseki_III.js
// Tom (tomrock645), readString based on Koukdw's version, modified by Kventin Dorvard.
// MIT license and copyright notice in licenses/agent-scripts-MIT.txt.
"use strict";

const BUFFER_LIMIT = 4096;
const VOICE_CONTROL = 0x11;
const VOICE_OPERAND_SIZE = 4;
const SEPARATOR_PAGE_PREFIX = "#E_2#M_A#B_0";
const MEASURED_PAGE_PREFIX = "#E_0#M_0#B_0";
const RUBY_SEPARATOR_PREFIX = "#E_6#M_0#B_0";
const PREPARE = "e8 ?? ?? ?? ?? eb ?? ?? 8d 05 ?? ?? ?? ?? ba 00 04 00 00 ?? 8d 4c ?? 30 e8 ?? ?? ?? ?? ?? 0f";
// Agent's first system-message site calls the same textbox preparation function.
const SYSTEM_PREPARE = "e8 ?? ?? ?? ?? ?? 8b 7c ?? ?? 2b";
const DISPLAY = "0f b6 0e 80 f9 20 0f 83 ?? ?? ?? ?? 0f b6 c1 48 ff c6 83 f8 16";

function rubySourcePlan(text, body, separator) {
    const exactStart = text.startsWith("#k");
    const prefix = exactStart ? "#k" : RUBY_SEPARATOR_PREFIX;
    if (!text.startsWith(prefix) || (!exactStart && !separator)) return null;
    const match = /^([^#\n]+)#([46])R([^#\n]+)#([^#\n]+)\n([^#\n]+)$/u.exec(text.slice(prefix.length));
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

function matchesLeadingVoice(bytes, start, body) {
    const key = bytes[start + 1] | (bytes[start + 2] << 8);
    if (bytes[start] !== VOICE_CONTROL || key === 0 || bytes[start + 3] !== 0 || bytes[start + 4] !== 0) {
        return false;
    }
    // Check the same snapshot used for binding, including the body projection.
    // Decode the snapshot without rereading native memory or normalizing UTF-8.
    const bodyBytes = bytes.subarray(start + 1 + VOICE_OPERAND_SIZE, -1);
    if (bodyBytes.some(byte => byte < 0x20 && byte !== 0x01)) return false;
    const encoded = Array.from(bodyBytes, byte =>
        "%" + (byte === 0x01 ? 0x0a : byte).toString(16).padStart(2, "0")).join("");
    return decodeURIComponent(encoded) === body;
}

function decodePages(address) {
    const pages = [];
    let start = 0;
    let offset = 0;
    let text = "";
    let sourceControl = null;
    let separator = null;

    function finishPage(boundary) {
        // Match the observed command forms without removing literal hashtags,
        // bracketed text or underscores as the Agent cleanup does.
        const cleaned = text
            .replace(/#[0-9]+R[^#]+#/g, "")
            .replace(/#(?:E\[[0-9]+\]|(?:k|[0-9]*[KU]|[EMB]_[0-9]+)(?![A-Za-z0-9_]))/g, "")
            .replace(/\\n/g, "\n");
        const body = cleaned.replace(/^([ \t\r\n]*)#M_A(?![A-Za-z0-9_])/, "$1");
        const removedMaPrefix = body !== cleaned;
        if (body.trim()) {
            const ordinary = sourceControl === null;
            const page = {
                start: address.add(start), end: address.add(offset), text: body, sent: false,
                ordinary: !removedMaPrefix && ordinary && (text === body || text === "#k" + body),
                ...(removedMaPrefix ? { geometryDetail: "renderer correspondence for #M_A pages is unverified" } : {}),
            };
            const measuredAdvances = text === MEASURED_PAGE_PREFIX + body;
            const ruby = ordinary && boundary === 0x02 ? rubySourcePlan(text, body, separator) : null;
            const qualifiedSeparator = ordinary && separator && !body.includes("#") &&
                (measuredAdvances || text === SEPARATOR_PAGE_PREFIX + body);
            const leadingVoice = sourceControl === "leading-voice" && boundary === 0x02 &&
                text === body && !body.includes("#");
            if (ruby || qualifiedSeparator || leadingVoice) {
                // Copy the bytes proven by this preparation, including the delimiter
                // when the parser starts there. Never search backward from the body.
                const fromSeparator = leadingVoice ? separator !== null : !ruby?.exactStart;
                const cursor = fromSeparator ? separator : page.start;
                const size = offset - start + 1 + Number(fromSeparator);
                try {
                    const bytes = new Uint8Array(cursor.readByteArray(size));
                    if (bytes.length === size && (!fromSeparator || bytes[0] === 0x03) &&
                        bytes[size - 1] === boundary &&
                        (!leadingVoice || matchesLeadingVoice(bytes, Number(fromSeparator), body))) {
                        page.preparedEntry = { cursor, bytes, measuredAdvances: measuredAdvances || leadingVoice };
                        if (leadingVoice) page.preparedEntry.voiceEntry = fromSeparator ? "separator" : "exact-start";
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
        const byte = address.add(offset).readU8();
        if (byte >= 0x20) {
            const run = offset++;
            while (offset < BUFFER_LIMIT && address.add(offset).readU8() >= 0x20) {
                offset++;
            }
            if (offset < BUFFER_LIMIT) {
                text += address.add(run).readUtf8String(offset - run);
            }
            continue;
        }
        switch (byte) {
            case 0:
                finishPage(byte);
                return pages;
            case 0x01:
                text += "\n";
                offset++;
                break;
            case 0x02:
            case 0x03:
                finishPage(byte);
                separator = byte === 0x03 ? address.add(offset) : null;
                start = ++offset;
                text = "";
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
    function collectPages() {
        positioning?.clear();
        pages = [];
        try {
            pages = decodePages(this.context.r8);
        } catch (error) {
            send({ type: "decode-error", detail: error.message });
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
                const id = ++pageId;
                send({ type: "dialogue", game: "sen3", text: page.text, pageId: id });
                positioning?.showPage(id, page, this.context);
            }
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
