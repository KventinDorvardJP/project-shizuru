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
const PREFIX_COMPOSITIONS = typeof SHIZURU_PREFIX_COMPOSITIONS !== "undefined" ? SHIZURU_PREFIX_COMPOSITIONS
    : typeof require === "function" ? require("./sen3_prefix_compositions.json") : {};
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

function presentationPolicy(tokens, boundary, voiced) {
    const format = expressionMotionBalloon(tokens);
    if (format && !voiced) {
        const { expression, motion } = format;
        // Preserve the two #7 policies at their existing boundaries. The new
        // presentation policies qualify only through the observed 0x02.
        const legacyMotionA = expression === "2" && motion === "A";
        const measured = motion === "0" && (expression === "0" || (expression === "2" && boundary === 0x02));
        return legacyMotionA || measured ? { family: "E/M/B", entry: "separator", measuredAdvances: measured } : null;
    }
    if (tokens.length !== 1 || boundary !== 0x02) return null;
    const [{ family, value, end }] = tokens;
    if (!voiced && family === "E[]" && value === "5") return { family, entry: "separator", measuredAdvances: true };
    if (family !== "K") return null;
    const policy = { family, entry: "exact-start", measuredAdvances: true };
    if (voiced) {
        if (value !== "") return null;
        const voiceEnd = 1 + VOICE_OPERAND_SIZE;
        const start = voiceEnd + end;
        return { ...policy, value, measuredBody: { start, dispatchOffsets: [voiceEnd, start] } };
    }
    if (value === "3") return policy;
    if (value === "4") return { ...policy, value, measuredBody: { start: end, dispatchOffsets: [] } };
    if (value === "" || value === "1" || value === "2") {
        return { ...policy, value, measuredBody: { start: end, dispatchOffsets: [end] } };
    }
    return null;
}

function retainedPPolicy(text, capture, boundary, voiced) {
    if (boundary !== 0x02 || text !== capture) return null;
    const prefix = /^#([1247])P(?![A-Za-z0-9_])/.exec(text);
    if (!prefix || (!voiced && !["1", "2"].includes(prefix[1]))) return null;
    const capturePrefix = prefix[0].length;
    const body = text.slice(capturePrefix);
    const rows = body.split("\n");
    if (body.includes("#") || rows.some(row => !row.trim()) || new Set(rows).size !== rows.length) return null;
    const voiceEnd = voiced ? 1 + VOICE_OPERAND_SIZE : 0;
    const start = voiceEnd + capturePrefix;
    return { family: "P", entry: "exact-start", value: prefix[1], measuredAdvances: true,
        measuredBody: { start, capturePrefix, dispatchOffsets: voiced ? [voiceEnd, start] : [start] } };
}

// Motion digits for each expression, in unvoiced and voiced order.
const SEPARATOR_MOTIONS = {
    "#E_0": ["2", "0"],
    "#E_2": ["24", ""],
    "#E_4": ["0", "04"],
    "#E_8": ["04", "024"],
    "#E[1]": ["0", "024"],
    "#E[3]": ["02", "4"],
    "#E[5]": ["04", ""],
    "#E[9]": ["04", "02"],
};

function separatorPresentationPolicy(text, tokens, boundary, voiced) {
    if (boundary !== 0x02 || tokens.length !== 3) return null;
    const [expression, motion, balloon] = tokens;
    if (motion.family !== "M" || balloon.family !== "B" || balloon.value !== "0") return null;
    const spelling = text.slice(0, expression.end);
    if (!SEPARATOR_MOTIONS[spelling]?.[Number(voiced)].includes(motion.value)) return null;
    const prefixStart = 1 + (voiced ? 1 + VOICE_OPERAND_SIZE : 0);
    const start = prefixStart + balloon.end;
    const dispatchOffsets = voiced ? [1, prefixStart] : [prefixStart];
    dispatchOffsets.push(prefixStart + motion.start, prefixStart + balloon.start, start);
    return { family: "E/M/B", entry: "separator", expression: spelling, motion: motion.value,
        measuredAdvances: true, measuredBody: { start, dispatchOffsets, displayOffset: 1 } };
}

