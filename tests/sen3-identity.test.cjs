const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const fs = require("node:fs");
const test = require("node:test");
const vm = require("node:vm");

const agent = ["sen3_identity", "sen3"].map(name =>
    fs.readFileSync(require.resolve(`../shizuru/engines/phyre/sen3/${name}.js`), "utf8")).join("\n");

function captureFixture() {
    const memory = Buffer.alloc(0x910000);
    const image = 0x100000, base = 0x1200, owner = 0x2600, scriptVM = 0x3000, frame = 0x4000;
    const firstTextbox = 0x50000, otherTextbox = 0x52000;
    const size = 256;
    const put = (offset, value) => memory.writeBigUInt64LE(BigInt(value), offset);
    const bytes = (offset, length) => Uint8Array.from(memory.subarray(offset, offset + length)).buffer;
    const ptr = address => ({ address, add: n => ptr(address + n), sub: n => ptr(address - n),
        compare: other => address - other.address, equals: other => address === other.address,
        isNull: () => address === 0, toInt32: () => address | 0,
        readPointer: () => ptr(Number(memory.readBigUInt64LE(address))),
        readU64: () => ({ toNumber: () => Number(memory.readBigUInt64LE(address)) }),
        readU8: () => memory.readUInt8(address), readU32: () => memory.readUInt32LE(address),
        readByteArray: length => bytes(address, length), readVolatile: length => bytes(address, length),
        readUtf8String: length => memory.toString("utf8", address, address + length),
    });

    put(base - 0x28, image + 0x80d2e0);
    put(base - 0x20, 0x2c2);
    put(base - 0x10, size + 1);
    put(base - 8, base - 0x38);
    put(base, 32);
    memory.writeUInt32LE(32, base + 24);
    memory.writeUInt32LE(0xabcdef00, base + 28);
    put(scriptVM + 0x68, owner);
    put(scriptVM + 0x70, base);
    put(owner + 0x6b8, base);
    put(owner + 0x6c0, base);
    for (const object of [firstTextbox, otherTextbox]) {
        put(object, image + 0x814de8);
        put(object + 0xb0, 1);
    }
    for (const [site, modrm] of [[0x489239, 0x83], [0x48a2a0, 0xbb]]) {
        memory.set([0x89, modrm, 0xb0, 0, 0, 0], image + site);
    }
    const callbacks = new Map(), events = [];
    const hooks = [0x3e0408, 0x3d96e1, 0x301e76];
    vm.runInNewContext(agent, {
        Process: { arch: "x64", mainModule: { name: "ed8_3_PC_JP.exe", base: ptr(image),
            enumerateRanges: () => [{}] } },
        Memory: { scanSync: (_, __, pattern) => [{ address: ptr(image + hooks[pattern.startsWith("0f b6") ? 2 :
            Number(pattern.endsWith("2b"))]) }] },
        Interceptor: { attach: (address, callback) => callbacks.set(address.address, callback), flush() {} },
        Checksum: { compute: (algorithm, data) => createHash(algorithm).update(Buffer.from(data)).digest("hex") },
        send: event => events.push(JSON.parse(JSON.stringify(event))),
    });
    function fire(site, context) {
        callbacks.get(image + site).call({ context, threadId: 1 });
    }
    function record(pc, opcode = 0x24, operand = Buffer.from("同じ。\x02\x03同じ。\x02\x00")) {
        const prefix = opcode === 0x24 ? 7 : 3;
        const start = base + pc + prefix;
        memory[base + pc] = opcode;
        memory.set(operand, start);
        return { pc, opcode, start, length: operand.length };
    }
    function prepare(row, object = firstTextbox) {
        const { pc, opcode, start, length } = row;
        const character = opcode === 0x24;
        const site = hooks[character ? 0 : 1];
        put(scriptVM + 0x78, pc);
        put(object + 0x7b8, start);
        fire(site, { rip: ptr(image + site), rdi: ptr(character ? object : object - 0x42870),
            r8: ptr(start), r14: ptr(scriptVM), r13: ptr(start),
            rbp: ptr(character ? start + length : scriptVM), r15: ptr(start - 3), rsi: ptr(start + length) });
    }
    function display(row, { offset = 0, entry = offset, object = firstTextbox, body = true } = {}) {
        put(frame + 0x478, object);
        put(frame + 0x588, body ? image + 0x48ca09 : 0);
        put(frame + 0x6b8, image + 0x48a7ac);
        put(object + 0x7c8, entry);
        fire(hooks[2], { rsi: ptr(row.start + offset), rbp: ptr(frame) });
    }
    function close(object = firstTextbox) {
        fire(0x489239, { rbx: ptr(object), rax: ptr(4) });
    }
    return { base, memory, size, firstTextbox, otherTextbox, record, prepare, display, close, events,
        dialogue: () => events.filter(event => event.type === "dialogue"),
        updates: () => events.filter(event => event.type === "script-identity") };
}

test("one capture lifecycle binds continuation and repeated Japanese displays to PC and byte spans", () => {
    const f = captureFixture();
    const one = f.record(0x40), two = f.record(0x80);
    f.prepare(one);
    f.display(one);
    f.display(one);
    f.display(one, { offset: 11, entry: 10 });
    f.close();
    f.prepare(two);
    f.display(two);
    f.prepare(two);
    f.display(two);
    const digest = createHash("sha256").update(f.memory.subarray(f.base, f.base + f.size)).digest("hex");
    assert.deepEqual(f.dialogue().map(({ pageId, text, scriptEvidence: e }) =>
        [pageId, text, e.pc, e.start, e.end, e.boundary, e.sha256]), [
        [1, "同じ。", 0x40, 0, 10, 2, digest], [2, "同じ。", 0x40, 11, 21, 2, digest],
        [3, "同じ。", 0x80, 0, 10, 2, digest], [4, "同じ。", 0x80, 0, 10, 2, digest],
    ]);
    assert.deepEqual(f.events.filter(event => event.type === "page-invalidated").map(e => [e.pageId, e.reason]),
        [[2, "native-close"], [3, "preparation-replaced"]]);
});

test("competing preparations cannot lend identity to another textbox or a retired page", () => {
    const f = captureFixture();
    const row = f.record(0x40);
    f.prepare(row);
    f.prepare(row, f.otherTextbox);
    f.display(row);
    f.display(row, { object: f.otherTextbox });
    assert.deepEqual(f.dialogue().map(e => [e.text, e.scriptEvidence.status]), [["同じ。", "textbox-conflict"]]);

    f.prepare(row);
    f.display(row, { body: false });
    f.close();
    f.display(row);
    assert.equal(f.updates().length, 0);

    f.prepare(row);
    f.display(row, { body: false });
    f.display(row);
    assert.deepEqual(f.updates().map(e => [e.pageId, e.scriptEvidence.pc]), [[3, 0x40]]);
});

test("generic Talk can bind, while missing allocator proof or a change outside the command only drops metadata", () => {
    const f = captureFixture();
    const row = f.record(0x40, 0x22, Buffer.from("\x0b説明。\x02\x00"));
    f.prepare(row);
    f.display(row);
    f.prepare(row);
    f.memory[f.base + 0xf0] = 1;
    f.display(row);
    f.memory[f.base - 0x20] = 0;
    f.prepare(row);
    f.display(row);
    assert.deepEqual(f.dialogue().map(e => [e.text, e.scriptEvidence.opcode ?? e.scriptEvidence.status]),
        [["説明。", 0x22], ["説明。", "resource-changed"], ["説明。", "unproven-resource"]]);
});
