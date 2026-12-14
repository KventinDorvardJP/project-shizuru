const assert = require("node:assert/strict");
const fs = require("node:fs");
const test = require("node:test");
const vm = require("node:vm");

const script = name => fs.readFileSync(require.resolve("../shizuru/" + name + ".js"), "utf8");
const observer = ["sen3", "sen3_sample", "sen3_notebook"].map(script).join("\n") + "\ninstallNotebook";
const guards = new Map([
    [0x455689, "e8f2c1eaff"], [0x45568e, "0f1045b0488d4590"], [0x2e31d5, "498b6b38498b7340"],
    [0x475ae3, "488991b8020000"], [0x447dc6, "c783ea07000000000300"],
    [0x398100, "48895c2408"], [0x398470, "48895c2408"],
]);
const calls = new Map([
    [0x3019c5, 0x301b20], [0x29e9e3, 0x29d830], [0x305ddd, 0x29e890],
    [0x305a94, 0x305aa0], [0x304fc5, 0x305970], [0x3021df, 0x304ef0], [0x301fc2, 0x304ef0],
]);
const image = 0x140000000, app = 0x10000, field = 0x390000, menu = 0x1000;
const panel = 0x1400, list = 0x1900, entries = 0x2300, item = 0x2400, selectedKey = 0x2500;
const table = 0x2600, rows = 0x4000, row = rows + 7 * 0x108, state = app + 0x36503e + 5 * 0x30;
const cursor = 0x3000, text = " 仮𠮷\n表示。";
const rsp = 0xf0000, rbp = rsp + 0x150, parser = rsp - 0x590, scratch = parser + 0x190;
const stack = parser - 0x910, wrapper = stack + 0x720, frame = stack - 0x148;
const glyphs = 0x50000, font = 0x51000, metrics = 0x52000, header = 0x53000, keys = 0x54000;

