// Each byte occupies one JS string slot. Only the opt-in local specimen contains raw text.
function byteString(address, count) {
    return String.fromCharCode(...new Uint8Array(address.readByteArray(count)));
}

function bodyBytes(frame) {
    const buffer = byteString(frame.add(0x190), 256);
    const end = buffer.indexOf("\0");
    if (end < 0) throw new Error("body scratch lacks a terminator");
    return buffer.slice(0, end);
}

function makeClock() {
    const lib = Process.getModuleByName("kernel32.dll");
    const counter = new NativeFunction(lib.getExportByName("QueryPerformanceCounter"), "int", ["pointer"]);
    const frequency = new NativeFunction(lib.getExportByName("QueryPerformanceFrequency"), "int", ["pointer"]);
    const value = Memory.alloc(8);
    if (!frequency(value)) throw new Error("missing QPC frequency");
    const hz = value.readS64().toNumber();
    return () => {
        if (!counter(value)) throw new Error("missing QPC");
        const ticks = value.readS64().toNumber();
        return Math.floor(ticks / hz) * 10000000 + Math.floor((ticks % hz) * 10000000 / hz);
    };
}
const specimenClock = startAtQpc ? makeClock() : null;

// These copies use the qualified run length, active font and the same metric
// fields as readNativeRun. Preserve measured operands before applying its guards.
function specimenDraw(c, size) {
    const data = { length: size, reg: {} };
    for (const key of ["rip", "rbp", "rdi", "rbx", "r10", "r11", "r15"]) data.reg[key] = String(c[key]);
    if (size < 1 || size > 96) return data;
    data.bytes = byteString(c.rdi, size);
    const chars = Array.from(c.rdi.readUtf8String(size));
    const table = c.r15.add(0x48).readPointer();
    const keys = c.r15.add(0x58).readPointer();
    const count = table.add(8).readU32();
    const keyCount = c.r15.add(0x50).readPointer().add(8).readU32();
    const heightBits = c.rbp.add(0x190).readU32();
    data.metrics = { fixed: c.r15.add(0x60).readS32(), half: c.r15.add(0x64).readS32(),
        units: c.r15.add(0x50).readPointer().add(2).readU16(), heightBits,
        stretchBits: c.rbp.add(0x198).readU32(), xBits: c.rbp.sub(0x60).readU32(),
        yBits: c.rbp.sub(0x68).readU32(), transform: String(c.rbp.sub(0x38).readPointer()) };
    data.sentinel = c.r10.add(4 * chars.length).readS32();
    data.glyphs = [];
    for (let i = 0; i < chars.length; i++) {
        const id = c.r10.add(4 * i).readU32();
        const glyph = { id };
        data.glyphs.push(glyph);
        if (id >= count || id >= keyCount) continue;
        glyph.key = keys.add(8 * id).readU32();
        const offset = table.add(0x44 + 8 * id).readU32();
        if (offset > 0) glyph.metricBytes = byteString(table.add(offset), 11);
    }
    return data;
}

const layouts = new Map();

function indexRanges(indices) {
    const result = [];
    for (const i of indices) {
        if (result.at(-1)?.[1] === i) result.at(-1)[1]++;
        else result.push([i, i + 1]);
    }
    return result;
}

