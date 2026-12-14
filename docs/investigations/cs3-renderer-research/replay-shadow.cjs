// Offline adapter for private issue #10 packets. Prints counts and metrics only.
const { readFileSync } = require("node:fs");
const { performance } = require("node:perf_hooks");
const { gunzipSync } = require("node:zlib");
const { shadowPlan, finishShadowInvocation } = require("../../../shizuru/engines/phyre/sen3/sen3_shadow.js");
const { decodePages } = require("../../../shizuru/engines/phyre/sen3/sen3.js");
const { pointer } = require("./offline-decoder.cjs");

function float(bits) {
    const buffer = Buffer.alloc(4);
    buffer.writeUInt32LE(bits);
    return buffer.readFloatLE();
}

function recordedDraw(draw, frame, imageBase) {
    const { anchor, data } = draw;
    const terminal = anchor?.route === "301fc2";
    if ((!terminal && anchor?.route !== "3021df") || !anchor.range || draw.buffer !== "body") {
        throw new Error("unqualified-flush-route");
    }
    if (!data || data.sentinel !== -1 || data.metrics.transform !== "0x0" || draw.scratch !== data.bytes ||
        BigInt(data.reg.rdi) !== BigInt(frame.parserBase) + 0x190n ||
        BigInt(data.reg.rip) !== BigInt(imageBase) + 0x29d8b6n) throw new Error("unqualified-draw");
    const bytes = Buffer.from(data.bytes, "latin1");
    const text = bytes.toString("utf8");
    const characters = Array.from(text);
    if (!Buffer.from(text, "utf8").equals(bytes) || data.length !== bytes.length ||
        data.glyphs.length !== characters.length) throw new Error("invalid-glyph-count");
    const metrics = data.metrics;
    const height = float(metrics.heightBits);
    const advances = data.glyphs.map(({ key, metricBytes }, index) => {
        if (key !== characters[index].codePointAt(0)) throw new Error("glyph-key-mismatch");
        if (!metricBytes) throw new Error("missing-glyph-metric");
        const record = Buffer.from(metricBytes, "latin1");
        const metric = record[10] & 1 ? (metrics.half < 0 ? metrics.fixed >> 1 : metrics.half) : metrics.fixed;
        return Math.max(record.readInt16LE(0), metric) * height * float(metrics.stretchBits) / metrics.units;
    });
    return { end: anchor.range[1], terminal, bytes, run: {
        text, x: float(metrics.xBits), y: float(metrics.yBits), height, advances,
    } };
}

function replay(frame, window, preparation, scenario) {
    if (frame.caller !== "3019c5" || frame.mode !== 3 || !frame.box || !frame.entryBytes) {
        throw new Error("outside-typed-invocation");
    }
    if (!frame.exit || (frame.pageBytes !== undefined && frame.pageBytes !== frame.entryBytes)) {
        throw new Error("invocation-retired");
    }
    if (!frame.draws.length) throw new Error("no-body-draw");
    const bound = preparation?.stillCurrentAtEnd && frame.effectiveSource === preparation.entry &&
        frame.entryBytes === preparation.entryBytes;
    if (scenario !== "held-shape" && !bound) throw new Error("no-current-preparation");
    const raw = Buffer.from(frame.entryBytes, "latin1");
    const captured = bound ? preparation.text : decodePages(pointer(Buffer.concat([raw, Buffer.from([0])])))[0].text;
    const plan = shadowPlan(raw, captured);
    const draws = frame.draws.map(draw => recordedDraw(draw, frame, window.imageBase));
    const recordedCommandEnabled = frame.dispatch.length > 0 &&
        frame.dispatch.every(dispatch => dispatch.commandFlag === 0);
    const commandFlag = recordedCommandEnabled || scenario === "assumed-command-state" ? 0 : undefined;
    // The archive has draw-time stack proof and dispatch flags in reference
    // passes. It predates independent wrapper counts and entry/exit flag reads.
    const evidence = { draws: draws.map(draw => ({ ...draw, commandFlag })),
        wrappers: draws.length, exited: true, current: true, commandFlag, exitCommandFlag: commandFlag };
    const cells = finishShadowInvocation(plan, evidence);
    return { plan, evidence, cells };
}

function increment(counts, key) {
    counts[key] = (counts[key] ?? 0) + 1;
}

const warm = [];
for (const [index, path] of process.argv.slice(2).entries()) {
    const packet = JSON.parse(gunzipSync(readFileSync(path)));
    if (packet.schema !== "cs3-render-observation/1" ||
        packet.imageSha256 !== "d9016f20dc5b7edee40c1e8128d8badc0103491296b343984d687e2317411f53") {
        throw new Error("unqualified-specimen");
    }
    const windows = packet.trace ? [packet.trace, packet.draws] : [packet];
    const scenarios = packet.preparation ? ["recorded-state", "assumed-command-state"] : ["held-shape"];
    const outcome = {};
    for (const scenario of scenarios) {
        const counts = {};
        let accepted;
        for (const window of windows) {
            for (const frame of window.invocations ?? []) {
                try {
                    accepted = replay(frame, window, packet.preparation, scenario);
                    increment(counts, "mapped");
                } catch (error) {
                    increment(counts, error.message);
                }
            }
        }
        outcome[scenario] = { counts, ...(accepted ? {
            cells: accepted.cells.length,
            firstIndex: accepted.cells[0].char_index,
            lastIndex: accepted.cells.at(-1).char_index,
            firstCell: accepted.cells[0],
            lastCell: accepted.cells.at(-1),
        } : {}) };
        if (accepted) warm.push(accepted);
    }
    console.log(JSON.stringify({ specimen: index + 1, prepared: Boolean(packet.preparation), outcome }));
}
if (warm.length) {
    for (let i = 0; i < 5000; i++) {
        const { plan, evidence } = warm[i % warm.length];
        finishShadowInvocation(plan, evidence);
    }
    const times = [];
    for (let sample = 0; sample < 7; sample++) {
        const start = performance.now();
        for (let i = 0; i < 20000; i++) {
            const { plan, evidence } = warm[i % warm.length];
            finishShadowInvocation(plan, evidence);
        }
        times.push((performance.now() - start) / 20);
    }
    times.sort((a, b) => a - b);
    console.log(JSON.stringify({ offline_median_microseconds_per_decision: times[3] }));
}
