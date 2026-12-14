const assert = require("node:assert/strict");
const fs = require("node:fs");
const test = require("node:test");
const vm = require("node:vm");

const source = new vm.Script(["positioning", "rewrite"].map(name =>
    fs.readFileSync(require.resolve("../shizuru/engines/siglus/rewrite/" + name + ".js"), "utf8")
).join("\n"));
const entry = 0x1b5740, call = 0x2234e6, collect = 0x1b4f20, collectCall = 0x1afe79, reset = 0x1b3cf0;
const owner = 0x700000, renderer = 0x701000, records = 0x710000, stride = 0x3b4;
const wait = 0x740000, scene = 0x741000, windowObject = 0x742000, settings = 0x743000;
const hide = 0x754000, layer = 0x755000, input = 0x756000, output = 0x757000;

// All game structures here are synthetic. Exercise the concatenated production
// scripts through their hook callbacks, with address arithmetic relative to an
// arbitrary executable base and time advanced independently of collection.
function fixture({ corrupt, failAttach, width = 1280, size = 30, gap = 0 } = {}) {
    const base = 0x1000000;
    const memory = Buffer.alloc(0x760000);
    const events = [], reads = [], hooks = new Map();
    let now = 1000, timer;
    const pointer = rva => ({
        toUInt32: () => base + rva,
        add: n => pointer(rva + n), sub: n => pointer(rva - n),
        equals: other => base + rva === other.toUInt32(),
        readU8: () => memory.readUInt8(rva),
        readU32: () => memory.readUInt32LE(rva),
        readS32: () => memory.readInt32LE(rva),
        readPointer: () => pointer(memory.readUInt32LE(rva) - base),
        readByteArray(n) {
            reads.push([rva, n]);
            return Uint8Array.from(memory.subarray(rva, rva + n)).buffer;
        },
    });
    const write = (offset, value) => memory.writeUInt32LE(value >>> 0, offset);
    const address = (offset, value) => write(offset, base + value);
    const float = (offset, value) => memory.writeFloatLE(value, offset);
    const image = { name: "SiglusEngine.exe", base: pointer(0), size: 0x6e0000 };
    const range = { base: pointer(0), size: memory.length, protection: "r-x" };
    memory[entry] = 0x55;
    memory.set([0x8b, 0x7d, 8, 0x83, 0x7f, 0x10, 0], entry + 0x30);
    memory.set([0x8d, 0x45, 0x10, 0x50, 0xe8], call - 4);
    write(call + 1, entry - call - 5);
    memory.set([0x55, 0x8b, 0xec, 0x83, 0xec, 8], reset);
    memory.set([0x89, 0x87, 0x88, 1, 0, 0], reset + 0x25);
    memory.set([0x55, 0x8b, 0xec, 0x83, 0xec, 0x10], collect);
    memory.set([0x80, 0x7e, 0x28, 0], collect + 0x48);
    memory.set([0x81, 0xc3, 0xb4, 3, 0, 0], collect + 0x96);
    memory[collectCall] = 0xe8;
    write(collectCall + 1, collect - collectCall - 5);
    if (corrupt) memory[corrupt] ^= 1;
    for (const [slot, target] of [
        [0x6d3d24, hide], [0x6d3d60, layer], [0x6d3d34, wait], [0x6d3df8, scene],
        [0x6d3d30, windowObject], [0x6d3e30, settings], [owner + 0x228, renderer],
        [owner + 0x22c, renderer + 0x1c0], [owner + 0x230, renderer + 0x1c0],
        [renderer + 0x1ac, records], [renderer + 0x1b0, records], [renderer + 0x1b4, records + 150 * stride],
    ]) address(slot, target);
    for (const [offset, value] of [
        [scene + 8, 1280], [scene + 12, 720], [scene + 0x20, width], [scene + 0x24, width * 9 / 16],
        [windowObject + 4, 1234], [renderer + 0xf0, size], [renderer + 0xf4, gap], [renderer + 0xf8, 12],
        [owner + 0x13c, 440], [owner + 0x148, 240], [owner + 0x14c, 120],
        [owner + 0x200, -1], [owner + 0x20c, -1], [owner + 0x218, -1],
    ]) write(offset, value);
    memory[0x6c3cb8] = 1;
    memory[owner + 0x1d6] = 1;
    memory[owner + 127] = 42;
    memory.copy(memory, wait + 4, owner, owner + 128);
    source.runInNewContext({
        Process: { mainModule: image, arch: "ia32", pointerSize: 4, findRangeByAddress: () => range },
        Interceptor: {
            attach(p, callbacks) {
                const rva = p.toUInt32() - base;
                if (rva === failAttach) throw new Error("private address");
                hooks.set(rva, callbacks);
                return { detach: () => hooks.delete(rva) };
            },
            flush() {},
        },
        ptr: n => pointer(n - base), Date: { now: () => now },
        setInterval(callback) { timer = callback; },
        send(event) { events.push(structuredClone(event)); },
    });

    function string(offset, text) {
        if (text.length >= 8) address(offset, offset + 0x40);
        memory.write(text, text.length >= 8 ? offset + 0x40 : offset, "utf16le");
        write(offset + 0x10, text.length);
        write(offset + 0x14, Math.max(7, text.length));
    }
    function enter(text, caller = call + 5) {
        string(input, text);
        const invocation = { context: { ecx: pointer(renderer), edi: pointer(owner) }, returnAddress: pointer(caller) };
        hooks.get(entry).onEnter.call(invocation, [pointer(input), pointer(output)]);
        return (suffix = "") => {
            string(output, suffix);
            hooks.get(entry).onLeave.call(invocation);
        };
    }
    function place(text, wrap = Infinity, indent = 0) {
        address(renderer + 0x1b0, records + text.length * stride);
        let x = 0, y = 0;
        for (let i = 0; i < text.length; i++) {
            const n = records + stride * i, code = text.charCodeAt(i);
            if (i === wrap) { x = indent; y += size + 12; }
            memory.fill(0, n, n + stride);
            memory[0x6c3cc0 + code] = code < 128 ? 1 : 2;
            write(n + 4, code);
            write(n + 8, size);
            write(n + 0x18, x);
            write(n + 0x1c, y);
            float(n + 0x40, 240 + x);
            float(n + 0x44, 560 + y);
            for (const k of [0x58, 0x5c, 0x60]) float(n + k, 1);
            x += (code < 128 ? Math.floor(size / 2) : size) + gap;
        }
    }
    function reveal(count, ready = true) {
        write(renderer + 0x188, count);
        memory[owner + 0x1d5] = ready ? 0 : 1;
        memory[owner + 0x338] = ready ? 1 : 0;
        write(wait, ready ? 26 : 25);
        for (let i = 0; i < count; i++) {
            const n = records + stride * i;
            memory[n + 0x20] = memory[n + 0x28] = memory[n + 0x29] = 1;
            memory[n + 0xa0] = 255;
        }
    }
    function submit(text = "文字", wrap, indent) {
        address(renderer + 0x1b0, records);
        write(wait, 1);
        const leave = enter(text);
        place(text, wrap, indent);
        leave();
        reveal(text.length);
    }
    function sample(elapsed = 80, { caller = collectCall + 5, r = renderer, o = owner } = {}) {
        now += elapsed;
        hooks.get(collect).onEnter.call({ context: { ecx: pointer(r), esi: pointer(o) }, returnAddress: pointer(caller) });
    }
    return {
        events, hooks, memory, reads, write, address, float, enter, place, reveal, submit, sample,
        tick(elapsed) { now += elapsed; timer(); },
        reset(r = renderer) { hooks.get(reset).onEnter.call({ context: { ecx: pointer(r) } }); },
        maps: () => events.filter(e => e.type === "rewrite-map"),
        last: () => events.at(-1),
    };
}