function compareMappings(frame, bytes, captured) {
    const units = sourceUnits(bytes);
    const starts = new Map(units.map(unit => [unit.start, unit.end]));
    const origins = captureOrigins(units, captured);
    if (!origins) return { mapped: false };
    const chars = Array.from(captured);
    const byByte = new Map();
    origins.forEach((unit, index) => { if (unit) byByte.set(unit.start, index); });
    let lower = 0;
    for (const item of frame.bodies) {
        const candidates = runCandidates(bytes, starts, item.bytes);
        item.run.candidateCount = candidates.length;
        if (candidates.length === 1) item.run.uniqueRange = candidates[0];
        const end = item.run.anchor?.range?.[1] ?? item.run.anchor?.end;
        item.run.bracket = bracketRanges(units, item.text, lower, end);
        if (item.run.bracket) lower = item.run.bracket.at(-1)[1];
    }
    function mapRuns(field) {
        const indices = [];
        for (const { run, text } of frame.bodies) {
            if (!run.terminated || run.keyMatches !== run.glyphs || !run.origin) return { issue: "glyph-or-metrics" };
            const ranges = field === "trace" ? run.sourceByteRanges : field === "bracket" ? run.bracket :
                field === "anchor" && run.anchor?.range ? [run.anchor.range] :
                field === "unique" && run.uniqueRange ? [run.uniqueRange] : null;
            if (!ranges) return { issue: "missing-run" };
            const part = [];
            for (const [start, end] of ranges) {
                let p = start;
                while (p < end) {
                    const index = byByte.get(p);
                    if (index === undefined) return { issue: "uncertain-capture-origin" };
                    part.push(index);
                    p = origins[index].end;
                }
                if (p !== end) return { issue: "split-scalar" };
            }
            if (part.map(i => chars[i]).join("") !== text) return { issue: "text-mismatch" };
            indices.push(...part);
        }
        if (!indices.length || indices.some((n, i) => i && n <= indices[i - 1])) return { issue: "order" };
        const covered = new Set(indices);
        const holes = indexRanges(chars.map((_, i) => i).filter(i => !covered.has(i)));
        return { indices: indexRanges(indices), holes: holes.map(([a, b]) => {
            const group = chars.slice(a, b).join("");
            const command = /^#[0-9]{0,6}[KkPWTCS]$/.test(group);
            const seen = command && origins.slice(a, b).every(u => u && frame.commands.some(
                ([first, last]) => u.start >= first && u.end <= last));
            return { range: [a, b], kind: /^\n+$/.test(group) ? "newline" :
                seen ? "dispatched-command" : command ? "command-spelling" : "unexplained" };
        }) };
    }
    return { ambiguousCaptureScalars: origins.filter(u => !u).length, unique: mapRuns("unique"),
        anchor: mapRuns("anchor"), bracket: mapRuns("bracket"), ...(frame.reference ? { trace: mapRuns("trace") } : {}) };
}

function compareCapturedProjection(frame) {
    if (frame.end === undefined) return { projection: "no-boundary" };
    // Copy one dispatched page only. Supply an end-of-buffer after its delimiter.
    const bytes = byteString(frame.start, frame.end + 1) + "\0";
    function at(i) {
        function get(n) {
            if (i < 0 || i + n > bytes.length) throw new Error("outside page");
            return bytes.slice(i, i + n);
        }
        return {
            add: n => at(i + n),
            readU8: () => get(1).charCodeAt(0),
            readByteArray: n => Uint8Array.from(get(n), b => b.charCodeAt(0)).buffer,
            readUtf8String: n => decodeURIComponent(Array.from(get(n),
                b => "%" + b.charCodeAt(0).toString(16).padStart(2, "0")).join("")),
        };
    }
    try {
        const pages = captureDecoder(at(0));
        if (pages.length !== 1) return { projection: "not-one-captured-page" };
        const [page] = pages;
        const decodedEntry = page.geometryDetail ??
            (page.preparedEntry ? "qualified-prepared-entry" : page.ordinary ? "ordinary" : "outside-ordinary");
        const body = frame.bodyTexts.join("");
        const projection = page.text === frame.bodyTexts.join("\n") ? "exact-with-run-breaks" :
            page.text.replace(/\n/g, "") === body ? "exact-ignoring-breaks" : "text-differs";
        let mappings;
        try { mappings = compareMappings(frame, bytes, page.text); }
        catch (_) { mappings = { issue: "unmodeled-source" }; }
        const leading = bytes.charCodeAt(0) === 3 ? 1 : 0;
        const voicePrefix = bytes.charCodeAt(leading) === 0x11;
        const literal = bytes.slice(leading + (voicePrefix ? 5 : 0));
        const prefix = ["#4S", "#E[I]"].find(command => literal.startsWith(command));
        return { projection, decodedEntry, mappings, voicePrefix, captureOnlyPrefix: prefix ?? null };
    } catch (error) {
        const opcode = /^unknown control (0x[0-9a-f]{2}) at byte /.exec(error.message);
        return { projection: opcode ? "unsupported-" + opcode[1] : "decoder-rejected" };
    }
}

