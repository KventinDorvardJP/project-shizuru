const assert = require("node:assert/strict");
const fs = require("node:fs");
const test = require("node:test");
const vm = require("node:vm");

const source = fs.readFileSync(require.resolve("../shizuru/engines/phyre/sen3/sen3_active_voice.js"), "utf8");
const base = 0x140000000, app = 0x10000, owner = app + 0x3738b8, window = owner + 8;
const table = 0x1000, rows = 0x1800, row = rows + 591 * 0x38, text = 0xb000, command = 0xc000;
const slot = 3, entry = owner + 0x880 + slot * 0x34, buffer = window + 0x178;
const japanese = " 一行目。\n#4R漢字#𠮷です。 ";
const sites = new Map([
    [0x136206, "e8c5d03500"], [0x136eab, "e8d0a91c00"], [0x2e31cc, "4c8d5c2450"],
    [0x489270, "8b81b000000085c0"], [0x48a2c0, "48895c2408574883ec20488bd933ff"],
    [0x1374a0, "48897c24084533c9"],
]);

function fixture({ mismatch, failAt, flush = () => {}, clock = () => "123456789" } = {}) {
    const callbacks = new Map(), events = [];
    const memory = Buffer.alloc(owner + 0x1000);
    const put = (address, value) => memory.writeBigUInt64LE(BigInt(value), address);
    const word = (address, value) => memory.writeUInt16LE(value, address);
    const alpha = value => memory.writeFloatLE(value, window + 0x5c);
    const decode = new TextDecoder("utf-8", { fatal: true });
    const ptr = address => ({
        address, isNull: () => address === 0, equals: other => address === other.address,
        add: n => ptr(address + n), sub: other => ptr(address - other.address), toInt32: () => address | 0,
        readPointer: () => ptr(address === base + 0xc3d290 ? app : Number(memory.readBigUInt64LE(address))),
        readU8: () => memory.readUInt8(address), readU16: () => memory.readUInt16LE(address),
        readU32: () => memory.readUInt32LE(address), readFloat: () => memory.readFloatLE(address),
        readUtf8String: n => decode.decode(memory.subarray(address, address + n)),
        readByteArray(n) {
            const data = Buffer.from(sites.get(address - base), "hex");
            if (address === base + mismatch) data[data.length - 1] ^= 1;
            return Uint8Array.from(data.subarray(0, n)).buffer;
        },
    });
    put(window, base + 0x8050a0);
    put(window + 0x10, app + 0x209b70);
    put(window + 0x38, 0x800);
    word(window + 0xb0, 0x40b);
    alpha(1);
    put(owner + 0x878, table);
    put(table, base + 0x7e9608);
    put(table + 0x38, 592);
    put(table + 0x40, rows);
    word(row, 17);
    word(row + 2, 41);
    word(row + 4, 4);
    word(row + 0x10, 27222);
    put(row + 0x18, text);
    word(command, slot);
    word(command + 4, 41);
    word(owner + 0x870, slot);
    word(owner + 0xc88, slot + 1);
    word(entry + 4, slot);
    word(entry + 8, 41);
    word(entry + 0xc, 1);
    memory.write(japanese, text);
    memory.write(japanese, buffer);

    const install = vm.runInNewContext(source + "\ninstallActiveVoice", {
        Interceptor: { flush, attach(address, callback) {
            const site = address.address - base;
            if (site === failAt) throw new Error("mock attach failed");
            callbacks.set(site, callback);
            return { detach: () => callbacks.delete(site) };
        } },
        send: message => events.push(structuredClone(message)),
    });
    function fire(site, context = {}) {
        const registers = Object.fromEntries(
            Object.entries(context).map(([register, address]) => [register, ptr(address)]));
        callbacks.get(site).call({ context: registers });
        return registers;
    }
    const prepare = changes => fire(0x136206,
        { rcx: window, rsi: owner, rbp: row, rdx: text, r14: command, ...changes });
    const draw = changes => fire(0x136eab, { rcx: app, rbx: window, r9: buffer, rdi: buffer, ...changes });
    return { events, memory, put, word, alpha, fire, prepare, draw, callbacks, finish: () => fire(0x2e31cc),
        install: () => install({ base: ptr(base) }, clock) };
}

test("only a positive Active Voice text draw publishes the resolved row, once per preparation", () => {
    const f = fixture();
    f.install();
    f.draw(); // Attaching mid-line gives no evidence of the resolved record.
    f.prepare();
    f.alpha(0);
    f.draw();
    f.finish();
    assert.deepEqual(f.events, []);
    f.alpha(0.125);
    f.draw();
    f.draw();
    f.finish();
    f.word(entry + 0xc, 2);
    f.draw();
    f.finish();
    assert.deepEqual(f.events, [{ type: "active-voice", game: "sen3", state: "pending", occurrenceId: 1,
        capturedNs: "123456789", identity: { record_index: 591, group_id: 17, record_id: 41, line_no: 4,
            voice_id: 27222, japanese_text: japanese } }]);
    f.prepare();
    f.draw();
    assert.deepEqual(f.events.map(e => [e.occurrenceId, e.state]), [[1, "pending"], [1, "invalidated"], [2, "pending"]]);
});

