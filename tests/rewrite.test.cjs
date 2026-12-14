const assert = require("node:assert/strict");
const fs = require("node:fs");
const test = require("node:test");
const vm = require("node:vm");

const source = fs.readFileSync(require.resolve("../shizuru/engines/siglus/rewrite/rewrite.js"), "utf8");

function fixture() {
    const base = 0x10000, heap = base + 0x100;
    const memory = Buffer.alloc(0x20200);
    const reads = [];
    const ptr = address => ({
        toUInt32: () => address,
        readByteArray(length) {
            reads.push([address, length]);
            const offset = address - base;
            return Uint8Array.from(memory.subarray(offset, offset + length)).buffer;
        },
    });
    const range = { base: ptr(base), size: memory.length, protection: "rw-" };
    const Process = { findRangeByAddress: address =>
        address.toUInt32() >= base && address.toUInt32() < base + range.size ? range : null };
    const module = { exports: {} };
    vm.runInNewContext(source, { Process, ptr, module });

    function write(text, capacity = Math.max(text.length, 7), output = false) {
        const offset = output ? 0x18 : 0;
        const address = output ? heap + 0x10000 : heap;
        memory.fill(0xff, offset, offset + 0x18);
        if (capacity >= 8) memory.writeUInt32LE(address, offset);
        memory.write(text, capacity >= 8 ? address - base : offset, "utf16le");
        memory.writeUInt32LE(text.length, offset + 0x10);
        memory.writeUInt32LE(capacity, offset + 0x14);
    }
    const read = (address = ptr(base)) => module.exports.readScenarioString(address);
    return { read, write, base, heap, ptr, memory, range, reads, Process };
}

test("inline and pointer storage obey the declared UTF-16 length, including surrogate pairs", () => {
    for (const [text, capacity] of [
        ["", 8], ["「𠮷」　…！", 7], ["12345678", 8], ["短い", 31],
        ["「Ａ…あ゙？　a!」\r\n行\n𠮷", 31], ["長い一行".repeat(300), 1200],
    ]) {
        const f = fixture();
        f.write(text, capacity);
        assert.equal(f.read(), text);
        const expected = [[f.base, 0x18]];
        if (text && capacity >= 8) expected.push([f.heap, text.length * 2]);
        assert.deepEqual(f.reads, expected);
    }
});

test("malformed UTF-16 is rejected as a whole in either storage form", () => {
    const f = fixture();
    for (const capacity of [7, 15]) {
        for (const text of ["文\ud800", "\udc00", "文\ud800後", "\ud800\ud800\udc00", "𠮷\udc00"]) {
            f.write(text, capacity);
            assert.throws(() => f.read(), /invalid UTF-16/);
        }
    }
});

test("bad lengths and pointer arithmetic never trigger a payload read", () => {
    const f = fixture();
    for (const [length, capacity, address] of [
        [8, 7, f.heap], [9, 8, f.heap], [32769, 32769, f.heap], [1, 0xffffffff, f.heap],
        [2, 8, 0], [2, 8, f.heap + 1], [8, 8, 0xfffffff0],
    ]) {
        f.memory.writeUInt32LE(address);
        f.memory.writeUInt32LE(length, 0x10);
        f.memory.writeUInt32LE(capacity, 0x14);
        assert.throws(() => f.read(), /invalid string/);
    }
    assert.throws(() => f.read(f.ptr(0xfffffffc)), /invalid string/);
    assert.ok(f.reads.every(([address, size]) => address === f.base && size === 0x18));
});

test("inaccessible, partial and failed reads produce a diagnostic without memory details", () => {
    const f = fixture();
    f.write("テスト", 12);
    f.range.size = f.heap - f.base + 4;
    assert.throws(() => f.read(), /unreadable string/);
    f.range.protection = "---";
    assert.throws(() => f.read(), /unreadable string/);
    assert.deepEqual(f.reads, [[f.base, 0x18]]);
    f.range.protection = "rw-";
    for (const readByteArray of [() => new ArrayBuffer(22), () => { throw new Error("private detail"); }]) {
        assert.throws(() => f.read({ ...f.ptr(f.base), readByteArray }), { message: "unreadable string" });
    }
});

const entryRva = 0x1b5740, callRva = 0x2234e6;

