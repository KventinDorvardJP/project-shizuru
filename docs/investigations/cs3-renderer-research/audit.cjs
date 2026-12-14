// Offline aggregate audit. Supply the Japanese install's data directory and full logs.
const { readFileSync, readdirSync } = require("node:fs");
const { join } = require("node:path");
const { createHash } = require("node:crypto");
const { decodePages } = require("../../../shizuru/engines/phyre/sen3/sen3.js");
const { auditOrigins, inspectRuby } = require("./audit-origins.cjs");
const { pointer, utf8 } = require("./offline-decoder.cjs");

const args = process.argv.slice(2);
const pageId = args[0] === "--page" ? Number(args.splice(0, 2)[1]) : null;
const [dataDir, ...logs] = args;
if (!dataDir || !logs.length) throw new Error("Expected CS3 data directory and original log paths");
if (pageId !== null && (!Number.isSafeInteger(pageId) || pageId <= 0 || logs.length !== 1)) {
    throw new Error("--page requires a positive page ID and one original session log");
}
const records = logs.flatMap(path => readFileSync(path, "utf8").trim().split(/\r?\n/).map(JSON.parse));
const failures = records.filter(row => row.type === "geometry-failure");
const byText = new Map(failures.map(row => [row.text, []]));

function increment(table, key) {
    table[key] = (table[key] ?? 0) + 1;
}

// A conditional static prediction of body characters, independent of decodePages.
// Only the simple command-enabled mode-3 branches traced in the report are modeled.
function predictedBody(raw, spans, first, runs) {
    if (raw.includes(Buffer.from([0xef, 0xbb, 0xbf]))) return null;
    let text = "";
    let runStart = 0;
    function flush(end) {
        if (spans.length > runStart) runs.push({ first: runStart, last: spans.length, end: first + end });
        runStart = spans.length;
    }
    for (let i = 0; i < raw.length;) {
        if (raw[i] === 0x11) {
            if (i + 5 > raw.length) return null;
            i += 5;
        } else if (raw[i] === 1) {
            flush(i);
            spans.push([first + i, first + i + 1]);
            runStart = spans.length;
            text += "\n";
            i++;
        } else if (raw[i] === 0x23) {
            const match = /^#[0-9]{0,6}[KkPWTCS]/.exec(raw.toString("latin1", i, i + 8));
            if (!match) return null;
            if (/[CS]$/.test(match[0])) flush(i);
            i += match[0].length;
        } else if (raw[i] < 0x20 || raw[i] === 0x5c) {
            return null;
        } else {
            const begin = i++;
            while (i < raw.length && raw[i] >= 0x20 && raw[i] !== 0x23 && raw[i] !== 0x5c) i++;
            const segment = utf8.decode(raw.subarray(begin, i));
            let offset = first + begin;
            for (const char of segment) {
                const end = offset + Buffer.byteLength(char);
                spans.push([offset, end]);
                offset = end;
            }
            text += segment;
        }
    }
    flush(raw.length);
    return text;
}

// A string-only alignment is unique iff earliest and latest possible embeddings agree.
function alignment(predicted, captured) {
    if (predicted === captured) return "equal";
    const needle = [...predicted];
    const haystack = [...captured];
    const first = [];
    let index = 0;
    for (const char of needle) {
        while (index < haystack.length && haystack[index] !== char) index++;
        if (index === haystack.length) return "no-embedding";
        first.push(index++);
    }
    index = haystack.length;
    for (let i = needle.length - 1; i >= 0; i--) {
        do { index--; } while (haystack[index] !== needle[i]);
        if (index !== first[i]) return "ambiguous-embedding";
    }
    return "unique-embedding-with-gaps";
}

// Conservative candidate boundaries. A matching script fragment is evidence about
// available records. Identical visible strings can belong to different occurrences.
const rubyTokens = new Map();
function scanPage(data, start, continuation, fileKey) {
    let voice = false;
    let otherControl = false;
    let hash = false;
    for (let i = start; i < data.length && i - start < 4093; i++) {
        const b = data[i];
        if (b === 2) {
            const bytes = Buffer.concat([data.subarray(start - Number(continuation), i + 1), Buffer.from([0])]);
            let pages;
            try {
                pages = decodePages(pointer(bytes));
            } catch {
                return;
            }
            if (pages.length !== 1) return;
            const [page] = pages;
            inspectRuby(bytes, page.text, fileKey, start - Number(continuation), rubyTokens, pointer);
            const matches = byText.get(page.text);
            if (!matches) return;
            const gate = page.geometryDetail ??
                (!page.ordinary && !page.preparedEntry ? "page uses controls outside the ordinary geometry path" : null);
            const family = [voice && "voice", otherControl && "other-binary", hash && "hash"]
                .filter(Boolean).join("+") || "plain";
            const spans = [];
            const runs = [];
            const predicted = predictedBody(data.subarray(start, i), spans, Number(continuation), runs);
            matches.push({ gate, family, predicted, bytes, spans, runs });
            return;
        }
        if (b === 0 || b === 3) return;
        if (b === 0x11) {
            voice = true;
            i += 4;
        } else if (b === 0x0e) {
            otherControl = true;
            i += 2;
        } else if (b === 0x23) hash = true;
        else if (b < 0x20 && b !== 1) otherControl = true;
    }
}