function fixture({ mismatch, fail, flushFailure, native = true, clock = () => "123456789", source = text } = {}) {
    const events = [], callbacks = new Map(), timers = new Set();
    const memory = Buffer.alloc(0x400000);
    const write = (a, v) => memory.writeBigUInt64LE(BigInt(v), a);
    const word = (a, v) => memory.writeUInt16LE(v, a);
    const int = (a, v) => memory.writeInt32LE(v, a);
    const float = (a, v) => memory.writeFloatLE(v, a);
    const decode = new TextDecoder("utf-8", { fatal: true });
    const ptr = a => ({
        a, add: n => ptr(a + n), sub: b => ptr(a - (b.a ?? b)), equals: b => a === b.a,
        compare: b => Math.sign(a - b.a), isNull: () => !a, toInt32: () => a | 0,
        readPointer: () => ptr(a === image + 0xc3d290 ? app : Number(memory.readBigUInt64LE(a))),
        readU8: () => a < image ? memory.readUInt8(a) : calls.has(a - image + 5) ? 0xe8 : 0,
        readU16: () => memory.readUInt16LE(a), readS16: () => memory.readInt16LE(a),
        readU32: () => memory.readUInt32LE(a), readFloat: () => memory.readFloatLE(a),
        readS32: () => a < image ? memory.readInt32LE(a) : calls.get(a - image + 4) - (a - image + 4),
        readUtf8String: n => decode.decode(memory.subarray(a, a + n)),
        readByteArray(n) {
            if (a < image) return Uint8Array.from(memory.subarray(a, a + n)).buffer;
            const data = Buffer.from(guards.get(a - image), "hex");
            if (a - image === mismatch) data[data.length - 1] ^= 1;
            return Uint8Array.from(data.subarray(0, n)).buffer;
        },
    });
    for (const [a, v] of [
        [app + 0x1ce8, field], [field + 0x5a730, menu], [menu, image + 0x80b0a8],
        [menu + 0x1f0, list], [menu + 0x230, panel], [list, image + 0x807068], [panel, image + 0x807120],
        [list + 0x2c0, entries], [entries + 8, item], [panel + 0x2b8, item],
        [item + 0x18, selectedKey], [selectedKey, 0x2801], [row, 0x2901], [row + 0xa8, cursor + 1],
        [app + 0x20d988, table], [table, image + 0x7fdcf8], [table + 0x40, rows],
        [rsp + 0x478, image + 0x450e5e], [rsp + 0x558, image + 0x39af69],
        [parser, cursor], [stack, image + 0x29e9e3], [stack + 0x4c0, image + 0x305ddd],
        [stack + 0x698, stack + 0x828], [stack + 0x6a0, image + 0x305a94], [wrapper, image + 0x304fc5],
        [stack + 0x858, parser], [font + 0x48, metrics], [font + 0x50, header], [font + 0x58, keys],
    ]) write(a, v);
    for (const [a, v] of [[menu + 0x58, 2], [panel + 0x2c2, 5], [item + 0x12, 4],
        [list + 0x7ea, 1], [list + 0x800, 1], [header + 2, 48]]) word(a, v);
    int(list + 0x2b8, 2);
    int(table + 0x38, 8);
    for (const address of [0x2800, 0x2900, state]) memory.write("test-key", address);
    memory[state + 0x21] = 8;
    memory.write(source, cursor);
    float(rbp - 0x38, 656);
    float(rbp - 0x34, 212);
    [1, 32, 1, 0, 1, 0].forEach((value, i) => float(rsp + 0x30 + 8 * i, value));
    int(rsp + 0xc0, 3);
    int(parser - 0x80, 3);
    memory[parser - 0x78] = 1;
    float(parser - 0x24, 768);
    float(parser - 0x64, 558);
    int(font + 0x60, 36);
    int(header + 8, 96);
    int(metrics + 8, 96);
    float(frame + 0x188, 1);
    float(frame + 0x190, 32);
    float(frame + 0x198, 1);
    float(frame - 0x60, 768);

    let flushes = 0;
    const install = vm.runInNewContext(observer, {
        module: { exports: {} }, Process: { arch: "x64", findRangeByAddress: () =>
            ({ base: ptr(0x80000), size: 0x80000, protection: "rw-" }) },
        Instruction: { parse: () => ({ mnemonic: native ? "movss" : "nop" }) },
        Interceptor: {
            attach(address, callback) {
                const site = address.a - image;
                if (site === fail) throw new Error("mock attach failed");
                callbacks.set(site, callback);
                return { detach: () => callbacks.delete(site) };
            },
            flush() { if (++flushes === flushFailure) throw new Error("mock flush failed"); },
        },
        setTimeout(callback) { timers.add(callback); return callback; },
        clearTimeout: callback => timers.delete(callback),
        send: event => events.push(structuredClone(event)),
    });
    function fire(site, registers = {}, threadId = 1) {
        const context = Object.fromEntries(Object.entries(registers).map(([k, v]) => [k, ptr(v)]));
        callbacks.get(site)?.call({ context, threadId });
        return context;
    }
    const registers = { rsp, rbp, r13: panel, r12: row, rsi: state };
    const before = changes => fire(0x455689, { ...registers, rcx: app, r9: cursor, ...changes });
    const after = changes => fire(0x45568e, { ...registers, ...changes });
    const finish = () => fire(0x2e31d5);
    const wrap = () => fire(0x305970, { rsp: wrapper, rbp: wrapper + 0x108, r9: scratch });
    function run(index, alter = () => {}) {
        const lines = source.split("\n"), line = lines[index], n = Buffer.byteLength(line);
        const saved = cursor + Buffer.byteLength(lines.slice(0, index + 1).join("\n")) + 1;
        write(stack + 0x878, saved);
        write(stack + 0x860, image + (index === lines.length - 1 ? 0x301fc2 : 0x3021df));
        memory.write(line + "\0", scratch);
        float(frame - 0x68, 558 + 36 * index);
        Array.from(line).forEach((letter, i) => {
            int(glyphs + 4 * i, i);
            int(keys + 8 * i, letter.codePointAt(0));
            int(metrics + 0x44 + 8 * i, 0x400 + 16 * i);
            word(metrics + 0x400 + 16 * i, i === 1 ? 39 : 37);
        });
        int(glyphs + Array.from(line).length * 4, -1);
        alter();
        fire(0x29d8b6, { rbp: frame, r11: stack, rdi: scratch, rbx: n, r10: glyphs, r15: font });
    }
    const render = () => { wrap(); run(0); wrap(); run(1); after(); finish(); };
    return { callbacks, events, timers, memory, write, word, int, float, before, after, wrap, run, render, fire, finish,
        install: () => install({ name: "ed8_3_PC_JP.exe", base: ptr(image) }, clock) };
}