test("only completed wait-state collection publishes the full wrapped body and refreshes at most every 80 ms", () => {
    const f = fixture();
    f.enter("無視", 0x1b600e)();
    const text = "「あ　aい」";
    f.submit(text, 3, 30);
    assert.deepEqual(f.events, [
        { type: "ready" }, { type: "rewrite-start", game: "rewrite", page: 1, at: 1000 },
        { type: "dialogue", game: "rewrite", page: 1, text },
    ]);
    f.reveal(0, false);
    f.sample();
    f.reveal(5, false);
    f.sample();
    f.reveal(6, false);
    f.sample();
    f.reveal(6);
    f.sample(0, { caller: 0x1b600e });
    f.sample(0, { r: renderer + 0x1c0 });
    assert.deepEqual(f.maps(), []);
    f.sample();
    assert.deepEqual(f.last(), {
        type: "rewrite-map", game: "rewrite", page: 1, at: 1320, hwnd: 1234, width: 1280, height: 720,
        cells: [[240, 560, 30], [270, 560, 30], [300, 560, 30], [270, 602, 15], [285, 602, 30], [315, 602, 30]]
            .map(([x, y, width], index) => ({ index, x, y, width, height: 30 })),
    });
    const reads = f.reads.length;
    for (let i = 0; i < 79; i++) f.sample(1);
    assert.equal(f.reads.length, reads);
    f.sample(1);
    assert.deepEqual(f.maps()[1], { ...f.maps()[0], at: 1400 });
    assert.equal(f.reads.filter(([at]) => at === records).length, 3);
});

