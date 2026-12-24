const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const fs = require("node:fs");
const test = require("node:test");
const vm = require("node:vm");

const code = new vm.Script(fs.readFileSync(require.resolve(
    "../shizuru/engines/siglus/rewrite/music.js"), "utf8"));
const base = 0x400000, manager = 0xc00000, config = 0xd00000, vector = 0xe00000;
const root = base + 0x6d3d44, settings = base + 0x6d3e30, movie = manager + 0x3bc + 0xac;
const row = config + 0xa44da4 + 3 * 60, slot = vector + 0x150;
const buffer = 0xf00000, decoder = 0xf10000, methods = 0xf20000;

// Sparse synthetic memory. The only available pointer operation is readVolatile.
function fixture() {
    const bytes = new Map(), reads = [];
    const write = (at, n) => {
        for (let i = 0; i < 4; i++) bytes.set(at + i, (n >>> (8 * i)) & 255);
    };
    const name = (at, text) => {
        write(at + 16, text.length);
        write(at + 20, 7);
        for (let i = 0; i < text.length; i++) bytes.set(at + 2 * i, text.charCodeAt(i));
    };
    const f = { write, bytes, reads };
    const ptr = n => ({
        toUInt32: () => n,
        readVolatile(size) {
            reads.push([n, size]);
            if (n === f.bad) return null;
            const result = Uint8Array.from({ length: size }, (_, i) => bytes.get(n + i) ?? 0);
            f.afterRead?.(n);
            return result.buffer;
        },
    });
    class Checksum {
        constructor() { this.size = 0; }
        update(bytes) { this.size += bytes.byteLength; }
        getString() {
            // Stand in for the digest of the five retail code ranges.
            assert.equal(this.size, 114);
            return f.mismatch ? "wrong" : "8cdc8554331dfcb7431c7d13b4820ddd2440291a3240bd5c5fbb43f5105ced33";
        }
        static compute(type, bytes) {
            return createHash(type).update(new Uint8Array(bytes)).digest("hex");
        }
    }
    const rpc = {};
    f.process = {
        id: 12, pointerSize: 4, arch: "ia32",
        mainModule: { name: "SiglusEngine.exe", base: ptr(base), size: 0x700000 },
        findRangeByAddress: () => ({ protection: f.unmapped ? "r--" : "r-x" }),
        findModuleByAddress: address => address.toUInt32() === 0xf30000 ? { name: "DSOUND.dll" } : null,
    };
    code.runInNewContext({ Process: f.process, Checksum, rpc, ptr });
    f.verify = () => rpc.exports.verify(12);
    f.poll = () => structuredClone(rpc.exports.poll());
    write(root, manager);
    write(settings, config);
    write(config + 0xa489a4, 100);
    name(row, "BGM101");
    name(row + 24, "bgm101");
    write(row + 52, -1);
    write(row + 56, 2000);
    name(manager + 0xa0, "Bgm101");
    write(manager + 0xb8, 255);
    write(manager + 0xc4, 1);
    write(manager + 0xc8, vector);
    write(manager + 0xcc, vector + 0x2a0);
    write(manager + 0xd4, 1);
    write(slot + 4, buffer);
    write(buffer, methods);
    for (const offset of [0x10, 0x30, 0x48]) write(methods + offset, 0xf30000);
    write(slot + 0x120, decoder);
    [2, 16, 44100, 3000000].forEach((n, i) => write(decoder + 4 + 4 * i, n));
    write(slot + 0x12c, 3);
    write(slot + 8, 1411200);
    write(slot + 0x18, 44100);
    write(slot + 0x1c, 1455300);
    write(slot + 0x28, 1);
    write(slot + 0x30, 3000000);
    write(slot + 0x34, 8000);
    write(slot + 0x38, 1);
    for (let i = 0; i < 8; i++) write(slot + 0x60 + i * 0x18, 255);
    return f;
}

test("requires the expected PID, architecture, executable image and mapped code before any data reads", () => {
    for (const alter of [
        f => { f.process.id++; }, f => { f.process.arch = "x64"; },
        f => { f.process.mainModule.name = "other.exe"; }, f => { f.mismatch = true; },
        f => { f.unmapped = true; },
    ]) {
        const f = fixture();
        assert.throws(f.poll, /unverified/);
        alter(f);
        assert.throws(f.verify);
        assert.throws(f.poll, /unverified/);
        assert.equal(f.reads.some(([at]) => at === root || at === settings), false);
    }
});

test("recovers from startup, binds by actual registration and reads both slots and independent cursor fields", () => {
    const f = fixture();
    f.verify();
    f.write(root, 0);
    assert.equal(f.poll(), null);
    f.write(root, manager);
    f.write(config + 0xa489a4, 0);
    assert.equal(f.poll(), null);
    f.write(config + 0xa489a4, 100);
    const { table, state } = f.poll();
    assert.deepEqual(table[3], ["bgm101", "bgm101", 0, -1, 2000]);
    assert.equal(state.cue, 3);
    assert.equal(state.id, 1);
    assert.equal(state.slots[0].sound, null);
    assert.deepEqual(state.slots[1], {
        row: 3, type: 0, sound: true, fmt: [2, 16, 44100, 3000000], size: 1411200,
        cursor: 44100, pos: 1455300, loop: 1, start: 0, end: 3000000, repeat: 8000,
        started: 1, ready: 0, fadeIn: 0, fadeOut: 0, keep: 0, gains: Array(8).fill(255),
    });
    assert.deepEqual(f.poll(), { state });
    f.write(row + 56, 3000);
    const next = f.poll();
    assert.equal(next.table[3][4], 3000);
    assert.notEqual(next.state.instance, state.instance);
});

test("movie, changed ownership, malformed names, unreadable decoder and unknown buffer fail closed", () => {
    const f = fixture();
    f.verify();
    f.write(movie + 16, 5);
    assert.equal(f.poll(), null);
    f.write(movie + 16, 0);
    f.write(manager + 0xa0 + 16, 9);
    assert.equal(f.poll(), null);
    f.write(manager + 0xa0 + 16, 6);
    f.bad = decoder;
    assert.equal(f.poll(), null);
    f.bad = null;
    f.afterRead = at => {
        if (at === decoder) f.write(slot + 4, 0);
    };
    assert.equal(f.poll(), null);
    f.afterRead = null;
    f.write(slot + 4, buffer);
    f.afterRead = at => {
        if (at === decoder) f.write(row + 56, 4000);
    };
    assert.equal(f.poll(), null);
    f.afterRead = null;
    f.write(methods + 0x10, 0);
    assert.equal(f.poll().state.slots[1].sound, false);
    f.write(manager + 0xcc, vector + 0x150);
    assert.equal(f.poll(), null);
});
