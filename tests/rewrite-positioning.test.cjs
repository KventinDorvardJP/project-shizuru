const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const fs = require("node:fs");
const test = require("node:test");
const vm = require("node:vm");

const script = (...names) => new vm.Script(names.map(name =>
    fs.readFileSync(require.resolve("../shizuru/engines/siglus/rewrite/" + name + ".js"), "utf8")
).join("\n"));
const source = script("positioning", "rewrite");
const subtitles = script("identity", "positioning", "rewrite");
const entry = 0x1b5740, call = 0x2234e6, collect = 0x1b4f20, collectCall = 0x1afe79, reset = 0x1b3cf0;
const owner = 0x700000, renderer = 0x701000, records = 0x710000, stride = 0x3b4;
const wait = 0x740000, scene = 0x741000, windowObject = 0x742000, settings = 0x743000;
const hide = 0x754000, layer = 0x755000, input = 0x756000, output = 0x757000;
const frame = 0x11000, machine = 0x13000, slots = 0x14000, pack = 0x300000;
const slot = slots + 0x54, item = pack + 0x3b44 + 8, start = pack + 0x4044 + 0x101;
const code = 0x9c, flags = 0x24000, length = flags + 8;
const prefix = "68503aeeeb092be83c4964d4a2896d98cc21c06dce06af62dcf243dac0b1e706";

class Checksum {
    constructor(type) { this.hash = createHash(type); }
    update(bytes) { this.hash.update(new Uint8Array(bytes)); }
    getString() { return this.hash.digest("hex"); }
    static compute(type, bytes) {
        // Only the known retail prefix is stubbed. Hash actual synthetic scene bytes.
        assert.equal(type, "sha256");
        assert.equal(bytes.byteLength, 0x3b44);
        return new Uint8Array(bytes)[0] === 0 ? prefix : "wrong";
    }
}

function englishFixture() {
    const f = fixture({ english: true });
    const { address, write, memory } = f;
    const fields = (offset, ...values) => values.forEach((v, i) => write(offset + i * 4, v));
    address(0x6d3d38, machine);
    address(frame + 4, 0x24931d);
    fields(frame + 8, 1, 1);
    fields(wait + 0x328, 1, 1);
    const end = slots + 160 * 0x54;
    for (const [at, offset] of [
        [machine, pack], [machine + 4, pack + 0x234c6d2], [machine + 8, pack + 0x234c6d2],
        [machine + 0x34, pack + 0x3b44], [machine + 0x38, pack + 0x4044],
        [machine + 0x54, slots], [machine + 0x58, end], [machine + 0x5c, end],
        [machine + 0x60, start + code + 14], [slot, start], [slot + 4, start],
        [slot + 8, start + code], [slot + 0x14, start + 0x84], [slot + 0x18, start + 0x94],
        [slot + 0x40, start + flags],
    ]) address(at, offset);
    fields(machine + 0x64, 1, 77);
    fields(item, 0x101, length);
    fields(start, 0x84, code, flags - code, 0x84, 2, 0x94, 2);
    fields(start + 0x7c, flags, 2);
    fields(start + 0x84, 0, 2, 2, 2);
    fields(start + flags, 44, 77);
    for (const op of [start + code, start + code + 14]) {
        memory[op] = 2;
        fields(op + 1, 20, 1);
        memory[op + 9] = 0x31;
        write(op + 10, 1);
    }
    f.finish = () => {
        for (let i = 0; i < 3 && f.deferred.size; i++) f.pump();
        assert.equal(f.deferred.size, 0);
        f.sample();
        assert.equal(f.last().type, "rewrite-map");
        return f.last().identity;
    };
    return f;
}