test("native sizes, half-width truncation and spacing scale each cell's two edges to the client", () => {
    const f = fixture({ width: 1920, size: 27, gap: 2 });
    f.submit("a字a");
    f.sample();
    assert.deepEqual(f.last().cells, [
        { index: 0, x: 360, y: 840, width: 20, height: 41 },
        { index: 1, x: 383, y: 840, width: 40, height: 41 },
        { index: 2, x: 426, y: 840, width: 20, height: 41 },
    ]);
});

test("identical submissions, nested returns and reset within the call never revive a retired page", () => {
    const f = fixture();
    const leave = f.enter("文字");
    f.submit();
    leave();
    f.sample();
    f.reset(renderer + 0x1c0);
    f.sample();
    f.reset();
    f.sample();
    f.address(renderer + 0x1b0, records);
    const stale = f.enter("文字");
    f.place("文字");
    f.reset();
    stale();
    f.reveal(2);
    f.sample();
    f.submit();
    f.sample();
    assert.deepEqual(f.events.filter(e => e.type === "dialogue").map(e => e.page), [2, 1, 3, 4]);
    assert.deepEqual(f.maps().map(e => e.page), [2, 2, 4]);
});

test("opening fades, translation and the completion task may settle before publication", () => {
    const f = fixture();
    f.submit();
    for (const offset of [0x200, 0x218]) {
        f.write(owner + offset, 0);
        f.sample();
        f.write(owner + offset, -1);
    }
    f.write(wait, 25);
    f.sample();
    assert.deepEqual(f.maps(), []);
    f.write(wait, 26);
    f.sample();
    // Between collections the dispatcher can briefly run a different task.
    f.write(wait, 1);
    f.tick(40);
    f.write(wait, 26);
    f.sample(40);
    assert.deepEqual(f.maps().map(e => e.at), [1320, 1400]);
});

test("unsupported text, empty consumption, overflow, appended or mismatched vectors keep console semantics", () => {
    const f = fixture();
    const bodies = ["あ\nい", "あ\x07い", "は\u3099", "字𠮷", "文".repeat(129)];
    for (const text of bodies) { f.submit(text); f.sample(); }
    const append = f.enter("追");
    f.place("追");
    append();
    f.sample();
    for (const [text, suffix, recordsText] of [
        ["今次", "次", "今"], ["次", "次", ""], ["文　字", "", "文字"], ["文字", "", "文書"],
    ]) {
        f.address(renderer + 0x1b0, records);
        const leave = f.enter(text);
        f.place(recordsText);
        leave(suffix);
        f.reveal(recordsText.length);
        f.sample();
    }
    assert.deepEqual(f.events.filter(e => e.type === "dialogue").map(e => e.text), [...bodies, "追", "今", "文　字", "文字"]);
    assert.deepEqual(f.maps(), []);
});

test("every admitted entry supersedes its predecessor before decoding, including malformed input and suffix", () => {
    const f = fixture();
    f.submit();
    f.sample();
    f.enter("\ud800")();
    f.sample();
    f.enter("文")("他");
    f.sample();
    f.enter("")();
    f.sample();
    assert.deepEqual(f.events.filter(e => e.type === "rewrite-start").map(e => e.page), [1, 2, 3, 4]);
    assert.deepEqual(f.events.filter(e => e.type === "decode-error").map(e => e.detail),
        ["invalid UTF-16", "inconsistent dialogue remainder"]);
    assert.deepEqual(f.maps().map(e => e.page), [1]);
});