// Account for an ordinary source scalar only after seeing its exact bytes
// materialize at the tail of the same parser scratch buffer.
function reconcile(frame, current) {
    const next = frame.pending;
    if (!current.length) frame.spans = [];
    else if (next && current === frame.bytes + next.bytes && frame.spans) {
        frame.spans.push(next);
    } else if (current !== frame.bytes) {
        frame.spans = null;
    }
    frame.pending = null;
    frame.bytes = current;
}

// Distinguish the helper's saved RSI from the wrapper's saved RSI on direct calls.
function savedAnchor(image, frame, c, buffer) {
    const stack = c.r11;
    const at = rva => image.base.add(rva);
    const region = Process.findRangeByAddress(stack);
    const readable = n => region?.protection.startsWith("r") &&
        stack.add(n).compare(region.base.add(region.size)) <= 0 && stack.add(n).compare(frame.base) <= 0;
    if (!readable(0x728) || !stack.add(0x6a0).readPointer().equals(at(0x305a94))) {
        return { miss: "stack-route" };
    }
    let caller = stack.add(0x720).readPointer();
    let saved;
    if (caller.equals(at(0x304fc5))) {
        if (!readable(0x880) || !stack.add(0x698).readPointer().equals(stack.add(0x828)) ||
            !stack.add(0x858).readPointer().equals(frame.base)) return { miss: "helper-frame" };
        caller = stack.add(0x860).readPointer();
        saved = stack.add(0x878).readPointer();
    } else {
        if (!stack.add(0x698).readPointer().equals(frame.base)) return { miss: "direct-frame" };
        saved = stack.add(0x6b8).readPointer();
    }
    if (caller.compare(at(0x301b20)) < 0 || caller.compare(at(0x304ef0)) >= 0) return { miss: "caller" };
    const site = caller.sub(image.base).toUInt32();
    const route = site.toString(16);
    if (saved.compare(frame.start) < 0 || saved.compare(frame.start.add(4096)) > 0) return { miss: "cursor", route };
    const cursor = saved.sub(frame.start).toInt32();
    let end;
    if ([0x3021df, 0x301fc2, 0x303c70].includes(site)) {
        const allowed = site === 0x3021df ? [1, 10] : site === 0x301fc2 ? [0, 2] : [35];
        if (!cursor || !allowed.includes(saved.sub(1).readU8())) return { miss: "delimiter", route };
        end = cursor - 1;
    } else if (site === 0x304aa4) {
        end = cursor;
    } else if (site === 0x302d75) {
        if (cursor < 2 || byteString(saved.sub(2), 2) !== "\\n") return { miss: "delimiter", route };
        end = cursor - 2;
    } else {
        const letter = { [0x3039a5]: "R", [0x303ee6]: "C", [0x30425c]: "S" }[site];
        if (!letter || cursor >= 4096 || saved.readU8() !== letter.charCodeAt(0)) return { miss: "flush", route };
        end = cursor;
        while (end > 0 && cursor - end <= 6 && /[0-9]/.test(byteString(frame.start.add(end - 1), 1))) end--;
        if (!end || cursor - end > 6 || frame.start.add(end - 1).readU8() !== 35) return { miss: "command", route };
        end--;
    }
    const size = c.rbx.toInt32();
    const start = end - size;
    if ((site === 0x303c70) !== (buffer === "auxiliary")) return { miss: "buffer", route };
    if (size < 1 || size > 96 || start < 0) return { miss: "bounds", route };
    if (site === 0x303c70 && (!start || frame.start.add(start - 1).readU8() !== 82)) return { miss: "ruby", route };
    if (byteString(frame.start.add(start), size) !== byteString(c.rdi, size)) return { miss: "source-bytes", end, route };
    return { range: [start, end], route };
}

function snapshotEnd(start) {
    for (let i = 0; i < 4096; i++) {
        const b = start.add(i).readU8();
        if (b === 0 || b === 2) return i;
        if (b === 0x11) i += 4;
        if (b === 0x0e) i += 2;
    }
    throw new Error("no qualified page boundary");
}