// All game structures here are synthetic. Exercise the concatenated production
// scripts through their hook callbacks, with address arithmetic relative to an
// arbitrary executable base and time advanced independently of collection.
function fixture({ corrupt, failAttach, width = 1280, size = 30, gap = 0, english = false } = {}) {
    const base = 0x1000000;
    const memory = Buffer.alloc(0x760000);
    const events = [], reads = [], hooks = new Map(), deferred = new Set();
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
        readVolatile(n) { return this.readByteArray(n); },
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
    (english ? subtitles : source).runInNewContext({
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
        setImmediate(callback) { deferred.add(callback); return callback; },
        clearImmediate(callback) { deferred.delete(callback); },
        Checksum,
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
        const invocation = { context: { ecx: pointer(renderer), edi: pointer(owner), ebp: pointer(frame) },
            returnAddress: pointer(caller) };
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
        events, hooks, memory, reads, write, address, float, enter, place, reveal, submit, sample, deferred,
        pump() {
            const [callback] = deferred;
            deferred.delete(callback);
            callback();
        },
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
    assert.deepEqual(f.last(), { type: "rewrite-clear", game: "rewrite", page: bodies.length + 1,
        at: f.events.at(-2).at, reason: "existing-layout-text" });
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

test("unsupported viewport extents and offsets explain clears without reopening the occurrence", () => {
    for (const [field, invalid, normal] of [[8, 1600, 1280], [0x10, 1, 0], [0x14, 1, 0],
        [0x20, 1600, 1280], [0x24, 900, 720]]) {
        for (const active of [false, true]) {
            const f = fixture();
            if (active) { f.submit(); f.sample(); }
            f.write(scene + field, invalid);
            if (active) f.sample();
            else f.submit();
            const clear = f.events.find(e => e.type === "rewrite-clear");
            assert.deepEqual(clear, { type: "rewrite-clear", game: "rewrite", page: 1,
                at: clear.at, reason: "unsupported-game-viewport" });
            assert.equal(f.events.find(e => e.type === "dialogue").text, "文字");
            f.write(scene + field, normal);
            f.sample();
            assert.equal(f.maps().length, active ? 1 : 0);
            f.submit();
            f.sample();
            assert.equal(f.maps().at(-1).page, 2);
        }
    }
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
        assert.equal(f.last().reason, undefined);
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

test("English snapshots the executing instruction and defers bounded hashing until full consumption", () => {
    const f = englishFixture();
    const leave = f.enter("文字");
    assert.equal(f.deferred.size, 0);
    f.place("文字");
    leave();
    f.reveal(2);
    assert.equal(f.deferred.size, 1);
    f.address(machine + 0x60, start + code + 46); // IP is already past the original CD_TEXT.
    f.write(machine + 0x68, 78);
    f.sample();
    assert.deepEqual(f.last().identity, { page: 1, reason: "pending" });
    const sceneReads = () => f.reads.filter(([at, size]) => at >= pack && at < start + length && size > 0x84);
    assert.deepEqual(sceneReads(), []);
    const result = f.finish();
    const sha = createHash("sha256").update(f.memory.subarray(start, start + length)).digest("hex");
    assert.deepEqual(result, { page: 1, scene: 1, pc: 9, stringId: 1, readFlag: 1, line: 77, stringOffset: 2,
        units: 2, sceneBytes: length, sceneSha256: sha, prefixSha256: prefix, storageGeneration: 1 });
    assert.equal(f.last().identity_timing.hash_ms, 80);
    f.sample();
    assert.deepEqual(f.last().identity, result);
    assert.deepEqual(sceneReads(), [[pack, 0x3b44], [start, 0x10000],
        [start + 0x10000, 0x10000], [start + 0x20000, length - 0x20000]]);
});

test("new executions rehash reused storage and preserve independent PCs for the same literal", () => {
    const f = englishFixture();
    f.submit();
    const first = f.finish();
    f.address(machine + 0x60, start + code + 28);
    f.submit();
    assert.deepEqual(f.finish(), { ...first, page: 2, pc: 23 });
    f.write(start + 0x8000, 1);
    f.submit();
    const changed = f.finish();
    assert.notEqual(changed.sceneSha256, first.sceneSha256);
    assert.equal(changed.storageGeneration, 2);
    const moved = slots + 0x8000;
    f.memory.copy(f.memory, moved, slots, slots + 160 * 0x54);
    f.address(machine + 0x54, moved);
    f.address(machine + 0x58, moved + 160 * 0x54);
    f.address(machine + 0x5c, moved + 160 * 0x54);
    f.submit();
    assert.deepEqual(f.finish(), { ...changed, page: 4, storageGeneration: 3 });
});

test("a reset, partial consumption or rapid replacement cannot finish obsolete native work", () => {
    const f = englishFixture();
    const leave = f.enter("文字");
    f.place("文");
    leave("字");
    assert.equal(f.deferred.size, 0);
    f.submit();
    f.pump();
    const [obsolete] = f.deferred;
    f.reset();
    assert.equal(f.deferred.size, 0);
    for (let i = 0; i < 20; i++) f.submit();
    assert.equal(f.deferred.size, 1);
    obsolete();
    assert.equal(f.finish().page, 22);
    assert.equal(f.maps().length, 1);
});

test("storage changes while hashing or during renewal withdraw only English for the occurrence", () => {
    for (const at of [machine, machine + 0x54, item, slot, start + 0x7c, start + code,
        start + 0x8c, start + 0x98, start + flags + 4]) {
        for (const inFlight of [false, true]) {
            const f = englishFixture();
            f.submit();
            if (inFlight) f.pump();
            else assert.equal(f.finish().storageGeneration, 1);
            f.memory[at] ^= 1;
            const reason = inFlight ? "storage-changed-during-hash" : "storage-changed-at-collection";
            assert.deepEqual(f.finish(), { page: 1, reason });
            f.memory[at] ^= 1;
            f.sample();
            assert.equal(f.last().identity.reason, reason);
            assert.equal(f.last().cells.length, 2);
        }
    }
});

test("deferred work checks storage during a temporary task switch and leaves wait evidence to collection", () => {
    const f = englishFixture();
    f.submit();
    for (const at of [wait, machine + 0x64, wait + 0x328, wait + 0x32c]) f.write(at, 5);
    for (let i = 0; i < 3; i++) f.pump();
    assert.equal(f.maps().length, 0);
    for (const at of [machine + 0x64, wait + 0x328, wait + 0x32c]) f.write(at, 1);
    f.write(wait, 26);
    assert.equal(f.finish().storageGeneration, 1);

    f.submit();
    f.write(machine + 0x64, 5);
    f.write(machine + 0x54, 0);
    f.pump();
    f.write(machine + 0x64, 1);
    assert.deepEqual(f.finish(), { page: 2, reason: "storage-changed-before-hash" });
});

test("a conflicting dispatcher at the matched collector always withdraws the English evidence", () => {
    for (const at of [machine + 0x64, wait + 0x328, wait + 0x32c]) {
        const f = englishFixture();
        f.submit();
        f.write(at, 5);
        const reason = at === machine + 0x64 ? "active-scene-changed" : "staged-identity-changed";
        assert.deepEqual(f.finish(), { page: 1, reason });
        f.write(at, 1);
        f.sample();
        assert.equal(f.last().identity.reason, reason);
        assert.equal(f.last().cells.length, 2);
    }
});

test("unsupported wrapper, VM, package, instruction or span never suppress the Japanese map", () => {
    for (const [at, value, reason] of [
        [frame + 4, 0x1288f7, "caller"], [frame + 12, 0, "caller"], [wait + 0x328, 0, "scene"],
        [machine + 4, 0, "package"], [machine + 0x34, 1, "package"], [pack, 1, "prefix"],
        [item + 4, 0xffffffff, "extent"], [slot + 8, 0, "header"], [start + 0x80, 0xffffffff, "header"],
        [machine + 0x60, 0, "instruction"], [start + code + 1, 10, "instruction"],
        [start + code + 9, 0x32, "instruction"], [start + code + 5, 2, "string"],
        [frame + 8, 0, "flag"], [wait + 0x32c, 0, "flag"], [machine + 0x68, 44, "flag"],
        [start + 0x90, 1, "span"], [start + 0x90, 3, "span"], [0x6d3d38, 0xffffffff, "unreadable-at-entry"],
    ]) {
        const f = englishFixture();
        f.write(at, value);
        f.submit();
        assert.deepEqual(f.finish(), { page: 1, reason });
        assert.equal(f.last().cells.length, 2);
        assert.deepEqual(f.events.find(e => e.type === "dialogue"), {
            type: "dialogue", page: 1, game: "rewrite", text: "文字",
        });
    }
});