test("inconsistent records, unsupported transforms or an invalid destination reject the whole map", () => {
    for (const change of [
        f => f.write(owner + 0x1e0, -1), f => f.write(renderer + 0x188, 3),
        f => f.address(renderer + 0x1b0, records + stride * 2 + 1),
        f => f.address(renderer + 0x1b4, records + stride),
        f => f.write(records + stride, 1), f => f.write(records + 4, 0),
        f => f.write(records + 8, 29), f => f.write(records + 0x18, 1),
        f => f.write(settings + 0xcf84, 1), f => f.float(records + 0x40, NaN),
        f => f.float(records + 0x44, 561), f => f.float(records + 0x58, 2),
        f => f.float(records + 0x6c, 15), f => f.write(scene + 0x10, 1),
        f => { f.write(owner + 0x148, 1250); f.float(records + 0x40, 1250); f.float(records + stride + 0x40, 1280); },
        ...[0x20, 0x28, 0x29, 0xa0].map(flag => f => { f.memory[records + stride + flag] = 0; }),
    ]) {
        const f = fixture();
        f.submit();
        change(f);
        f.sample();
        assert.equal(f.last().type, "rewrite-clear", String(change));
        assert.equal(f.maps().length, 0);
    }
});

test("submission rejects bad metrics, misplaced rows and inaccessible record spans without losing dialogue", () => {
    for (const change of [
        f => { f.memory[0x6c3cb8] = 0; },
        f => { f.memory[0x6c3cc0 + "字".charCodeAt(0)] = 0; },
        f => f.write(records + 8, 0), f => f.write(records + stride + 0x18, 29),
        f => f.write(records + stride + 0x1c, 1),
        f => {
            for (const [i, offset] of [0x1ac, 0x1b0, 0x1b4].entries()) {
                f.address(renderer + offset, f.memory.length - stride + i * stride * 2);
            }
        },
    ]) {
        const f = fixture();
        const leave = f.enter("文字");
        f.place("文字");
        change(f);
        leave();
        f.reveal(2);
        f.sample();
        assert.equal(f.last().type, "rewrite-clear", String(change));
        assert.equal(f.events.find(e => e.type === "dialogue").text, "文字");
        assert.equal(f.maps().length, 0);
    }
});

test("loss of collection, hide, Save, key, renderer, reveal or viewport changes are terminal", () => {
    for (const invalidate of [
        f => f.tick(240), f => f.sample(300), f => f.tick(-1),
        ...[hide + 2, layer + 0x138, wait + 0x367, scene + 0xb4].map(flag =>
            f => { f.memory[flag] = 1; f.tick(40); f.memory[flag] = 0; }),
        f => { f.write(wait, 1); f.sample(); },
        f => { f.memory[wait + 4 + 127] ^= 1; f.sample(); },
        f => { f.memory[owner + 127] ^= 1; f.memory[wait + 4 + 127] ^= 1; f.sample(); },
        f => { f.memory[owner + 0x338] = 0; f.sample(); },
        f => { f.memory[owner + 0x1d6] = 0; f.sample(); },
        ...[0x200, 0x20c, 0x218].map(offset => f => { f.write(owner + offset, 0); f.sample(); }),
        f => { f.address(renderer + 0x1ac, records + stride); f.sample(); },
        f => f.sample(0, { o: owner + 0x100 }), f => { f.reveal(1, false); f.sample(); },
        f => { f.write(windowObject + 4, 1235); f.sample(); },
        f => { f.write(scene + 0x20, 1920); f.write(scene + 0x24, 1080); f.sample(); },
    ]) {
        const f = fixture();
        f.submit();
        f.sample();
        invalidate(f);
        assert.equal(f.last().type, "rewrite-clear", String(invalidate));
        f.reveal(2);
        f.sample();
        assert.equal(f.maps().length, 1);
    }
});

test("mismatched mapped code or failed optional installation preserves capture and releases optional hooks", () => {
    for (const options of [{ corrupt: reset + 0x25 }, { corrupt: collect + 0x48 },
        { corrupt: collectCall + 1 }, { failAttach: collect }]) {
        const f = fixture(options);
        assert.deepEqual([...f.hooks.keys()], [entry]);
        assert.deepEqual(f.events, [{ type: "ready" }, { type: "rewrite-unavailable", game: "rewrite" }]);
        f.submit();
        assert.deepEqual(f.last(), { type: "dialogue", game: "rewrite", page: 1, text: "文字" });
    }
});
