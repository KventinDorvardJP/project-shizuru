// Evaluate only geometry inputs available at parser entry/exit and draw. The
// dispatch history stays hidden until the final independent-reference count.
const { readFileSync } = require("node:fs");
const { gunzipSync } = require("node:zlib");
const { sourceUnits } = require("./projection.js");
const { OverlayState } = require("../../../overlay/state.cjs");
const { LookupState } = require("../../../overlay/lookup-state.cjs");
const { DiagnosticLog } = require("../../../overlay/diagnostic-log.cjs");

function requiredSource(raw) {
    // Conditional model limited to the observed inputs. #5S is a consumed
    // command only on the enabled command path. Flag evidence is counted separately.
    const units = sourceUnits(raw);
    const prefix = raw.charCodeAt(0) === 0x11 ? 5 : 0;
    const hasSize = raw.startsWith("#5S", prefix);
    const body = units.filter(u => u.char !== "\n" && !(hasSize && u.start >= prefix && u.start < prefix + 3));
    if (body.some(u => u.char === "#")) throw new Error("outside analyzed command subset");
    return { body, hasSize };
}

function classify(frame, base, prep) {
    if (!frame.box || frame.caller !== "3019c5" || frame.mode !== 3 || !frame.entryBytes) return "other";
    const raw = frame.entryBytes;
    if (!frame.draws.length) return "noDraw";
    if (!frame.exit || (frame.pageBytes !== undefined && frame.pageBytes !== raw) || raw.charCodeAt(raw.length - 1) !== 2 ||
        frame.draws.at(-1).anchor?.route !== "301fc2") return "partialOrNoTerminal";
    const plan = requiredSource(raw);
    const offsets = [];
    for (const draw of frame.draws) {
        const data = draw.data;
        const range = draw.anchor?.range;
        if (!range || !["3021df","301fc2"].includes(draw.anchor.route) ||
            draw.buffer !== "body" || data?.sentinel !== -1 ||
            data.metrics.transform !== "0x0" || BigInt(data.reg.rdi) !== BigInt(frame.parserBase) + 0x190n ||
            BigInt(data.reg.rip) !== BigInt(base) + 0x29d8b6n) return "unqualified";
        const [start,end] = range;
        if (raw.slice(start,end) !== data.bytes || draw.scratch !== data.bytes ||
            data.length !== end-start) return "sourceMismatch";
        const units = plan.body.filter(u => u.start >= start && u.end <= end);
        if (units.length !== data.glyphs.length ||
            !units.every((u,i) => data.glyphs[i].key === u.char.codePointAt(0))) return "fontOrSourceMismatch";
        offsets.push(...units.map(u => u.start));
    }
    if (frame.draws.at(-1).anchor.range[1] !== raw.length - 1 || offsets.length !== plan.body.length ||
        !plan.body.every((u,i) => u.start === offsets[i])) return "sourceCoverageMismatch";
    if (!prep || prep.entryBytes !== raw || prep.entry !== frame.effectiveSource || !prep.stillCurrentAtEnd) {
        return "shapeOnly";
    }
    return plan.hasSize ? "boundConditionalCommand" : "boundOrdinary";
}

const counts = {}, hidden = {};
let selected = 0, inPassFlag = 0;
for (const path of process.argv.slice(2)) {
    const packet = JSON.parse(gunzipSync(readFileSync(path)));
    if (packet.imageSha256 !== "d9016f20dc5b7edee40c1e8128d8badc0103491296b343984d687e2317411f53") {
        throw new Error("unqualified specimen");
    }
    for (const window of packet.trace ? [packet.trace,packet.draws] : [packet]) {
        for (const f of window.invocations ?? []) {
            const { dispatch, boundaryAtDispatch, firstCursor, ...drawOnly } = f;
            const outcome = classify(drawOnly,window.imageBase,packet.preparation);
            counts[outcome] = (counts[outcome] ?? 0) + 1;
            if (outcome !== "boundConditionalCommand") continue;
            selected++;
            if (dispatch.some(d => d.lead === 35 && d.commandFlag === 0)) inPassFlag++;
            // Keep earlier flags inaccessible to the candidate. Change only
            // available evidence, one field at a time, on private copies.
            const missingMetric = structuredClone(drawOnly);
            delete missingMetric.draws[0].data.glyphs[0].metricBytes;
            const wrongKey = structuredClone(drawOnly);
            wrongKey.draws[0].data.glyphs[0].key++;
            for (const [label, frame, prep] of [
                ["changedKey",wrongKey,packet.preparation], ["missingMetric",missingMetric,packet.preparation],
                ["retired",drawOnly,{...packet.preparation,stillCurrentAtEnd:false}],
                ["differentPreparedSource",drawOnly,{...packet.preparation,entryBytes:""}],
            ]) {
                const result = classify(frame,window.imageBase,prep);
                const key = label + "/" + result;
                hidden[key] = (hidden[key] ?? 0) + 1;
            }
        }
    }
}
function presentationTrial() {
    const ui = new OverlayState({ fullClient: true, lookup: true });
    const log = new DiagnosticLog("", "failed", {}, () => {}, { fs: {
        openSync: () => 1, mkdirSync() {}, closeSync() {}, writeSync: (_fd, b) => b.length
    } });
    function send(event) {
        ui.backend(event);
        log.backend(event);
    }
    const session_id = "synthetic";
    send({type: "session-start", session_id, pid: 11});
    ui.viewport({revision: ui.revision, pid: 11, epoch: 1, epoch_ns: "0", State: "windowed", Width: 1280, Height: 720});
    const page = {type: "active-page", session_id, page_id: 1};
    send({...page, state: "pending", received_ns: "1"});
    send({...page, state: "unavailable"});
    send({...page, state: "sampled", dismissal_bound: true, lookup_text: "abc",
        cells: [{char_index: 0, left: 1, top: 1, right: 3, bottom: 5}]});
    const presenterAfterRecovery = ui.page.state;
    send({...page, state: "invalidated"});
    log.finish(0);
    const lookup = new LookupState();
    const first = {key: "same",text: "abc",cells: [{index: 0,x: 2}]};
    lookup.setPage(first);
    const replaced = lookup.setPage({...first,cells: [{index: 0,x: 4}]});
    return { presenterAfterRecovery, countedSampled: log.totals.sampled_bound, countedFailed: log.totals.failed,
        replacedSameKey: replaced, retainedX: lookup.page.cells[0].x };
}

console.log(JSON.stringify({ counts, boundCommandDraws: selected, independentInPassFlag: inPassFlag,
    mutations: hidden, presentation: presentationTrial() },null,2));
