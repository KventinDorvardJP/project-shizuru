"use strict";

// Japanese Steam build 16668702. The Agent bookSig at 446bd8 prepares
// pages, including previews. 458bad draws one row of the current page.
function installBook(image, captureTime) {
    if (!captureTime()) throw new Error("book clock unavailable");
    const at = rva => image.base.add(rva);
    const untag = field => field.readPointer().sub(field.readU8() & 1);
    let current = null, frame = null, serial = 0, sites;
    try {
        sites = nativeFlushSites(image, nativeRunSites(image));
    } catch (_) {
        // The independently checked row calls still qualify for bound OCR.
    }

    function emit(occurrenceId, state, fields) {
        send({ type: "book", game: "sen3", occurrenceId, state, ...fields });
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

    function binding({ rdi: panel, rbp, rsp }) {
        // HelpMenu also calls this renderer. Require NoteMenu and its own
        // typed info panel, dispatcher and current record.
        if (!rsp.add(0x278).readPointer().equals(at(0x450f10)) ||
            !rsp.add(0x358).readPointer().equals(at(0x39af69))) return null;
        const app = at(0xc3d290).readPointer();
        const menu = app.add(0x1ce8).readPointer().add(0x5a730).readPointer();
        if (!menu.readPointer().equals(at(0x80b0a8)) || !menu.add(0x258).readPointer().equals(panel) ||
            !panel.readPointer().equals(at(0x807120)) || panel.add(0x2c0).readU16() !== 0 ||
            panel.add(0x2c2).readU16() !== 14 || panel.add(0x2c4).readU16() !== 15 ||
            panel.add(0x144).readFloat() !== 1 || panel.add(0x310).readFloat() !== 0) return null;
        const item = panel.add(0x2b8).readPointer();
        if (item.add(0x12).readU16() !== 9) return null;
        const record = item.add(0x18).readPointer();
        const table = app.add(0x20da08).readPointer();
        const script = record.add(0x28).readPointer();
        if (!table.readPointer().equals(at(0x7fddf8)) || script.isNull() ||
            !table.add(0x58).readPointer().equals(script)) return null;
        const tab = menu.add(0x58).readS16();
        let list = null;
        if (tab === 7) {
            // Reproduce 39bcb2 -> 445e80. Collapsed categories continue to
            // draw the last page and are not selected books.
            list = menu.add(0x218).readPointer();
            if (!list.readPointer().equals(at(0x807068)) || list.add(0x7ea).readS16() !== 1 ||
                list.add(0x7ec).readS16() !== 0) return null;
            const index = list.add(0x7fe).readS16() + list.add(0x800).readS16();
            if (index < 0 || index >= list.add(0x2b8).readU32() ||
                !list.add(0x2c0).readPointer().add(index * 8).readPointer().equals(item)) return null;
            const first = table.add(0x50).readPointer();
            const offset = record.sub(first).toInt32();
            if (first.isNull() || offset < 0 || offset % 0x30 || offset / 0x30 >= table.add(0x48).readU32() ||
                !first.add(offset).equals(record)) return null;
        } else if (tab !== 10 || !item.equals(menu.add(0x88)) || !record.equals(menu.add(0xa8))) {
            // 39abed binds a scripted book directly to these embedded fields.
            return null;
        }
        const page = panel.add(0x32a).readS16();
        const total = panel.add(0x328).readS16();
        const count = panel.add(0x2d0).readU32();
        const rows = panel.add(0x2d8).readPointer();
        if (page < 1 || page > total || total >= 99 || page !== panel.add(0x32c).readS16() ||
            !count || count > 15 || rows.isNull()) return null;
        const x = Math.trunc(rbp.sub(0x50).readFloat() + 128);
        const y = Math.trunc(rbp.sub(0x4c).readFloat() + 136);
        if (!(x >= 0 && x < 1920 && y >= 0 && y + 36 <= 1080)) return null;
        return { app, menu, panel, list, item, record, script, page, total, rows, count, x, y,
            commands: app.add(0x2452).readU8() === 0 };
    }

    function unchanged(saved, next) {
        if (!next || saved.page !== next.page || saved.total !== next.total || saved.count !== next.count ||
            saved.x !== next.x || saved.y !== next.y || saved.commands !== next.commands ||
            !["app", "menu", "panel", "item", "record", "script", "rows"].every(k => saved[k].equals(next[k])) ||
            !(saved.list ? next.list && saved.list.equals(next.list) : !next.list)) return false;
        return saved.lines.every(({ cursor, bytes }, i) => {
            const row = next.rows.add(i * 0x28);
            if (row.readFloat() !== 0 || row.add(4).readFloat() !== 48 * i || row.add(12).readFloat() !== 1 ||
                !untag(row.add(16)).equals(cursor)) return false;
            const copy = new Uint8Array(cursor.readByteArray(bytes.length));
            return bytes.every((value, index) => value === copy[index]);
        });
    }

    // The game has already split authored separators into rows. Preserve
    // the raw scalar offsets and identify only the parser's verified commands.
    function project(raw, commands) {
        if (/[\\\x00-\x1f\x7f-\x9f]/.test(raw) || (!commands && raw.includes("#"))) return null;
        const hidden = [], parts = [];
        let offset = 0, dy = 0, text = "";
        for (const match of raw.matchAll(/#(?:00[03]c|-(656|706|810)y|[1-9]\d?R([^#]+)#)/gu)) {
            const before = raw.slice(offset, match.index);
            if (before.includes("#")) return null;
            const start = Array.from(raw.slice(0, match.index)).length;
            hidden.push([start, start + Array.from(match[0]).length]);
            if (match[1]) {
                if (match.index !== 0) return null;
                dy = -Number(match[1]);
            }
            if (before) {
                const marker = match[2] ? match[0].indexOf("R") : match[0].length - 1;
                parts.push({ text: before, caller: match[2] ? 0x3039a5 : 0x303d65,
                    prefix: raw.slice(0, match.index + marker) });
            }
            if (match[2]) parts.push({ text: match[2], ruby: true });
            text += before;
            offset = match.index + match[0].length;
        }
        const tail = raw.slice(offset);
        if (tail.includes("#")) return null;
        if (tail) parts.push({ text: tail });
        return { raw, hidden, parts, dy, text: text + tail };
    }

    function drawRow({ rdi, rsp, rcx, rbx, rdx, r8, r9: cursor }) {
        const { panel, app, rows, count, lines, x, y, commands } = frame;
        const i = lines.length;
        const row = rows.add(i * 0x28);
        if (i >= count || !panel.equals(rdi) || !frame.rsp.equals(rsp) || !app.equals(rcx) ||
            (rbx.toInt32() & 0xffff) !== i || cursor.isNull() || !untag(row.add(16)).equals(cursor) ||
            rdx.toInt32() !== x || r8.toInt32() !== y + 48 * i ||
            rsp.add(0x30).readFloat() !== 1 || rsp.add(0x38).readFloat() !== 36 ||
            rsp.add(0x40).readFloat() !== 1 || rsp.add(0x48).readU32() !== 0 ||
            rsp.add(0x50).readFloat() !== 16 || rsp.add(0xb8).readFloat() !== 1 ||
            rsp.add(0xc0).readU32() !== 3) return stop();
        // 42aa20 builds each row in a 512-byte buffer. 443080 can append
        // empty padding. Keep authored blanks, exclude synthetic padding.
        let length = 0;
        while (length < 512 && cursor.add(length).readU8()) length++;
        if (length === 512) return stop();
        const line = project(length ? cursor.readUtf8String(length) : "", commands);
        const padding = row.add(8).readU32() === 0;
        if (!line || (padding && length) || (!padding && lines.at(-1)?.padding)) return stop();
        lines.push({ ...line, padding, cursor, bytes: new Uint8Array(cursor.readByteArray(length + 1)),
            x, y: r8.toInt32() + line.dy, index: 0, advances: [] });
    }

    function wrapper({ rsp, rbp, r9 }) {
        const line = frame.lines.at(-1);
        if (!line?.text.trim()) return;
        const part = line.parts[line.index];
        if (line.wrapper) throw new Error("missing book draw");
        // A trailing command can leave an empty terminal flush.
        if (!part && !r9.readU8()) return;
        const ruby = part?.ruby;
        if (!part || !rsp.readPointer().equals(ruby ? at(0x303c70) : sites.wrapperCaller) ||
            !rbp.equals(ruby ? frame.base : rsp.add(0x108)) ||
            !r9.equals(frame.base.add(ruby ? 0x290 : 0x190))) throw new Error("book wrapper");
        line.wrapper = rsp;
    }

    function drawRun(c) {
        const line = frame.lines.at(-1);
        if (!line?.text.trim()) return;
        const part = line.parts[line.index];
        const { base } = frame;
        const n = c.rbx.toInt32();
        if (!line.wrapper?.equals(c.r11.add(0x720)) || !part || n < 1 || n > NATIVE_MAX_RUN_BYTES ||
            !hasNativeRunCallers(c, sites) || c.rbp.add(0x188).readFloat() !== 1 ||
            c.rbp.add(0x198).readFloat() !== 1 || !base.readPointer().equals(line.cursor) ||
            base.sub(0x80).readS32() !== 3 || base.sub(0x78).readU8() !== 1 ||
            base.sub(0x24).readFloat() !== line.x || base.sub(0x64).readFloat() !== line.y - line.dy ||
            !c.rdi.equals(base.add(part.ruby ? 0x290 : 0x190)) || c.rdi.add(n).readU8() ||
            c.rdi.readUtf8String(n) !== part.text) throw new Error("book run");
        if (part.ruby) {
            // Direct auxiliary draw at 303c6b. Its reading is never a body cell.
            if (!c.r11.add(0x698).readPointer().equals(base) ||
                c.rbp.add(0x190).readFloat() !== 21 || c.rbp.sub(0x68).readFloat() !== line.y - 15) {
                throw new Error("book ruby");
            }
        } else {
            const flush = nativeFlush(c, base, line, part.caller ? { ...sites, newline: at(part.caller) } : sites);
            if (part.caller ? flush.terminal || line.cursor.readUtf8String(flush.end + 1) !== part.prefix :
                !flush.terminal || flush.end !== line.bytes.length - 1) throw new Error("book flush");
            const run = readNativeRun(c, part.text, true, 0, true);
            if (run.height !== 36 || run.y !== line.y || run.x !== (line.nextX ?? line.x)) {
                throw new Error("book origin");
            }
            // 3039a5/303d65 add integer run widths. Preserve the next
            // measured origin at a join instead of accumulating fractions.
            if (line.advances.length) line.advances[line.advances.length - 1] -= line.fraction;
            const advance = run.advances.reduce((sum, value) => sum + value, 0);
            line.nextX = run.x + Math.trunc(advance);
            line.fraction = advance - Math.trunc(advance);
            line.advances.push(...run.advances);
        }
        line.index++;
        line.wrapper = null;
    }

    function begin(c, threadId) {
        stop();
        const next = binding(c);
        if (!next || c.rbp.sub(0x64).readFloat() !== 1) return retire("binding-lost");
        if (current && unchanged(current, next)) {
            current.drawn = true;
            return;
        }
        retire("replaced");
        const capturedNs = captureTime();
        if (!capturedNs) return;
        const sample = { ...next, capturedNs, threadId, rsp: c.rsp, base: c.rsp.sub(0x850),
            lines: [], listeners: [], native: Boolean(sites) };
        frame = sample;
        sample.timer = setTimeout(() => { if (frame === sample) stop(); }, 400);
        // Only the first complete loop for a changed page needs row calls
        // or shared renderer listeners. No text equality deduplication.
        sample.listeners.push(Interceptor.attach(rowCall, observe(drawRow, sample)));
        if (sites) {
            try {
                for (const [site, fn] of [[sites.wrapper, wrapper], [sites.draw, drawRun]]) {
                    sample.listeners.push(Interceptor.attach(site, function () {
                        if (frame !== sample || !sample.native || threadId !== this.threadId) return;
                        try { fn(this.context); } catch (_) { sample.native = false; }
                    }));
                }
            } catch (_) {
                sample.native = false;
            }
        }
        Interceptor.flush();
    }

    function block(lines) {
        let offset = 0;
        const rows = [], hidden = [], runs = [];
        for (const line of lines) {
            const end = offset + Array.from(line.raw).length;
            hidden.push(...line.hidden.map(([a, b]) => [offset + a, offset + b]));
            if (line.text.trim()) {
                const { x, y, text, advances } = line;
                if (!(y >= 0 && y + 36 <= 1080)) return null;
                rows.push({ start: offset, end, x, y, height: 36, width: Math.min(1920 - x, 29.25 * Array.from(text).length) });
                if (!line.wrapper && line.index === line.parts.length) runs.push({ x, y, height: 36, text, advances });
            }
            offset = end + 1;
        }
        if (!rows.length) return null;
        return { payload: { text: lines.map(line => line.raw).join("\n"), hidden, rows },
            runs: runs.length === rows.length ? runs : null };
    }

    function end(c, threadId) {
        const saved = frame;
        if (!saved || saved.threadId !== threadId) return;
        stop();
        if (!saved.rsp.equals(c.rsp) || saved.lines.length !== saved.count || !unchanged(saved, binding(c))) return;
        // Some books draw the title last, above the prose, using #−Ny.
        const lines = saved.lines.filter(line => !line.padding);
        const title = lines.at(-1)?.dy ? lines.pop() : null;
        if (lines.some(line => line.dy) || (title && title.y + 36 > saved.y)) return;
        const blocks = [title && block([title]), block(lines)].filter(Boolean);
        if (!blocks.length) return;
        current = { ...saved, id: ++serial, drawn: true };
        emit(current.id, "pending", { capturedNs: saved.capturedNs, blocks: blocks.map(entry => entry.payload) });
        if (saved.native) blocks.forEach(({ runs }, blockIndex) => {
            if (runs) emit(current.id, "sampled", { blockIndex, runs });
        });
    }

    function finishPass() {
        stop();
        if (!current?.drawn) return retire("not-drawn");
        current.drawn = false;
    }

    function observe(callback, sample) {
        return function () {
            if (sample && (sample !== frame || sample.threadId !== this.threadId)) return;
            try { callback(this.context, this.threadId); } catch (_) { retire("binding-lost"); }
        };
    }

    function guard(rva, signature) {
        const expected = signature.split(" ").map(s => parseInt(s, 16));
        const bytes = new Uint8Array(at(rva).readByteArray(expected.length));
        if (!expected.every((value, i) => value === bytes[i])) throw new Error("book site mismatch");
        return at(rva);
    }

    let afterPass;
    const rowCall = guard(0x458bad, "e8 de 82 ea ff");
    const selected = () => frame ?? current;
    const close = c => { if (selected()?.menu.equals(c.rcx)) retire("menu-close"); };
    const listeners = [];
    try {
        for (const [rva, signature, callback] of [
            [0x458a93, "41 0f b7 de f3 44 0f 58 25 28 c7 39 00", begin],
            [0x458bca, "4c 39 b7 20 03 00 00", end],
            [0x446b2c, "66 44 89 81 2a 03 00 00", c => {
                if (selected()?.panel.equals(c.rcx)) retire("page-changed");
            }],
            [0x475ad6, "48 39 91 b8 02 00 00", c => {
                if (selected()?.panel.equals(c.rcx) && !selected().item.equals(c.rdx)) retire("selection-changed");
            }],
            [0x447dba, "66 83 bb ea 07 00 00 01", c => {
                if (selected()?.list?.equals(c.rbx)) retire("list-exit");
            }],
            [0x398120, "66 89 51 58 0f b7 ea", c => {
                if (selected()?.menu.equals(c.rcx)) retire("tab-changed");
            }],
            [0x398475, "48 89 6c 24 10", close],
            [0x398710, "48 89 5c 24 08", close],
            [0x2e31dd, "49 8b e3 41 5f", (c, threadId) => {
                finishPass();
                afterPass?.(c, threadId);
            }],
        ]) listeners.push(Interceptor.attach(guard(rva, signature), observe(callback)));
        Interceptor.flush();
    } catch (error) {
        for (const listener of listeners) listener.detach();
        throw error;
    }
    // Share this guarded FieldMap exit with the optional VM observer.
    return callback => { afterPass = callback; };
}
