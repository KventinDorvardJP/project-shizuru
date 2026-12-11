// Loaded only by observe.py on the host-fingerprinted Japanese image.
function systemBody(page) {
    const span = page.sourceSpan;
    const entry = page.lifecycleEntry;
    if (!entry || !span || span.separator !== null || span.boundary !== 2 || !entry.cursor.equals(page.start)) return false;
    const bytes = entry.bytes;
    if (bytes.length > 4096 || bytes.length !== span.end - span.start || bytes[0] !== 11 || bytes.at(-1) !== 2) return false;
    const rows = page.text.split("\n");
    if (new Set(rows).size !== rows.length || rows.length > SPECIMEN_LIMITS.runEvents) return false;
    let start = 1, row = 0;
    for (let i = start; i < bytes.length; i++) {
        if (bytes[i] === 1 || i === bytes.length - 1) {
            if (i <= start || i - start > 96 || !rows[row]?.trim() ||
                entry.cursor.add(start).readUtf8String(i - start) !== rows[row++]) return false;
            start = i + 1;
        } else if (bytes[i] < 32 || bytes[i] === 35 || bytes[i] === 92) return false;
    }
    return row === rows.length;
}

function createSpecimenRecorder(image, runSites, dismissal, clock) {
    const at = offset => image.base.add(offset);
    const rva = p => p.sub(image.base).toUInt32();
    const sites = nativeFlushSites(image, runSites);
    if (!dismissal) throw new Error("System diagnostic requires verified caller sites");
    const writes = [
        { site: 0x489280, hex: "8981b0000000", kind: "close", owner: "rcx", value: "rax", width: 4 },
        { site: 0x48a348, hex: "4889bbb0000000", kind: "reset", owner: "rbx", value: "rdi", width: 8 },
    ];
    for (const w of writes) {
        if (specimenHex(at(w.site), w.hex.length / 2) !== w.hex) throw new Error("System lifetime instruction mismatch");
    }
    let sequence = 0, generation = 0, selected = false, active = null, boundCommand = null;
    let candidates = new Map(), frames = new Map(), sampleHooks = [], lifeHooks = [];
    let sampleTimer, poll, passes = 0, terminals = 0;
    const tick = () => ({ seq: ++sequence, qpc_ns: clock() });
    function emit(event, detail = {}) {
        send({ type: "system-observation", event, pageId: active.id, generation: active.prep.generation,
            ...tick(), ...detail });
    }
    function endSample() {
        clearTimeout(sampleTimer);
        for (const hook of sampleHooks.splice(0)) hook.detach();
        frames.clear();
    }
    function retire(reason, detail = {}) {
        if (!active) return;
        emit("retired", { reason, passes, terminals, inflight: frames.size, ...detail });
        active = null;
        endSample();
        clearInterval(poll);
        for (const hook of lifeHooks.splice(0)) hook.detach();
    }
    function state(object, command) {
        const a = active;
        const manager = command.add(0x1ce8).readPointer();
        const vtable = object.readPointer();
        const info = { object: String(object), manager: String(manager), command: String(command),
            vtable_rva: rva(vtable), current: false };
        if (!vtable.equals(at(0x7f7e90)) || !manager.equals(a.prep.manager) ||
            !manager.add(0x42870).equals(object)) return info;
        let source = object.add(0x7b8).readPointer();
        info.external_source = String(source);
        if (source.isNull()) source = object.add(0x178);
        const index = object.add(0x7c8).readU64();
        const flags = object.add(0xb0).readU32();
        Object.assign(info, { flags, source: String(source), input_offset: index.toString() });
        if (index.compare(4096) >= 0) return info;
        const cursor = source.add(index.toNumber());
        info.effective = String(cursor);
        info.current = (flags & 5) === 1 && cursor.equals(a.cursor) &&
            specimenHex(cursor, a.length) === a.record.prepared.hex;
        return info;
    }
    function dispatch(thread, c) {
        const f = frames.get(thread);
        if (!f || f.inv.dispatch.length >= 2) return;
        const inv = f.inv;
        if (!c.rbp.equals(f.base)) { inv.errors++; return; }
        const saved = dismissal.textboxObject(f.base, true);
        const step = { ...tick(), offset: c.rsi.sub(f.effective).toInt32(), cursor: String(c.rsi),
            lead: c.rsi.readU8(), parser_locals_hex: specimenHex(f.base.sub(0x80), 128),
            scratch_prefix_hex: specimenHex(f.base.add(0x190), 1), command_flag: f.command.readU8(),
            saved_manager: String(f.base.sub(0x20).readPointer()), saved_owner: saved && String(saved) };
        inv.dispatch.push(step);
        if (!saved || !saved.equals(f.owner)) return;
        step.owner = state(saved, f.cmd);
        if (inv.dispatch.length === 1) inv.binding = step.owner;
        if (!boundCommand && step.owner.current && step.offset === 0 &&
            step.saved_manager === step.owner.manager && f.cmd.equals(f.base.sub(0x30).readPointer())) {
            boundCommand = f.cmd;
            emit("bound", { pass: inv.entry.seq, step: step.seq, owner: step.owner });
        }
    }
    function sample() {
        sampleHooks.push(Interceptor.attach(sites.parser, {
            onEnter() {
                const c = this.context, rsp = c.rsp;
                this.previous = frames.get(this.threadId);
                frames.delete(this.threadId);
                if (!active || !this.returnAddress.equals(at(0x3019c5))) return;
                const source = rsp.add(0x28).readPointer();
                const off = rsp.add(0x88).readPointer();
                const index = off.isNull() ? 0 : off.readU64().toNumber();
                const mode = rsp.add(0xd0).readS32();
                if (mode !== 3 || !Number.isSafeInteger(index) || index < 0 || index >= 4096 ||
                    !source.add(index).equals(active.cursor)) {
                    if (c.rbx.equals(active.object)) emit("other-owner-pass", { mode, index });
                    return;
                }
                const base = rsp.sub(0x488), effective = source.add(index), command = c.rcx.add(0x2452);
                const inv = { entry: tick(), caller_rva: rva(this.returnAddress), mode, stack: String(rsp),
                    nested_under: this.previous?.inv.entry.seq ?? null, parser_base: String(base),
                    command_owner: String(c.rcx), entry_owner: state(c.rbx, c.rcx), entry_command_flag: command.readU8(),
                    source: String(source), input_offset: index, effective_source: String(effective),
                    active_source: specimenSource(effective, active.length), dispatch: [], wrappers: [], draws: [],
                    wrapper_visits: 0, draw_visits: 0, dropped: 0, errors: 0 };
                this.frame = { inv, base, effective, command, cmd: c.rcx, owner: c.rbx, occurrence: active };
                frames.set(this.threadId, this.frame);
                passes++;
            },
            onLeave() {
                const f = this.frame;
                if (!active || !sampleHooks.length) return;
                if (this.previous) frames.set(this.threadId, this.previous);
                else frames.delete(this.threadId);
                if (!f || f.occurrence !== active) return;
                const inv = f.inv;
                inv.exit = tick();
                inv.exit_command_flag = f.command.readU8();
                inv.exit_owner = state(this.context.rbx, f.cmd);
                inv.result = specimenInvocationResult(inv);
                if (inv.result === "terminal-body-draw") terminals++;
                if (passes <= 2 || inv.result === "terminal-body-draw") emit("pass", { inv });
                if (terminals >= 2 || passes >= 160) endSample();
            },
        }));
        sampleHooks.push(Interceptor.attach(sites.wrapper, function () {
            const f = frames.get(this.threadId);
            if (!f) return;
            if (++f.inv.wrapper_visits > SPECIMEN_LIMITS.runEvents) { f.inv.dropped++; return; }
            const c = this.context;
            f.inv.wrappers.push({ ...tick(), return_rva: rva(c.rsp.readPointer()),
                registers: { rsp: String(c.rsp), rbp: String(c.rbp), r9: String(c.r9) } });
        }));
        sampleHooks.push(Interceptor.attach(sites.draw, function () {
            const f = frames.get(this.threadId);
            if (!f) return;
            if (++f.inv.draw_visits > SPECIMEN_LIMITS.runEvents) { f.inv.dropped++; return; }
            try { f.inv.draws.push(specimenDraw(this.context, f, image, sites, tick())); }
            catch (_) { f.inv.errors++; }
        }));
        sampleTimer = setTimeout(endSample, 3200);
    }
    function lifetime() {
        for (const w of writes) {
            const pending = new Map();
            const word = obj => w.width === 4 ? String(obj.add(0xb0).readU32()) : obj.add(0xb0).readU64().toString();
            lifeHooks.push(Interceptor.attach(at(w.site), function () {
                const c = this.context, obj = c[w.owner];
                if (!active || !obj.equals(active.object) || !boundCommand) return;
                const pre = { ...tick(), kind: w.kind, width: w.width, owner: state(obj, boundCommand),
                    old: word(obj), operand: w.width === 4 ? String(c[w.value].toUInt32()) : c[w.value].toString(10) };
                pending.set(this.threadId, pre);
                emit("pre-write", { pre });
            }));
            lifeHooks.push(Interceptor.attach(at(w.site + w.hex.length / 2), function () {
                const pre = pending.get(this.threadId);
                if (!pre || !active || !this.context[w.owner].equals(active.object)) return;
                pending.delete(this.threadId);
                retire("post-" + w.kind, { pre, after: word(active.object), owner: state(active.object, boundCommand) });
            }));
        }
        poll = setInterval(() => {
            if (!active || !boundCommand) return;
            try {
                const owner = state(active.object, boundCommand);
                if (!owner.current) retire("binding-loss", { owner });
            } catch (_) { retire("binding-unreadable"); }
        }, 50);
    }
    return {
        prepare(c, thread) {
            retire("preparation-replaced");
            candidates.clear();
            generation++;
            if (selected || !c.rip.equals(at(0x3d96e1))) return null;
            return { generation, manager: c.rdi, source: c.r8, site_rva: rva(c.rip), thread, entered: tick() };
        },
        decoded(prep, pages, error) {
            if (!prep || error) return;
            for (const page of pages) {
                if (systemBody(page)) candidates.set(page, prep);
            }
        },
        display(id, page, c, capturedNs) {
            retire("page-replaced");
            const prep = candidates.get(page);
            if (selected || !prep || !c.rsi.equals(page.start)) return;
            selected = true;
            const { bytes, cursor } = page.lifecycleEntry;
            const span = page.sourceSpan;
            const record = { preparation: { ...prep, manager: String(prep.manager), source: String(prep.source) },
                prepared: { address: String(cursor), span, start: span.start, end: span.end,
                    state: "observed", hex: Array.from(bytes, b => SPECIMEN_HEX[b]).join("") },
                capture_text: page.text, display: { ...tick(), cursor: String(c.rsi), source_offset: c.rsi.sub(prep.source).toInt32(),
                    captured_ns: capturedNs, saved_owner: String(dismissal.textboxObject(c.rbp, false)),
                    manager: String(c.rbp.sub(0x20).readPointer()) } };
            active = { id, prep, cursor, object: prep.manager.add(0x42870), length: bytes.length, record };
            emit("candidate", { record });
            lifetime();
            sample();
        },
        cursor: dispatch,
        decision() {},
        dismiss() {}, // Ordinary PopupMsgWindow notifications do not retire this diagnostic.
        stop() { retire("detach"); },
    };
}
