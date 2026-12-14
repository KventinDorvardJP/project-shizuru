"use strict";

// Layouts qualified on build 16668702. The recorder never supplies lookup cells.
const SPECIMEN_LIMITS = Object.freeze({ source: 4096, runBytes: 96, glyphs: 48, runEvents: 12,
    dispatchEvents: 48, parser: 96, wrapper: 128, draw: 128, windowMs: 240, callbackNs: 12000000, pending: 4 });
const SPECIMEN_DELAYS = [450, 1350, 3100];
const SPECIMEN_HEX = Array.from({ length: 256 }, (_, byte) => byte.toString(16).padStart(2, "0"));

function specimenHex(address, length) {
    return Array.from(new Uint8Array(address.readByteArray(length)), byte => SPECIMEN_HEX[byte]).join("");
}

function specimenRead(output, field, read) {
    try {
        output[field] = read();
    } catch (_) {
        (output.unreadable ??= []).push(field);
    }
}

function specimenSource(address, length, allowPartial = false) {
    try {
        return { state: "observed", hex: specimenHex(address, length), bytes: length };
    } catch (_) {
        if (!allowPartial) return { state: "unreadable" };
        const range = Process.findRangeByAddress(address);
        if (!range?.protection.startsWith("r")) return { state: "unreadable" };
        const end = range.base.add(range.size);
        if (address.add(length).compare(end) <= 0) return { state: "unreadable" };
        const size = end.sub(address).toInt32();
        return { state: "truncated", hex: specimenHex(address, size), bytes: size };
    }
}