function hookFixture() {
    const f = fixture();
    const base = 0x700000;
    const image = Buffer.alloc(callRva + 5);
    image[entryRva] = 0x55;
    image.set([0x8b, 0x7d, 0x08, 0x83, 0x7f, 0x10, 0], entryRva + 0x30);
    image.set([0x8d, 0x45, 0x10, 0x50, 0xe8], callRva - 4);
    image.writeInt32LE(entryRva - callRva - 5, callRva + 1);
    const at = rva => ({
        toUInt32: () => base + rva,
        add: n => at(rva + n), sub: n => at(rva - n),
        equals: other => base + rva === other.toUInt32(),
        readU8: () => image.readUInt8(rva),
        readS32: () => image.readInt32LE(rva),
        readByteArray: n => Uint8Array.from(image.subarray(rva, rva + n)).buffer,
    });
    const code = { protection: "r-x" };
    const Process = {
        arch: "ia32", pointerSize: 4,
        mainModule: { name: "SiglusEngine.exe", base: at(0), size: image.length },
        findRangeByAddress: at => at.toUInt32() >= base ? code : f.Process.findRangeByAddress(at),
    };
    const events = [], lifecycle = [];
    let hooks, pending, now = 0;
    const Interceptor = {
        attach(entry, callbacks) {
            assert.ok(entry.equals(at(entryRva)));
            hooks = callbacks;
            lifecycle.push("attach");
            return { detach: () => lifecycle.push("detach") };
        },
        flush: () => lifecycle.push("flush"),
    };
    const load = () => vm.runInNewContext(source, {
        Process, Interceptor, ptr: f.ptr, Date: { now: () => now },
        setTimeout: callback => { pending = callback; },
        send(event) { events.push({ ...event }); lifecycle.push(event.type); },
    });
    function tick(elapsed) {
        now += elapsed;
        const callback = pending;
        pending = null;
        callback();
    }
    function enter(text, caller = callRva + 5) {
        f.write(text);
        const invocation = { returnAddress: at(caller) };
        hooks.onEnter.call(invocation, [f.ptr(f.base), f.ptr(f.base + 0x18)]);
        return (suffix = "") => {
            f.write(suffix, undefined, true);
            hooks.onLeave.call(invocation);
        };
    }
    return { load, enter, events, lifecycle, tick, image, Process, Interceptor, code, reads: f.reads, range: f.range };
}

test("startup waits for executable code, installs once and only then acknowledges readiness", () => {
    const f = hookFixture();
    f.code.protection = "rw-";
    f.load();
    assert.deepEqual(f.lifecycle, []);
    f.code.protection = "r-x";
    f.tick(100);
    assert.deepEqual(f.lifecycle, ["attach", "flush", "ready"]);
});

test("wrong architecture, changed instructions and failed installation cannot report ready", () => {
    for (const change of [
        p => { p.arch = "x64"; }, p => { p.pointerSize = 8; },
        p => { p.mainModule.name = "Other.exe"; }, p => { p.mainModule.size = 1024; },
    ]) {
        const f = hookFixture();
        change(f.Process);
        assert.throws(f.load, /32-bit SiglusEngine/);
        assert.deepEqual(f.lifecycle, []);
    }
    for (const rva of [entryRva, entryRva + 0x32, callRva, callRva + 1]) {
        const f = hookFixture();
        f.image[rva] ^= 1;
        f.load();
        assert.throws(() => f.tick(9000), /display code unavailable/);
        assert.deepEqual(f.lifecycle, []);
    }
    const f = hookFixture();
    f.Interceptor.flush = () => { throw new Error("install failed"); };
    assert.throws(f.load, /install failed/);
    assert.deepEqual(f.lifecycle, ["attach", "detach"]);
});

test("only the scenario caller reads strings and only its consumed prefix is emitted on return", () => {
    const f = hookFixture();
    f.load();
    f.enter("other", 0x1b600e)();
    assert.deepEqual(f.reads, []);
    f.enter("")();
    f.enter("未表示")("未表示");
    const first = f.enter("今の文𠮷。\n次の文。");
    assert.deepEqual(f.events, [{ type: "ready" }]);
    first("次の文。");
    assert.deepEqual(f.events.slice(1), [{ type: "dialogue", game: "rewrite", text: "今の文𠮷。\n" }]);
    f.enter("次の文。")();
    f.enter("次の文。")();
    assert.deepEqual(f.events.slice(2).map(e => e.text), ["次の文。", "次の文。"]);
});

test("inconsistent, unreadable and malformed remainders never leak partial dialogue", () => {
    const f = hookFixture();
    f.load();
    f.enter("言葉")("他");
    f.enter("言葉𠮷")("\udfb7");
    f.enter("文\ud800")();
    const leave = f.enter("読み取り");
    f.range.size = 0x18;
    leave();
    assert.deepEqual(f.events.slice(1).map(e => [e.type, e.detail]), [
        ["decode-error", "inconsistent dialogue remainder"], ["decode-error", "invalid UTF-16"],
        ["decode-error", "invalid UTF-16"], ["decode-error", "unreadable string"],
    ]);
});

test("nested invocations preserve distinct input snapshots even when storage is reused", () => {
    const f = hookFixture();
    f.load();
    const outer = f.enter("「長い台詞の先頭」その次の台詞も長い。");
    f.enter("短い")();
    outer("その次の台詞も長い。");
    assert.deepEqual(f.events.slice(1).map(e => e.text), ["短い", "「長い台詞の先頭」"]);
});
