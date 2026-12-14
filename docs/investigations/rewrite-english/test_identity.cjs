const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const fs = require("node:fs");
const test = require("node:test");
const vm = require("node:vm");

const script = new vm.Script(fs.readFileSync(require.resolve("./identity.js"), "utf8"));
const prefix = "68503aeeeb092be83c4964d4a2896d98cc21c06dce06af62dcf243dac0b1e706";
const frame = 0x11000, state = 0x12000, machine = 0x13000, slots = 0x14000, pack = 0x18000;
const slot = slots + 0x54, item = pack + 0x3b44 + 8, start = pack + 0x4044 + 0x101;
const code = 0x9c, flags = 0xb8, length = flags + 8;
const sha = bytes => createHash("sha256").update(new Uint8Array(bytes)).digest("hex");

function fixture() {
    // Entirely synthetic. A nondefault image base and odd scene address test
    // address arithmetic. Stub only the known package-prefix digest.
    const base = 0x4000000;
    const memory = Buffer.alloc(0x6e0000);
    const write = (offset, ...values) => values.forEach((v, i) => memory.writeUInt32LE(v, offset + i * 4));
    const addr = offset => base + offset;
    const ptr = value => ({
        toUInt32: () => value,
        readByteArray: n => Uint8Array.from(memory.subarray(value - base, value - base + n)).buffer,
    });
    const range = { base: ptr(base), size: memory.length, protection: "r--" };
    const env = {
        ptr, Process: { mainModule: { base: ptr(base) }, findRangeByAddress: () => range },
        Checksum: { compute: (_, b) => b.byteLength === 0x3b44 && !new Uint8Array(b)[0] ? prefix : sha(b) },
    };
    write(0x6d3d34, addr(state), addr(machine));
    write(frame + 4, addr(0x24931d), 1, 1);
    write(state + 0x328, 1, 1);
    write(machine, addr(pack), addr(start + length), addr(start + length));
    write(machine + 0x34, addr(pack + 0x3b44), addr(pack + 0x4044));
    const end = addr(slots + 160 * 0x54);
    write(machine + 0x54, addr(slots), end, end, addr(start + code + 14), 1, 77);
    write(item, 0x101, length);
    write(slot, addr(start), addr(start), addr(start + code));
    write(slot + 0x14, addr(start + 0x84), addr(start + 0x94));
    write(slot + 0x40, addr(start + flags));
    write(start, 0x84, code, flags - code, 0x84, 2, 0x94, 2);
    write(start + 0x7c, flags, 2);
    write(start + 0x84, 0, 2, 2, 2);
    write(start + flags, 44, 77);
    for (const offset of [code, code + 14]) {
        memory[start + offset] = 2;
        write(start + offset + 1, 20, 1);
        memory[start + offset + 9] = 0x31;
        write(start + offset + 10, 1);
    }
    script.runInNewContext(env);
    const run = page => structuredClone(env.rewriteIdentity({ ebp: ptr(addr(frame)) }, page));
    return { run, write, addr, range, digest: () => sha(memory.subarray(start, start + length)) };
}

test("same literal at distinct PCs and a reload keep independent occurrence IDs", () => {
    const { run, write, addr, digest } = fixture();
    const result = { page: 1, scene: 1, pc: 9, stringId: 1, readFlag: 1, line: 77, stringOffset: 2,
        units: 2, sceneBytes: length, sceneSha256: digest(), prefixSha256: prefix };
    assert.deepEqual(run(1), result);
    write(machine + 0x60, addr(start + code + 28));
    assert.deepEqual(run(2), { ...result, page: 2, pc: 23 });
    write(machine + 0x60, addr(start + code + 14));
    assert.deepEqual(run(3), { ...result, page: 3 });
    write(start + 0x94, 1);
    assert.notEqual(run(4).sceneSha256, result.sceneSha256);
});

test("abstains without leaking memory or script text on inconsistent or unsupported input", () => {
    for (const [where, value, reason] of [
        [frame + 4, 0x4000000 + 0x1288f7, "caller"], [frame + 12, 0, "caller"],
        [state + 0x328, 0, "scene"], [machine + 0x34, 1, "package"], [pack, 1, "prefix"],
        [item + 4, 0xffffffff, "extent"], [slot + 8, 0, "header"], [start + 0x80, 0xffffffff, "header"],
        [machine + 0x60, 0, "instruction"], [start + code + 1, 10, "instruction"],
        [start + code + 9, 0x32, "instruction"], [start + code + 5, 2, "string"],
        [frame + 8, 0, "flag"], [state + 0x32c, 0, "flag"], [machine + 0x68, 44, "flag"],
        [start + 0x90, 3, "span"], [0x6d3d34, 0xffffffff, "unreadable"],
    ]) {
        const { run, write } = fixture();
        write(where, value);
        assert.deepEqual(run(1), { page: 1, reason });
    }
    const { run, range } = fixture();
    range.protection = "---";
    assert.deepEqual(run(2), { page: 2, reason: "unreadable" });
});