function specimenDraw(context, frame, image, sites, sequence) {
    const c = context;
    const s = c.r11;
    const draw = { ...sequence, buffer: c.rdi.equals(frame.base.add(0x190)) ? "body" :
        c.rdi.equals(frame.base.add(0x290)) ? "auxiliary" : "other", length: c.rbx.toInt32(), registers: {} };
    for (const name of ["rip", "rbp", "rdi", "rbx", "r10", "r11", "r15"]) draw.registers[name] = String(c[name]);
    specimenRead(draw, "native_callers", () => hasNativeRunCallers(c, sites));
    if (draw.native_callers !== true) return draw;
    specimenRead(draw, "parser_locals_hex", () => specimenHex(frame.base.sub(0x80), 0x80));
    specimenRead(draw, "command_flag", () => frame.command.readU8());
    specimenRead(draw, "route", () => {
        // The native caller checks precede stack interpretation. Frida's
        // bounded reads throw on an inaccessible page, including guard pages.
        const inFrame = size => s.add(size).compare(frame.base) <= 0 && s.add(0x10000).compare(frame.base) >= 0;
        const route = { status: "stack-range" };
        if (!inFrame(0x728)) return route;
        const pointer = offset => s.add(offset).readPointer();
        const rva = address => address.compare(image.base) >= 0 && address.compare(image.base.add(image.size)) < 0
            ? address.sub(image.base).toUInt32() : null;
        const savedFrame = pointer(0x698);
        const wrapper = pointer(0x720);
        Object.assign(route, { shared_return_rva: rva(pointer(0x6a0)), wrapper_return_rva: rva(wrapper),
            saved_frame: String(savedFrame) });
        if (route.shared_return_rva !== 0x305a94) return { ...route, status: "shared-return" };
        let saved;
        if (route.wrapper_return_rva === 0x304fc5) {
            if (!inFrame(0x880) || !savedFrame.equals(s.add(0x828)) || !pointer(0x858).equals(frame.base)) {
                return { ...route, status: "helper-frame" };
            }
            route.flush_return_rva = rva(pointer(0x860));
            saved = pointer(0x878);
        } else {
            if (!savedFrame.equals(frame.base)) return { ...route, status: "direct-frame" };
            route.flush_return_rva = route.wrapper_return_rva;
            saved = pointer(0x6b8);
        }
        route.saved_cursor = String(saved);
        if (saved.compare(frame.effective) < 0 || saved.compare(frame.effective.add(SPECIMEN_LIMITS.source)) > 0) {
            return { ...route, status: "source-range" };
        }
        route.source_offset = saved.sub(frame.effective).toInt32();
        return { ...route, status: "stack-observed" };
    });
    if (draw.length < 0 || draw.length > SPECIMEN_LIMITS.runBytes) {
        draw.scratch = { state: draw.length < 0 ? "invalid-length" : "truncated" };
    }
    if (draw.length >= 0) specimenRead(draw, "scratch", () => ({
        state: draw.length > SPECIMEN_LIMITS.runBytes ? "truncated" : "observed",
        hex: specimenHex(c.rdi, Math.min(draw.length, SPECIMEN_LIMITS.runBytes)),
    }));

    const font = c.r15;
    const metrics = draw.metrics = {};
    for (const [field, offset] of [["height_bits", 0x190], ["stretch_bits", 0x198],
        ["x_bits", -0x60], ["y_bits", -0x68]]) {
        specimenRead(metrics, field, () => c.rbp.add(offset).readU32());
    }
    specimenRead(metrics, "transform", () => String(c.rbp.sub(0x38).readPointer()));
    specimenRead(metrics, "fixed", () => font.add(0x60).readS32());
    specimenRead(metrics, "half", () => font.add(0x64).readS32());
    let table, header, keys;
    specimenRead(metrics, "table", () => String(table = font.add(0x48).readPointer()));
    specimenRead(metrics, "header", () => String(header = font.add(0x50).readPointer()));
    specimenRead(metrics, "keys", () => String(keys = font.add(0x58).readPointer()));
    specimenRead(metrics, "count", () => table.add(8).readU32());
    specimenRead(metrics, "key_count", () => header.add(8).readU32());
    specimenRead(metrics, "units", () => header.add(2).readU16());
    draw.glyphs = [];
    draw.glyph_state = "truncated";
    // Walk to the native sentinel, independent of UTF-8 decoding or key matching.
    for (let i = 0; i <= SPECIMEN_LIMITS.glyphs; i++) {
        const word = {};
        specimenRead(word, "id", () => c.r10.add(i * 4).readS32());
        if (word.id === undefined) { draw.glyph_state = "unreadable"; break; }
        if (word.id === -1) { draw.glyph_state = "terminated"; break; }
        if (i === SPECIMEN_LIMITS.glyphs) break;
        draw.glyphs.push(word);
        if (word.id >= 0 && word.id < metrics.key_count) {
            specimenRead(word, "key", () => keys.add(8 * word.id).readU32());
        }
        if (word.id >= 0 && word.id < metrics.count) {
            specimenRead(word, "metric_offset", () => table.add(0x44 + 8 * word.id).readU32());
            if (word.metric_offset > 0) {
                specimenRead(word, "metric_hex", () => specimenHex(table.add(word.metric_offset), 11));
            }
        }
    }
    return draw;
}

function specimenInvocationResult(invocation) {
    if (!invocation.exit) return "incomplete-invocation";
    if (invocation.dropped || invocation.errors || invocation.wrapper_visits !== invocation.wrappers.length ||
        invocation.draw_visits !== invocation.draws.length) return "truncated-invocation";
    const nativeDraws = invocation.draws.filter(draw => draw.native_callers === true);
    if (invocation.wrapper_visits > nativeDraws.length) return "unobserved-draw-route";
    if (!invocation.draw_visits) return "observed-no-draw";
    const body = nativeDraws.filter(draw => draw.buffer === "body");
    if (body.some(draw => draw.route?.flush_return_rva === 0x304aa4)) return "partial-reveal";
    if (body.some(draw => draw.route?.flush_return_rva === 0x301fc2 && draw.glyph_state === "terminated" &&
        draw.glyphs.length > 0)) return "terminal-body-draw";
    return "completion-unverified";
}

