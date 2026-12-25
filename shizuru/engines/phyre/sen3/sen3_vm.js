"use strict";

// Japanese Steam 16668702. Only the match's selected CardStatus draws this
// printed strip. The opening hand, deck and enlarged text have other callers.
function installVm(image, captureTime, onPass) {
    if (!captureTime()) throw new Error("VM clock unavailable");
    const at = offset => image.base.add(offset);
    const ptr = (p, n) => p.add(n).readPointer();
    const word = (p, n) => p.add(n).readU16();
    const float = (p, n) => p.add(n).readFloat();
    const fields = { name: 8, range: 32, flight: 48, skill: 64, body: 80, ability: 96, magic: 112 };
    const warned = new Set();
    let frame, source, current, timer;
    let serial = 0;

    function requireMatch(ok, reason) {
        if (ok) return;
        // Only qualified normal calls can opt in to a diagnostic. Deduplicate
        // per attachment and never report values read from game memory.
        if (reason && !warned.has(reason)) {
            warned.add(reason);
            send({ type: "vm-hook", game: "sen3", state: "warning", reason });
        }
        throw new Error("VM binding lost");
    }

    function sendState(state, data) {
        send({ type: "vm", game: "sen3", occurrenceId: serial, state, ...data });
    }

    function retire(reason) {
        frame = null;
        if (!current) return;
        current = null;
        clearTimeout(timer);
        sendState("invalidated", { reason });
    }

    // 375060 looks up the item byte, then installs the ID, row and held
    // detail flag on the match's selected status. A new item is significant
    // even when its printed key is identical to the previous item's.
    function assign({ rdi: owner, rsi: item, rdx: panel, rax: row, rbp }) {
        const previous = source;
        source = null;
        const key = item.add(0x2b0).readU8();
        if ((rbp.toInt32() & 255) || key > 43 || row.isNull() ||
            word(row, 0) !== key || word(panel, 0x2c0) !== key) return retire("selection-changed");
        if (previous && previous.key === key && previous.owner.equals(owner) && previous.panel.equals(panel) &&
            previous.item.equals(item) && previous.row.equals(row)) {
            source = previous;
            return;
        }
        retire("selection-changed");
        source = { owner, item, panel, row, key };
    }

    function begin({ rsp, rcx: field }, threadId) {
        if (frame) retire("incomplete-pass");
        frame = { rsp, threadId, field };
    }

    function visible(panel) {
        // Visibility traverses parents (446270). Alpha propagates through
        // the 10000h flag (443a90). Bound the walk even on a broken chain.
        let inherited = true;
        for (let n = 0; n < 12; n++) {
            const flags = panel.add(0x28).readU32();
            if ((flags & 1) || (inherited && float(panel, 0x144) !== 1)) return false;
            inherited = inherited && (flags & 0x10000);
            panel = ptr(panel, 0x278);
            if (panel.isNull()) return true;
        }
        return false;
    }

    function binding({ owner, item, panel, row, key }, field, texture) {
        // 2e2fa8 -> 3482f0 dispatches the active minigame; only type 8
        // tail-calls 35c270. Recheck the owner and table at pass completion.
        const game = ptr(field, 0x8d8).add(0x36f448);
        requireMatch(game.readU8() && game.add(8).readU32() === 8 && ptr(game, 0x48).equals(owner), "vm-owner");
        const info = ptr(owner, 0x1a8), table = ptr(owner, 0x118);
        const first = ptr(table, 0x40), delta = row.sub(first).toInt32();
        requireMatch(info.readPointer().equals(at(0x809660)) && ptr(info, 0x290).equals(panel) &&
            panel.readPointer().equals(at(0x8095a8)) && ptr(panel, 0x2b8).equals(row) &&
            !first.isNull() && delta >= 0 && delta % 0x78 === 0 && first.add(delta).equals(row) &&
            delta / 0x78 < table.add(0x38).readU32() && item.add(0x2b0).readU8() === key &&
            word(panel, 0x2c0) === key && word(row, 0) === key && word(panel, 0x2c2) === 2 &&
            panel.add(0x2d7).readU8() === 0 && visible(panel), "vm-record");
        requireMatch(ptr(panel, 0x290).equals(texture) &&
            texture.add(0x28).readU32() === 4096 && texture.add(0x2c).readU32() === 4096 &&
            texture.add(0x9c).readU32() !== 0, "vm-texture");
        return { info, table };
    }

    function readFields(row) {
        const values = {}, strings = [];
        for (const [name, offset] of Object.entries(fields)) {
            const field = row.add(offset);
            const p = field.readPointer().sub(field.readU8() & 1);
            requireMatch(!p.isNull(), "vm-fields");
            let n = 0;
            while (n < 512 && p.add(n).readU8()) n++;
            requireMatch(n < 512, "vm-fields");
            values[name] = n ? p.readUtf8String(n) : "";
            strings.push({ field, p, bytes: new Uint8Array(p.readByteArray(n + 1)) });
        }
        return { values, strings };
    }

    function draw({ rsp, rbp, rbx, rsi, rcx: texture }, threadId) {
        if (!ptr(rsp, 0x248).equals(at(0x35c8ce))) return;
        if (!source || !frame || !visible(rbx) || float(rbp, -0x64) !== 1 ||
            word(rbx, 0x2c2) !== 2 || rbx.add(0x2d7).readU8() !== 0) return retire("not-drawn");
        requireMatch(!frame.draw && frame.threadId === threadId &&
            rsp.add(0x380).equals(frame.rsp) && ptr(rsp, 0x378).equals(at(0x2e2fad)) &&
            ptr(rsp, 0x298).equals(at(0x35c46c)) && ptr(rsp, 0x208).equals(at(0x3877e4)) &&
            ptr(rsp, 0x240).equals(source.owner) && rbx.equals(source.panel) &&
            (rsi.toInt32() & 0xffff) === source.key, "vm-stack");
        const capturedNs = captureTime();
        const { key } = source;
        const { info, table } = binding(source, frame.field, texture);
        const u = 300 * (key % 6), v = 2576 + 160 * Math.floor(key / 6);
        const uv = [0x38, 0x40, 0x48, 0x50].map(n => float(rsp, n) * 4096);
        requireMatch(capturedNs && [u, v, u + 300, v + 160].every((value, i) => uv[i] === value), "vm-strip");

        // 388c18..388d0d sets X to origin.x and Y to origin.y + 160.
        // The unrotated sprite's offsets are (-150,-80)..(150,80).
        const x = float(rbp, -0x80), y = float(rbp, -0x7c) + 160;
        const strip = [x - 150, y + float(rsp, 0x20), x + float(rsp, 0x28), y + float(rsp, 0x30)];
        requireMatch(y === 740 && [1495, 660, 1795, 820].every((v, i) => v === strip[i]) &&
            float(rsp, 0x58) === 0 && ptr(rsp, 0x60).equals(rbp.sub(0x70)) &&
            ptr(rsp, 0x68).equals(rbp.sub(0x60)) && rsp.add(0x70).readU32() === 0, "vm-destination");
        if (current) requireMatch(current.info.equals(info) && current.table.equals(table) &&
            current.texture.equals(texture));
        const row = current?.row ?? readFields(source.row);
        frame.draw = { source, rsp, texture, info, table, row, capturedNs, strip, uv };
    }

    function returned({ rsp, rbx, rax }, threadId) {
        const d = frame?.draw;
        if (!d || !ptr(rsp, 0x248).equals(at(0x35c8ce))) return;
        // The normal sprite returns directly through 388d12. 243690
        // spills X to its caller's home space and returns the draw status.
        requireMatch(!d.done && frame.threadId === threadId && rsp.equals(d.rsp) &&
            rbx.equals(source.panel) && float(rsp, 8) === 1645 && rax.toInt32() === 0, "vm-return");
        d.done = true;
    }

    function finish({ rsp }, threadId) {
        const saved = frame, d = saved?.draw;
        frame = null;
        if (!d) return retire("not-drawn");
        requireMatch(d.done && threadId === saved.threadId && saved.rsp.equals(rsp) &&
            source === d.source, "vm-pass");
        const { info, table } = binding(source, saved.field, d.texture);
        requireMatch(info.equals(d.info) && table.equals(d.table));
        for (const { field, p, bytes } of d.row.strings) {
            requireMatch(field.readPointer().sub(field.readU8() & 1).equals(p), "vm-fields");
            const actual = new Uint8Array(p.readByteArray(bytes.length));
            requireMatch(bytes.every((value, i) => value === actual[i]), "vm-fields");
        }
        if (current) {
            clearTimeout(timer);
            // The presenter may have changed epochs while the game was
            // paused. Only a fresh complete draw can renew the same card.
            sendState("redraw", { capturedNs: d.capturedNs });
        } else {
            serial++;
            sendState("displayed", { capturedNs: d.capturedNs, key: source.key,
                fields: d.row.values, uv: d.uv, strip: d.strip });
        }
        current = d;
        timer = setTimeout(() => { if (current === d) retire("pass-timeout"); }, 400);
    }

    function observe(callback) {
        return (context, threadId) => {
            try { callback(context, threadId); } catch (_) { retire("binding-lost"); }
        };
    }

    const hooks = [
        [0x2e2a60, "48 c7 40 b8 fe ff ff ff", begin],
        [0x3750fa, "48 89 82 b8 02 00 00", assign],
        [0x388d0d, "e8 7e a9 eb ff e9 84 06 00 00", draw],
        [0x38939b, "48 8b 83 b8 02 00 00", returned],
    ];
    if (!onPass) hooks.push([0x2e31dd, "49 8b e3 41 5f", finish]);
    const sites = hooks.map(([rva, signature, callback]) => {
        const code = signature.split(" ").map(s => parseInt(s, 16));
        const bytes = new Uint8Array(at(rva).readByteArray(code.length));
        requireMatch(code.every((b, i) => bytes[i] === b));
        return [at(rva), observe(callback)];
    });
    const listeners = [];
    try {
        for (const [address, callback] of sites) listeners.push(Interceptor.attach(address, function () {
            callback(this.context, this.threadId);
        }));
        Interceptor.flush();
        onPass?.(observe(finish));
    } catch (error) {
        for (const listener of listeners) listener.detach();
        throw error;
    }
}