let files = 0;
const scriptDigest = createHash("sha256");
for (const group of ["scena", "talk"]) {
    const dir = join(dataDir, "scripts", group, "dat");
    for (const name of readdirSync(dir).filter(name => name.endsWith(".dat")).sort()) {
        const file = readFileSync(join(dir, name));
        scriptDigest.update(group + "/dat/" + name + "\0");
        scriptDigest.update(createHash("sha256").update(file).digest());
        files++;
        const fileKey = group + "/" + name;
        for (let i = 0; i + 7 < file.length; i++) {
            if (file[i] === 2 && file[i + 1] === 3) scanPage(file, i + 2, true, fileKey);
            else if (file[i] === 0x22 && file.readUInt16LE(i + 1) === 0xffff) scanPage(file, i + 3, false, fileKey);
            else if (file[i] === 0x24 && file.readUInt32LE(i + 3) === 0) scanPage(file, i + 7, false, fileKey);
        }
    }
}

const matchCounts = {};
const families = {};
const projections = {};
for (const row of failures) {
    const matches = byText.get(row.text).filter(candidate => candidate.gate === row.detail);
    increment(matchCounts, matches.length === 0 ? "none" : matches.length === 1 ? "single" : "multiple");
    const options = [...new Set(matches.map(m => m.family))];
    increment(families, options.length > 1 ? "ambiguous" : options[0] ?? "unmatched");
    const bodies = new Set(matches.map(m => m.predicted));
    if (matches.length && !bodies.has(null) && bodies.size === 1) {
        increment(projections, alignment([...bodies][0], row.text));
    } else increment(projections, "outside-subset");
}

const font = readFileSync(join(dataDir, "fonts", "font_48.itf"));
const fontSha256 = createHash("sha256").update(font).digest("hex");
if (fontSha256 !== "7f9d03f9d93b385fbf4085d6d062b9786b0280a2819add4250277c7d5b4ae881") {
    throw new Error("Unqualified font_48.itf");
}
const slots = font.readUInt32LE(8);
function fontId(key) {
    let node = 1;
    while (node <= slots) {
        const value = font.readUInt32LE(0x40 + 8 * (node - 1));
        if (value === key) return node - 1;
        node = node * 2 + Number(key > value);
    }
    return null;
}
let indexed = 0;
for (let i = 0; i < slots; i++) {
    const key = font.readUInt32LE(0x40 + 8 * i);
    const metrics = font.readUInt32LE(0x44 + 8 * i);
    if (!metrics) continue;
    if (fontId(key) !== i || metrics < 0x40 + 8 * slots || metrics + 11 > font.length) {
        throw new Error("Font table failed round trip or metric bounds check");
    }
    indexed++;
}
const keys = new Set();
let codePoints = 0;
let absent = 0;
for (const row of failures) {
    for (const char of row.text) {
        if (char === "\n") continue;
        const key = char.codePointAt(0);
        keys.add(key);
        codePoints++;
        if (fontId(key) === null) absent++;
    }
}
const ruby = { tokens: rubyTokens.size, inCapture: 0, adjacent: 0, widthMatchedBase: 0,
    scalarChecks: 0, bodyOnly: 0, potentiallyAmbiguous: 0 };
const rubyMasking = { projectable: 0, embeddingPreserved: 0, tokensWithGain: 0,
    ambiguousBefore: 0, resolved: 0, confirmed: 0, contradicted: 0, indeterminate: 0 };
for (const record of rubyTokens.values()) {
    for (const key of ["inCapture", "adjacent", "scalarChecks", "bodyOnly", "potentiallyAmbiguous"]) {
        ruby[key] += Number(record[key]);
    }
    if (record.baseCheck) {
        let width = 0;
        for (const c of record.baseCheck.payload) {
            const id = fontId(c.codePointAt(0));
            if (id === null) { width = NaN; break; }
            const metric = font.readUInt32LE(0x44 + 8 * id);
            width += c.codePointAt(0) < 128 || (font[metric + 10] & 1) ? 1 : 2;
        }
        if (width === record.baseCheck.units) ruby.widthMatchedBase++;
    }
    if (record.masking) {
        rubyMasking.projectable++;
        rubyMasking.embeddingPreserved += Number(record.masking.embedding);
        rubyMasking.tokensWithGain += Number(record.masking.resolved > 0);
        for (const key of ["ambiguousBefore", "resolved", "confirmed", "contradicted", "indeterminate"]) {
            rubyMasking[key] += record.masking[key];
        }
    }
}
const { timing, describePage } = require("./log-evidence.cjs");
const selected = failures.filter(row => row.page_id === pageId);
if (pageId !== null && selected.length !== 1) throw new Error("Expected one failure for the selected ID");
console.log(JSON.stringify({ files, scriptsSha256: scriptDigest.digest("hex"),
    occurrences: failures.length, matchCounts, families, projections,
    fontSha256, slots, indexed, codePoints, distinctKeys: keys.size, absent,
    origins: auditOrigins(failures, byText, pointer), ruby, rubyMasking, failureTiming: timing(records, failures),
    ...(selected.length ? { selectedPage: describePage(records, selected[0], byText) } : {}) }, null, 2));