function specimenLedger() {
    let count = 0;
    const early = [];
    const recent = [];
    let firstFailure = null;
    let terminal = null;
    let recovery = null;
    let firstAnomaly = null;
    return {
        add(invocation) {
            count++;
            if (early.length < 2) early.push(invocation);
            recent.push(invocation);
            if (recent.length > 3) recent.shift();
            const result = invocation.result;
            if (invocation.binding?.current && result === "terminal-body-draw") {
                terminal ??= invocation;
                if (firstFailure) recovery ??= invocation;
            } else if (invocation.binding?.current) {
                firstFailure ??= invocation;
                // A stopped observation is a gap. A completed pass with a
                // missing route, truncated evidence or regressed reveal is material.
                if (["truncated-invocation", "unobserved-draw-route", "completion-unverified"].includes(result) ||
                    (terminal && ["observed-no-draw", "partial-reveal"].includes(result))) {
                    firstAnomaly ??= invocation;
                }
            }
            return firstFailure === invocation;
        },
        snapshot() {
            const invocations = [...new Set([...early, firstFailure, terminal, recovery, firstAnomaly, ...recent].filter(Boolean))]
                .sort((a, b) => a.entry.seq - b.entry.seq);
            return { invocations, invocation_count: count, invocations_evicted: count - invocations.length,
                first_failed_invocation: firstFailure?.entry.seq ?? null,
                first_terminal_invocation: terminal?.entry.seq ?? null,
                recovery_invocation: recovery?.entry.seq ?? null,
                first_renderer_anomaly: firstAnomaly?.entry.seq ?? null };
        },
    };
}

