"use strict";

// Called only by the one-shot host after it verifies the exact executable hash.
function sampleRuns(lines) {
    const image = Process.mainModule;
    if (Process.arch !== "x64" || image.name.toLowerCase() !== "ed8_3_pc_jp.exe") {
        throw new Error("image mismatch");
    }
    // Qualified by issue #3. Sample the unshifted body-text draw, outside the byte loop.
    const site = image.base.add(0x29d8b6);
    const innerCaller = image.base.add(0x29e9e3);
    const outerCaller = image.base.add(0x305ddd);
    if (Instruction.parse(site).mnemonic !== "movss") {
        throw new Error("native run site mismatch");
    }

    const runs = new Map();
    const expected = new Set(lines);
    let visits = 0;
    let nextLine = 0;
    let completePage = false;
    let done = false;
    let timer;
    function stop(error) {
        if (done) return;
        done = true;
        clearTimeout(timer);
        listener.detach();
        send({ type: "native-runs", error, runs: completePage ? [...runs.values()] : [], visits });
    }

    const listener = Interceptor.attach(site, function () {
        if (done) return;
        visits++;
        try {
            const c = this.context;
            if (!c.r11.readPointer().equals(innerCaller) ||
                !c.r11.add(0x4c0).readPointer().equals(outerCaller)) return;
            const length = c.rbx.toInt32();
            const text = length >= 1 && length <= 96 ? c.rdi.readUtf8String(length) : null;
            // Require a complete ordered sequence of body draws for the known page.
            nextLine = text === lines[nextLine] ? nextLine + 1 : Number(text === lines[0]);
            if (nextLine === lines.length) {
                completePage = true;
                nextLine = 0;
            }
            if (!expected.has(text)) return;
            const run = readFixedRun(c, text);
            const previous = runs.get(text);
            if (previous && JSON.stringify(previous) !== JSON.stringify(run)) {
                throw new Error("matching line drawn with conflicting geometry");
            }
            runs.set(text, run);
        } catch (error) {
            stop(error.message);
        } finally {
            if (visits >= 128) stop(null);
        }
    });
    timer = setTimeout(() => stop(null), 400);
}

function readFixedRun(c, text) {
    const glyphCount = Array.from(text).length;
    if (c.r10.add(4 * glyphCount).readS32() !== -1) {
        throw new Error("glyph count does not match decoded code-point count");
    }
    if (!c.rbp.sub(0x38).readPointer().isNull()) {
        throw new Error("transformed text run");
    }
    const font = c.r15;
    const table = font.add(0x48).readPointer();
    const count = table.add(8).readU32();
    const fixed = font.add(0x60).readS32();
    const half = font.add(0x64).readS32();
    const units = font.add(0x50).readPointer().add(2).readU16();
    const height = c.rbp.add(0x190).readFloat();
    const stretch = c.rbp.add(0x198).readFloat();
    const x = c.rbp.sub(0x60).readFloat();
    const y = c.rbp.sub(0x68).readFloat();
    if (fixed <= 0 || units === 0 || height <= 0 || stretch <= 0 ||
        ![x, y, height, stretch].every(Number.isFinite)) {
        throw new Error("unsupported run metrics");
    }
    const advances = [];
    for (let i = 0; i < glyphCount; i++) {
        const id = c.r10.add(4 * i).readU32();
        if (id >= count) throw new Error("out-of-range glyph index");
        const record = table.add(table.add(0x44 + id * 8).readU32());
        const alternate = (record.add(10).readU8() & 1) !== 0;
        const metric = alternate ? (half < 0 ? fixed >> 1 : half) : fixed;
        advances.push(Math.max(record.readS16(), metric) * height * stretch / units);
    }
    if (advances.some(advance => advance <= 0 || advance !== advances[0])) {
        throw new Error("run does not have a positive fixed advance");
    }
    return { text, x, y, height, advances };
}
