"use strict";

// Japanese Steam build 16668702. The two owner passes never lend each
// other a selection. A sheet and its list belong to one envelope pass.
function installQuest(image, captureTime, onPass) {
    if (!captureTime()) throw new Error("quest clock unavailable");
    const lookup = typeof SHIZURU_QUEST_LOOKUP !== "undefined" && SHIZURU_QUEST_LOOKUP;
    const at = rva => image.base.add(rva);
    const untag = p => p.readPointer().sub(p.readU8() & 1);
    const plain = s => !/[#\\\x00-\x1f\x7f-\x9f]/u.test(s);
    const scalarCount = s => Array.from(s).length;
    const width = run => run.advances.reduce((sum, advance) => sum + advance, 0);
    let serial = 0, current = null, frame = null, preparation = null, sites;
    const listListeners = [];

    function guard(rva, code) {
        const expected = code.split(" ").map(s => parseInt(s, 16));
        const actual = new Uint8Array(at(rva).readByteArray(expected.length));
        if (!expected.every((b, i) => b === actual[i])) throw new Error("quest site mismatch");
        return at(rva);
    }

    function check(ok) {
        if (!ok) throw new Error("quest binding lost");
    }

    function emit(occurrenceId, state, fields) {
        send({ type: "quest", game: "sen3", occurrenceId, state, ...fields });
    }

    function detach(listeners) {
        while (listeners.length) listeners.pop().detach();
    }

    function stop() {
        const f = frame;
        frame = null;
        if (!f) return;
        clearTimeout(f.timer);
        detach(f.listeners);
    }

    function retire(reason) {
        stop();
        detach(listListeners);
        const previous = current;
        current = null;
        if (previous) emit(previous.id, "invalidated", { reason });
    }

    function finishPass() {
        if (frame || !current?.drawn) return retire("not-drawn");
        current.drawn = false;
    }

    function read(cursor, limit) {
        check(!cursor.isNull());
        let n = 0;
        while (n < limit && cursor.add(n).readU8()) n++;
        check(n < limit);
        return { cursor, bytes: new Uint8Array(cursor.readByteArray(n + 1)), text: n ? cursor.readUtf8String(n) : "" };
    }

    function matches({ cursor, bytes }, pointer = cursor) {
        const now = new Uint8Array(pointer.readByteArray(bytes.length));
        return bytes.every((v, i) => now[i] === v);
    }

    // Group 1 of 27a850 and 27a7f0. Validate the table and element before
    // trusting either tagged string. A title alone proves no text unlocks.
    function member(table, p, offset, stride) {
        const first = table.add(offset + 8).readPointer();
        const delta = p.sub(first).toInt32();
        return !first.isNull() && delta >= 0 && delta % stride === 0 &&
            delta / stride < table.add(offset).readU32() && first.add(delta).equals(p);
    }

    function questTable(app) {
        const table = app.add(0x20d9d0).readPointer();
        check(table.readPointer().equals(at(0x7fdd78)) && !app.add(0x2452).readU8());
        return table;
    }

    // 475e5b assembles unlocked slots in saved order. 476030 is an
    // append, not a draw. Keep only slot ownership and row boundaries.
    function prepare(c, threadId) {
        const panel = c.rdi;
        if ((frame ?? current)?.panel?.equals(panel)) retire("selection-changed");
        preparation = { panel, record: c.rbx.add(0x18).readPointer(), parts: [], threadId };
    }

    function append(c, threadId) {
        const p = preparation;
        if (!p || p.threadId !== threadId || !p.panel.equals(c.rdi)) return;
        const slot = c.rax.add(2).readU8();
        if (p.complete || p.parts.length >= 32 || !p.record.equals(c.r14) || !p.panel.equals(c.rcx) ||
            c.rax.readU16() !== p.record.readU16() || !untag(c.rax.add(8)).equals(c.rdx) ||
            c.rsi.add(c.r12.toInt32()).readU8() !== slot) {
            preparation = null;
            return;
        }
        p.parts.push({ slot, record: c.rax, cursor: c.rdx, start: c.rdi.add(0x2d0).readU32() });
    }

    function beforePadding(c, threadId) {
        const p = preparation;
        if (p && p.threadId === threadId && p.panel.equals(c.rdi) && p.record.equals(c.r14)) {
            p.complete = true;
            p.total = c.rdi.add(0x2d0).readU32();
        }
    }

    function notebook(c) {
        const { rsp, rbp, rdi: panel } = c;
        check(rsp.add(0x318).readPointer().equals(at(0x450e38)) &&
            rsp.add(0x3f8).readPointer().equals(at(0x39af69)));
        const app = at(0xc3d290).readPointer();
        const menu = app.add(0x1ce8).readPointer().add(0x5a730).readPointer();
        check(menu.readPointer().equals(at(0x80b0a8)) && menu.add(0x58).readS16() === 1 &&
            menu.add(0x228).readPointer().equals(panel) && panel.readPointer().equals(at(0x807120)) &&
            panel.add(0x2c2).readU16() === 3 && panel.add(0x144).readFloat() === 1);
        const list = menu.add(0x1e8).readPointer(), item = panel.add(0x2b8).readPointer();
        check(list.readPointer().equals(at(0x807068)) && list.add(0x7ea).readS16() === 1 &&
            list.add(0x7ec).readS16() === 0);
        const index = list.add(0x7fe).readS16() + list.add(0x800).readS16();
        check(index >= 0 && index < list.add(0x2b8).readU32() &&
            list.add(0x2c0).readPointer().add(8 * index).readPointer().equals(item) &&
            item.add(0x12).readU16() === 3);
        const table = questTable(app), record = item.add(0x18).readPointer();
        check(member(table, record, 0x68, 40));
        const key = record.readU16(), flags = record.add(2).readU8(), title = untag(record.add(0x18));
        const count = panel.add(0x2d0).readU32(), rows = panel.add(0x2d8).readPointer();
        const top = panel.add(0x2c8).readS16();
        const x = rbp.sub(0x38).readFloat(), y = rbp.sub(0x34).readFloat();
        check(key >= 1 && key <= 72 && count >= 9 && count <= 128 && !rows.isNull() &&
            panel.add(0x2c4).readU16() === 9 && top >= 0 && top + 9 <= count &&
            panel.add(0x310).readFloat() === 48 * top &&
            panel.add(0x314).readFloat() === panel.add(0x318).readFloat() &&
            x >= 0 && x + 203 < 1920 && y >= 0 && y + 706 <= 1080);

        // Reproduce 3b3ae0, 3b3b10 and 3b3430. A mask change matters even
        // if the selected row, prepared buffers and scroll offset are reused.
        const saved = new DataView(app.add(0x36f4a0 + 0x418 + key * 64).readByteArray(0x2c));
        const mask = saved.getUint32(0x28, true), order = [];
        for (let i = 0; i < 32; i++) {
            const slot = saved.getUint8(4 + i);
            if (slot === 255) break;
            check(slot < 32);
            if (mask & (1 << slot)) order.push(slot);
        }
        const p = preparation;
        const plan = lookup && p?.complete && p.panel.equals(panel) && p.record.equals(record) &&
            Math.max(9, p.total) === count && p.parts.length === order.length &&
            p.parts.every((part, i) => part.slot === order[i] && member(table, part.record, 0x88, 24) &&
                part.record.readU16() === key && part.record.add(2).readU8() === part.slot &&
                untag(part.record.add(8)).equals(part.cursor)) ? p : null;
        const signature = [app, menu, list, panel, item, index, table, record, title, key, flags, count, rows,
            top, x, y, mask, order, Boolean(plan)].join("/");
        return { surface: "notebook", signature, app, menu, list, panel, record, title, flags, key, rows, top, plan, x, y };
    }

    function envelope(c) {
        const app = at(0xc3d290).readPointer(), manager = app.add(0x36f4b0);
        check(c.rdi.equals(manager) && manager.readPointer().equals(manager.sub(16)) &&
            c.rsp.add(0xd8).readPointer().equals(at(0x2e30ad)));
        const mode = manager.add(0x2ca).readU16(), open = mode === 2;
        const modal = app.add(0x20a2e8).readU16() === 1 && (app.add(0x20a3a0).readU32() & 8);
        check((mode === 1 || open) && !modal);
        const list = manager.add(8).readPointer(), inner = list.add(0x290), sheet = manager.add(16);
        check(list.readPointer().equals(at(0x8126b0)) && inner.readPointer().equals(at(0x812550)) &&
            sheet.readPointer().equals(at(0x8051a8)) && list.add(0x144).readFloat() === 1 &&
            sheet.add(0x144).readFloat() === (open ? 1 : 0) && !(list.add(0x28).readU32() & 1));
        const count = list.add(0x448).readU32(), items = list.add(0x450).readPointer();
        const top = list.add(0x412).readS16(), cap = list.add(0x410).readS16();
        const selected = list.add(0x40c).readS16(), pitch = list.add(0x45c).readS32();
        const visible = Math.min(count - top, cap);
        check(count >= 1 && count <= 7 && top >= 0 && selected >= 0 && selected < visible && pitch >= 36 &&
            list.add(0x49c).readU16() === 4 && list.add(0x468).readFloat() === 1);
        const key = items.add(32 * (top + selected) + 8).readU32();
        check(key >= 1 && key <= 72);
        // A retained sheet pointer outlives Back. Never consult it in list mode.
        let record, title, flags, body, request, lines, length;
        if (open) {
            const table = questTable(app);
            record = sheet.add(0x290).readPointer();
            body = sheet.add(0x298).readPointer();
            check(member(table, record, 0x68, 40) && member(table, body, 0x88, 24) &&
                record.readU16() === key && body.readU16() === key && body.add(2).readU8() === 31);
            title = untag(record.add(0x18));
            flags = record.add(2).readU8();
            request = untag(body.add(8));
            lines = sheet.add(0x2a8).readPointer();
            length = sheet.add(0x2a0).readU32();
            check(length >= 1 && length <= 12 && !lines.isNull());
        }
        const signature = [app, list, items, count, top, selected, cap, pitch, key, mode, record, title, flags,
            body, request, lines, length, sheet.add(0x60).readU32(), sheet.add(0x64).readU32(),
            ...[0x78, 0x7c, 0xe0, 0xe4, 0xe8, 0x1d0].map(offset => inner.add(offset).readU32())].join("/");
        return { surface: open ? "sheet" : "envelope", signature, app, sheet, inner, top, pitch, visible, items,
            key, selected, title, flags, request, lines, length };
    }

    // Keep the Japanese as supplied. The two preparation routines split
    // LF into individual draw operands, including empty and space-only rows.
    function sources(f) {
        const capture = (cursor, limit) => {
            const source = read(cursor, limit);
            f.sources.push(source);
            return source.text;
        };
        if (f.title) {
            f.name = capture(f.title, 128);
            check(f.name.trim() && plain(f.name));
        }
        if (f.request && lookup) {
            f.prose = capture(f.request, 512).split("\n");
            check(f.prose.length === f.length);
        }
        if (f.plan) {
            const rows = [];
            for (const { start, cursor, slot } of f.plan.parts) {
                check(start === rows.length);
                for (const text of capture(cursor, 512).split("\n")) rows.push({ slot, text });
            }
            check(rows.length === f.plan.total);
            f.prose = rows.slice(f.top, f.top + 9);
        }
    }

    function call(c, role, cursor, x, y, height, slot, suffix = "") {
        const { rsp } = c, f = frame;
        check(c.rcx.equals(f.app) && cursor.equals(c.r9) && !cursor.isNull() &&
            rsp.add(0x30).readFloat() === 1 && rsp.add(0x38).readFloat() === height &&
            rsp.add(0x40).readFloat() === 1 && rsp.add(0xc0).readU32() === 3 &&
            x >= 0 && x < 1920 && y >= 0 && y + height <= 1080);
        const i = f.index++;
        if (f.reuse) {
            const line = current.tasks[i];
            check(line && line.role === role && line.slot === slot && line.x === x && line.y === y &&
                line.cursor.equals(cursor) && matches(line));
            return line;
        }
        const source = read(cursor, role === "title" ? 256 : 128);
        const text = role === "title" ? f.name : source.text;
        check((role !== "title" || source.text === text + suffix) &&
            (role !== "row" || text.trim()) && (plain(text) || role === "divider"));
        const base = rsp.sub(role === "row" || (role === "title" && f.panel) ? 0x6b0 : 0x850);
        const line = { ...source, role, slot, text, suffix, base, rsp, x, y, height, right: 1920 };
        f.tasks.push(line);
        if (role !== "divider" && text.trim()) f.task = line;
        return line;
    }

    function beginNotebook(c, threadId) {
        const n = notebook(c);
        check(c.rsi.equals(n.record));
        start(n, c, threadId);
        const suffix = n.flags & 2 ? "#911c【必須】" : n.flags & 4 ? "#911c【準必須】" : "";
        call(c, "title", c.rbp.sub(0x10), Math.fround(n.x + 202.88), n.y + 74, 36, 0, suffix);
    }

    function notebookRow(c) {
        const f = frame, i = f.rowsSeen++;
        check(f.rsp.equals(c.rsp) && f.panel.equals(c.rdi) && (c.rbx.toInt32() & 0xffff) === f.top + i && i < 9);
        if (!f.plan || f.top + i >= f.plan.total) return;
        const row = f.rows.add(40 * (f.top + i));
        const x = Math.trunc(f.x + 80), y = Math.trunc(f.y + 286) + 48 * i;
        check(row.readFloat() === 0 && row.add(4).readFloat() === 48 * i && row.add(12).readFloat() === 1 &&
            c.rdx.toInt32() === x && c.r8.toInt32() === y);
        const expected = f.prose[i];
        const role = expected.slot === 31 ? "description" :
            /^#666c[◆\s]+$/u.test(expected.text) ? "divider" : "progress";
        const line = call(c, role, untag(row.add(16)), x, y, 36, expected.slot);
        check(line.text === expected.text);
    }

    function beginEnvelope(c, threadId) {
        start(envelope(c), c, threadId);
    }

    function listRow(c) {
        const f = frame;
        if (!c.rsi.equals(f.inner)) return;
        const { rbp, rsp } = c;
        const index = rbp.sub(0x68).readS32(), slot = index - f.top;
        // 440e99 can submit zero-alpha neighbors on either side of the
        // window. Never even dereference their strings.
        if (slot < 0 || slot >= f.visible) return check(rsp.add(0x30).readFloat() === 0);
        const item = f.items.add(index * 32), key = item.add(8).readU32();
        const x = rbp.sub(0x60).readS32(), y = rbp.sub(0x78).readS32();
        check(slot === f.rowsSeen++ && f.rsp.sub(0x4c0).equals(rsp) &&
            rsp.add(0x358).readPointer().equals(at(0x44fb1f)) && key >= 1 && key <= 72 &&
            c.rdi.toInt32() === key && c.r12.toInt32() === index * 32 &&
            rbp.sub(0x70).readS32() === slot * f.pitch);
        const row = call(c, "row", untag(item), x, y, 36, slot);
        if (f.reuse) check(row.key === key);
        else row.key = key;
        if (slot === f.selected) {
            check(key === f.key && (!f.title || row.text === f.name));
            f.name = row.text;
        }
        f.row = row;
    }

    function badge(c) {
        const f = frame, row = f.row;
        if (!c.rsi.equals(f.inner) || c.rsp.add(0x30).readFloat() === 0) return;
        const right = c.rdx.toInt32();
        check(row && row.rsp.equals(c.rsp) && c.rdi.toInt32() === row.key && c.r8.toInt32() === row.y &&
            right > row.x && right <= 1920);
        if (f.reuse) check(row.right === right);
        else row.right = right;
        f.row = null;
        f.badges++;
    }

    function sheetCall(c, subject) {
        const f = frame, z = c.rsp;
        if (f.surface !== "sheet") return check(z.add(0x30).readFloat() === 0);
        check(f.rsp.sub(0x250).equals(z) && c.rdi.equals(f.sheet) &&
            z.add(0x248).readPointer().equals(at(0x3b54a2)));
        const x = c.rdx.toInt32(), y = c.r8.toInt32();
        if (subject) {
            check(!f.subject && f.rowsSeen === f.visible);
            f.subject = call(c, "title", z.add(0xe0), x, y, 29, 0, f.flags & 2 ? "#911c【必須】" : "");
            return;
        }
        if (!lookup) return;
        const i = f.requests++;
        check(f.subject && i < f.length && c.rbx.toInt32() === i &&
            x === f.subject.x - 85 && y === f.subject.y + 96 + 32 * i);
        const line = call(c, "request", untag(f.lines.add(8 * i)), x, y, 29, i);
        check(line.text === f.prose[i]);
    }

    function afterCall(c) {
        if (frame.task) check(frame.task.rsp.equals(c.rsp));
        frame.task = null;
    }

    // Only the changed, opaque pass observes the shared body renderer.
    // nativeFlush's normal 96-byte limit and allowed routes remain intact.
    function draw(c) {
        const line = frame.task;
        if (!line || line.failed || !hasNativeRunCallers(c, sites)) return;
        try {
            const { base, cursor, suffix, x, y, height } = line;
            check(base.readPointer().equals(cursor) && base.add(0x488).readPointer().equals(at(0x30182a)) &&
                base.sub(0x80).readS32() === 3 && base.sub(0x78).readU8() === 1 &&
                base.sub(0x24).readFloat() === x && base.sub(0x64).readFloat() === y &&
                c.rbp.add(0x188).readFloat() === 1 && c.rbp.add(0x198).readFloat() === 1);
            const split = suffix && !line.run;
            const maxBytes = line.role === "request" || line.role === "description" ? 99 : NATIVE_MAX_RUN_BYTES;
            const flush = boundedNativeFlush(c, base, line, split ? { ...sites, newline: at(0x303d65) } : sites, maxBytes);
            const text = line.run ? suffix.slice(5) : line.text;
            check(!line.complete && c.rdi.readUtf8String(flush.bytes.length) === text);
            // 302f09 flushes before consuming the final 'c' in #911c.
            // The next flush must consume the exact remaining badge.
            if (split) check(!flush.terminal && flush.end + 1 === flush.bytes.length + 4);
            else check(flush.terminal && flush.end === line.bytes.length - 1);
            const run = readNativeRun(c, text, true, 0, true);
            check(run.height === height && run.y === y && run.x + width(run) <= 1920);
            if (!line.run) {
                check(run.x === x);
                line.run = run;
            } else {
                // 29ee30 truncates the accumulated width before 303d65
                // starts the badge. Cap the last cell at its measured start.
                const advances = line.run.advances;
                const total = width(line.run);
                check(suffix && run.x === Math.fround(x + Math.trunc(Math.fround(total))));
                advances[advances.length - 1] -= Math.max(0, x + total - run.x);
                check(advances.at(-1) > 0);
            }
            line.complete = !split;
        } catch (_) {
            line.failed = true;
        }
    }

    function blocks(f) {
        const result = [];
        let block = null;
        for (const line of f.tasks) {
            const { role, text, slot, run } = line;
            // Submit only fully measured rows. A rejected row also breaks
            // dictionary continuity. A real blank consumes its exact span.
            const edge = role === "row" && f.subject ? Math.min(line.right, f.subject.x - 146) : line.right;
            if (role === "divider" || (text.trim() && (line.failed || !line.complete || run.x + width(run) > edge))) {
                block = null;
                continue;
            }
            if (!block || block.role !== role || role === "row" ||
                (role === "progress" && (slot !== block.slot || text.startsWith("・")))) {
                block = { role, slot, text: "", rows: [], runs: [], count: 0 };
                result.push(block);
            }
            if (block.count++) block.text += "\n";
            const start = scalarCount(block.text);
            block.text += text;
            if (text.trim()) {
                const { x, y, height } = run, end = start + scalarCount(text);
                block.rows.push({ start, end, x, y, height });
                block.runs.push({ ...run, start, end });
            }
        }
        return result.filter(b => b.runs.length);
    }

    function unchanged(next, saved) {
        return saved && next.signature === saved.signature && next.plan === saved.plan &&
            saved.sources.every(source => matches(source));
    }

    function start(next, c, threadId) {
        if (frame) retire("interrupted");
        const reuse = unchanged(next, current) && threadId === current.threadId;
        if (!reuse) retire("replaced");
        const f = frame = { ...next, threadId, rsp: c.rsp, reuse, listeners: [], sources: [], tasks: [],
            rowsSeen: 0, badges: 0, requests: 0, index: 0 };
        if (reuse) {
            f.name = current.name;
            f.prose = current.prose;
            return;
        }
        f.capturedNs = captureTime();
        check(f.capturedNs);
        sources(f);
        // 4414e9 is shared by unrelated menus. Keep its call and badge
        // listeners only while this envelope is active.
        if (!f.panel) {
            for (const [site, callback] of listCalls) {
                listListeners.push(Interceptor.attach(site, observe(callback, "envelope")));
            }
        }
        f.timer = setTimeout(() => { if (frame === f) retire("sample-timeout"); }, 400);
        if (sites) {
            try {
                for (const site of f.panel ? notebookReturns : envelopeReturns) {
                    f.listeners.push(Interceptor.attach(site, observe(afterCall, f)));
                }
                f.listeners.push(Interceptor.attach(sites.draw, observe(draw, f)));
            } catch (_) {
                // A failed metric observer cannot decide the English name.
                detach(f.listeners);
            }
        }
        Interceptor.flush();
    }

    function end(c, threadId) {
        const f = frame;
        check(f.rsp.equals(c.rsp) && f.threadId === threadId && f.name &&
            (f.panel ? f.rowsSeen === 9 : f.rowsSeen === f.visible && f.badges === f.visible &&
                (f.surface !== "sheet" || (f.subject && (!lookup || f.requests === f.length)))));
        if (f.reuse) {
            check(f.index === current.tasks.length);
            current.drawn = true;
            return stop();
        }
        stop();
        const next = f.panel ? notebook(c) : envelope(c);
        check(unchanged(next, f) && f.tasks.every(line => line.role === "title" || matches(line)));
        const measured = sites ? blocks(f) : [];
        current = { ...f, id: ++serial, drawn: true };
        emit(current.id, "pending", { capturedNs: f.capturedNs, surface: f.surface, key: f.key, title: f.name,
            blocks: measured.map(({ role, text, rows }) => ({ role, text, rows })) });
        measured.forEach(({ runs }, blockIndex) => emit(current.id, "sampled", { blockIndex, runs }));
    }

    function observe(callback, sample) {
        return function () {
            if (sample && (!frame || this.threadId !== frame.threadId ||
                (typeof sample === "string" ? sample !== (frame.panel ? "notebook" : "envelope") : sample !== frame))) return;
            try {
                callback(this.context, this.threadId);
            } catch (_) {
                if (callback === prepare || callback === append || callback === beforePadding) preparation = null;
                retire("binding-lost");
            }
        };
    }

    const listCalls = [
        [0x4414e9, "e8 22 ff eb ff", listRow],
        [0x441983, "e8 08 f5 eb ff", badge],
    ].map(([rva, code, callback]) => [guard(rva, code), callback]);
    const notebookReturns = [
        [0x46561c, "48 8b 0d 6d 7c 7d 00"],
        [0x46636f, "0f 10 45 a8 48 8d 45 90"],
    ].map(args => guard(...args));
    const envelopeReturns = [
        [0x4414ee, "44 88 6d 8c 45 0f 28 de"],
        [0x3b5bc5, "48 8b 8f 90 02 00 00"],
        [0x3b5fc1, "83 c6 20 ff c3"],
    ].map(args => guard(...args));
    if (lookup) {
        try {
            guard(0x303d60, "e8 8b 11 00 00");
            sites = nativeFlushSites(image, nativeRunSites(image));
        } catch (_) {
            // The title can still be identified from the opaque call.
        }
    }
    const selected = () => frame ?? current;
    const menuExit = reason => c => { if (selected()?.menu?.equals(c.rcx)) retire(reason); };
    const hooks = [
        [0x465617, "e8 f4 bd e9 ff", beginNotebook],
        [0x46636a, "e8 21 ab e9 ff", notebookRow, "notebook"],
        [0x466415, "f3 0f 58 3d 27 ee 38 00", end, "notebook"],
        [0x475af0, "45 8b c6 33 d2", c => {
            if (selected()?.panel?.equals(c.rdi)) retire("selection-changed");
        }],
        [0x472941, "f3 0f 10 15 d3 9b 37 00", c => {
            if (selected()?.panel?.equals(c.rbx)) retire("scroll");
        }],
        [0x447db5, "e8 56 da 02 00", c => {
            if (selected()?.list?.equals(c.rbx)) retire("list-exit");
        }],
        [0x39810a, "48 89 74 24 18", menuExit("tab-changed")],
        [0x39847f, "48 89 7c 24 20", menuExit("menu-close")],
        [0x398722, "b8 ff ff ff ff", menuExit("menu-exit")],
        [0x3b535b, "e8 f0 12 00 00", beginEnvelope],
        [0x3b54b6, "44 0f 28 84 24 a0 00 00 00", end, "envelope"],
        [0x3b5bc0, "e8 cb b2 f4 ff", c => sheetCall(c, true), "envelope"],
    ];
    if (lookup) hooks.push(
        [0x475e5b, "c7 87 c2 02 00 00 03 00 09 00", prepare],
        [0x476030, "e8 eb 49 fb ff", append],
        [0x476043, "0f b7 97 c4 02 00 00", beforePadding],
        [0x3b5fbc, "e8 cf ae f4 ff", c => sheetCall(c, false), "envelope"],
    );
    if (!onPass) hooks.push([0x2e31d5, "49 8b 6b 38 49 8b 73 40", finishPass]);
    const listeners = [];
    try {
        for (const [rva, code, callback, scope] of hooks) {
            listeners.push(Interceptor.attach(guard(rva, code), observe(callback, scope)));
        }
        Interceptor.flush();
        onPass?.(finishPass);
    } catch (error) {
        detach(listeners);
        throw error;
    }
}
