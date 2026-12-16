const fs = require("node:fs");
const vm = require("node:vm");

const script = name => fs.readFileSync(require.resolve("../shizuru/engines/phyre/sen3/" + name + ".js"), "utf8");
const calls = new Map([
    [0x3019c5, 0x301b20], [0x29e9e3, 0x29d830], [0x305ddd, 0x29e890],
    [0x305a94, 0x305aa0], [0x304fc5, 0x305970], [0x3021df, 0x304ef0], [0x301fc2, 0x304ef0],
]);
const image = 0x140000000, app = 0x10000, field = 0x390000;
const cursor = 0x3000, text = " 仮𠮷\n表示。";
const rsp = 0xf0000, rbp = rsp + 0x150;
const glyphs = 0x50000, font = 0x51000, metrics = 0x52000, header = 0x53000, keys = 0x54000;

function frames(distance) {
    const parser = rsp - distance, scratch = parser + 0x190, stack = parser - 0x910, frame = stack - 0x148;
    return { parser, scratch, stack, frame };
}

// Fake only Frida and memory. Run the actual observer, nativeFlush and glyph metrics.
function descriptionFixture({ observer, guards, parser, stack, scratch, frame, x, y, height, pitch }, {
    mismatch, fail, flushFailure, native = true, clock = () => "123456789", source = text, lookup = true,
} = {}) {
    const wrapper = stack + 0x720;
    const events = [], callbacks = new Map(), timers = new Set();
    const memory = Buffer.alloc(0x400000);
    const write = (a, v) => memory.writeBigUInt64LE(BigInt(v), a);
    const word = (a, v) => memory.writeUInt16LE(v, a);
    const int = (a, v) => memory.writeInt32LE(v, a);
    const float = (a, v) => memory.writeFloatLE(v, a);
    const decode = new TextDecoder("utf-8", { fatal: true });
    const ptr = a => ({
        a, toString: () => String(a), add: n => ptr(a + n), sub: b => ptr(a - (b.a ?? b)), equals: b => a === b.a,
        compare: b => Math.sign(a - b.a), isNull: () => !a, toInt32: () => a | 0,
        readPointer: () => ptr(a === image + 0xc3d290 ? app : Number(memory.readBigUInt64LE(a))),
        readU8: () => a < image ? memory.readUInt8(a) : calls.has(a - image + 5) ? 0xe8 : 0,
        readU16: () => memory.readUInt16LE(a), readS16: () => memory.readInt16LE(a),
        readU32: () => memory.readUInt32LE(a), readFloat: () => memory.readFloatLE(a),
        readS32: () => a < image ? memory.readInt32LE(a) : calls.get(a - image + 4) - (a - image + 4),
        readUtf8String(n) {
            const bytes = memory.subarray(a, a + n);
            if (bytes.includes(0)) throw new Error("read past the string terminator");
            return decode.decode(bytes);
        },
        readByteArray(n) {
            if (a < image) return Uint8Array.from(memory.subarray(a, a + n)).buffer;
            const data = Buffer.from(guards.get(a - image), "hex");
            if (a - image === mismatch) data[data.length - 1] ^= 1;
            return Uint8Array.from(data.subarray(0, n)).buffer;
        },
    });
    for (const [a, v] of [
        [app + 0x1ce8, field],
        [parser, cursor], [stack, image + 0x29e9e3], [stack + 0x4c0, image + 0x305ddd],
        [stack + 0x698, stack + 0x828], [stack + 0x6a0, image + 0x305a94], [wrapper, image + 0x304fc5],
        [stack + 0x858, parser], [font + 0x48, metrics], [font + 0x50, header], [font + 0x58, keys],
    ]) write(a, v);
    word(header + 2, 48);
    memory.write(source, cursor);
    int(rsp + 0xc0, 3);
    int(parser - 0x80, 3);
    memory[parser - 0x78] = 1;
    float(parser - 0x24, x);
    float(parser - 0x64, y);
    int(font + 0x60, 36);
    int(header + 8, 96);
    int(metrics + 8, 96);
    float(frame + 0x188, 1);
    float(frame + 0x190, height);
    float(frame + 0x198, 1);
    float(frame - 0x60, x);

    let flushes = 0;
    const install = vm.runInNewContext(observer, {
        ...(lookup ? { SHIZURU_BATTLE_LOOKUP: true } : {}),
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
    function fire(site, registers = {}, threadId = 1, method) {
        const context = Object.fromEntries(Object.entries(registers).map(([k, v]) => [k, ptr(v)]));
        const hook = callbacks.get(site);
        (method ? hook?.[method] : hook)?.call({ context, threadId });
        return context;
    }
    const wrap = () => fire(0x305970, { rsp: wrapper, rbp: wrapper + 0x108, r9: scratch });
    function run(index, alter = () => {}) {
        const lines = source.split("\n"), line = lines[index], n = Buffer.byteLength(line);
        const saved = cursor + Buffer.byteLength(lines.slice(0, index + 1).join("\n")) + 1;
        write(stack + 0x878, saved);
        write(stack + 0x860, image + (index === lines.length - 1 ? 0x301fc2 : 0x3021df));
        memory.write(line + "\0", scratch);
        float(frame - 0x68, y + pitch * index);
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
    return { callbacks, events, timers, memory, write, word, int, float, wrap, run, fire,
        install: () => install({ name: "ed8_3_PC_JP.exe", base: ptr(image) }, clock) };
}

module.exports = { descriptionFixture, frames, script, image, app, field, cursor, text, rsp, rbp, keys, metrics };