test("normal and renderer-error exits retire a missing draw without changing the native result", () => {
    // Build 16668702 rel32 targets. The normal path executes a two-byte
    // xor eax,eax. The error jump bypasses that instruction after mov eax,edi.
    const clearResult = 0x2e2aa8 + 6 + 0x71c;
    const errorExit = 0x2e2d22 + 5 + 0x4a5;
    assert.equal(clearResult, 0x2e31ca);
    assert.equal(errorExit, 0x2e31cc);
    for (const [exit, result] of [[clearResult + 2, 0], [errorExit, 0x80000001]]) {
        const f = fixture();
        f.install();
        assert.equal(f.callbacks.has(clearResult), false, "a detour here would span the error target");
        assert.ok(f.callbacks.has(exit));
        f.prepare();
        f.draw();
        f.finish();
        const registers = f.fire(exit, { rax: result });
        assert.equal(registers.rax.address, result);
        assert.equal("eax" in registers, false);
        f.draw();
        f.finish();
        assert.deepEqual(f.events.slice(1), [
            { type: "active-voice", game: "sen3", state: "invalidated", occurrenceId: 1, reason: "not-drawn" }]);
    }
});

test("close, reset and area change retire without reviving on redraw", () => {
    for (const [site, object, reason] of [[0x489270, window, "native-close"], [0x48a2c0, window, "native-reset"],
        [0x1374a0, owner, "queue-reset"]]) {
        const f = fixture();
        f.install();
        f.prepare();
        f.draw();
        f.finish();
        f.fire(0x489270, { rcx: app });
        f.fire(0x48a2c0, { rcx: app });
        assert.equal(f.events.length, 1);
        f.fire(site, { rcx: object });
        f.draw();
        f.finish();
        assert.deepEqual(f.events.slice(1), [
            { type: "active-voice", game: "sen3", state: "invalidated", occurrenceId: 1, reason }]);
    }
});

test("unsupported preparations displace the old line without publishing a replacement", () => {
    for (const change of [
        () => ({ rsi: owner + 8 }), () => ({ rbp: row + 1 }), () => ({ rbp: row + 0x100000000 }),
        () => ({ rdx: buffer }), () => ({ r14: 0xdeadbeef }),
        f => { f.put(table, base + 1); }, f => { f.put(table + 0x38, 591); },
        f => { f.word(row + 0x10, 0); }, f => { f.word(command, 16); }, f => { f.word(command + 4, 42); },
        f => { f.memory[text] = 0xff; }, f => { f.memory[text] = 2; },
        f => { f.memory.fill(65, text, text + 0x63f); },
    ]) {
        const f = fixture();
        f.install();
        f.prepare();
        f.draw();
        f.prepare(change(f));
        f.draw();
        assert.deepEqual(f.events.map(e => e.state), ["pending", "invalidated"]);
    }
});

test("queued, closing, detached, rebound and mismatched text draws cannot start or keep a subtitle", () => {
    for (const change of [
        () => ({ rcx: owner }), () => ({ rbx: app }), () => ({ r9: text }), () => ({ rdi: text }),
        f => { f.put(window, base + 1); }, f => { f.put(window + 0x10, 0); }, f => { f.put(window + 0x38, 0); },
        f => { f.word(window + 0xb0, 5); }, f => { f.alpha(NaN); }, f => { f.put(window + 0x7b8, text); },
        f => { f.put(window + 0x7c8, 1); }, f => { f.put(table + 0x40, rows + 8); },
        f => { f.word(row + 4, 5); }, f => { f.word(owner + 0xc88, 2); }, f => { f.word(entry + 8, 42); },
        f => { f.word(entry + 0xc, 4); }, f => { f.word(entry + 0xc, 3); },
        f => { f.memory[buffer] = 65; }, f => { f.memory[buffer + Buffer.byteLength(japanese)] = 65; },
    ]) {
        for (const published of [false, true]) {
            const f = fixture();
            f.install();
            f.prepare();
            if (published) f.draw();
            f.draw(change(f));
            assert.deepEqual(f.events.map(e => e.state), published ? ["pending", "invalidated"] : [], String(change));
        }
    }
});

test("a failed optional flush detaches every Active Voice listener and preserves other hooks", () => {
    const f = fixture({ flush() {
        assert.equal(f.callbacks.size, sites.size + 1);
        throw new Error("mock flush failed");
    } });
    const ordinary = () => {};
    f.callbacks.set(0x301e76, ordinary);
    assert.throws(f.install, /mock flush failed/);
    assert.deepEqual([...f.callbacks], [[0x301e76, ordinary]]);
});

test("the optional adapter cleans up incomplete installation and suppresses unclocked draws", () => {
    for (const options of [{ mismatch: 0x2e31cc }, { failAt: 0x1374a0 }, { clock: () => null }]) {
        const f = fixture(options);
        assert.throws(f.install, /site mismatch|mock attach failed|clock unavailable/);
        assert.equal(f.callbacks.size, 0);
    }
    const readings = ["100", null];
    const f = fixture({ clock: () => readings.shift() });
    f.install();
    f.prepare();
    f.draw();
    assert.deepEqual(f.events, []);
});
