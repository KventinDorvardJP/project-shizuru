// Loaded with sen3_sample.js by observe.py after the executable hash check.
// Each byte occupies one JS string slot for exact comparison. No text leaves the probe.
function byteString(address, count) {
    return String.fromCharCode(...new Uint8Array(address.readByteArray(count)));
}

function bodyBytes(frame) {
    const buffer = byteString(frame.add(0x190), 256);
    const end = buffer.indexOf("\0");
    if (end < 0) throw new Error("body scratch lacks a terminator");
    return buffer.slice(0, end);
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
        return { projection, decodedEntry };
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

// Independent test of a once-per-run source anchor on the two binary delimiter
// routes. The flush helper saves its caller's RSI at its entry RSP + 0x18.
function delimiterAnchor(image, frame, c) {
    const stack = c.r11;
    const at = rva => image.base.add(rva);
    const region = Process.findRangeByAddress(stack);
    if (!region?.protection.startsWith("r") || stack.add(0x880).compare(region.base.add(region.size)) > 0 ||
        stack.add(0x880).compare(frame.base) > 0 ||
        !stack.add(0x6a0).readPointer().equals(at(0x305a94)) ||
        !stack.add(0x720).readPointer().equals(at(0x304fc5)) ||
        !stack.add(0x698).readPointer().equals(stack.add(0x828)) ||
        !stack.add(0x858).readPointer().equals(frame.base)) return null;
    const caller = stack.add(0x860).readPointer();
    const line = caller.equals(at(0x3021df));
    if (!line && !caller.equals(at(0x301fc2))) return null;
    const saved = stack.add(0x878).readPointer();
    const size = c.rbx.toInt32();
    const end = saved.sub(1);
    const start = end.sub(size);
    if (size < 1 || size > 96 || start.compare(frame.start) < 0 ||
        end.compare(frame.start.add(4096)) >= 0) return null;
    const delimiter = end.readU8();
    if (!(line ? [1, 10] : [0, 2]).includes(delimiter) ||
        byteString(start, size) !== byteString(c.rdi, size)) return null;
    return { range: [start.sub(frame.start).toInt32(), end.sub(frame.start).toInt32()], delimiter };
}

function observe(target = null) {
    const image = Process.mainModule;
    const sites = nativeRunSites(image);
    const at = rva => image.base.add(rva);
    const stack = new Map();
    const results = { entriesByReturn: {}, cursorVisits: 0, mode3Frames: 0, emptyFrames: 0, frames: [] };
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
        send({ ...results, drawVisits: visits, error: error ?? null });
    }

    // Require the same typed, active object and effective entry as the existing
    // dismissal binding. Here the study begins at an already displayed frame.
    function qualifies(c) {
        if (!c.rbp.add(0x588).readPointer().equals(at(0x48ca09)) ||
            !c.rbp.add(0x6b8).readPointer().equals(at(0x48a7ac))) return false;
        const box = c.rbp.add(0x478).readPointer();
        if (box.isNull() || !box.readPointer().equals(at(0x814de8)) ||
            (box.add(0xb0).readU32() & 5) !== 1) return false;
        let source = box.add(0x7b8).readPointer();
        if (source.isNull()) source = box.add(0x178);
        const offset = box.add(0x7c8).readU64().toNumber();
        return Number.isSafeInteger(offset) && offset >= 0 && offset < 4096 &&
            source.add(offset).equals(c.rsi) && c.rbp.sub(0x80).readS32() === 3;
    }

    try {
        listeners.push(Interceptor.attach(at(0x301b20), {
            onEnter() {
                this.outer = stack.get(this.threadId);
                const caller = callers.get(this.returnAddress.toString());
                this.frame = caller ? { caller, runs: [], bodyTexts: [], boundary: false } : null;
                stack.set(this.threadId, this.frame);
                if (caller) results.entriesByReturn[caller] = (results.entriesByReturn[caller] ?? 0) + 1;
            },
            onLeave() {
                if (this.outer) stack.set(this.threadId, this.outer);
                else stack.delete(this.threadId);
                if (this.frame?.eligible && !done) {
                    if (!this.frame.runs.length) {
                        results.emptyFrames++;
                        return;
                    }
                    const { caller, textbox, boundary, runs } = this.frame;
                    const record = { caller, textbox, boundary, ...compareCapturedProjection(this.frame), runs };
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
        listeners.push(Interceptor.attach(at(0x301e76), function () {
            if (done) return;
            if (++results.cursorVisits > 512) return stopDraw?.("cursor budget reached");
            const frame = stack.get(this.threadId);
            if (!frame) return;
            try {
                const c = this.context;
                if (frame.eligible === undefined) {
                    frame.eligible = c.rbp.sub(0x80).readS32() === 3;
                    if (target) {
                        frame.eligible &&= frame.caller === "3019c5" && target.current() &&
                            c.rsi.equals(target.entry) && qualifies(c) &&
                            byteString(target.entry, target.bytes.length) === target.bytes;
                    }
                    if (frame.eligible) {
                        results.mode3Frames++;
                        frame.textbox = frame.caller === "3019c5" && qualifies(c);
                        Object.assign(frame, { base: c.rbp, start: c.rsi, bytes: "", spans: [] });
                    }
                }
                if (!frame.eligible) return;
                if (!c.rbp.equals(frame.base) || c.rsi.compare(frame.start) < 0 ||
                    c.rsi.compare(frame.start.add(4096)) >= 0) throw new Error("cursor outside frame");
                reconcile(frame, bodyBytes(frame.base));
                const lead = c.rsi.readU8();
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
        stopDraw = watchNativeRuns(sites, tid => !done && stack.get(tid)?.eligible,
            (tid, c, text) => {
                const frame = stack.get(tid);
                if (frame.runs.length >= 16) throw new Error("frame run budget reached");
                const body = c.rdi.equals(frame.base.add(0x190));
                const aux = c.rdi.equals(frame.base.add(0x290));
                const run = { buffer: body ? "body" : aux ? "auxiliary" : "other" };
                frame.runs.push(run);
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
                if (!body) return;
                run.anchor = delimiterAnchor(image, frame, c);
                frame.bodyTexts.push(text);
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
                try {
                    const metrics = readNativeRun(c, text, true);
                    run.origin = [metrics.x, metrics.y];
                    run.height = metrics.height;
                    run.totalAdvance = metrics.advances.reduce((sum, n) => sum + n, 0);
                } catch (_) {
                    run.metricsUnavailable = true;
                }
            }, finish);
    } catch (_) {
        if (stopDraw) stopDraw("probe setup failed");
        else finish("probe setup failed", 0);
    }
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
        send({ outcome: "no fresh rejected page in the 45-second window", preparations: generation });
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
                    if (!gate || page.end.readU8() !== 2) continue;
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
            observe(page);
        }, 1500);
    });
}

if (waitForRejected) nextRejected();
else observe();