function prefixCompositionPolicy(text, capture, boundary, entry, voiced, popup) {
    if (boundary !== 0x02 || !text.startsWith("#")) return null;
    const key = entry + (voiced ? ":voiced" : ":unvoiced");
    const lastToken = text.lastIndexOf("#");
    const matches = form => text.startsWith(form) &&
        form.lastIndexOf("#") === lastToken && !/[A-Za-z0-9_]/.test(text.charAt(form.length));
    const existing = PREFIX_COMPOSITIONS[key]?.find(matches);
    const prefix = existing || (popup && PREFIX_COMPOSITIONS["popup:" + key]?.find(form =>
        matches(form) && !/[\[\]]/.test(text.charAt(form.length))));
    if (!prefix) return null;
    const body = text.slice(prefix.length);
    const rows = body.split("\n");
    if (body.includes("\\") || rows.some(row => !row.trim()) || new Set(rows).size !== rows.length) return null;
    // Capture drops #4S only at line start, before numeric K cleanup.
    const retained = cleanDialogue(prefix.replace(/^#4S/, "")).replace(MA_PREFIX, "$1");
    if (retained + body !== capture) return null;

    const displayOffset = Number(entry === "separator");
    const tokenStart = displayOffset + (voiced ? 1 + VOICE_OPERAND_SIZE : 0);
    const start = tokenStart + prefix.length;
    // The common sampler checks dispatch zero at binding. These are the
    // subsequent boundaries through the first body byte.
    const dispatchOffsets = Array.from(prefix.matchAll(/#/g), token => tokenStart + token.index);
    if (!tokenStart) dispatchOffsets.shift();
    if (displayOffset && voiced) dispatchOffsets.unshift(displayOffset);
    dispatchOffsets.push(start);
    return { family: "prefix-composition", entry, prefix, popupOnly: !existing, measuredAdvances: true,
        measuredBody: { start, capturePrefix: Array.from(retained).length, dispatchOffsets, displayOffset,
            emptyPrefixScratch: true } };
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

function preparedText(bytes, start) {
    // Check the same snapshot used for binding, including the body projection.
    // Decode the snapshot without rereading native memory or normalizing UTF-8.
    const bodyBytes = bytes.subarray(start, -1);
    if (bodyBytes.some(byte => byte < 0x20 && byte !== 0x01)) return null;
    const encoded = Array.from(bodyBytes, byte =>
        "%" + (byte === 0x01 ? 0x0a : byte).toString(16).padStart(2, "0")).join("");
    return decodeURIComponent(encoded);
}

function preparedTextMatches(bytes, start, text) {
    return preparedText(bytes, start) === text;
}

// The embedded MsgWindow and PopupMsgWindow share their body renderer. Only
// the embedded window uses this slot, vtable and system lifetime policy.
function systemDisplayError({ system, start }, context, dismissal) {
    const { manager, owner, reading, previousEntry } = system;
    try {
        if (!context.rbp.sub(0x20).readPointer().equals(manager)) return "system display manager mismatch";
        if (reading && ((previousEntry && !system.preceded) || !context.rsi.equals(start) ||
            !systemPageFrame(system, context.rbp) || !currentSystemEntry(system))) return "unverified system page entry";
    } catch (_) {
        return "unreadable system display frame";
    }
    // A missing guarded owner at display is provisional. Never discard a
    // known conflict by applying the popup type test.
    try {
        const displayed = dismissal.textboxObject(context.rbp, false);
        if (displayed && !displayed.equals(owner)) return "system display owner mismatch";
    } catch (_) { /* A fresh guarded parser bind is still required. */ }
    return null;
}

// Both the update and draw callers forward the MsgWindow and its input
// cursor. An internal layout walk can dispatch the same bytes from offset 0.
function systemPageFrame({ owner, source }, frame) {
    return frame.add(0x558).readS32() === 3 && frame.add(0x4f8).readU8() === 0 &&
        frame.add(0x4b0).readPointer().equals(source) && frame.add(0x528).readPointer().equals(owner) &&
        frame.add(0x510).readPointer().equals(owner.add(0x7c8));
}

function currentSystemEntry({ owner, vtable, source, start }) {
    return owner.readPointer().equals(vtable) && (owner.add(0xb0).readU32() & 5) === 1 &&
        owner.add(0x7b8).readPointer().equals(source) && owner.add(0x7c8).readU64().toNumber() === start &&
        (start === 0 || source.add(start - 1).readU8() === 2);
}

function itemText(bytes, start) {
    const text = preparedText(bytes, start);
    if (!text?.trim() || /[#\\\x00-\x1f\x7f-\x9f]/.test(text)) throw new Error("unsupported item notice text");
    return text;
}

// The system walker (48cbf0) advances over both operand bytes, even NUL
// or 02. Keep its exact extent and defer the variable text until display.
function prepareItemNotice({ r8: source, rsi: limit, rdi: manager }, image, trace) {
    const length = limit.sub(source).toInt32();
    if (length < 9 || length > BUFFER_LIMIT || !source.add(length).equals(limit)) {
        throw new Error("invalid item notice extent");
    }
    const snapshot = new Uint8Array(source.readByteArray(length));
    trace.frontier = length;
    const bytes = snapshot.subarray(0, -1);
    const owner = manager.add(0x42870), vtable = image.base.add(0x7f7e90);
    if (snapshot.length !== length || snapshot.at(-1) !== 0 || bytes.at(-1) !== 2 || bytes.at(-2) !== 6 ||
        manager.isNull() || !owner.readPointer().equals(vtable) || !owner.add(0x7b8).readPointer().equals(source) ||
        owner.add(0x7c8).readU64().toNumber() !== 0) throw new Error("unverified item notice preparation");
    const notice = [];
    for (let row = 0; ; ) {
        if (notice.length >= 6 || bytes[row] !== 0x0c || bytes[row + 1] !== 0x10 || bytes[row + 4] !== 7) {
            throw new Error("unsupported item notice row");
        }
        const operand = bytes[row + 2] | (bytes[row + 3] << 8);
        let end = row + 5;
        while (bytes[end] >= 0x20) end++;
        const last = end === bytes.length - 2;
        if (!last && bytes[end] !== 1) throw new Error("unsupported item notice boundary");
        notice.push({ start: row + 1, after: row + 4, operand },
            { start: row + 5, end, after: last ? bytes.length : end + 1,
                text: itemText(bytes.subarray(0, end + 1), row + 5) });
        if (last) break;
        row = end + 1;
    }
    return { start: source, end: source.add(bytes.length - 1), sent: false, ordinary: false,
        sourceSpan: { start: 0, end: bytes.length, boundary: 2, separator: null, sourceControl: "item-name" },
        system: { manager, owner, vtable, source, start: 0, reading: "item-notice" },
        preparedEntry: { cursor: source, bytes, notice } };
}

// 302415 -> 3339e0 -> 277fc0 uses the direct slot (including ID zero),
// never a search for similar names or an arbitrary duplicate table row.
function resolveItemNotice(page, frame, image) {
    const { manager, source } = page.system;
    const prepared = page.preparedEntry;
    const { bytes, notice } = prepared;
    const root = image.base.add(0xc3d290);
    const app = root.readPointer();
    if (app.isNull() || !frame.sub(0x30).readPointer().equals(app)) return false;
    const table = app.add(0x20d920).readPointer();
    if (table.isNull()) return false;
    const first = table.add(0x40).readPointer();
    const count = table.add(0x38).readU32();
    function currentTable() {
        return root.readPointer().equals(app) && app.add(0x1ce8).readPointer().equals(manager) &&
            app.add(0x2452).readU8() === 0 && app.add(0x20d920).readPointer().equals(table) &&
            table.readPointer().equals(image.base.add(0x7fdbf8)) && !first.isNull() &&
            table.add(0x40).readPointer().equals(first) && table.add(0x38).readU32() === count;
    }
    function item(operand) {
        const id = operand === 0x270e ? manager.add(0x5a6c0).readU16() : operand;
        if (id >= 5000) throw new Error("unsupported item ID");
        const entry = table.add(0x58 + 8 * id).readPointer();
        const offset = entry.sub(first).toInt32();
        if (entry.isNull() || offset < 0 || offset % 0xd0 || offset / 0xd0 >= count ||
            !first.add(offset).equals(entry) || entry.add(0x18).readU16() !== id) {
            throw new Error("unverified item slot");
        }
        const tagged = entry.add(0x28).readPointer();
        const name = tagged.sub(tagged.toUInt32() & 1);
        if (name.isNull()) throw new Error("missing item name");
        return { id, entry, name };
    }
    if (!currentTable()) return false;
    const rows = [], splits = [];
    for (let i = 0; i < notice.length; i += 2) {
        const part = notice[i];
        const value = item(part.operand);
        // strncpy(..., 0xff) does not guarantee a terminator after truncation.
        let size = 0;
        while (size < 0xff && value.name.add(size).readU8() !== 0) size++;
        if (!size || size === 0xff) return false;
        const raw = new Uint8Array(value.name.readByteArray(size + 1));
        if (raw.length !== size + 1 || raw[size] !== 0) return false;
        const text = itemText(raw, 0);
        part.item = { ...value, bytes: raw.subarray(0, size) };
        splits.push(Array.from(text).length);
        rows.push(text + notice[i + 1].text);
    }
    prepared.currentItems = () => currentTable() && source.add(bytes.length).readU8() === 0 &&
        notice.every(({ operand, item: saved }) => {
            if (!saved) return true;
            const { id, entry, name } = item(operand);
            if (id !== saved.id || !entry.equals(saved.entry) || !name.equals(saved.name)) return false;
            const raw = new Uint8Array(name.readByteArray(saved.bytes.length + 1));
            return raw[saved.bytes.length] === 0 && saved.bytes.every((b, i) => raw[i] === b);
        });
    const current = new Uint8Array(source.readByteArray(bytes.length));
    if (!bytes.every((b, i) => current[i] === b) || !prepared.currentItems()) return false;
    page.system.app = app;
    page.text = rows.join("\n");
    prepared.presentation = { family: "system-notice", form: page.system.reading, splits };
    return true;
}

function prepareSystemColor(page, source, manager, image) {
    const { start, end, boundary, separator, sourceControl } = page.sourceSpan;
    if (separator !== null || boundary !== 2 || sourceControl !== "unsupported" || page.geometryDetail ||
        !manager || manager.isNull() || source.isNull()) return;
    try {
        const bytes = new Uint8Array(page.start.readByteArray(end - start));
        if (bytes.length !== end - start || bytes[0] !== 0x0b || bytes.at(-1) !== 2 ||
            !preparedTextMatches(bytes, 1, page.text) || page.text.includes("#") || page.text.includes("\\")) return;
        const rows = page.text.split("\n");
        if (rows.some(row => !row.trim()) || new Set(rows).size !== rows.length) return;
        let rowStart = 1;
        for (let i = 1; i < bytes.length; i++) {
            if (bytes[i] !== 1 && bytes[i] !== 2) continue;
            if (i - rowStart > NATIVE_MAX_RUN_BYTES) return;
            rowStart = i + 1;
        }
        page.system = { manager, source, start, owner: manager.add(0x42870), vtable: image.base.add(0x7f7e90) };
        page.preparedEntry = { cursor: page.start, bytes, measuredAdvances: true,
            presentation: { family: "system-color", entry: "exact-start" },
            measuredBody: { start: 1, capturePrefix: 0, dispatchOffsets: [1], emptyPrefixScratch: true } };
    } catch (_) {
        // Optional correspondence evidence cannot prevent Japanese capture.
    }
}

// Each run names an exact scratch slice [start,end) and the source cursor
// after dispatch of its flush. A terminal 06 is consumed without a glyph.
function noticeRuns(bytes, start, split = -1) {
    const end = bytes.length - (bytes.at(-2) === 6 ? 2 : 1);
    if (split < 0) split = bytes.indexOf(1, start);
    if (split < 0) return [{ start, end, after: bytes.length }];
    return [{ start, end: split, after: split + 1 }, { start: split + 1, end, after: bytes.length }];
}

function prepareVoicedNotices(pages, window) {
    const entries = [];
    let offset = 0;
    for (const [index, page] of pages.entries()) {
        const { start, end, separator, boundary } = page.sourceSpan;
        if (page.system || page.geometryDetail || boundary !== 2 || start !== offset + index ||
            separator !== (index ? offset : null)) return;
        const cursor = window.source.add(offset);
        const bytes = new Uint8Array(cursor.readByteArray(end - offset));
        const prefix = index ? "#8C#800W" : "#T#8C#800W";
        const body = page.text.slice(prefix.length);
        if (bytes.length !== end - offset || bytes[0] !== (index ? 3 : 7) || bytes.at(-1) !== 2 ||
            !matchesLeadingVoice(bytes, 1, page.text) || !page.text.startsWith(prefix) ||
            /[#\\]/.test(body) || /[A-Za-z0-9_\[\]]/.test(body[0]) ||
            body.split("\n").length > 2 || body.split("\n").some(row => !row.trim())) return;
        const reading = index ? "separator-voiced-notice" : "voiced-notice";
        const system = { ...window, start: offset, reading };
        const entry = { cursor, bytes, notice: noticeRuns(bytes, 6 + prefix.length),
            presentation: { family: "system-notice", form: reading } };
        entries.push({ system, preparedEntry: entry });
        offset = end;
    }
    // A malformed second page must not authorize a partial preparation.
    pages.forEach((page, i) => Object.assign(page, entries[i]));
    if (pages.length === 2) {
        pages[1].system.previousEntry = pages[0].preparedEntry;
        pages[0].system.next = pages[1];
    }
}

// Keep the separator in the parser snapshot and out of the JP span.
function prepareSystemReading(pages, source, manager, image, length) {
    const page = pages.at(-1);
    if (!page || pages.length > 2 || page.system || page.geometryDetail || !manager || manager.isNull()) return;
    const { start, end, boundary, separator } = page.sourceSpan;
    if (boundary !== 2 || end + 1 !== length || page.text.includes("\\")) return;
    try {
        const owner = manager.add(0x42870), vtable = image.base.add(0x7f7e90);
        if (!owner.readPointer().equals(vtable) || !owner.add(0x7b8).readPointer().equals(source) ||
            owner.add(0x7c8).readU64().toNumber() !== 0) return;
        if (source.readU8() === 7) return prepareVoicedNotices(pages, { manager, source, owner, vtable });
        const offset = separator ?? start;
        const cursor = source.add(offset);
        const bytes = new Uint8Array(cursor.readByteArray(end - offset));
        if (bytes.length !== end - offset || bytes.at(-1) !== 2) return;
        let reading, notice, split;
        if (separator !== null) {
            const first = pages[0];
            if (pages.length !== 2 || first.system?.start !== 0 || !first.end.add(1).equals(cursor) ||
                start !== separator + 1 || cursor.sub(1).readU8() !== 2 || bytes[0] !== 3) return;
            if (bytes[1] === 0x0b && !page.text.includes("#") && preparedTextMatches(bytes, 2, page.text)) {
                reading = "separator-color";
            } else if (/^#1C[^#]+$/u.test(page.text) && preparedTextMatches(bytes, 1, page.text)) {
                reading = "separator-1C";
            } else return;
        } else if (start !== 0 || pages.length !== 1) return;
        else if (bytes[0] === 0x0c && bytes.at(-2) === 6 && bytes.includes(7)) {
            const seam = bytes.indexOf(7);
            const left = preparedText(bytes.subarray(0, seam + 1), 1);
            const right = preparedText(bytes.subarray(0, -1), seam + 1);
            if (!left?.trim() || !right?.trim() || left + right !== page.text || /[#\n]/.test(page.text)) return;
            reading = "quest-notice";
            notice = noticeRuns(bytes, 1, seam);
            split = Array.from(left).length;
        } else if (bytes[0] === 0x0b && /^(?:[^#\n]+#3C[^#\n]+#1C[^#\n]+\n){2}[^#\n]+$/u.test(page.text) &&
            preparedTextMatches(bytes, 1, page.text)) {
            reading = "paired-colors";
        } else {
            if (bytes.at(-2) !== 6 || !preparedTextMatches(bytes.subarray(0, -1), 1, page.text)) return;
            if (bytes[0] === 0x0b && !/[#\n]/.test(page.text)) {
                reading = "trailing-color";
                notice = noticeRuns(bytes, 1);
            }
            else if (bytes[0] === 0x0c && /^[^#\n]+#1C[^#\n]+\n#3C[^#\n]+#1C[^#\n]+$/u.test(page.text)) {
                reading = "inline-color";
            } else return;
        }
        if (page.text.replace(/#[13]C/g, "").split("\n").some(row => !row.trim())) return;
        page.system = { manager, source, start: offset, owner, vtable, reading };
        page.preparedEntry = { cursor, bytes };
        if (notice) {
            page.preparedEntry.notice = notice;
            page.preparedEntry.presentation = { family: "system-notice", form: reading, ...(split ? { split } : {}) };
        }
        if (separator !== null) {
            page.system.previousEntry = pages[0].preparedEntry;
            pages[0].system.next = page;
        }
    } catch (_) {
        // Optional source evidence cannot prevent Japanese capture.
    }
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

function decodePages(address, shadow = false, trace = null, popup = true) {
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
            const voiceControl = sourceControl === "leading-voice";
            const voiced = !captureOnly && voiceControl;
            const tokens = (ordinary || voiced) && text.startsWith("#") ? leadingPresentation(text) : [];
            const sourceBody = text.slice(tokens.at(-1)?.end ?? 0);
            const ruby = ordinary && tokens.length && boundary === 0x02
                ? rubySourcePlan(tokens, sourceBody, body, separator) : null;
            const entry = separator === null ? "exact-start" : "separator";
            let presentation = separator === null && (ordinary || voiced)
                ? retainedPPolicy(text, body, boundary, voiced) : null;
            if (presentation) page.geometryDetail = "could not verify the prepared P-command entry";
            else if (sourceBody === body && !body.includes("#")) {
                const policy = presentationPolicy(tokens, boundary, voiced) ??
                    (separator && separatorPresentationPolicy(text, tokens, boundary, voiced));
                if (policy?.entry === entry) {
                    const rows = body.split("\n");
                    if ((!policy.measuredBody || rows.every(row => row.trim())) &&
                        (!policy.expression || new Set(rows).size === rows.length)) presentation = policy;
                }
            }
            // Only a single leading size removal can enter the composition
            // allowlist from capture-only cleanup, including after a voice.
            const leadingSize = captureOnly && separator === null && (sourceControl === null || voiceControl) &&
                text === "#4S" + projected;
            if (!presentation && !ruby && (ordinary || voiced || leadingSize)) {
                presentation = prefixCompositionPolicy(text, body, boundary, entry, voiceControl, popup);
                if (presentation) {
                    // A failed snapshot must not fall back to drawing literal T commands.
                    page.ordinary = false;
                    page.geometryDetail = "could not verify the prepared page entry";
                }
            }
            const leadingVoice = voiced && boundary === 0x02 && text === body && !body.includes("#");
            const voiceEntry = leadingVoice || (voiceControl && Boolean(presentation?.measuredBody));
            const trailingEmptyLine = page.ordinary && tokens.length === 1 && tokens[0].family === "k" &&
                entry === "exact-start" && boundary === 0x02 && sourceBody === body && !body.includes("#") &&
                body.endsWith("\n") && body.indexOf("\n") === body.length - 1;
            // Both ordinary popup entries (03 and the first body byte) use
            // the same snapshot, body offsets and measured draw evidence.
            const plainSeparator = popup && separator !== null && boundary === 2 && page.ordinary &&
                text === body && !/[#\\]/.test(body);
            if (plainSeparator) page.geometryDetail = "could not verify the prepared page entry";
            if (ruby || presentation || leadingVoice || trailingEmptyLine || plainSeparator) {
                // Copy the bytes proven by this preparation, including the delimiter
                // when the parser starts there. Never search backward from the body.
                const fromSeparator = entry === "separator" && !ruby?.exactStart;
                const cursor = fromSeparator ? separator : page.start;
                const size = offset - start + 1 + Number(fromSeparator);
                try {
                    const bytes = new Uint8Array(cursor.readByteArray(size));
                    if (bytes.length === size && (!fromSeparator || bytes[0] === 0x03) &&
                        bytes[size - 1] === boundary && (!trailingEmptyLine || bytes[size - 2] === 0x01) &&
                        (voiceEntry ? matchesLeadingVoice(bytes, Number(fromSeparator), text)
                            : preparedTextMatches(bytes, Number(fromSeparator), text))) {
                        page.preparedEntry = { cursor, bytes, measuredAdvances: leadingVoice || trailingEmptyLine ||
                            presentation?.measuredAdvances === true || plainSeparator };
                        if (plainSeparator || presentation?.popupOnly) page.preparedEntry.popupSource = address;
                        if (plainSeparator) {
                            page.preparedEntry.plainSeparator = true;
                            page.preparedEntry.measuredBody = { start: 1, dispatchOffsets: [1],
                                displayOffset: 1, emptyPrefixScratch: true };
                        }
                        if (trailingEmptyLine) page.preparedEntry.trailingEmptyLine = true;
                        if (voiceEntry) page.preparedEntry.voiceEntry = entry;
                        if (presentation) page.preparedEntry.presentation = { family: presentation.family, entry };
                        if (presentation?.measuredBody) page.preparedEntry.measuredBody = presentation.measuredBody;
                        if (presentation?.prefix) page.preparedEntry.presentation.prefix = presentation.prefix;
                        if (presentation?.value !== undefined) page.preparedEntry.presentation.value = presentation.value;
                        if (presentation?.expression) Object.assign(page.preparedEntry.presentation,
                            { expression: presentation.expression, motion: presentation.motion });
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
            case 0x18:
            case 0x19:
                sourceControl = "unsupported";
                offset++;
                break;
            case 0x10:
                // A generic decode has neither the system walker bound nor
                // the game's current item table. Never emit a literal fragment.
                throw new Error("unsupported item substitution at byte " + offset);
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

// A ChrTalk layout walk can cross 02 03 before the next page is displayed.
// Keep this check local to the first ordinary E/M/B continuation. Its popup
// lifetime is independent of whether the script resource can be identified.
function popupContinuation(pages, { r8: source, rdi: owner }, dismissal) {
    const [previous, page] = pages;
    const entry = page?.preparedEntry;
    if (!dismissal || entry?.presentation?.family !== "E/M/B" || entry.presentation.entry !== "separator" ||
        entry.measuredBody || entry.bytes.at(-1) !== 2 || !previous.start.equals(source) ||
        !previous.end.add(1).equals(entry.cursor) || !entry.cursor.add(1).equals(page.start)) return null;
    try {
        if (!dismissal.retainsType(owner) || !owner.add(0x7b8).readPointer().equals(source)) return null;
        const separator = entry.cursor.sub(source).toInt32();
        const bytes = new Uint8Array(source.readByteArray(separator + entry.bytes.length));
        if (bytes[separator - 1] !== 2 || !entry.bytes.every((b, i) => b === bytes[separator + i])) return null;
        return { page, owner, source, bytes, dismissal, deferred: false, active: false };
    } catch (_) {
        return null;
    }
}

function layoutWalk(frame, source, fromFirst) {
    // Parser entry RSP is RBP + 488h. At 302048 and 3020d5 the traversal
    // byte determines whether the parser can pass the terminator and separator.
    try {
        if (frame.add(0x558).readS32() !== 3 || frame.add(0x4f8).readU8() === 0 ||
            !frame.add(0x4b0).readPointer().equals(source)) return false;
        if (!fromFirst) return true;
        const offset = frame.add(0x510).readPointer();
        return offset.isNull() || offset.readU64().toNumber() === 0;
    } catch (_) {
        return false; // An unknown parser frame cannot establish traversal.
    }
}

function deferContinuation(next, frame) {
    const { page, owner, source, bytes, dismissal } = next;
    const walking = layoutWalk(frame, source, true);
    if (!walking && !next.deferred) return false;
    let displayed;
    try { displayed = dismissal.textboxObject(frame, true); } catch (_) { /* No guarded owner yet. */ }
    try {
        const active = (owner.add(0xb0).readU32() & 5) === 1;
        if ((!displayed || displayed.equals(owner)) && dismissal.retainsType(owner) &&
            owner.add(0x7b8).readPointer().equals(source) && (!next.active || active)) {
            next.active ||= active;
            // Do not copy the operand for every glyph in the same walk.
            if (walking && next.deferred) return true;
            const current = new Uint8Array(source.readByteArray(bytes.length));
            if (bytes.every((b, i) => b === current[i])) {
                next.deferred = walking;
                return walking;
            }
        }
    } catch (_) {
        if (!next.deferred) return false;
    }
    page.sent = true; // A stale deferred page cannot resume in a later walk.
    return true;
}

// The display cursor alone cannot distinguish layout from page entry. Record
// RSI just after the parser applied its input, before any nested walk. The
// generation tag belongs to one preparation, even if all pointers repeat.
function watchPopupParsers(image, current, listeners) {
    const frames = new Map();
    // Keep only nested invocations on each live stack. Prune unwound frames
    // on entry as well as exit, including after a skipped epilogue. A frame
    // never retains the old preparation, operand, sampler or identity.
    function unwind(thread, frame) {
        let top = frames.get(thread);
        while (top && top.frame.compare(frame) <= 0) top = top.outer;
        if (top) frames.set(thread, top);
        else frames.delete(thread);
        return top;
    }
    const hooks = [
        [0x301d94, [0x44, 0x8b, 0x85, 0x58, 5, 0, 0], function () {
            const popup = current();
            if (!popup && !frames.size) return;
            const { rbp, rsi } = this.context;
            const outer = unwind(this.threadId, rbp);
            if (!popup || rsi.compare(popup.source) < 0 || rsi.compare(popup.end) >= 0) return;
            const invocation = { generation: popup.generation, frame: rbp, input: rsi, outer };
            frames.set(this.threadId, invocation);
            popup.observe(invocation);
        }],
        [0x304e0c, [0x48, 0x8b, 0x8d, 0x90, 3, 0, 0], function () {
            if (frames.size) unwind(this.threadId, this.context.rbp);
        }],
        // The advance at 3e7556 can be followed by a synchronous relayout.
        // 48dbc0 clears activity and 48e580 restores it before 3e75f8.
        [0x3e758c, [0x48, 0x81, 0xc2, 0x68, 0x9b, 0x20, 0], function () {
            current()?.relayout(this.context, this.threadId, true);
        }],
        [0x3e75f8, [0x83, 0x8f, 0xe8, 0xf8, 0xff, 0xff, 0x10], function () {
            current()?.relayout(this.context, this.threadId, false);
        }],
    ];
    const installed = [];
    try {
        for (const [rva, bytes] of hooks) {
            const code = new Uint8Array(image.base.add(rva).readByteArray(bytes.length));
            if (!bytes.every((byte, i) => byte === code[i])) return null;
        }
        for (const [rva, , hook] of hooks) installed.push(Interceptor.attach(image.base.add(rva), hook));
    } catch (_) {
        for (const listener of installed) listener.detach();
        return null; // Keep ordinary capture and the original #41 guard.
    }
    listeners.push(...installed);
    return (thread, frame) => {
        const top = frames.get(thread);
        return top?.frame.equals(frame) ? top : null;
    };
}

function popupPages(pages, { r8: source, rdi: owner }, dismissal, retire) {
    if (!pages[0].start.equals(source)) return null;
    const entries = new Map();
    const inputs = new Map([[0, 0]]);
    let bytes;
    try {
        if (!dismissal.retainsType(owner) || !owner.add(0x7b8).readPointer().equals(source)) return null;
        let previous = pages[0];
        for (const page of pages.slice(1)) {
            if (!previous.end.add(2).equals(page.start) || previous.end.readU8() !== 2 ||
                page.start.sub(1).readU8() !== 3 || page.end.readU8() !== 2) break;
            const separator = page.start.sub(source).toInt32() - 1;
            entries.set(page, separator);
            inputs.set(separator, separator);
            inputs.set(separator + 1, separator);
            previous = page;
        }
        if (!entries.size) return null;
        bytes = new Uint8Array(source.readByteArray(previous.end.sub(source).toInt32() + 1));
    } catch (_) {
        return null;
    }

    let active = false;
    let layout = null;
    let displayed = 0;
    let advanced = 0;
    let heldThrough = 0;
    let timer;
    const popup = { owner, source, end: source.add(bytes.length), generation: {}, id: null,
        defer, observe, current, published, invalidated, relayout, close, stop };

    function state(verifyBytes = true) {
        try {
            if (!dismissal.retainsType(owner) || !owner.add(0x7b8).readPointer().equals(source)) return null;
            const flags = owner.add(0xb0).readU32() & 5;
            const offset = owner.add(0x7c8).readU64().toNumber();
            const entry = inputs.get(offset);
            if (entry === undefined || entry < advanced || (flags & 4) ||
                (active && !flags && !layout) || (layout && layout.offset !== offset)) return null;
            if (verifyBytes) {
                const current = new Uint8Array(source.readByteArray(bytes.length));
                if (!bytes.every((byte, i) => byte === current[i])) return null;
            }
            active ||= flags === 1;
            advanced = entry;
            return { entry, offset, active: flags === 1 };
        } catch (_) {
            return null;
        }
    }

    function parser(frame, input) {
        let saved;
        try { saved = dismissal.textboxObject(frame, true); } catch (_) { /* No guarded draw. */ }
        if (saved && !saved.equals(owner)) return { conflict: true };
        try {
            if (frame.add(0x558).readS32() !== 3) return null;
            if (!frame.add(0x4b0).readPointer().equals(source) || !frame.add(0x528).readPointer().equals(owner)) {
                return { conflict: true };
            }
            if (!input || !frame.add(0x510).readPointer().equals(owner.add(0x7c8))) return null;
            // The mutable offset can advance before this walk reaches the
            // separator. Require agreement with it only on genuine release.
            const offset = input.sub(source).toInt32();
            if (!inputs.has(offset)) return null;
            const traversal = frame.add(0x4f8).readU8();
            const update = frame.add(0x500).readU8();
            if (traversal === 1 && update === 0) return { route: "layout", offset };
            if (traversal !== 0) return null;
            if (update === 1) {
                const base = Process.mainModule.base;
                if (!frame.add(0x518).readPointer().equals(owner.add(0x7c0)) ||
                    !frame.add(0x6a8).readPointer().equals(base.add(0x30128a)) ||
                    !frame.add(0x848).readPointer().equals(base.add(0x49428f))) return null;
                return { route: "update", offset };
            }
            // Frida's sampling listener can rewrite the immediate return.
            // Use both body/draw returns and the saved owner, as for identity.
            return update === 0 && saved ? { route: "draw", offset } : null;
        } catch (_) {
            return null;
        }
    }

    function observe(invocation) {
        const path = parser(invocation.frame, invocation.input);
        if (heldThrough) {
            if (path?.conflict || !state(false)) return close("textbox-binding-lost");
        } else if (path?.route === "layout" && !state(false)) return;
        invocation.path = path;
    }

    // Check the first cursor of a current parser even on an already-sent
    // predecessor. Restoring the same pointers cannot undo an observed loss.
    function current({ rbp, rsi }, invocation) {
        if (!heldThrough || invocation?.checked) return true;
        if (invocation) invocation.checked = true;
        else if (rsi.compare(source) < 0 || rsi.compare(popup.end) >= 0 ||
            !inputs.has(rsi.sub(source).toInt32())) return true;
        if (!parser(rbp)?.conflict && state()) return true;
        close("textbox-binding-lost");
        return false;
    }

    function defer(page, cursor, invocation) {
        const separator = entries.get(page);
        if (!separator) return false;
        // A contiguous walk to page three also crossed page two. Bypassing
        // any outstanding page requires the same proof as entering it.
        const pending = heldThrough > displayed;
        if (pending && !cursor.equals(page.start)) return true;
        const start = invocation?.path;
        const walking = start?.route === "layout" && start.offset < separator;
        if (!pending && !walking) return false;
        const path = invocation && parser(invocation.frame, invocation.input);
        const now = state();
        if (!now || path?.conflict) {
            if (!heldThrough) return false;
            close("textbox-binding-lost");
            return true;
        }
        if (walking) {
            heldThrough = Math.max(heldThrough, separator);
            return true;
        }
        return !now.active || layout !== null || !path || path.route === "layout" ||
            path.route !== start?.route || now.offset !== path.offset || now.entry !== separator;
    }

    function published(page, id) {
        const entry = entries.get(page);
        if (page !== pages[0] && !entry) return heldThrough ? close("page-replaced") : stop();
        stop();
        popup.id = id;
        displayed = entry ?? 0;
        if (heldThrough) {
            // An actual forward skip does not enter the skipped pages.
            for (const [prior, candidate] of entries) {
                if (candidate >= displayed) break;
                prior.sent = true;
            }
        }
    }

    function stop() {
        if (timer !== undefined) clearInterval(timer);
        timer = undefined;
        popup.id = null;
    }

    function close(reason) {
        const id = popup.id;
        stop();
        for (const page of entries.keys()) page.sent = true;
        popup.generation = null;
        heldThrough = 0;
        if (id !== null) retire(id, reason);
    }

    function invalidated(id, reason) {
        if (popup.id !== id) return reason;
        popup.id = null;
        if (!heldThrough || reason === "page-replaced") return reason;
        // A 75 ms binding poll can run after the input write but before the
        // first new display cursor. Retire the old work immediately. Only the
        // verified forward handoff remains eligible, with no sampling running.
        if (reason === "textbox-binding-lost" && state()?.entry > displayed) {
            const watch = setInterval(() => {
                if (timer === watch && !state()) close("textbox-binding-lost");
            }, 75);
            timer = watch;
            return "page-replaced";
        }
        close(reason);
        return reason;
    }

    function relayout({ rbp, rdi, rsp }, thread, start) {
        if (!heldThrough || !owner.equals(rbp) || !owner.add(0x7c8).equals(rdi)) return;
        if (start) {
            const now = state();
            if (!now) return close("textbox-binding-lost");
            if (!layout && now.active && now.entry > displayed) layout = { thread, rsp, offset: now.offset };
        } else if (layout?.thread === thread && layout.rsp.equals(rsp)) {
            const now = state();
            layout = null;
            if (!now?.active) close("textbox-binding-lost");
        }
    }

    return popup;
}

function takeDisplayedPage(pages, address, continuation, frame, popup, invocation) {
    for (const page of pages) {
        if (!page.sent && address.compare(page.start) >= 0 && address.compare(page.end) < 0) {
            if (page.system?.reading && layoutWalk(frame, page.system.source, false)) return null;
            if (pages[0].sent && popup?.defer(page, address, invocation)) return null;
            if (page === continuation?.page && pages[0].sent && deferContinuation(continuation, frame)) return null;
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

function installTextboxDismissal(image, invalidate) {
    const vtable = image.base.add(0x814de8);
    const retainsType = object => !object.isNull() && object.readPointer().equals(vtable);
    const sites = [
        { rva: 0x489239, bytes: [0x89, 0x83, 0xb0, 0, 0, 0], reason: "native-close",
            writesState: context => (context.rax.toInt32() & 4) !== 0 },
        { rva: 0x48a2a0, bytes: [0x89, 0xbb, 0xb0, 0, 0, 0], reason: "native-reset",
            writesState: context => context.rdi.toInt32() === 0 },
    ];
    const parserCaller = image.base.add(0x3019c5);
    const bodyCaller = image.base.add(0x48ca09);
    const drawCaller = image.base.add(0x48a7ac);
    for (const site of sites) {
        const bytes = new Uint8Array(image.base.add(site.rva).readByteArray(site.bytes.length));
        if (!site.bytes.every((byte, index) => bytes[index] === byte)) {
            throw new Error("textbox lifecycle site mismatch");
        }
    }
    const listeners = [];
    try {
        for (const site of sites) {
            listeners.push(Interceptor.attach(image.base.add(site.rva), function () {
                const context = this.context;
                if (site.writesState(context)) invalidate(context.rbx, site.reason, retainsType,
                    site.reason === "native-close" ? context.rax.toInt32() : context.rdi.toInt32());
            }));
        }
    } catch (error) {
        for (const listener of listeners) listener.detach();
        throw error;
    }

    function matchesTextbox(object, page, cursor = null) {
        if (!retainsType(object)) return false;
        const flags = object.add(0xb0).readU32();
        if ((flags & 5) !== 1) return false;
        let source = object.add(0x7b8).readPointer();
        // A different external source and offset can sum to the same cursor.
        const entry = page.preparedEntry;
        if (entry?.popupSource && (!source.equals(entry.popupSource) ||
            (entry.popupOwner && !entry.popupOwner.equals(object)))) return false;
        if (source.isNull()) source = object.add(0x178);
        const offset = object.add(0x7c8).readU64().toNumber();
        if (!Number.isInteger(offset) || offset < 0 || offset >= 4096) return false;
        const start = source.add(offset);
        if (cursor !== null) return start.equals(cursor);
        return page.preparedEntry
            ? start.equals(page.boundCursor ?? page.preparedEntry.cursor)
            : start.compare(page.start) >= 0 && start.compare(page.end) < 0;
    }

    function textboxObject(frame, parserQualified) {
        // The display parser saves the body renderer's RBX at entry.
        // Verify all three returns before reading any object fields.
        // Frida can replace the parser's stack return when onLeave is installed.
        if ((!parserQualified && !frame.add(0x488).readPointer().equals(parserCaller)) ||
            !frame.add(0x588).readPointer().equals(bodyCaller) ||
            !frame.add(0x6b8).readPointer().equals(drawCaller)) return null;
        return frame.add(0x478).readPointer();
    }

    return {
        matchesTextbox,
        textboxObject,
        retainsType,
        textbox(context, page, parserQualified, cursor = null) {
            const object = textboxObject(context.rbp, parserQualified);
            return object && matchesTextbox(object, page, cursor) ? object : null;
        },
        detach() {
            for (const listener of listeners) listener.detach();
        },
    };
}

// Battle descriptions share a plain LF/NUL renderer with the Battle Notebook.
// Each surface owns its selection, lifetime, guards and short-lived listeners.
function createDescriptionObserver(image, captureTime, {
    type, binding, pointers, lookup, parserDistance, height, pitch, shadow,
}) {
    if (!captureTime()) throw new Error(type + " clock unavailable");
    let current = null;
    let serial = 0;
    let sample = null;
    let sites;
    try {
        if (lookup) sites = nativeFlushSites(image, nativeRunSites(image));
    } catch (_) {
        // The selected source and lifetime can still support bound OCR.
    }

    function emit(occurrenceId, state, fields) {
        send({ type, game: "sen3", occurrenceId, state, ...fields });
    }

    function stopSample() {
        const frame = sample;
        sample = null;
        if (!frame) return;
        clearTimeout(frame.timer);
        for (const listener of frame.listeners) listener.detach();
    }

    function retire(reason) {
        const previous = current;
        current = null;
        stopSample();
        if (previous) emit(previous.id, "invalidated", { reason });
    }

    function unchanged(next) {
        if (!next || !current || current.origin.x !== next.origin.x || current.origin.y !== next.origin.y ||
            current.name !== next.name || current.variant !== next.variant ||
            !pointers.every(field => current[field].equals(next[field]))) return false;
        const bytes = new Uint8Array(next.cursor.readByteArray(current.bytes.length));
        return current.bytes.every((byte, index) => bytes[index] === byte);
    }

    function wrapper(frame, { rsp, rbp, r9 }) {
        if (frame.wrapper || frame.runs.length >= current.lines.length ||
            !rsp.readPointer().equals(sites.wrapperCaller) || !rbp.equals(rsp.add(0x108)) ||
            !r9.equals(frame.base.add(0x190))) return stopSample();
        frame.wrapper = rsp;
    }

    function drawRun(frame, c) {
        const { base, offset, runs } = frame;
        const { origin, lines, cursor, bytes } = current;
        if (!frame.wrapper) return stopSample();
        const y = origin.y + pitch * runs.length;
        const isShadow = shadow && !frame.shadow;
        if (isShadow) {
            if (!shadow(c, sites, origin.x, y)) return stopSample();
        } else if (!hasNativeRunCallers(c, sites) || c.rbp.add(0x188).readFloat() !== 1 ||
            c.rbp.add(0x198).readFloat() !== 1) return stopSample();
        if (!base.readPointer().equals(cursor) ||
            base.sub(0x80).readS32() !== 3 || base.sub(0x78).readU8() !== 1 ||
            base.sub(0x24).readFloat() !== origin.x || base.sub(0x64).readFloat() !== origin.y) return stopSample();
        const flush = nativeFlush(c, base, current, sites);
        const end = offset + flush.bytes.length;
        const terminal = runs.length === lines.length - 1;
        const text = lines[runs.length];
        if (!frame.wrapper.equals(flush.wrapperStack) || flush.end !== end || flush.terminal !== terminal ||
            bytes[end] !== (terminal ? 0 : 10) || !flush.bytes.every((v, i) => bytes[offset + i] === v) ||
            c.rdi.readUtf8String(flush.bytes.length) !== text) return stopSample();
        if (isShadow) {
            frame.shadow = true;
            return;
        }
        const run = readNativeRun(c, text, true, 0, true);
        if (run.x !== origin.x || run.y !== y || run.height !== height) return stopSample();
        frame.shadow = false;
        runs.push(run);
        frame.offset = end + 1;
        frame.wrapper = null;
    }

    function startSample(rsp, threadId) {
        if (!sites || new Set(current.lines).size !== current.lines.length) return;
        // Limit the shared renderer listeners to this one synchronous call.
        // A lost return can also be cleaned up by the pass exit or watchdog.
        const frame = { base: rsp.sub(parserDistance), offset: 0, runs: [], listeners: [] };
        sample = frame;
        function watch(address, callback) {
            frame.listeners.push(Interceptor.attach(address, function () {
                if (sample !== frame || this.threadId !== threadId) return;
                try {
                    callback(frame, this.context);
                } catch (_) {
                    stopSample();
                }
            }));
        }
        try {
            frame.timer = setTimeout(() => { if (sample === frame) stopSample(); }, 400);
            watch(sites.wrapper, wrapper);
            watch(sites.draw, drawRun);
            Interceptor.flush();
        } catch (_) {
            stopSample();
        }
    }

    function draw(c, threadId) {
        const next = binding(c, c.rcx, c.r9, threadId);
        if (!next) return retire("binding-lost");
        if (unchanged(next)) {
            current.drawn = true;
            return;
        }
        retire("replaced");
        const { cursor, origin } = next;
        let length = 0;
        while (length < BUFFER_LIMIT && cursor.add(length).readU8() !== 0) length++;
        if (!length || length === BUFFER_LIMIT) return;
        const bytes = new Uint8Array(cursor.readByteArray(length + 1));
        const text = cursor.readUtf8String(length);
        const lines = text.split("\n");
        if (/[#\\\x00-\x09\x0b-\x1f\x7f-\x9f]/.test(text) || lines.some(line => !line.trim())) return;
        const capturedNs = captureTime();
        if (!capturedNs) return;
        current = { ...next, bytes, lines, id: ++serial, drawn: true, first: { rsp: c.rsp, threadId } };
        emit(current.id, "pending", { capturedNs, text, origin, ...(next.identity ? { identity: next.identity } : {}) });
        startSample(c.rsp, threadId);
    }

    function afterDraw(c, threadId) {
        const first = current?.first;
        if (!first || first.threadId !== threadId) return;
        current.first = null;
        const frame = sample;
        stopSample();
        if (!first.rsp.equals(c.rsp) || !unchanged(binding(c, current.app, current.cursor, threadId))) {
            return retire("binding-lost");
        }
        if (frame && !frame.wrapper && frame.runs.length === current.lines.length &&
            frame.offset === current.bytes.length) {
            emit(current.id, "sampled", { runs: frame.runs });
        }
    }

    function finishPass() {
        if (!current) return;
        stopSample();
        if (!current.drawn) return retire("not-drawn");
        current.first = null;
        current.drawn = false;
    }

    function observe(callback) {
        return function () {
            try {
                callback(this.context, this.threadId);
            } catch (_) {
                retire("binding-lost");
            }
        };
    }

    function install(hooks) {
        const listeners = [];
        try {
            for (const [rva, signature, callback] of hooks) {
                const address = image.base.add(rva);
                const expected = signature.split(" ").map(v => parseInt(v, 16));
                const actual = new Uint8Array(address.readByteArray(expected.length));
                if (!expected.every((v, i) => actual[i] === v)) throw new Error(type + " site mismatch");
                listeners.push(Interceptor.attach(address, typeof callback === "function" ? observe(callback) : {
                    onEnter: observe(callback.onEnter), onLeave: observe(callback.onLeave),
                }));
            }
            Interceptor.flush();
        } catch (error) {
            for (const listener of listeners) listener.detach();
            throw error;
        }
    }
    return { draw, afterDraw, finishPass, install, retire, selected: () => current };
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
    let continuation = null;
    let popup = null;
    let popupFrame = null;
    let pageId = 0;
    let preparedIdentity = null;
    let pendingIdentity = null;
    let displayedIdentity = null;
    let dismissal;
    let dismissalError;
    let positioning;
    function invalidatePage(id, reason, retiredNs) {
        if (popup) reason = popup.invalidated(id, reason);
        // A displayed continuation can still use its original command. A
        // retired system window cannot lend that command to a later display.
        if (id === pageId && preparedIdentity?.system && reason !== "page-replaced") preparedIdentity = null;
        if (pendingIdentity?.id === id) pendingIdentity = null;
        if (displayedIdentity?.id === id) displayedIdentity = null;
        send({ type: "page-invalidated", pageId: id, reason,
            ...(retiredNs === undefined ? {} : { retiredNs }) });
    }
    function retirePopup(id, reason) {
        if (pageId !== id) return;
        if (positioning) positioning.clear(reason);
        else invalidatePage(id, reason);
    }
    try {
        dismissal = installTextboxDismissal(image, (object, reason, retainsType, nextFlags) => {
            if (continuation?.deferred && continuation.owner.equals(object)) continuation.page.sent = true;
            if (popup?.owner.equals(object) && pages[0].sent) popup.close(reason);
            positioning?.dismiss(object, reason, retainsType, nextFlags);
            if (!preparedIdentity?.system && preparedIdentity?.textbox?.equals(object)) {
                preparedIdentity = null;
                pendingIdentity = null;
            }
            if (displayedIdentity?.textbox.equals(object)) invalidatePage(displayedIdentity.id, reason);
        });
    } catch (error) {
        dismissalError = error.message;
    }
    positioning = typeof createActiveSampler === "function"
        ? createActiveSampler(image, dismissal, dismissalError, invalidatePage) : null;
    const identity = typeof createScriptIdentity === "function"
        ? createScriptIdentity(image, prepare, systemPrepare, display, dismissal) : null;
    const specimens = positioning?.specimens;
    function collectPages() {
        continuation = null;
        popup?.stop();
        popup = null;
        positioning?.clear();
        if (displayedIdentity) invalidatePage(displayedIdentity.id, "preparation-replaced");
        preparedIdentity = null;
        pendingIdentity = null;
        const preparation = specimens?.prepare(this.context.r8, this.context.rip, this.threadId);
        const system = this.context.rip?.equals(image.base.add(0x3d96e1)) &&
            this.context.rip.equals(systemPrepare);
        const trace = preparation ?? (identity || system ? {} : null);
        const popupSite = this.context.rip?.equals(prepare) &&
            prepare.equals(image.base.add(0x3e0408)) && display.equals(image.base.add(0x301e76));
        pages = [];
        let failure = null;
        try {
            const item = system && display.equals(image.base.add(0x301e76)) &&
                this.context.r8.readU8() === 0x0c && this.context.r8.add(1).readU8() === 0x10;
            pages = item ? [prepareItemNotice(this.context, image, trace)] :
                decodePages(this.context.r8, typeof SHIZURU_NATIVE_SHADOW !== "undefined" && SHIZURU_NATIVE_SHADOW,
                    trace, Boolean(positioning && popupSite));
            // ChrTalk supplies its popup in RDI. A later window can point at
            // the very same operand, so a fresh typed draw alone is insufficient.
            if (pages.some(page => page.preparedEntry?.popupSource)) {
                const { rdi, r8 } = this.context;
                let verified = false;
                try {
                    verified = dismissal?.retainsType(rdi) && rdi.add(0x7b8).readPointer().equals(r8);
                } catch (_) { /* A fresh typed lookup binding can still qualify. */ }
                for (const { preparedEntry } of pages) {
                    if (!preparedEntry?.popupSource) continue;
                    if (rdi && !rdi.isNull()) preparedEntry.popupOwner = rdi;
                    preparedEntry.popupVerified = verified;
                }
            }
            if (system && positioning && !item) {
                for (const page of pages) prepareSystemColor(page, this.context.r8, this.context.rdi, image);
                if (display.equals(image.base.add(0x301e76))) {
                    prepareSystemReading(pages, this.context.r8, this.context.rdi, image, trace.frontier);
                }
            } else if (pages.length > 1 && popupSite) {
                continuation = popupContinuation(pages, this.context, dismissal);
                if (popupFrame) popup = popupPages(pages, this.context, dismissal, retirePopup);
            }
        } catch (error) {
            failure = error.message;
            send({ type: "decode-error", detail: failure });
        } finally {
            specimens?.decoded(preparation, pages, failure);
        }
        if (identity && pages.length) {
            preparedIdentity = identity.collect(this.context, trace.frontier, pages.find(page => page.system)?.system);
        }
    }

    function verifySystemIdentity(id, page, object) {
        if (id !== pageId || !preparedIdentity?.system) return;
        const evidence = identity.systemBound(preparedIdentity, page, object);
        send({ type: "script-identity", game: "sen3", pageId: id, scriptEvidence: evidence });
    }

    function verifyPendingIdentity(context, invocation) {
        if (!pendingIdentity) return;
        const { id, page } = pendingIdentity;
        const cursor = context.rsi;
        // Retry on page entry only. Most cursor visits are individual glyphs.
        if (!cursor.equals(page.start) &&
            (page.sourceSpan.separator === null || !cursor.equals(page.start.sub(1)))) return;
        if (invocation?.path?.route === "layout") return;
        let evidence = identity.displayed(preparedIdentity, page, context);
        if (evidence.status === "awaiting-textbox") {
            if (++pendingIdentity.attempts < 16) return;
            evidence = { status: "display-unverified" };
        }
        pendingIdentity = null;
        if (!evidence.status) displayedIdentity = { id, textbox: preparedIdentity.textbox };
        send({ type: "script-identity", game: "sen3", pageId: id, scriptEvidence: evidence });
    }

    const listeners = [];
    try {
        if (dismissal && image.base.add(0x3e0408).equals(prepare) && image.base.add(0x301e76).equals(display)) {
            popupFrame = watchPopupParsers(image, () => popup?.generation ? popup : null, listeners);
        }
        listeners.push(Interceptor.attach(prepare, collectPages));
        listeners.push(Interceptor.attach(systemPrepare, collectPages));
        listeners.push(Interceptor.attach(display, function () {
            const cursor = this.context.rsi;
            const invocation = popupFrame?.(this.threadId, this.context.rbp);
            if (invocation && invocation.generation !== popup?.generation) return;
            if (popup && !popup.current(this.context, invocation)) return;
            positioning?.observeCursor(this.threadId, this.context);
            const page = takeDisplayedPage(pages, cursor, continuation, this.context.rbp, popup, invocation);
            if (page !== null) {
                if (page.system) page.system.displayError = systemDisplayError(page, this.context, dismissal);
                if (page.system?.reading === "item-notice") {
                    let resolved = false;
                    try {
                        resolved = !page.system.displayError && resolveItemNotice(page, this.context.rbp, image);
                    } catch (_) { /* A missing or unreadable name withholds the entire occurrence. */ }
                    if (!resolved) {
                        send({ type: "decode-error", detail: "unverified item notice at display" });
                        specimens?.cursor(this.threadId, this.context);
                        return;
                    }
                }
                positioning?.replaceShadow();
                const id = ++pageId;
                popup?.published(page, id);
                const capturedNs = positioning?.captureTime();
                const scriptEvidence = identity?.displayed(preparedIdentity, page, this.context);
                const pending = scriptEvidence?.status === "awaiting-textbox";
                // System identity can only be completed by a fresh typed parser
                // binding. Generic display retries lack that lifetime evidence.
                pendingIdentity = pending && !page.system ? { id, page, attempts: 0 } : null;
                displayedIdentity = scriptEvidence && !scriptEvidence.status
                    ? { id, textbox: preparedIdentity.textbox } : null;
                send({ type: "dialogue", game: "sen3", text: page.text, pageId: id,
                    ...(page.system?.reading ? { systemReading: page.system.reading } : {}),
                    ...(page.preparedEntry?.measuredBody?.emptyPrefixScratch || page.preparedEntry?.notice ? {
                        nativePlan: page.preparedEntry.presentation,
                        voiceEntry: page.preparedEntry.voiceEntry,
                    } : {}),
                    ...(capturedNs === undefined ? {} : { capturedNs }),
                    ...(scriptEvidence === undefined ? {} : { scriptEvidence }) });
                specimens?.display(id, page, this.context, capturedNs, this.threadId);
                positioning?.showPage(id, page, this.context, pending && page.system ? verifySystemIdentity : null);
            } else verifyPendingIdentity(this.context, invocation);
            specimens?.cursor(this.threadId, this.context);
        }));
        Interceptor.flush();
    } catch (error) {
        positioning?.detach();
        dismissal?.detach();
        for (const listener of listeners) listener.detach();
        throw error;
    }
    // Each optional observer rolls back its own listeners. Keep independent
    // readiness reports behind the ordinary capture acknowledgement.
    const observers = [];
    function optional(type, install, ...args) {
        if (!install) return;
        let result, state = "ready";
        try {
            result = install(image, positioning.captureTime, ...args);
        } catch (_) {
            state = "unavailable";
        }
        observers.push({ type, game: "sen3", state });
        return result;
    }
    optional("active-voice-hook", typeof installActiveVoice === "function" && installActiveVoice);
    const onPass = optional("notebook-hook", typeof installNotebook === "function" && installNotebook);
    optional("battle-hook", typeof installBattle === "function" && installBattle);
    const bookPass = optional("book-hook", typeof installBook === "function" && installBook);
    optional("profile-hook", typeof installProfile === "function" && installProfile);
    optional("quest-hook", typeof installQuest === "function" && installQuest, onPass);
    optional("vm-hook", typeof installVm === "function" && installVm, bookPass);
    send({ type: "ready" });
    for (const report of observers) send(report);
    if (typeof SHIZURU_MOUSE_EVENT !== "undefined") {
        try {
            installMouseRecenter(image, SHIZURU_MOUSE_EVENT);
            send({ type: "mouse-lookup", state: "ready" });
        } catch (error) {
            send({ type: "mouse-lookup", state: "unavailable", reason: error.message });
        }
    }
}

if (typeof module !== "undefined" && module.exports) {
    module.exports = { decodePages, takeDisplayedPage, findHook };
} else {
    installHooks();
}