test("a current unlocked selection binds once and measures LF and NUL rows in a single draw", () => {
    const f = fixture();
    f.install();
    f.before();
    assert.equal(f.callbacks.size, guards.size + 2);
    f.fire(0x305970, {}, 2);
    f.fire(0x29d8b6, {}, 2);
    f.render();
    for (let i = 0; i < 5; i++) {
        f.before();
        assert.equal(f.callbacks.size, guards.size);
        f.after();
        f.finish();
    }
    assert.equal(f.timers.size, 0);
    const identity = { type: "notebook", game: "sen3", occurrenceId: 1 };
    const advances = [37 * 32 / 48, 26, 37 * 32 / 48];
    assert.deepEqual(f.events, [
        { ...identity, state: "pending", text, capturedNs: "123456789", origin: { x: 768, y: 558 } },
        { ...identity, state: "sampled", runs: [
            { x: 768, y: 558, height: 32, text: " 仮𠮷", advances },
            { x: 768, y: 594, height: 32, text: "表示。", advances },
        ] },
    ]);
});

test("selection, category, tab and menu exits retire the owner before identical content can return", () => {
    for (const [site, register, owner] of [
        [0x475ae3, "rcx", panel], [0x447dc6, "rbx", list], [0x398100, "rcx", menu], [0x398470, "rcx", menu],
    ]) {
        const f = fixture();
        f.install();
        f.before();
        f.fire(site, { [register]: owner + 8 });
        assert.equal(f.events.length, 1);
        f.fire(site, { [register]: owner });
        assert.equal(f.timers.size, 0);
        f.after();
        f.finish();
        f.before();
        f.render();
        assert.deepEqual(f.events.map(e => [e.state, e.occurrenceId]), [
            ["pending", 1], ["invalidated", 1], ["pending", 2], ["sampled", 2],
        ]);
    }
});

test("distinct records with identical text, an absent pass and re-entry each give a fresh occurrence", () => {
    const f = fixture();
    f.install();
    f.before();
    f.render();
    f.memory.copy(f.memory, row - 0x108, row, row + 0x108);
    f.before({ r12: row - 0x108 });
    f.after({ r12: row - 0x108 });
    f.finish();
    const result = f.fire(0x2e31d5, { rax: 0x80000001 });
    assert.equal(result.rax.a, 0x80000001);
    f.before();
    assert.deepEqual(f.events.map(e => [e.occurrenceId, e.reason ?? e.state]), [
        [1, "pending"], [1, "sampled"], [1, "replaced"], [2, "pending"], [2, "not-drawn"], [3, "pending"],
    ]);
});

test("hidden, preloaded, transitioning, untyped or shifted draws cannot keep the old selection", () => {
    for (const change of [
        () => ({ rsi: 0 }), () => ({ r12: row + 2 ** 32 }), () => ({ r9: cursor + 2 }),
        f => { f.memory[state + 0x21] = 0; }, f => { f.memory[state] = 0x5a; },
        f => { f.write(menu, 0); }, f => { f.word(menu + 0x58, 1); }, f => { f.write(list, 0); },
        f => { f.word(list + 0x7ea, 0); }, f => { f.word(list + 0x7ec, 1); },
        f => { f.int(list + 0x2b8, 1); }, f => { f.write(entries + 8, item + 8); },
        f => { f.write(panel, 0); }, f => { f.word(panel + 0x2c2, 4); }, f => { f.word(item + 0x12, 1); },
        f => { f.write(row + 0xa8, 0); }, f => { f.write(rsp + 0x478, 0); }, f => { f.write(rsp + 0x558, 0); },
        f => { f.float(rsp + 0x30, 0.5); }, f => { f.float(rsp + 0x38, 40); }, f => { f.float(rsp + 0x40, 2); },
        f => { f.float(rsp + 0x48, 1); }, f => { f.int(rsp + 0xc0, 1); }, f => { f.float(rbp - 0x34, NaN); },
    ]) {
        const f = fixture();
        f.install();
        f.before();
        f.after();
        f.finish();
        const registers = change(f);
        f.before(registers);
        f.before(registers);
        assert.deepEqual(f.events.map(e => e.state), ["pending", "invalidated"], String(change));
    }
    for (const source of ["", "前\n\n後", "前#1C後", "前\\後", "改行\x01", "A".repeat(4096)]) {
        const f = fixture({ source });
        f.install();
        f.before();
        assert.deepEqual(f.events, []);
    }
});

