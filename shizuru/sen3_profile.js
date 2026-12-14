"use strict";

// Japanese Steam build 16668702. The three pinned Agent sites draw the
// title, biography and unlocked detail. The name and each heading have
// separate origins and lookup boundaries. A heading can be a placeholder.
function installProfile(image, captureTime) {
    if (!captureTime()) throw new Error("profile clock unavailable");
    const at = rva => image.base.add(rva);
    const untag = field => field.readPointer().sub(field.readU8() & 1);
    let current = null, frame = null, serial = 0, sites;
    try {
        sites = nativeFlushSites(image, nativeRunSites(image));
    } catch (_) {
        // The selected opaque text calls can still qualify for bound OCR.
    }

    function emit(occurrenceId, state, fields) {
        send({ type: "profile", game: "sen3", occurrenceId, state, ...fields });
    }

    function stop() {
        const previous = frame;
        frame = null;
        if (!previous) return;
        clearTimeout(previous.timer);
        for (const listener of previous.listeners) listener.detach();
    }

    function retire(reason) {
        stop();
        const previous = current;
        current = null;
        if (previous) emit(previous.id, "invalidated", { reason });
    }

    // 308f90 returns the first matching saved word. 473340 selects a table
    // variant for that word. Some distinct profile records share a numeric ID.
    function flagsFor(app, record) {
        const slot = record.readU16();
        const variants = record.add(6).readU16();
        const states = new DataView(app.add(0x364c3c).readByteArray(0x80 * 8));
        for (let p = 0; p < states.byteLength; p += 8) {
            if (states.getUint16(p, true) !== slot) continue;
            const flags = states.getUint16(p + 2, true);
            const eligible = flags & 0x4000 ? variants & 4 : flags & 0x2000 ? variants & 2 : !(variants & 6);
            return eligible ? flags : 0;
        }
        return 0;
    }

    function binding({ rbx: panel, rsi: record, rsp, rbp }) {
        if (!rsp.add(0x318).readPointer().equals(at(0x450e84)) ||
            !rsp.add(0x3f8).readPointer().equals(at(0x39af69))) return null;
        const app = at(0xc3d290).readPointer();
        const menu = app.add(0x1ce8).readPointer().add(0x5a730).readPointer();
        if (!menu.readPointer().equals(at(0x80b0a8)) || menu.add(0x58).readS16() !== 3 ||
            !menu.add(0x238).readPointer().equals(panel) || !panel.readPointer().equals(at(0x807120)) ||
            panel.add(0x2c2).readU16() !== 7 || panel.add(0x144).readFloat() !== 1 ||
            rbp.sub(0x6c).readFloat() !== 1 || app.add(0x2452).readU8()) return null;

        // 445e80. The category list can continue drawing a retained child.
        const list = menu.add(0x1f8).readPointer();
        if (!list.readPointer().equals(at(0x807068)) || list.add(0x7ea).readS16() !== 1 ||
            list.add(0x7ec).readS16() !== 0) return null;
        const index = list.add(0x7fe).readS16() + list.add(0x800).readS16();
        const item = panel.add(0x2b8).readPointer();
        if (index < 0 || index >= list.add(0x2b8).readU32() ||
            !list.add(0x2c0).readPointer().add(8 * index).readPointer().equals(item) ||
            item.add(0x12).readU16() !== 5 || !item.add(0x18).readPointer().equals(record)) return null;
        const table = app.add(0x20d9d8).readPointer();
        const first = table.add(0x50).readPointer();
        const offset = record.sub(first).toInt32();
        if (!table.readPointer().equals(at(0x7fdda8)) || first.isNull() || offset < 0 || offset % 0x78 ||
            offset / 0x78 >= table.add(0x48).readU32() || !first.add(offset).equals(record)) return null;

        // 476259 decodes the entry count. 46fe70 scrolls two visible slots
        // by -176 per step. Withhold the whole display throughout the fade.
        const count = panel.add(0x2c4).readU16();
        const top = panel.add(0x2c8).readS16();
        if (count < 2 || count > 4 || record.add(4).readU16() !== (0x80 << count) ||
            top < 0 || top + 2 > count || panel.add(0x310).readFloat() !== -176 * top ||
            panel.add(0x314).readFloat() !== panel.add(0x318).readFloat()) return null;
        const flags = flagsFor(app, record);
        const x = rbp.sub(0x20).readFloat(), y = rbp.sub(0x1c).readFloat();
        if (!flags || !(x >= 0 && x < 1920 && y >= 0 && y < 1080)) return null;
        return { app, menu, panel, list, item, table, record, index, flags, top, count, x, y };
    }

    function matches(pointer, bytes) {
        const copy = new Uint8Array(pointer.readByteArray(bytes.length));
        return bytes.every((byte, i) => byte === copy[i]);
    }

    function unchanged(saved, next) {
        return next && ["app", "menu", "panel", "list", "item", "table", "record"].every(k => saved[k].equals(next[k])) &&
            ["index", "flags", "top", "count", "x", "y"].every(k => saved[k] === next[k]) &&
            saved.blocks.every(({ field, source, bytes }) =>
                untag(next.record.add(field)).equals(source) && matches(source, bytes));
    }

    function entryIndex(c) {
        const i = c.rdi.toInt32();
        if (i < 0 || i > frame.top + 1 || (c.r15.toInt32() & 0xffff) !== (0x100 << i)) {
            throw new Error("profile slot");
        }
        return i;
    }

    // Only 45b70a copies an unlocked heading from the selected record. The
    // other branch copies UI message 9d into the very same stack buffer.
    function unlocked(c) {
        const i = entryIndex(c);
        if (!(frame.flags & c.rax.toInt32() & (0x100 << i))) return stop();
        frame.unlocked = i;
    }

    function before(c, kind) {
        const { rsp, rbp, rcx, r9: cursor } = c;
        const heading = kind === "heading", name = kind === "name", title = kind === "title";
        const i = heading || kind === "detail" ? entryIndex(c) : -1;
        frame.task = null;
        // 45b4cf subtracts the distance above the window from 30. The
        // zero-only skip at 45b545 still submits negative-opacity slots.
        // Check the draw argument before touching either text pointer.
        if (i >= 0 && i < frame.top) {
            const opacity = rsp.add(0x30).readFloat();
            if (!rcx.equals(frame.app) || !Number.isFinite(opacity) || opacity >= 0 ||
                (!heading && frame.unlocked !== i)) stop();
            return;
        }
        if (heading && !(frame.flags & (0x100 << i))) return;
        const next = frame.plan[frame.blocks.length];
        if (!next || next.kind !== kind || next.i !== i || !rcx.equals(frame.app) ||
            (heading && frame.unlocked !== i) || cursor.isNull()) return stop();
        const { field, x, y } = next;
        const source = untag(frame.record.add(field));
        if (!(heading ? rbp.add(0x70) : source).equals(cursor)) return stop();
        // 45b8ac scales the heading horizontally to fit the 180-unit slot.
        const width = heading ? rbp.sub(0x48).readS32() : 0;
        const stretch = width > 180 ? Math.fround(180 / width) : 1;
        const height = name ? 40 : 36;
        const spacing = title ? 1 : heading ? 0 : 4;
        if (rsp.add(0x30).readFloat() !== 1 || rsp.add(0x38).readFloat() !== height ||
            rsp.add(0x40).readFloat() !== stretch || (name ?
                rsp.add(0x50).readU32() !== 0 || rsp.add(0x58).readU32() !== 3 :
                rsp.add(0x48).readU32() !== 0 || rsp.add(0x50).readFloat() !== spacing ||
                rsp.add(0x58).readU32() !== 0 || rsp.add(0xc0).readU32() !== 3)) return stop();
        let length = 0;
        const limit = heading ? 0x80 : BUFFER_LIMIT;
        while (length < limit && cursor.add(length).readU8()) length++;
        if (!length || length === limit) return stop();
        const bytes = new Uint8Array(cursor.readByteArray(length + 1));
        if (heading && !matches(source, bytes)) return stop();
        const text = cursor.readUtf8String(length);
        const prefix = title && text.startsWith("#147c") ? 5 : 0;
        const body = text.slice(prefix);
        const lines = body.split("\n");
        if (/[#\\\x00-\x09\x0b-\x1f\x7f-\x9f]/.test(body) ||
            lines.length > (heading ? 2 : name || title ? 1 : 3) || lines.some(s => !s.trim())) return stop();
        let start = prefix;
        const rows = lines.map((line, n) => {
            const size = Array.from(line).length;
            // Installed Japanese font maxima are exclusion bounds for OCR.
            // Only measured glyphs create native cells.
            const width = Math.min(heading ? 180 : 1920 - x, size * (name ? 37 * 40 / 48 : 29.25));
            const row = { start, end: start + size, x, y: y + n * (40 + spacing), height, width };
            start = row.end + 1;
            return row;
        });
        if (rows.some(r => r.width <= 0 || r.y + height > 1080)) return stop();
        const payload = { text, rows, ...(prefix ? { hidden: [[0, prefix]] } : {}) };
        const base = name ? null : rsp.sub(title ? 0x590 : 0x6b0);
        frame.task = { field, source, bytes, cursor, base, payload, lines, stretch, offset: prefix, runs: [] };
        frame.blocks.push(frame.task);
    }

    function wrapper(task, { rsp, rbp, r9 }) {
        if (task.wrapper || task.runs.length >= task.lines.length) throw new Error("extra profile wrapper");
        if (task.base ? !rsp.readPointer().equals(sites.wrapperCaller) || !rbp.equals(rsp.add(0x108)) ||
            !r9.equals(task.base.add(0x190)) :
            !rsp.equals(frame.rsp.sub(8)) || !rbp.equals(frame.rbp) || !r9.equals(task.cursor)) {
            throw new Error("profile wrapper");
        }
        task.wrapper = rsp;
    }

    function draw(task, c) {
        const { base, bytes, cursor, offset, runs } = task;
        const row = task.payload.rows[runs.length];
        const text = task.lines[runs.length];
        if (!row || !task.wrapper?.equals(c.r11.add(0x720)) || !hasNativeRunCallers(c, sites) ||
            c.rbp.add(0x188).readFloat() !== 1 || c.rbp.add(0x198).readFloat() !== task.stretch) {
            throw new Error("profile draw");
        }
        if (base) {
            const flush = nativeFlush(c, base, task, sites);
            const end = offset + flush.bytes.length;
            const terminal = runs.length === task.lines.length - 1;
            if (!base.readPointer().equals(cursor) || base.sub(0x80).readS32() !== 3 ||
                base.sub(0x78).readU8() !== 1 || base.sub(0x24).readFloat() !== row.x ||
                base.sub(0x64).readFloat() !== task.payload.rows[0].y ||
                flush.end !== end || flush.terminal !== terminal || bytes[end] !== (terminal ? 0 : 10) ||
                !flush.bytes.every((value, i) => bytes[offset + i] === value) ||
                c.rdi.readUtf8String(flush.bytes.length) !== text) throw new Error("profile flush");
            task.offset = end + 1;
        } else {
            // The name goes directly to 305970, without parser or scratch.
            if (!c.r11.add(0x6a0).readPointer().equals(sites.sharedReturn) || !c.rdi.equals(cursor) ||
                c.rbx.toInt32() !== bytes.length - 1 || !matches(cursor, bytes)) throw new Error("profile name");
        }
        const run = readNativeRun(c, text, true, 0, true);
        if (run.x !== row.x || run.y !== row.y || run.height !== row.height) throw new Error("profile origin");
        runs.push(run);
        task.wrapper = null;
    }

    function begin(c, threadId) {
        stop();
        const next = binding(c);
        if (!next || !c.rcx.equals(next.app) || !untag(next.record.add(0x18)).equals(c.r9) ||
            c.rsp.add(0x30).readFloat() !== 1) return retire("binding-lost");
        if (current && unchanged(current, next)) {
            current.drawn = true;
            return;
        }
        retire("replaced");
        const capturedNs = captureTime();
        if (!capturedNs) return;
        const { x, y, flags, top } = next;
        const plan = [
            { kind: "name", i: -1, field: 0x18, x: x + 88, y: y + 50 },
            { kind: "title", i: -1, field: flags & 0x1000 ? 0x28 : 0x20, x: x + 368, y: y + 138 },
            { kind: "body", i: -1, field: 0x30, x: x + 368, y: y + 182 },
        ];
        for (let i = top; i < top + 2; i++) {
            if (!(flags & (0x100 << i))) continue;
            const origin = y + 362 + (i - top) * 176;
            plan.push({ kind: "heading", i, field: 0x38 + i * 8, x: x + 146, y: origin },
                { kind: "detail", i, field: 0x58 + i * 8, x: x + 370, y: origin });
        }
        const sample = { ...next, capturedNs, threadId, rsp: c.rsp, rbp: c.rbp, plan, blocks: [], listeners: [] };
        frame = sample;
        before(c, "name");
        if (!frame) return;
        sample.timer = setTimeout(() => { if (frame === sample) stop(); }, 400);
        for (const [site, callback] of calls) {
            sample.listeners.push(Interceptor.attach(site, observe(callback, sample)));
        }
        if (sites) {
            try {
                for (const [site, callback] of [[sites.wrapper, wrapper], [sites.draw, draw]]) {
                    sample.listeners.push(Interceptor.attach(site, function () {
                        const task = sample.task;
                        if (frame !== sample || threadId !== this.threadId || !task?.runs) return;
                        try { callback(task, this.context); } catch (_) { task.runs = null; }
                    }));
                }
            } catch (_) {
                // Failed native installation cannot invalidate the source.
                sample.task.runs = null;
            }
        }
        Interceptor.flush();
    }

    function end(c, threadId) {
        const saved = frame;
        if (!saved || threadId !== saved.threadId) return;
        stop();
        if (!c.rsp.equals(saved.rsp) || saved.blocks.length !== saved.plan.length ||
            !unchanged(saved, binding(c))) return;
        current = { ...saved, id: ++serial, drawn: true };
        emit(current.id, "pending", { capturedNs: saved.capturedNs, blocks: saved.blocks.map(b => b.payload) });
        saved.blocks.forEach(({ runs, lines, wrapper }, blockIndex) => {
            if (!wrapper && runs?.length === lines.length) emit(current.id, "sampled", { blockIndex, runs });
        });
    }

    function finishPass() {
        stop();
        if (!current?.drawn) return retire("not-drawn");
        current.drawn = false;
    }

    function observe(callback, sample) {
        return function () {
            if (sample && (sample !== frame || this.threadId !== sample.threadId)) return;
            try {
                const c = this.context;
                if (sample && (!c.rsp.equals(sample.rsp) || !c.rbx.equals(sample.panel) ||
                    !c.rsi.equals(sample.record) || !c.rbp.equals(sample.rbp))) return stop();
                callback(c, this.threadId);
            } catch (_) {
                retire("binding-lost");
            }
        };
    }

    function guard(rva, signature) {
        const expected = signature.split(" ").map(s => parseInt(s, 16));
        const actual = new Uint8Array(at(rva).readByteArray(expected.length));
        if (!expected.every((v, i) => actual[i] === v)) throw new Error("profile site mismatch");
        return at(rva);
    }

    // Observe only the first complete display of a changed selection. End
    // each sampling window before e.g. the next heading's width calculation.
    const done = () => { frame.task = null; };
    const calls = [
        [0x45adaa, "48 8b 8b 90 02 00 00", done],
        [0x45b1d0, "e8 ab 66 ea ff", c => before(c, "title")],
        [0x45b1d5, "f3 0f 10 05 63 f5 38 00", done],
        [0x45b297, "e8 74 61 ea ff", c => before(c, "body")],
        [0x45b29c, "44 0f b7 ab c4 02 00 00", done],
        [0x45b70a, "0f b6 44 fe 38", unlocked],
        [0x45b984, "e8 87 5a ea ff", c => before(c, "heading")],
        [0x45b989, "0f b7 16 48 8b 0d fd 18 7e 00", done],
        [0x45ba72, "e8 99 59 ea ff", c => before(c, "detail")],
        [0x45ba77, "44 0f 28 de f3 0f 10 75 84", done],
    ].map(([rva, signature, fn]) => [guard(rva, signature), fn]);
    const selected = () => frame ?? current;
    const close = c => { if (selected()?.menu.equals(c.rcx)) retire("menu-close"); };
    const listeners = [];
    try {
        for (const [rva, signature, callback] of [
            [0x45ada5, "e8 c6 ab ea ff", begin],
            [0x45bbf3, "44 0f 28 bc 24 50 02 00 00", end],
            [0x46feae, "f3 0f 10 1d 66 c6 37 00", c => {
                if (selected()?.panel.equals(c.rcx)) retire("scroll");
            }],
            [0x475aea, "41 be 00 01 00 00", c => {
                if (selected()?.panel.equals(c.rcx)) retire("selection-changed");
            }],
            [0x447dd0, "48 83 c4 20 5b", c => {
                if (selected()?.list.equals(c.rbx)) retire("list-exit");
            }],
            [0x398105, "48 89 6c 24 10", c => {
                if (selected()?.menu.equals(c.rcx)) retire("tab-changed");
            }],
            [0x39847a, "48 89 74 24 18", close],
            [0x398715, "48 89 74 24 10", close],
            // Both FieldMap exits, after the other surfaces' listeners.
            [0x2e31e2, "41 5e 41 5d 41 5c", finishPass],
        ]) listeners.push(Interceptor.attach(guard(rva, signature), observe(callback)));
        Interceptor.flush();
    } catch (error) {
        for (const listener of listeners) listener.detach();
        throw error;
    }
}
