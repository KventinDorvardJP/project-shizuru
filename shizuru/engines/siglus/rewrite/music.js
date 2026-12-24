"use strict";

// Japanese Rewrite+ 1.1.101.0. A separate read-only QJS script in the
// verified dialogue session. No game calls, command hooks or target timers.
const base = Process.mainModule.base.toUInt32();
const u32 = (view, offset) => view.getUint32(offset, true);
const i32 = (view, offset) => view.getInt32(offset, true);
const rowCount = 100, rowSize = 60, slotSize = 0x150;
let verified = false, registration = null, previous = null, instance = 0;

function read(address, length) {
    // The sound worker can release the decoder or buffer during a poll.
    if (address < 0x10000 || address + length > 0x100000000) throw new Error("range");
    const bytes = ptr(address).readVolatile(length);
    if (bytes?.byteLength !== length) throw new Error("partial read");
    return new DataView(bytes);
}

function verify(pid) {
    verified = false;
    const image = Process.mainModule;
    if (Process.id !== pid || Process.arch !== "ia32" || Process.pointerSize !== 4 ||
        image.name.toLowerCase() !== "siglusengine.exe" || base !== 0x400000 ||
        image.size < 0x6d3e34) throw new Error("unsupported image");

    // #78 mapped lookup, selection, registration binding, position and loop
    // arithmetic. Do not depend on the already instrumented display prologue.
    const hash = new Checksum("sha256");
    for (const [rva, length] of [[0x24b6ae, 26], [0x1d72fa, 18], [0x1db94d, 9],
                                 [0x2b18d3, 43], [0x2b1ce9, 18]]) {
        if (!Process.findRangeByAddress(ptr(base + rva))?.protection.includes("x")) {
            throw new Error("unmapped BGM code");
        }
        hash.update(read(base + rva, length).buffer);
    }
    if (hash.getString() !== "8cdc8554331dfcb7431c7d13b4820ddd2440291a3240bd5c5fbb43f5105ced33") {
        throw new Error("mismatched BGM code");
    }
    verified = true;
}

function name(view, at) {
    const length = u32(view, at + 16), capacity = u32(view, at + 20);
    if (!length) return "";
    if (length !== 6 || length > capacity) throw new Error("unsupported BGM name");
    if (capacity >= 8) {
        view = read(u32(view, at), length * 2);
        at = 0;
    }
    let value = "";
    for (let i = 0; i < length; i++) {
        const code = view.getUint16(at + i * 2, true);
        if (code > 127) throw new Error("non-ASCII BGM name");
        value += String.fromCharCode(code);
    }
    return value.toLowerCase();
}

function row(view, index) {
    const at = index * rowSize;
    return [name(view, at), name(view, at + 24), i32(view, at + 48),
        i32(view, at + 52), i32(view, at + 56)];
}

function soundBuffer(address) {
    if (!address) return null;
    const methods = read(u32(read(address, 4), 0), 0x4c);
    return [0x10, 0x30, 0x48].every(offset =>
        Process.findModuleByAddress(ptr(u32(methods, offset)))?.name.toLowerCase() === "dsound.dll");
}

function slot(view, at) {
    const int = offset => i32(view, at + offset);
    const flag = offset => view.getUint8(at + offset);
    const decoder = u32(view, at + 0x120);
    const format = decoder ? read(decoder, 20) : null;
    return {
        row: int(0x12c), type: int(0x128), sound: soundBuffer(u32(view, at + 4)),
        fmt: format && [4, 8, 12, 16].map(offset => i32(format, offset)),
        size: int(8), cursor: int(0x18), pos: int(0x1c), loop: flag(0x28),
        start: int(0x2c), end: int(0x30), repeat: int(0x34),
        started: flag(0x38), ready: flag(0x39), fadeIn: flag(0x3a),
        fadeOut: flag(0x4c), keep: flag(0x4d),
        gains: Array.from({ length: 8 }, (_, i) => int(0x60 + 0x18 * i)),
    };
}

function snapshot() {
    const controller = () => u32(read(base + 0x6d3d44, 4), 0);
    const settings = () => u32(read(base + 0x6d3e30, 4), 0);
    const manager = controller(), config = settings();
    if (manager < 0x10000 || config < 0x10000 ||
        u32(read(config + 0xa489a4, 4), 0) !== rowCount) return null;
    const owner = read(manager + 0xa0, 0x38);
    const id = i32(owner, 0x34), vector = u32(owner, 0x28);
    if ((id !== 0 && id !== 1) || !vector || u32(owner, 0x2c) - vector !== slotSize * 2) return null;
    const cue = name(owner, 0);
    // Only the movie name's presence is evidence. The neighboring state
    // field can be nonzero throughout ordinary BGM playback.
    const movie = () => u32(read(manager + 0x3bc + 0xac + 16, 4), 0) !== 0;
    if (!cue || movie()) return null;

    const table = read(config + 0xa44da4, rowCount * rowSize);
    const digest = Checksum.compute("sha256", table.buffer);
    const changed = registration?.digest !== digest || registration.config !== config;
    const rows = changed ? Array.from({ length: rowCount }, (_, i) => row(table, i)) : registration.rows;
    const index = rows.findIndex(entry => entry[0] === cue);
    if (index < 0) return null;
    const buffers = read(vector, slotSize * 2);
    const slots = [slot(buffers, 0), slot(buffers, slotSize)];

    // Recheck ownership and selection after following the transient pointers.
    // The play cursors themselves can advance between these two reads.
    if (manager !== controller() || config !== settings() || movie() ||
        u32(read(config + 0xa489a4, 4), 0) !== rowCount) return null;
    const binding = read(config + 0xa44da4 + index * rowSize, rowSize);
    if (!row(binding, 0).every((value, i) => value === rows[index][i])) return null;
    const current = read(manager + 0xa0, 0x38);
    if (name(current, 0) !== cue || [0x18, 0x1c, 0x24, 0x28, 0x2c, 0x34].some(
        offset => u32(current, offset) !== u32(owner, offset))) return null;
    const check = read(vector, slotSize * 2);
    for (const at of [0, slotSize]) {
        for (const offset of [4, 8, 0x28, 0x2c, 0x30, 0x34, 0x38, 0x4c, 0x120, 0x128, 0x12c]) {
            if (u32(buffers, at + offset) !== u32(check, at + offset)) return null;
        }
    }
    // A retired companion decoder can disappear without restarting this slot.
    const active = id * slotSize;
    const identity = [manager, vector, u32(buffers, active + 4), u32(buffers, active + 0x120)];
    if (changed || !previous || identity.some((value, i) => value !== previous[i])) instance++;
    previous = identity;
    const state = {
        instance, id, cue: index, named: true, volume: i32(owner, 0x18), delay: i32(owner, 0x1c),
        loop: owner.getUint8(0x24), pause: owner.getUint8(0x25), slots, movie: [null, ""],
    };
    if (!changed) return { state };
    registration = { config, rows, digest };
    return { table: rows, state };
}

rpc.exports = {
    verify,
    poll() {
        if (!verified) throw new Error("unverified BGM reader");
        try {
            return snapshot();
        } catch (_) {
            return null; // Uninitialized, unreadable or changing state. Retry next poll.
        }
    },
};