test("incomplete, conflicting and unverified rows preserve only the OCR binding", () => {
    for (const fault of [
        f => f.wrap(), f => f.run(0), f => { f.wrap(); f.wrap(); },
        f => { f.wrap(); f.run(0); f.wrap(); f.run(0); },
        f => { f.wrap(); f.run(0); f.wrap(); f.run(1); f.wrap(); },
        ...[
            f => f.write(stack, 0), f => f.write(stack + 0x878, cursor + 2),
            f => f.write(stack + 0x860, image + 0x301fc2), f => f.write(parser, cursor + 1),
            f => f.int(parser - 0x80, 1), f => f.float(parser - 0x64, 557), f => f.int(keys, 0),
            f => f.float(frame + 0x188, 0), f => f.float(frame + 0x198, 0.5),
            f => f.int(metrics + 0x44, 0), f => f.float(frame - 0x60, 767), f => { f.memory[scratch] ^= 1; },
        ].map(change => f => { f.wrap(); f.run(0, () => change(f)); f.wrap(); f.run(1); }),
    ]) {
        const f = fixture();
        f.install();
        f.before();
        fault(f);
        f.after();
        f.finish();
        f.before();
        assert.deepEqual(f.events.map(e => e.state), ["pending"], String(fault));
        assert.equal(f.callbacks.size, guards.size);
        assert.equal(f.timers.size, 0);
    }
});

test("layout or source changes before return invalidate even a complete set of measured rows", () => {
    for (const change of [f => f.float(rbp - 0x38, 660), f => { f.memory[cursor] ^= 1; }]) {
        const f = fixture();
        f.install();
        f.before();
        f.wrap(); f.run(0); f.wrap(); f.run(1);
        change(f);
        f.after();
        assert.deepEqual(f.events.map(e => e.state), ["pending", "invalidated"]);
    }
});

test("sampling setup, watchdog and lost return are bounded independently of OCR", () => {
    for (const options of [{ native: false }, { fail: 0x29d8b6 }, { flushFailure: 2 }, {}, { timeout: true }]) {
        const f = fixture(options);
        f.install();
        f.before();
        if (options.timeout) [...f.timers][0]();
        f.finish();
        assert.equal(f.callbacks.size, guards.size);
        assert.equal(f.timers.size, 0);
        assert.deepEqual(f.events.map(e => e.state), ["pending"]);
    }
});

test("site, attach, flush and clock failures clean up only notebook listeners", () => {
    for (const options of [{ mismatch: 0x2e31d5 }, { fail: 0x398470 }, { flushFailure: 1 }, { clock: () => null }]) {
        const f = fixture(options);
        const sibling = () => {};
        f.callbacks.set(0x2e31cc, sibling);
        assert.throws(f.install, /site mismatch|mock (attach|flush) failed|clock unavailable/);
        assert.deepEqual([...f.callbacks], [[0x2e31cc, sibling]]);
    }
});

test("notebook startup is optional and reports its state after the ordinary ready event", () => {
    for (const state of [undefined, "ready", "unavailable"]) {
        const events = [], installed = [], listeners = [];
        const mainModule = {
            name: "ed8_3_PC_JP.exe",
            enumerateRanges: () => [{ base: 0, size: 1 }],
            base: { add: offset => ({ offset, readByteArray: () =>
                Uint8Array.from([0x89, offset === 0x489239 ? 0x83 : 0xbb, 0xb0, 0, 0, 0]).buffer }) },
        };
        const captureTime = () => "123456789";
        vm.runInNewContext(script("sen3"), {
            Process: { arch: "x64", mainModule },
            Memory: { scanSync: (_, __, signature) => [{ address: signature }] },
            Interceptor: { attach: address => listeners.push(address), flush() {} },
            createActiveSampler: () => ({ captureTime }),
            installActiveVoice() {},
            installNotebook: state && ((image, clock) => {
                installed.push([image === mainModule, clock === captureTime, events.length]);
                if (state === "unavailable") throw new Error("mock private details");
            }),
            send: e => events.push(structuredClone(e)),
        });
        assert.equal(listeners.length, 5);
        assert.deepEqual(installed, state ? [[true, true, 0]] : []);
        assert.deepEqual(events, [
            { type: "ready" }, { type: "active-voice-hook", game: "sen3", state: "ready" },
            ...(state ? [{ type: "notebook-hook", game: "sen3", state }] : []),
        ]);
    }
});