function observe(target = null, reference = true, complete = send) {
    const image = Process.mainModule;
    const sites = nativeRunSites(image);
    const at = rva => image.base.add(rva);
    const stack = new Map();
    const results = { entriesByReturn: {}, cursorVisits: 0, mode3Frames: 0, emptyFrames: 0, frames: [] };
    const began = Date.now();
    let entries = 0;
    let leaves = 0;
    let sequence = 0;
    if (saveSpecimen) Object.assign(results, { invocations: [], imageBase: String(image.base), startUnixMs: began });
    const parserReturns = [0x30113e, 0x3013fb, 0x3016be, 0x30182a, 0x3019c5, 0x301b09];
    const callers = new Map(parserReturns.map(ret => {
        if (at(ret - 5).readU8() !== 0xe8 || ret + at(ret - 4).readS32() !== 0x301b20) {
            throw new Error("unexpected parser caller");
        }
        return [at(ret).toString(), ret.toString(16)];
    }));
    const listeners = [];
    let stopDraw;
    let done = false;
    function finish(error, visits) {
        if (done) return;
        done = true;
        for (const listener of listeners) listener.detach();
        complete({ ...results, reference, entries, leaves, elapsedMs: Date.now() - began,
            drawVisits: visits, error: error ?? null });
    }

    // Require the same typed, active object and effective entry as the existing
    // dismissal binding. Here the study begins at an already displayed frame.
    function textbox(c) {
        if (!c.rbp.add(0x588).readPointer().equals(at(0x48ca09)) ||
            !c.rbp.add(0x6b8).readPointer().equals(at(0x48a7ac))) return false;
        const box = c.rbp.add(0x478).readPointer();
        if (box.isNull() || !box.readPointer().equals(at(0x814de8)) ||
            (box.add(0xb0).readU32() & 5) !== 1) return false;
        let source = box.add(0x7b8).readPointer();
        if (source.isNull()) source = box.add(0x178);
        const offset = box.add(0x7c8).readU64().toNumber();
        return Number.isSafeInteger(offset) && offset >= 0 && offset < 4096 &&
            source.add(offset).equals(c.rsi) && c.rbp.sub(0x80).readS32() === 3 ? box : null;
    }

    function initialize(frame, c) {
        frame.eligible = c.rbp.sub(0x80).readS32() === 3;
        const box = frame.eligible && frame.caller === "3019c5" && textbox(c);
        if (target) frame.eligible &&= Boolean(box) && target.current() &&
            c.rsi.equals(target.entry) && byteString(target.entry, target.bytes.length) === target.bytes;
        if (frame.eligible) {
            results.mode3Frames++;
            Object.assign(frame, { base: c.rbp, start: c.rsi, box, textbox: Boolean(box),
                bytes: "", spans: [], reference });
            if (saveSpecimen) Object.assign(frame.copy, { parserBase: String(c.rbp),
                effectiveParserStart: String(c.rsi), box: box ? String(box) : null });
        }
    }

    try {
        listeners.push(Interceptor.attach(at(0x301b20), {
            onEnter() {
                entries++;
                this.outer = stack.get(this.threadId);
                const caller = callers.get(this.returnAddress.toString());
                this.frame = caller ? { caller, runs: [], bodies: [], bodyTexts: [], commands: [],
                    boundary: reference ? false : null } : null;
                if (this.frame) {
                    // Keep the entry stack pointer. Locals become valid only after the prologue.
                    const s = this.context.rsp;
                    this.frame.entryStack = s;
                    if (saveSpecimen) {
                        const copy = { entry: ++sequence, caller, tid: this.threadId, stack: String(s),
                            mode: s.add(0xd0).readS32(), dispatch: [], draws: [] };
                        if (specimenClock) copy.entryQpc100ns = specimenClock();
                        results.invocations.push(copy);
                        this.frame.copy = copy;
                    }
                    if (s.add(0xd0).readS32() === 3) {
                        const source = s.add(0x28).readPointer();
                        const offset = s.add(0x88).readPointer();
                        const n = offset.isNull() ? 0 : offset.readU64().toNumber();
                        if (!source.isNull() && Number.isSafeInteger(n) && n >= 0 && n < 4096) {
                            this.frame.entrySource = source.add(n);
                            this.frame.entryOffset = n;
                            if (saveSpecimen) Object.assign(this.frame.copy, { source: String(source),
                                inputOffset: n, effectiveSource: String(this.frame.entrySource) });
                            const out = s.add(0x90).readPointer();
                            if (!out.isNull() && !s.add(0x70).readU8() && s.add(0x78).readU8()) {
                                this.frame.output = out;
                                this.frame.before = out.readU64().toNumber();
                            }
                        }
                    }
                }
                stack.set(this.threadId, this.frame);
                if (caller) results.entriesByReturn[caller] = (results.entriesByReturn[caller] ?? 0) + 1;
            },
            onLeave() {
                leaves++;
                const frame = this.frame;
                if (saveSpecimen && frame?.copy) {
                    const copy = frame.copy;
                    copy.exit = ++sequence;
                    if (specimenClock) copy.exitQpc100ns = specimenClock();
                    if (frame.start && frame.end !== undefined) {
                        copy.pageBytes = byteString(frame.start, frame.end + 1);
                        copy.boundaryAtDispatch = frame.boundary;
                    }
                }
                if (this.outer) stack.set(this.threadId, this.outer);
                else stack.delete(this.threadId);
                if (this.frame?.eligible && !done) {
                    if (!this.frame.runs.length) {
                        results.emptyFrames++;
                        return;
                    }
                    const { caller, textbox, boundary, runs } = this.frame;
                    const record = { caller, textbox, boundary, ...compareCapturedProjection(this.frame), runs };
                    record.entryAgrees = Boolean(this.frame.entrySource?.equals(this.frame.start));
                    if (this.frame.output && this.frame.end !== undefined) {
                        const relative = n => Number.isSafeInteger(n) && n >= this.frame.entryOffset &&
                            n - this.frame.entryOffset <= 4096 ? n - this.frame.entryOffset : null;
                        record.cursorOutput = { before: relative(this.frame.before),
                            after: relative(this.frame.output.readU64().toNumber()), afterBoundary: this.frame.end + 1 };
                    }
                    if (this.frame.end !== undefined) {
                        const key = JSON.stringify([caller, String(this.frame.box), String(this.frame.start),
                            byteString(this.frame.start, this.frame.end + 1), this.frame.bodies.map(b =>
                                [b.text, b.run.origin, b.run.height, b.advances])]);
                        if (!layouts.has(key)) layouts.set(key, layouts.size + 1);
                        record.layoutId = layouts.get(key);
                    }
                    if (target) {
                        record.preparedExact = target.current() && this.frame.end + 1 === target.bytes.length &&
                            byteString(target.entry, target.bytes.length) === target.bytes;
                        record.capturedEqualsDrawnRows = target.text === this.frame.bodyTexts.join("\n");
                        record.preparationGate = target.gate;
                    }
                    results.frames.push(record);
                    if (results.frames.length >= 3) stopDraw?.(null);
                }
            },
        }));
        if (reference) listeners.push(Interceptor.attach(at(0x301e76), function () {
            if (done) return;
            if (++results.cursorVisits > 512) return stopDraw?.("cursor budget reached");
            const frame = stack.get(this.threadId);
            if (!frame) return;
            try {
                const c = this.context;
                if (frame.eligible === undefined) initialize(frame, c);
                if (!frame.eligible) return;
                if (!c.rbp.equals(frame.base) || c.rsi.compare(frame.start) < 0 ||
                    c.rsi.compare(frame.start.add(4096)) >= 0) throw new Error("cursor outside frame");
                reconcile(frame, bodyBytes(frame.base));
                const lead = c.rsi.readU8();
                const offset = c.rsi.sub(frame.start).toInt32();
                if (saveSpecimen) {
                    if (!frame.copy.dispatch.length) {
                        frame.copy.parserBase = String(c.rbp);
                        frame.copy.firstCursor = String(frame.start);
                        frame.copy.box = frame.box ? String(frame.box) : null;
                        try { frame.copy.entryBytes = byteString(frame.start, snapshotEnd(frame.start) + 1); }
                        catch (_) { frame.copy.entryReadFailed = true; }
                    }
                    frame.copy.dispatch.push({ seq: ++sequence, offset, lead, scratch: frame.bytes,
                        parserLocals: byteString(c.rbp.sub(0x80), 0x80), r11: String(c.r11),
                        commandFlag: c.rbp.sub(0x30).readPointer().add(0x2452).readU8() });
                }
                if (frame.commandStart !== undefined) {
                    if (offset > frame.commandStart) frame.commands.push([frame.commandStart, offset]);
                    frame.commandStart = undefined;
                }
                if (lead === 35 && c.rbp.sub(0x30).readPointer().add(0x2452).readU8() === 0) {
                    frame.commandStart = offset;
                }
                frame.boundary ||= lead === 0 || lead === 2;
                if (frame.boundary && frame.end === undefined) frame.end = c.rsi.sub(frame.start).toInt32();
                if (lead < 0x20 || lead === 0x23 || lead === 0x5c) return;
                const size = lead < 0x80 ? 1 : lead >= 0xf0 && lead <= 0xf4 ? 4 :
                    lead >= 0xe0 && lead < 0xf0 ? 3 : lead >= 0xc2 && lead < 0xe0 ? 2 : 0;
                if (!size || c.rsi.add(size).compare(frame.start.add(4096)) > 0 ||
                    Array.from(c.rsi.readUtf8String(size)).length !== 1) return;
                frame.pending = { offset: c.rsi.sub(frame.start).toInt32(), bytes: byteString(c.rsi, size) };
            } catch (_) {
                stopDraw?.("cursor observation failed");
            }
        }));
        stopDraw = watchNativeRuns(sites, tid => !done && Boolean(stack.get(tid)) &&
            (!reference || stack.get(tid).eligible),
            (tid, c, text) => {
                const frame = stack.get(tid);
                if (!reference && frame.eligible === undefined) {
                    const base = frame.entryStack.sub(0x488);
                    if (!frame.entrySource) {
                        frame.eligible = false;
                        return;
                    }
                    initialize(frame, { rbp: base, rsi: frame.entrySource });
                    if (frame.eligible) {
                        frame.end = target ? target.bytes.length - 1 : snapshotEnd(frame.start);
                        if (saveSpecimen) frame.copy.entryBytes = byteString(frame.start, frame.end + 1);
                    }
                }
                if (!frame.eligible) return;
                if (frame.runs.length >= 16) throw new Error("frame run budget reached");
                const body = c.rdi.equals(frame.base.add(0x190));
                const aux = c.rdi.equals(frame.base.add(0x290));
                const run = { buffer: body ? "body" : aux ? "auxiliary" : "other" };
                frame.runs.push(run);
                if (saveSpecimen) {
                    const copy = { seq: ++sequence, buffer: run.buffer };
                    frame.copy.draws.push(copy);
                    try {
                        copy.parserLocals = byteString(frame.base.sub(0x80), 0x80);
                        copy.data = specimenDraw(c, c.rbx.toInt32());
                        if (body || aux) copy.anchor = savedAnchor(image, frame, c, run.buffer);
                        if (body) copy.scratch = bodyBytes(frame.base);
                    } catch (_) { copy.incomplete = true; }
                }
                if (!text) return;
                const chars = Array.from(text);
                run.glyphs = chars.length;
                const count = c.r15.add(0x50).readPointer().add(8).readU32();
                const keys = c.r15.add(0x58).readPointer();
                run.terminated = c.r10.add(4 * chars.length).readS32() === -1;
                run.keyMatches = 0;
                for (let i = 0; i < chars.length; i++) {
                    const id = c.r10.add(4 * i).readU32();
                    if (id >= count) break;
                    if (keys.add(8 * id).readU32() === chars[i].codePointAt(0)) run.keyMatches++;
                }
                if (body || aux) run.anchor = savedAnchor(image, frame, c, run.buffer);
                if (!body) return;
                frame.bodyTexts.push(text);
                const item = { run, text, bytes: byteString(c.rdi, c.rbx.toInt32()) };
                frame.bodies.push(item);
                try {
                    const metrics = readNativeRun(c, text, true);
                    run.origin = [metrics.x, metrics.y];
                    run.height = metrics.height;
                    item.advances = metrics.advances;
                    run.totalAdvance = metrics.advances.reduce((sum, n) => sum + n, 0);
                } catch (_) {
                    run.metricsUnavailable = true;
                }
                if (!reference) return;
                reconcile(frame, bodyBytes(frame.base));
                if (!frame.spans || frame.spans.length !== chars.length ||
                    frame.bytes.length !== c.rbx.toInt32()) return;
                let end = -1;
                const ranges = [];
                for (const { offset, bytes } of frame.spans) {
                    if (offset < end || byteString(frame.start.add(offset), bytes.length) !== bytes) return;
                    if (offset === end) ranges[ranges.length - 1][1] += bytes.length;
                    else ranges.push([offset, offset + bytes.length]);
                    end = offset + bytes.length;
                }
                run.sourceByteRanges = ranges;
                const start = ranges[0][0];
                if (frame.lastBodyEnd !== undefined && start === frame.lastBodyEnd + 1) {
                    const separator = frame.start.add(frame.lastBodyEnd).readU8();
                    run.precedingSingleByte = separator < 0x20 ? separator : "printable";
                }
                frame.lastBodyEnd = end;
            }, finish);
    } catch (_) {
        if (stopDraw) stopDraw("probe setup failed");
        else finish("probe setup failed", 0);
    }
}

