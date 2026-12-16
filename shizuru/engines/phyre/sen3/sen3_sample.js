"use strict";

const NATIVE_MAX_RUN_BYTES = 96;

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

function nativeFlushSites(image, sites) {
    const at = rva => image.base.add(rva);
    for (const [ret, callee] of [
        [0x3019c5, 0x301b20], [0x29e9e3, 0x29d830], [0x305ddd, 0x29e890],
        [0x305a94, 0x305aa0], [0x304fc5, 0x305970], [0x3021df, 0x304ef0], [0x301fc2, 0x304ef0],
    ]) {
        if (at(ret - 5).readU8() !== 0xe8 || ret + at(ret - 4).readS32() !== callee) {
            throw new Error("native-flush-callsite-mismatch");
        }
    }
    return { ...sites, parser: at(0x301b20), wrapper: at(0x305970), wrapperCaller: at(0x304fc5),
        sharedReturn: at(0x305a94), newline: at(0x3021df), terminal: at(0x301fc2) };
}

function nativeFlush(c, base, entry, sites) {
    return boundedNativeFlush(c, base, entry, sites, NATIVE_MAX_RUN_BYTES);
}

function boundedNativeFlush(c, base, entry, sites, maxBytes) {
    const stack = c.r11;
    const range = Process.findRangeByAddress(stack);
    if (!range?.protection.startsWith("r") || stack.add(0x880).compare(range.base.add(range.size)) > 0 ||
        stack.add(0x880).compare(base) > 0 ||
        !stack.add(0x6a0).readPointer().equals(sites.sharedReturn) ||
        !stack.add(0x720).readPointer().equals(sites.wrapperCaller) ||
        !stack.add(0x698).readPointer().equals(stack.add(0x828)) ||
        !stack.add(0x858).readPointer().equals(base)) throw new Error("unqualified-draw-stack");
    const caller = stack.add(0x860).readPointer();
    const terminal = caller.equals(sites.terminal);
    if (!terminal && !caller.equals(sites.newline)) throw new Error("unqualified-flush-route");
    const saved = stack.add(0x878).readPointer();
    if (saved.compare(entry.cursor) <= 0 || saved.compare(entry.cursor.add(entry.bytes.length)) > 0) {
        throw new Error("unqualified-source-cursor");
    }
    const end = saved.sub(entry.cursor).toInt32() - 1;
    const length = c.rbx.toInt32();
    if (!c.rdi.equals(base.add(0x190)) || length < 1 || !(length <= maxBytes) ||
        c.rdi.add(length).readU8() !== 0) throw new Error("unqualified-body-buffer");
    return { end, terminal, bytes: new Uint8Array(c.rdi.readByteArray(length)), wrapperStack: stack.add(0x720) };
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
            const text = length >= 1 && length <= NATIVE_MAX_RUN_BYTES ? c.rdi.readUtf8String(length) : null;
            onRun(this.threadId, c, text, visits);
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