function createSpecimenRecorder(image, sites, dismissal, clock) {
    const at = rva => image.base.add(rva);
    const rva = address => address.compare(image.base) >= 0 && address.compare(image.base.add(image.size)) < 0
        ? address.sub(image.base).toUInt32() : null;
    const imageInfo = { base: String(image.base), size: image.size, viewport_reference: [1920, 1080] };
    const frames = new Map();
    const outbox = new Map();
    let sequence = 0, generation = 0, recordId = 0, dropped = 0, coalesced = 0;
    let preparation, active, window, windowTimers = [], wake = null, credit = true, closed = false;
    let setup = sites && dismissal ? "available" : "positioning-sites-unavailable";
    const tick = () => ({ seq: ++sequence, qpc_ns: clock() });
    const failed = (record, reason, event) => {
        if (!record || record.first_failure) return;
        record.first_failure = { ...event, reason };
        enqueue(record, false);
    };

    function packet({ record, final }) {
        const { preparation: prep, page, ledger, ...copy } = record;
        return { ...copy, capture_text: page?.text ?? null,
            preparation: prep.info, image: imageInfo, setup, ...ledger.snapshot(),
            kind: record.first_failure || !record.sampled ? "failure" : "control", final,
            transport: { dropped, coalesced }, limits: SPECIMEN_LIMITS };
    }

    function pump() {
        wake = null;
        if (!credit || closed || !outbox.size) return;
        // Serialize send payloads off the intercepted native instruction.
        const [id, item] = outbox.entries().next().value;
        outbox.delete(id);
        credit = false;
        try {
            send({ type: "cs3-specimen", packet: packet(item) });
        } catch (_) {
            dropped++;
            credit = true;
            wake = setImmediate(pump);
        }
    }

    function acknowledge() {
        recv("cs3-specimen-ack", () => {
            credit = true;
            if (!closed) {
                acknowledge();
                wake ??= setImmediate(pump);
            }
        });
    }
    acknowledge();

    function enqueue(record, final) {
        if (outbox.has(record.record_id)) coalesced++;
        else if (outbox.size >= SPECIMEN_LIMITS.pending) {
            const control = [...outbox].find(([, item]) => !item.record.first_failure);
            if (!control && !record.first_failure) { dropped++; return; }
            outbox.delete(control?.[0] ?? outbox.keys().next().value);
            dropped++;
        }
        outbox.set(record.record_id, { record, final });
        wake ??= setImmediate(pump);
    }

    function createRecord(page) {
        const prep = preparation;
        const span = page?.sourceSpan;
        const start = span?.separator ?? span?.start ?? 0;
        const end = span?.end ?? prep.frontier;
        const hex = prep.source.hex?.slice(start * 2, end * 2);
        const prepared = { address: String(prep.address.add(start)), span: span ?? null, start, end,
            state: hex?.length === (end - start) * 2 && end > start ? "observed" :
                hex === undefined ? "unreadable" : "truncated", hex };
        return { record_id: null, page_id: null, opened: tick(), preparation: prep, page, prepared,
            first_binding: null, retirement: null, first_failure: null, windows: [], decisions: [],
            display: null, sampled: false, ledger: specimenLedger() };
    }

    function activate(record) {
        record.record_id = ++recordId;
        return active = record;
    }

    function saveFrame(frame, reason) {
        if (frame.record !== active) return;
        const invocation = frame.copy;
        invocation.result = specimenInvocationResult(invocation);
        if (reason) invocation.stop_reason = reason;
        if (frame.record.ledger.add(invocation)) {
            failed(frame.record, invocation.result, invocation.exit ?? invocation.entry);
        }
    }

    function closeWindow(reason) {
        const current = window;
        if (!current) return;
        window = null;
        clearTimeout(current.timer);
        for (const listener of current.listeners) listener.detach();
        current.data.stop = { ...tick(), reason };
        for (const frame of current.inflight) saveFrame(frame, reason);
        current.inflight.clear();
        frames.clear();
        if (active && reason.endsWith("-budget")) failed(active, reason, current.data.stop);
    }

    function retire(reason, detail = {}, keepWindow = false) {
        for (const timer of windowTimers) clearTimeout(timer);
        windowTimers = [];
        if (keepWindow) {
            for (const frame of window.inflight) {
                if (frame.record !== active) continue;
                saveFrame(frame, reason);
                window.inflight.delete(frame);
                const thread = frame.copy.thread_id;
                if (frames.get(thread) === frame) frames.delete(thread);
            }
        } else closeWindow(reason);
        const record = active;
        active = null;
        if (!record) return;
        record.retirement = { ...tick(), reason, ...detail };
        if (keepWindow) {
            const data = window.data;
            record.windows = record.windows.map(item => item === data ? {
                ...data, counts: { ...data.counts }, callback_ns_by_site: { ...data.callback_ns_by_site },
                stop: record.retirement,
            } : item);
        }
        if (!record.sampled) failed(record, record.page_id === null ? "display-not-observed" : "position-result-missing",
            record.retirement);
        enqueue(record, true);
    }

    function linkWindow(record, current) {
        if (!record.windows.includes(current.data)) record.windows.push(current.data);
    }

    function sourcePage(effective) {
        return preparation?.pages.find(page => (!page.sent || page === active?.page) &&
            effective.compare(preparation.address.add(page.sourceSpan.separator ?? page.sourceSpan.start)) >= 0 &&
            effective.compare(page.end) < 0);
    }

    function measure(current, kind, run) {
        const counts = current.data.counts;
        const count = counts[kind] = (counts[kind] ?? 0) + 1;
        const begin = clock();
        try {
            if (count > (SPECIMEN_LIMITS[kind] ?? Infinity)) closeWindow(`${kind}-budget`);
            else run();
        } catch (_) {
            current.data.callback_errors++;
        } finally {
            const end = clock();
            if (begin !== null && end !== null) {
                const ns = Number(BigInt(end) - BigInt(begin));
                current.data.timed_callbacks++;
                current.data.callback_ns += ns;
                const timing = current.data.callback_ns_by_site;
                timing[kind] = (timing[kind] ?? 0) + ns;
                if (window === current && current.data.callback_ns >= SPECIMEN_LIMITS.callbackNs) {
                    closeWindow("callback-cost-budget");
                }
            }
        }
    }

    function watch(last = false) {
        if (closed || !preparation || setup !== "available") return;
        closeWindow("next-window");
        const data = { start: tick(), stop: null, counts: {}, timed_callbacks: 0, callback_ns: 0,
            callback_ns_by_site: {}, callback_errors: 0 };
        const current = { listeners: [], inflight: new Set(), data, detailed: 0 };
        const timeoutRecord = last ? active : null;
        window = current;
        if (active) linkWindow(active, current);
        try {
            current.listeners.push(Interceptor.attach(at(0x301b20), {
                onEnter() {
                    if (window !== current) return;
                    measure(current, "parser", () => {
                        this.outer = frames.get(this.threadId);
                        frames.delete(this.threadId);
                        const c = this.context;
                        const rsp = c.rsp;
                        const mode = rsp.add(0xd0).readS32();
                        const source = rsp.add(0x28).readPointer();
                        const offset = rsp.add(0x88).readPointer();
                        const index = offset.isNull() ? 0 : offset.readU64().toNumber();
                        if (source.isNull() || !Number.isSafeInteger(index) || index < 0 || index >= SPECIMEN_LIMITS.source) return;
                        const effective = source.add(index);
                        const page = sourcePage(effective);
                        const failedDecode = preparation.info.decoder_error && effective.compare(preparation.address) >= 0 &&
                            effective.compare(preparation.address.add(preparation.frontier)) < 0;
                        if (!page && !failedDecode) return;
                        // The display cursor confirms the page. Keep a next-page
                        // entry on its own in-flight frame until then.
                        const record = active && (active.page === page || failedDecode) ? active : createRecord(page);
                        if (!active) activate(record);
                        linkWindow(record, current);
                        const base = rsp.sub(0x488);
                        const copy = { entry: tick(), thread_id: this.threadId, nested_under: this.outer?.copy.entry.seq ?? null,
                            caller_rva: rva(this.returnAddress), caller: String(this.returnAddress), mode, stack: String(rsp),
                            parser_base: String(base), source: String(source), input_offset: index,
                            effective_source: String(effective), source_offset_in_preparation: effective.sub(preparation.address).toInt32(),
                            dispatch: [], wrappers: [], draws: [], dispatch_visits: 0, dispatch_skipped: 0,
                            wrapper_visits: 0, draw_visits: 0, dropped: 0, errors: 0, exit: null };
                        const command = c.rcx.add(0x2452);
                        copy.command_owner = String(c.rcx);
                        if (copy.caller_rva === 0x3019c5 && mode === 3) {
                            specimenRead(copy, "entry_command_flag", () => command.readU8());
                        }
                        const length = Math.max(0, record.prepared.end - copy.source_offset_in_preparation);
                        // Copy even when the bytes changed. Repeated identical reads can reference preparation.
                        specimenRead(copy, "active_source", () => {
                            const sourceCopy = specimenSource(effective, length);
                            const delta = copy.source_offset_in_preparation - record.prepared.start;
                            if (sourceCopy.state === "observed" && sourceCopy.hex === record.prepared.hex?.slice(delta * 2)) {
                                return { state: "matches-prepared", bytes: length };
                            }
                            return sourceCopy;
                        });
                        const frame = { record, copy, base, effective, command, detailed: current.detailed++ < 2 };
                        this.frame = frame;
                        current.inflight.add(frame);
                        frames.set(this.threadId, frame);
                    });
                },
                onLeave() {
                    if (window !== current) return;
                    measure(current, "parser_leave", () => {
                        const frame = this.frame;
                        if (frame && !current.inflight.delete(frame)) return;
                        if (current.inflight.has(this.outer)) frames.set(this.threadId, this.outer);
                        else frames.delete(this.threadId);
                        if (!frame || frame.record !== active) return;
                        const copy = frame.copy;
                        copy.exit = tick();
                        if (copy.caller_rva === 0x3019c5 && copy.mode === 3) {
                            specimenRead(copy, "exit_command_flag", () => frame.command.readU8());
                            if (copy.binding?.object) specimenRead(copy, "exit_owner", () =>
                                inspectOwner(ptr(copy.binding.object), frame.effective));
                        }
                        saveFrame(frame);
                    });
                },
            }));
            current.listeners.push(Interceptor.attach(at(0x305970), function () {
                if (window !== current) return;
                measure(current, "wrapper", () => {
                    const frame = frames.get(this.threadId);
                    if (!frame) return;
                    const copy = frame.copy;
                    if (++copy.wrapper_visits > SPECIMEN_LIMITS.runEvents) { copy.dropped++; return; }
                    const wrapper = { ...tick(), registers: {} };
                    copy.wrappers.push(wrapper);
                    for (const name of ["rsp", "rbp", "rcx", "rdx", "r8", "r9"]) {
                        wrapper.registers[name] = String(this.context[name]);
                    }
                    specimenRead(wrapper, "return_rva", () => rva(this.context.rsp.readPointer()));
                });
            }));
            current.listeners.push(Interceptor.attach(sites.draw, function () {
                if (window !== current) return;
                measure(current, "draw", () => {
                    const frame = frames.get(this.threadId);
                    if (!frame) return;
                    const copy = frame.copy;
                    if (++copy.draw_visits > SPECIMEN_LIMITS.runEvents) { copy.dropped++; return; }
                    try { copy.draws.push(specimenDraw(this.context, frame, image, sites, tick())); }
                    catch (_) { copy.errors++; }
                });
            }));
            current.timer = setTimeout(() => {
                closeWindow("window-elapsed");
                if (timeoutRecord && active === timeoutRecord && !active.sampled &&
                    !active.ledger.snapshot().first_terminal_invocation) {
                    failed(active, "observation-timeout", data.stop);
                }
            }, SPECIMEN_LIMITS.windowMs);
        } catch (_) {
            setup = "observer-hook-setup-failed";
            closeWindow("observer-hook-setup-failed");
        }
    }

    function inspectOwner(object, effective) {
        const owner = { object: String(object), typed: dismissal.retainsType(object), current: false };
        if (!owner.typed) return owner;
        owner.vtable = String(object.readPointer());
        owner.flags = object.add(0xb0).readU32();
        let source = object.add(0x7b8).readPointer();
        if (source.isNull()) source = object.add(0x178);
        const index = object.add(0x7c8).readU64().toNumber();
        Object.assign(owner, { source: String(source), input_offset: index });
        if (Number.isSafeInteger(index) && index >= 0 && index < SPECIMEN_LIMITS.source) {
            const start = source.add(index);
            owner.effective = String(start);
            owner.current = (owner.flags & 5) === 1 && (!effective || start.equals(effective));
        }
        return owner;
    }

    function guard(operation) {
        return (...args) => {
            if (closed) return null;
            try { return operation(...args); }
            catch (_) {
                if (active) active.recorder_errors = (active.recorder_errors ?? 0) + 1;
                else setup = "recorder-error";
                return null;
            }
        };
    }

    function stop(reason = "host-detach") {
        if (closed) return { packets: [], dropped, coalesced };
        retire(reason);
        closed = true;
        if (wake !== null) clearImmediate(wake);
        const packets = [...outbox.values()].map(packet);
        outbox.clear();
        return { packets, dropped, coalesced };
    }

    // RPC is called while the script is still loaded so normal shutdown can
    // preserve in-flight evidence and any remaining outbox entries.
    rpc.exports.stopSpecimens = guard(stop);

    return {
        stop: guard(stop),
        prepare: guard((address, instruction, thread) => {
            retire("preparation-replaced");
            const entered = tick();
            let source;
            try { source = specimenSource(address, SPECIMEN_LIMITS.source, true); }
            catch (_) { source = { state: "unreadable" }; }
            preparation = { address, source, frontier: 0, pages: [], info: { generation: ++generation,
                entered, source_copied: tick(), source: String(address), site_rva: rva(instruction), thread_id: thread } };
            return preparation;
        }),
        decoded: guard((prep, pages, failure) => {
            if (!prep || prep !== preparation) return;
            prep.pages = pages;
            prep.info = { ...prep.info, decoded: tick(), bytes_inspected: prep.frontier, decoder_error: failure,
                decoded_pages: pages.length, snapshot_extent: prep.source.bytes ?? 0 };
            if (prep.source.hex !== undefined) prep.source.hex = prep.source.hex.slice(0, prep.frontier * 2);
            if (failure) failed(activate(createRecord(null)), "decode-error", prep.info.decoded);
            if (pages.length || failure) watch();
        }),
        display: guard((id, page, c, capturedNs, thread) => {
            const frame = frames.get(thread);
            const matching = frame?.record.page === page && frame.base.equals(c.rbp) ? frame : null;
            if (active && active.page !== page) retire("page-replaced", { replacement_page_id: id }, Boolean(matching));
            const record = active ?? activate(matching?.record ?? createRecord(page));
            record.page_id = id;
            record.display = { ...tick(), captured_ns: capturedNs ?? null, cursor: String(c.rsi),
                source_offset: c.rsi.sub(preparation.address).toInt32(),
                invocation_seq: matching?.copy.entry.seq ?? null };
            if (!window) watch();
            if (window) linkWindow(record, window);
            windowTimers = SPECIMEN_DELAYS.map((delay, i) => setTimeout(() => watch(i === SPECIMEN_DELAYS.length - 1), delay));
        }),
        cursor: guard((thread, c) => {
            const current = window;
            const frame = frames.get(thread);
            if (!current || !frame || !c.rbp.equals(frame.base)) return;
            const copy = frame.copy;
            const first = ++copy.dispatch_visits === 1;
            if (!first && (!frame.detailed || copy.dispatch.length >= SPECIMEN_LIMITS.dispatchEvents)) {
                copy.dispatch_skipped++;
                return;
            }
            measure(current, "dispatch", () => {
                const offset = c.rsi.compare(frame.effective) >= 0 &&
                    c.rsi.compare(frame.effective.add(SPECIMEN_LIMITS.source)) < 0 ? c.rsi.sub(frame.effective).toInt32() : null;
                const item = { ...tick(), cursor: String(c.rsi), offset, r11: String(c.r11) };
                copy.dispatch.push(item);
                if (offset !== null) specimenRead(item, "lead", () => c.rsi.readU8());
                if (frame.detailed) {
                    specimenRead(item, "parser_locals_hex", () => specimenHex(c.rbp.sub(0x80), 0x80));
                    specimenRead(item, "scratch_prefix_hex", () => specimenHex(c.rbp.add(0x190), 48));
                }
                if (copy.caller_rva !== 0x3019c5 || copy.mode !== 3) return;
                specimenRead(item, "command_flag", () => frame.command.readU8());
                if (!first) return;
                specimenRead(copy, "binding", () => {
                    const object = dismissal.textboxObject(frame.base, true);
                    return object ? inspectOwner(object, frame.effective) : { current: false, status: "caller-chain" };
                });
                const record = frame.record;
                if (copy.binding?.current) {
                    const previous = record.first_binding;
                    if (previous && previous.object !== copy.binding.object) {
                        record.binding_change = { ...item, previous: previous.object, next: copy.binding.object };
                        failed(record, "textbox-replaced", item);
                    }
                    record.first_binding ??= { seq: item.seq, qpc_ns: item.qpc_ns, ...copy.binding };
                    record.bound_object = copy.binding.object;
                }
            });
        }),
        dismiss: guard((object, reason, nextFlags) => {
            if (active?.bound_object !== String(object) || !dismissal.retainsType(object)) return;
            const detail = { object: String(object), next_flags: nextFlags };
            specimenRead(detail, "previous_owner", () => inspectOwner(object, null));
            retire(reason, detail);
        }),
        decision: guard(result => {
            const record = active;
            if (!record || record.page_id !== result.pageId) return;
            const qualified = result.type === "page-runs";
            const { pageId, type, runs, cells, ...detail } = result;
            const event = { ...tick(), mapper: qualified ? "native-qualified" : "native-shadow", ...detail,
                run_count: runs?.length ?? null, cell_count: cells?.length ?? null };
            if (record.decisions.length === 8) record.decisions.splice(1, 1);
            record.decisions.push(event);
            if (qualified && !result.error && result.dismissalBound) {
                record.sampled = true;
                enqueue(record, false);
            } else if (qualified || result.outcome === "unavailable") {
                record.mapper_failure ??= event;
                failed(record, result.error ?? result.reason ?? "unbound-position", event);
            }
        }),
    };
}

if (typeof module !== "undefined" && module.exports) module.exports = { specimenInvocationResult, specimenLedger };