function measure(target = null) {
    function finish(result) {
        if (saveSpecimen && target) result.preparation = { entryBytes: target.bytes, text: target.text,
            gate: target.gate, entry: String(target.entry), stillCurrentAtEnd: target.current() };
        send(result);
    }
    if (!compareWindows) return observe(target, true, finish);
    const delay = saveSpecimen && target ? 750 : 100;
    observe(target, true, trace => setTimeout(() =>
        observe(target, false, draws => finish({ trace, draws, delayMs: delay })), delay));
}

// Use the existing capture sites for a single naturally prepared and displayed
// occurrence. In this mode the sampled invocation must match that exact entry.
function nextRejected() {
    const base = Process.mainModule.base;
    let generation = 0;
    let pages = [];
    let scheduled = false;
    const prepare = [];
    let display;
    const timer = setTimeout(() => {
        for (const listener of prepare) listener.detach();
        display.detach();
        send({ outcome: "no matching fresh page in the 45-second window", preparations: generation });
    }, 45000);
    for (const rva of [0x3e0408, 0x3d96e1]) {
        const site = base.add(rva);
        if (site.readU8() !== 0xe8 || rva + 5 + site.add(1).readS32() !== 0x345ff0) {
            throw new Error("unexpected preparation site");
        }
        prepare.push(Interceptor.attach(site, function () {
            generation++;
            pages = [];
            if (scheduled) return;
            const current = generation;
            const source = this.context.r8;
            try {
                for (const page of captureDecoder(source)) {
                    const gate = page.geometryDetail ??
                        (!page.ordinary && !page.preparedEntry ? "outside-ordinary" : null);
                    if ((!anyPage && (wantMarkup ? !page.text.includes("#") : !gate)) || page.end.readU8() !== 2) continue;
                    const separator = page.start.compare(source) > 0 && page.start.sub(1).readU8() === 3;
                    const entry = separator ? page.start.sub(1) : page.start;
                    const size = page.end.sub(entry).toInt32() + 1;
                    if (size < 1 || size > 4096) continue;
                    pages.push({ ...page, gate, entry, bytes: byteString(entry, size),
                        current: () => generation === current });
                }
            } catch (_) {
                pages = [];
            }
        }));
    }
    display = Interceptor.attach(base.add(0x301e76), function () {
        if (scheduled || !pages.length) return;
        const cursor = this.context.rsi;
        const page = pages.find(p => cursor.compare(p.start) >= 0 && cursor.compare(p.end) < 0);
        if (!page) return;
        scheduled = true;
        clearTimeout(timer);
        display.detach();
        setTimeout(() => {
            // Preparation listeners continue to detect replacements until the host unloads.
            measure(page);
        }, saveSpecimen ? 0 : 1500);
    });
}

if (waitForRejected) nextRejected();
else if (specimenClock) setTimeout(() => measure(), Math.max(0, Math.min(5000, (startAtQpc - specimenClock()) / 10000)));
else measure();
