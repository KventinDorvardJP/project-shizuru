"use strict";

// Both hosts verify the exact executable hash before loading this code.
function nativeRunSites(image) {
    if (Process.arch !== "x64" || image.name.toLowerCase() !== "ed8_3_pc_jp.exe") {
        throw new Error("image mismatch");
    }
    // Qualified by issue #3. Sample the unshifted body-text draw, outside the byte loop.
    const draw = image.base.add(0x29d8b6);
    if (Instruction.parse(draw).mnemonic !== "movss") {
        throw new Error("native run site mismatch");
    }
    return {
        draw,
        innerCaller: image.base.add(0x29e9e3),
        outerCaller: image.base.add(0x305ddd),
    };
}

function hasNativeRunCallers(c, sites) {
    return c.r11.readPointer().equals(sites.innerCaller) &&
        c.r11.add(0x4c0).readPointer().equals(sites.outerCaller);
}

function watchNativeRuns(sites, accepts, onRun, onStop) {
    let visits = 0;
    let done = false;
    let timer;
    function stop(error) {
        if (done) return;
        done = true;
        clearTimeout(timer);
        listener.detach();
        onStop(error, visits);
    }

    const listener = Interceptor.attach(sites.draw, function () {
        if (done) return;
        visits++;
        try {
            const c = this.context;
            if (!accepts(this.threadId) || !hasNativeRunCallers(c, sites)) return;
            const length = c.rbx.toInt32();
            const text = length >= 1 && length <= 96 ? c.rdi.readUtf8String(length) : null;
            onRun(this.threadId, c, text);
        } catch (error) {
            stop(error.message);
        } finally {
            if (visits >= 128) stop(null);
        }
    });
    timer = setTimeout(() => stop(null), 400);
    return stop;
}

function sampleRuns(lines) {
    const sites = nativeRunSites(Process.mainModule);
    const runs = new Map();
    const expected = new Set(lines);
    let nextLine = 0;
    let completePage = false;
    watchNativeRuns(sites, () => true, (_, context, text) => {
        // The one-shot diagnostic has no capture identity.
        nextLine = text === lines[nextLine] ? nextLine + 1 : Number(text === lines[0]);
        if (nextLine === lines.length) {
            completePage = true;
            nextLine = 0;
        }
        if (!expected.has(text)) return;
        const run = readNativeRun(context, text);
        const previous = runs.get(text);
        if (previous && JSON.stringify(previous) !== JSON.stringify(run)) {
            throw new Error("matching line drawn with conflicting geometry");
        }
        runs.set(text, run);
    }, (error, visits) => {
        send({ type: "native-runs", error, runs: completePage ? [...runs.values()] : [], visits });
    });
}

function readNativeRun(c, text, measuredAdvances = false, rubyBaseCount = 0, verifyKeys = false) {
    const characters = Array.from(text);
    const glyphCount = characters.length;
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
    const fontHeader = font.add(0x50).readPointer();
    const units = fontHeader.add(2).readU16();
    const keys = verifyKeys ? font.add(0x58).readPointer() : null;
    const keyCount = verifyKeys ? fontHeader.add(8).readU32() : 0;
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
        if (verifyKeys && (keys.isNull() || id >= keyCount ||
            keys.add(8 * id).readU32() !== characters[i].codePointAt(0))) {
            throw new Error("glyph-key-mismatch");
        }
        const offset = table.add(0x44 + id * 8).readU32();
        if (verifyKeys && offset === 0) throw new Error("missing-glyph-metric");
        const record = table.add(offset);
        const alternate = (record.add(10).readU8() & 1) !== 0;
        if (i >= glyphCount - rubyBaseCount && alternate) {
            throw new Error("ruby base is not entirely native width class two");
        }
        const metric = alternate ? (half < 0 ? fixed >> 1 : half) : fixed;
        advances.push(Math.max(record.readS16(), metric) * height * stretch / units);
    }
    if (advances.some(advance => !Number.isFinite(advance) || advance <= 0)) {
        throw new Error("run has a non-finite or non-positive advance");
    }
    if (!measuredAdvances && advances.some(advance => advance !== advances[0])) {
        throw new Error("run does not have a positive fixed advance");
    }
    return { text, x, y, height, advances };
}
