"use strict";

// Japanese Steam build 16668702. The Agent activeVoiceSig points into a
// shared string setter. Only this caller resolves an ActiveVoiceTable row,
// and only the ActiveVoiceWindow text draw can publish that preparation.
function installActiveVoice(image, captureTime) {
    if (!captureTime()) throw new Error("Active Voice clock unavailable");
    const at = rva => image.base.add(rva);
    const root = at(0xc3d290);
    const windowType = at(0x8050a0);
    const tableType = at(0x7e9608);
    const listeners = [];
    let current = null;
    let serial = 0;

    function retire(reason) {
        const previous = current;
        current = null;
        if (previous?.occurrenceId) {
            send({ type: "active-voice", game: "sen3", occurrenceId: previous.occurrenceId,
                state: "invalidated", reason });
        }
    }

    function validTable(table) {
        return !table.isNull() && table.readPointer().equals(tableType) && table.add(0x38).readU32() === 592;
    }

    function prepare({ rsi: owner, rcx: window, rbp: row, rdx: text, r14: command }) {
        retire("preparation-replaced");
        const app = root.readPointer();
        if (app.isNull() || !app.add(0x3738b8).equals(owner) || !owner.add(8).equals(window) ||
            !window.readPointer().equals(windowType)) return;
        const table = owner.add(0x878).readPointer();
        if (!validTable(table)) return;
        const rows = table.add(0x40).readPointer();
        const offset = row.sub(rows).toInt32();
        if (rows.isNull() || offset < 0 || offset >= 592 * 0x38 || offset % 0x38 ||
            !rows.add(offset).equals(row) || text.isNull() || !row.add(0x18).readPointer().equals(text)) return;

        // The queue can contain future lines. Its secondary key can repeat
        // across groups, so keep the actual resolved ordinal and row fields.
        const slot = command.readU16();
        const recordId = row.add(2).readU16();
        const voiceId = row.add(0x10).readU16();
        if (slot >= 16 || command.add(4).readU16() !== recordId || !voiceId) return;
        let length = 0;
        // The setter copies at most 0x63f bytes into the inline buffer.
        while (length < 0x63f && text.add(length).readU8() !== 0) length++;
        if (!length || length === 0x63f) return;
        const japanese = text.readUtf8String(length);
        if (!japanese || /[\x00-\x09\x0b-\x1f\x7f]/.test(japanese)) return;
        const identity = { record_index: offset / 0x38, group_id: row.readU16(), record_id: recordId,
            line_no: row.add(4).readU16(), voice_id: voiceId, japanese_text: japanese };
        current = { app, owner, window, table, rows, row, text, slot, length, identity, drawn: false };
    }

    function sameRow({ owner, table, rows, row, text, identity }) {
        return owner.add(0x878).readPointer().equals(table) && validTable(table) &&
            table.add(0x40).readPointer().equals(rows) && row.add(0x18).readPointer().equals(text) &&
            row.readU16() === identity.group_id && row.add(2).readU16() === identity.record_id &&
            row.add(4).readU16() === identity.line_no && row.add(0x10).readU16() === identity.voice_id;
    }

    function activeSlot({ owner, slot, identity }) {
        const entry = owner.add(0x880 + slot * 0x34);
        // States 1 and 2 are current, 3 is closing and 4 is queued.
        return owner.add(0x870).readU16() === slot && owner.add(0xc88).readU16() === slot + 1 &&
            entry.add(4).readU16() === slot && entry.add(8).readU16() === identity.record_id &&
            [1, 2].includes(entry.add(0xc).readU16());
    }

    function draw({ rcx, rbx, r9, rdi }) {
        if (!current) return;
        const { app, window, length, identity } = current;
        if (!rcx.equals(app) || !root.readPointer().equals(app) || !rbx.equals(window) ||
            !window.readPointer().equals(windowType) || !window.add(0x10).readPointer().equals(app.add(0x209b70)) ||
            window.add(0x38).readPointer().isNull() || (window.add(0xb0).readU32() & 5) !== 1 ||
            !sameRow(current) || !activeSlot(current)) return retire("binding-lost");
        if (!window.add(0x7b8).readPointer().isNull() || !window.add(0x7c8).readPointer().isNull() ||
            !r9.equals(window.add(0x178)) || !rdi.equals(r9) || r9.add(length).readU8() !== 0 ||
            r9.readUtf8String(length) !== identity.japanese_text) return retire("text-changed");

        const alpha = window.add(0x5c).readFloat();
        current.drawn = true;
        if (alpha === 0 && !current.occurrenceId) return; // Opening fade.
        if (!(alpha > 0 && alpha <= 1)) return retire("not-visible");
        if (current.occurrenceId) return;
        const capturedNs = captureTime();
        if (!capturedNs) return retire("clock-unavailable");
        current.occurrenceId = ++serial;
        send({ type: "active-voice", game: "sen3", occurrenceId: serial, state: "pending", capturedNs, identity });
    }

    // Both FieldMap rendering branches converge here, including skipped
    // passes. A hidden line cannot be resurrected by a later stray draw.
    function finishPass() {
        if (!current) return;
        if (!current.drawn) return retire("not-drawn");
        current.drawn = false;
    }

    const sites = [
        [0x136206, "e8 c5 d0 35 00", prepare],
        [0x136eab, "e8 d0 a9 1c 00", draw],
        // The error branch jumps past xor eax,eax with its own return value.
        // Observe the common five-byte LEA and leave both paths' EAX intact.
        [0x2e31cc, "4c 8d 5c 24 50", finishPass],
        // Observe entry before the shared MsgWindow close/reset writes.
        // Unrelated windows, including ordinary system text, stay independent.
        [0x489270, "8b 81 b0 00 00 00 85 c0", c => {
            if (current?.window.equals(c.rcx)) retire("native-close");
        }],
        [0x48a2c0, "48 89 5c 24 08 57 48 83 ec 20 48 8b d9 33 ff", c => {
            if (current?.window.equals(c.rcx)) retire("native-reset");
        }],
        [0x1374a0, "48 89 7c 24 08 45 33 c9", c => {
            if (current?.owner.equals(c.rcx)) retire("queue-reset");
        }],
    ];
    try {
        for (const [rva, signature, callback] of sites) {
            const expected = signature.split(" ").map(byte => parseInt(byte, 16));
            const address = at(rva);
            const actual = new Uint8Array(address.readByteArray(expected.length));
            if (!expected.every((byte, i) => byte === actual[i])) throw new Error("Active Voice site mismatch");
            listeners.push(Interceptor.attach(address, function () {
                try {
                    callback(this.context);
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
