// Offline only. Read a private observation and print numerical evidence without dialogue or pointers.
const { readFileSync } = require("node:fs");
const { gunzipSync } = require("node:zlib");
const { pointer } = require("./offline-decoder.cjs");
const { decodePages } = require("../../../shizuru/engines/phyre/sen3/sen3.js");
const { sourceUnits, captureOrigins, bracketRanges } = require("./projection.js");

function float(bits) {
    const b = Buffer.alloc(4);
    b.writeUInt32LE(bits);
    return b.readFloatLE();
}

function replayFrame(f, imageBase, preparation) {
    const raw = f.entryBytes ?? f.pageBytes;
    if (raw === undefined) return { caller: f.caller, observedDispatches: f.dispatch.length, sourceMissing: true };
    const bytes = Buffer.from(raw, "latin1");
    const last = f.dispatch.at(-1);
    const reached = f.dispatch.some(d => d.offset === bytes.length - 1 && [0, 2].includes(d.lead));
    let captured, units, origins, decoderError;
    try {
        const pages = decodePages(pointer(Buffer.concat([bytes, Buffer.from([0])])));
        if (pages.length === 1) captured = [...pages[0].text];
    } catch { decoderError = true; }
    try {
        units = sourceUnits(raw);
        if (captured) origins = captureOrigins(units, captured);
    } catch { /* source outside the model */ }
    const events = [...f.dispatch.map(d => ({ dispatch: d, seq: d.seq })), ...f.draws].sort((a,b) => a.seq-b.seq);
    const byByte = new Map((origins ?? []).flatMap((u, i) => u ? [[u.start, i]] : []));
    const indices = [];
    const bracketIndices = [];
    let lower = 0, scratch = "", spans = [], pending;
    function reconcile(now) {
        if (!now) spans = [];
        else if (pending && now === scratch + pending.bytes) spans?.push(pending);
        else if (now !== scratch) spans = null;
        pending = null;
        scratch = now;
    }
    const draws = [];
    for (const e of events) {
        if (e.dispatch) {
            const d = e.dispatch;
            reconcile(d.scratch);
            const u = units?.find(u => u.start === d.offset);
            if (u && d.lead >= 32 && ![35,92].includes(d.lead)) {
                pending = { start: u.start, end: u.end, bytes: raw.slice(u.start, u.end) };
            }
            continue;
        }
        if (e.buffer !== "body" || !e.data?.glyphs || e.scratch === undefined) {
            draws.push({ buffer: e.buffer, completeOperands: false });
            continue;
        }
        reconcile(e.scratch);
        const d = e.data, m = d.metrics, g = d.glyphs;
        const chars = [...Buffer.from(d.bytes, "latin1").toString("utf8")];
        const keys = g.filter((v,i) => v.key === chars[i]?.codePointAt(0)).length;
        const advances = g.map(v => {
            if (!v.metricBytes) return null;
            const metric = Buffer.from(v.metricBytes, "latin1");
            const alternate = metric[10] & 1;
            const nominal = alternate ? (m.half < 0 ? m.fixed >> 1 : m.half) : m.fixed;
            return Math.max(metric.readInt16LE(), nominal) * float(m.heightBits) * float(m.stretchBits) / m.units;
        });
        const good = advances.every(a => Number.isFinite(a) && a > 0);
        const end = e.anchor?.range?.[1] ?? e.anchor?.end;
        const bracket = units && bracketRanges(units, chars.join(""), lower, end);
        if (bracket) lower = bracket.at(-1)[1];
        const trace = spans?.length === chars.length && scratch === d.bytes ? spans : null;
        if (trace) indices.push(...trace.map(s => byByte.get(s.start) ?? null));
        const bracketBytes = (bracket ?? []).flatMap(([a,b]) =>
            (units ?? []).filter(u => u.start >= a && u.end <= b).map(u => u.start));
        bracketIndices.push(...bracketBytes.map(offset => byByte.get(offset) ?? null));
        const sameSpans = trace && bracket ? bracketBytes.length === trace.length &&
            trace.every((s,i) => s.start === bracketBytes[i]) : null;
        const locals = e.parserLocals === undefined ? null : Buffer.from(e.parserLocals, "latin1");
        draws.push({ glyphs: g.length, keys, sentinel: d.sentinel, checkedBodyPointer:
            BigInt(d.reg.rdi) === BigInt(f.parserBase) + 0x190n,
            drawSite: (BigInt(d.reg.rip) - BigInt(imageBase)).toString(16),
            route: e.anchor?.route, origin: [float(m.xBits),float(m.yBits)], height: float(m.heightBits),
            width: good ? advances.reduce((a,b) => a+b,0) : null,
            traceGlyphs: trace?.length ?? 0, bracketAgrees: sameSpans,
            ...(locals ? { countAtDraw: locals.readInt32LE(0x30), flagAtDraw: locals[8] } : {}) });
    }
    const locals = f.dispatch.filter(d => d.parserLocals !== undefined);
    const states = locals.map(d => {
        const b = Buffer.from(d.parserLocals, "latin1");
        return { count: b.readInt32LE(0x30), flag: b[8], register: Number(BigInt.asIntN(32,BigInt(d.r11))) };
    });
    return { caller: f.caller, typedTextbox: Boolean(f.box),
        entryEqualsDispatch: f.firstCursor === undefined ? null : f.effectiveSource === f.firstCursor,
        sourceBytes: bytes.length, lines: captured?.join("").split("\n").map(line=>[...line].length),
        ...(preparation ? { matchesPreparedBytes: raw === preparation.entryBytes,
            matchesPreparedAddress: f.effectiveSource === preparation.entry,
            matchesPreparedText: captured?.join("") === preparation.text } : {}),
        decoderError, dispatches: f.dispatch.length, lastDispatchOffset: last?.offset, reachedDelimiter: last ? reached : null,
        entryEqualsExitBytes: f.pageBytes !== undefined ? f.pageBytes === raw : null,
        ...(states.length ? { countFirstLast: [states[0].count, states.at(-1).count],
            localAgreesWithR11: states.every(s => s.count === s.register), flags: [...new Set(states.map(s=>s.flag))] } : {}),
        indices, bracketIndices, draws };
}

const packet = JSON.parse(gunzipSync(readFileSync(process.argv[2])));
if (packet.schema !== "cs3-render-observation/1") throw new Error("Unsupported schema");
if (packet.imageSha256 !== "d9016f20dc5b7edee40c1e8128d8badc0103491296b343984d687e2317411f53") {
    throw new Error("Unqualified CS3 executable");
}
function replayWindow(window) {
    const groups = new Map();
    for (const f of window.invocations ?? []) {
        const key = JSON.stringify(replayFrame(f, window.imageBase, packet.preparation));
        groups.set(key,(groups.get(key) ?? 0) + 1);
    }
    return [...groups].map(([layout, count]) => ({ count, ...JSON.parse(layout) }));
}
console.log(JSON.stringify({ preparationRecorded: !!packet.preparation, outcome: packet.outcome, error: packet.error,
    foreground: [packet.gameForegroundBefore, packet.gameForegroundAfter],
    frames: replayWindow(packet.trace ?? packet), ...(packet.draws ? { drawOnly: replayWindow(packet.draws) } : {}) }, null, 2));
