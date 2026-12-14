"use strict";

// Japanese Steam build 16668702. The pinned MIT Agent script's 455689 call
// renders both the description and a placeholder. Only the current, unlocked
// Battle Notebook child selection can own a dictionary occurrence.
function installNotebook(image, captureTime) {
    if (!captureTime()) throw new Error("notebook clock unavailable");
    const at = rva => image.base.add(rva);
    const root = at(0xc3d290);
    let current = null;
    let serial = 0;
    let sample = null;
    let sites;
    try {
        sites = nativeFlushSites(image, nativeRunSites(image));
    } catch (_) {
        // The selected source and lifetime can still support bound OCR.
    }

    function emit(occurrenceId, state, fields) {
        send({ type: "notebook", game: "sen3", occurrenceId, state, ...fields });
    }

    function stopSample() {
        const frame = sample;
        sample = null;
        if (!frame) return;
        clearTimeout(frame.timer);
        for (const listener of frame.listeners) listener.detach();
    }

    function retire(reason) {
        const previous = current;
        current = null;
        stopSample();
        if (previous) emit(previous.id, "invalidated", { reason });
    }

    function untag(field) {
        return field.readPointer().sub(field.readU8() & 1);
    }

    function inArray(pointer, first, stride, count) {
        const offset = pointer.sub(first).toInt32();
        return !first.isNull() && offset >= 0 && offset % stride === 0 && offset / stride < count &&
            first.add(offset).equals(pointer);
    }

    function binding({ r13: panel, r12: row, rsi: state, rsp, rbp }, app, cursor) {
        if (!root.readPointer().equals(app) || !rsp.add(0x478).readPointer().equals(at(0x450e5e)) ||
            !rsp.add(0x558).readPointer().equals(at(0x39af69))) return null;
        const menu = app.add(0x1ce8).readPointer().add(0x5a730).readPointer();
        if (!menu.readPointer().equals(at(0x80b0a8)) || menu.add(0x58).readS16() !== 2 ||
            !menu.add(0x230).readPointer().equals(panel) || !panel.readPointer().equals(at(0x807120)) ||
            panel.add(0x2c2).readU16() !== 5) return null;

        // The panel may retain a preselected monster in the category list or
        // during a tab fade. Reproduce the child branch of 445e80 each draw.
        const list = menu.add(0x1f0).readPointer();
        if (!list.readPointer().equals(at(0x807068)) || list.add(0x7ea).readS16() !== 1 ||
            list.add(0x7ec).readS16() !== 0) return null;
        const index = list.add(0x7fe).readS16() + list.add(0x800).readS16();
        if (index < 0 || index >= list.add(0x2b8).readU32()) return null;
        const item = panel.add(0x2b8).readPointer();
        if (!list.add(0x2c0).readPointer().add(index * 8).readPointer().equals(item) ||
            item.add(0x12).readU16() !== 4) return null;

        // 27b040 and 3325c0 resolve the same selected key. A null state
        // or clear bit 3 takes the UI text 9d path instead of row + a8.
        const table = app.add(0x20d988).readPointer();
        if (!table.readPointer().equals(at(0x7fdcf8)) ||
            !inArray(row, table.add(0x40).readPointer(), 0x108, table.add(0x38).readU32()) ||
            state.isNull() || !inArray(state, app.add(0x36503e), 0x30, 0x200) ||
            !(state.add(0x21).readU8() & 8) || cursor.isNull() || !untag(row.add(0xa8)).equals(cursor)) return null;
        const key = untag(item.add(0x18).readPointer());
        const rowKey = untag(row);
        let length = 0;
        while (length < 0x20 && state.add(length).readU8() !== 0) length++;
        if (!length || length === 0x20 || key.add(length).readU8() || rowKey.add(length).readU8()) return null;
        const name = state.readUtf8String(length);
        if (key.readUtf8String(length) !== name || rowKey.readUtf8String(length) !== name) return null;

        // Exact caller arguments for the opaque, unshifted mode-3 draw.
        if (rsp.add(0x30).readFloat() !== 1 || rsp.add(0x38).readFloat() !== 32 ||
            rsp.add(0x40).readFloat() !== 1 || rsp.add(0x48).readFloat() !== 0 ||
            rsp.add(0x50).readFloat() !== 1 || rsp.add(0x58).readFloat() !== 0 ||
            rsp.add(0xc0).readU32() !== 3) return null;
        const x = rbp.sub(0x38).readFloat() + 112;
        const y = rbp.sub(0x34).readFloat() + 346;
        if (!(x >= 0 && x < 1920 && y >= 0 && y + 32 <= 1080)) return null;
        return { menu, panel, list, item, row, state, app, cursor, name, origin: { x, y } };
    }

    function unchanged(next) {
        if (!next || !current || current.origin.x !== next.origin.x || current.origin.y !== next.origin.y ||
            current.name !== next.name || !["app", "menu", "panel", "list", "item", "row", "state", "cursor"]
                .every(field => current[field].equals(next[field]))) return false;
        const bytes = new Uint8Array(next.cursor.readByteArray(current.bytes.length));
        return current.bytes.every((byte, index) => bytes[index] === byte);
    }

    function wrapper(frame, { rsp, rbp, r9 }) {
        if (frame.wrapper || frame.runs.length >= current.lines.length ||
            !rsp.readPointer().equals(sites.wrapperCaller) || !rbp.equals(rsp.add(0x108)) ||
            !r9.equals(frame.base.add(0x190))) return stopSample();
        frame.wrapper = rsp;
    }

    function drawRun(frame, c) {
        const { base, offset, runs } = frame;
        const { origin, lines, cursor, bytes } = current;
        if (!frame.wrapper || !hasNativeRunCallers(c, sites) || !base.readPointer().equals(cursor) ||
            base.sub(0x80).readS32() !== 3 || base.sub(0x78).readU8() !== 1 ||
            base.sub(0x24).readFloat() !== origin.x || base.sub(0x64).readFloat() !== origin.y) return stopSample();
        if (c.rbp.add(0x188).readFloat() !== 1 || c.rbp.add(0x198).readFloat() !== 1) return stopSample();
        const flush = nativeFlush(c, base, current, sites);
        const end = offset + flush.bytes.length;
        const terminal = runs.length === lines.length - 1;
        const text = lines[runs.length];
        if (!frame.wrapper.equals(flush.wrapperStack) || flush.end !== end || flush.terminal !== terminal ||
            bytes[end] !== (terminal ? 0 : 10) || !flush.bytes.every((v, i) => bytes[offset + i] === v) ||
            c.rdi.readUtf8String(flush.bytes.length) !== text) return stopSample();
        const run = readNativeRun(c, text, true, 0, true);
        if (run.x !== origin.x || run.y !== origin.y + 36 * runs.length || run.height !== 32) return stopSample();
        runs.push(run);
        frame.offset = end + 1;
        frame.wrapper = null;
    }

    function startSample(rsp, threadId) {
        if (!sites || new Set(current.lines).size !== current.lines.length) return;
        // Limit the shared renderer listeners to this one synchronous call.
        // A lost return can also be cleaned up by the pass exit or watchdog.
        const frame = { rsp, base: rsp.sub(0x590), threadId, offset: 0, runs: [], listeners: [] };
        sample = frame;
        function watch(address, callback) {
            frame.listeners.push(Interceptor.attach(address, function () {
                if (sample !== frame || this.threadId !== threadId) return;
                try {
                    callback(frame, this.context);
                } catch (_) {
                    stopSample();
                }
            }));
        }
        try {
            frame.timer = setTimeout(() => { if (sample === frame) stopSample(); }, 400);
            watch(sites.wrapper, wrapper);
            watch(sites.draw, drawRun);
            Interceptor.flush();
        } catch (_) {
            stopSample();
        }
    }

    function draw(c, threadId) {
        const next = binding(c, c.rcx, c.r9);
        if (!next) return retire("binding-lost");
        if (unchanged(next)) {
            current.drawn = true;
            return;
        }
        retire("replaced");
        const { cursor, origin } = next;
        let length = 0;
        while (length < BUFFER_LIMIT && cursor.add(length).readU8() !== 0) length++;
        if (!length || length === BUFFER_LIMIT) return;
        const bytes = new Uint8Array(cursor.readByteArray(length + 1));
        const text = cursor.readUtf8String(length);
        const lines = text.split("\n");
        if (/[#\\\x00-\x09\x0b-\x1f\x7f-\x9f]/.test(text) || lines.some(line => !line.trim())) return;
        const capturedNs = captureTime();
        if (!capturedNs) return;
        current = { ...next, bytes, lines, id: ++serial, drawn: true };
        emit(current.id, "pending", { capturedNs, text, origin });
        startSample(c.rsp, threadId);
    }

    function afterDraw(c, threadId) {
        const frame = sample;
        if (!frame || frame.threadId !== threadId) return;
        stopSample();
        if (!frame.rsp.equals(c.rsp) || !unchanged(binding(c, current.app, current.cursor))) {
            return retire("binding-lost");
        }
        if (!frame.wrapper && frame.runs.length === current.lines.length && frame.offset === current.bytes.length) {
            emit(current.id, "sampled", { runs: frame.runs });
        }
    }

    function finishPass() {
        if (!current) return;
        stopSample();
        if (!current.drawn) return retire("not-drawn");
        current.drawn = false;
    }

    const listeners = [];
    try {
        for (const [rva, signature, callback] of [
            [0x455689, "e8 f2 c1 ea ff", draw],
            [0x45568e, "0f 10 45 b0 48 8d 45 90", afterDraw],
            // Both FieldMap exits pass here, after Active Voice's five-byte
            // LEA at 2e31cc. Observe two complete register restore instructions.
            [0x2e31d5, "49 8b 6b 38 49 8b 73 40", finishPass],
            [0x475ae3, "48 89 91 b8 02 00 00", c => {
                if (current?.panel.equals(c.rcx)) retire("selection-changed");
            }],
            [0x447dc6, "c7 83 ea 07 00 00 00 00 03 00", c => {
                if (current?.list.equals(c.rbx)) retire("list-exit");
            }],
            [0x398100, "48 89 5c 24 08", c => {
                if (current?.menu.equals(c.rcx)) retire("tab-changed");
            }],
            [0x398470, "48 89 5c 24 08", c => {
                if (current?.menu.equals(c.rcx)) retire("menu-close");
            }],
        ]) {
            const address = at(rva);
            const expected = signature.split(" ").map(v => parseInt(v, 16));
            const actual = new Uint8Array(address.readByteArray(expected.length));
            if (!expected.every((v, i) => actual[i] === v)) throw new Error("notebook site mismatch");
            listeners.push(Interceptor.attach(address, function () {
                try {
                    callback(this.context, this.threadId);
                } catch (_) {
                    retire("binding-lost");
                }
            }));
        }
        Interceptor.flush();
    } catch (error) {
        for (const listener of listeners) listener.detach();
        throw error;
    }
}
