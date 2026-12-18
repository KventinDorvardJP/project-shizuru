const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const { gunzipSync } = require("node:zlib");
const { spawnSync } = require("node:child_process");
const { decodePages } = require("../shizuru/engines/phyre/sen3/sen3.js");
const { pointer } = require("../docs/investigations/cs3-renderer-research/offline-decoder.cjs");
const { OverlayState } = require("../overlay/state.cjs");
const { LookupState } = require("../overlay/lookup-state.cjs");
const prefixCompositions = require("../shizuru/engines/phyre/sen3/sen3_prefix_compositions.json");

const readScript = name => fs.readFileSync(require.resolve("../shizuru/engines/phyre/sen3/" + name + ".js"), "utf8");
const captureSource = ["sen3_identity", "sen3"].map(readScript).join("\n");
const source = [readScript("sen3_sample"), readScript("sen3_active"), captureSource].join("\n");
const parser = 0x301b20, wrapper = 0x305970, draw = 0x29d8b6;
const popupPrepare = 0x3e0408, displaySite = 0x301e76;
const systemPrepare = 0x3d96e1, systemClose = 0x489280, systemReset = 0x48a348;
const calls = [
    [0x3019c5, parser], [0x29e9e3, 0x29d830], [0x305ddd, 0x29e890],
    [0x305a94, 0x305aa0], [0x304fc5, wrapper], [0x3021df, 0x304ef0], [0x301fc2, 0x304ef0],
    [0x30274b, 0x304ef0], [0x302606, 0x304ef0],
];
const base = 0x140000000;
const at = rva => base + rva;
const number = value => {
    if (value === undefined || value === null) throw new Error("unrecorded operand");
    return Number(value);
};

// Sparse process memory lets the real hooks and metric reader consume the
// recorded operands. Unrecorded values throw unless modeled explicitly below.
function harness(ocr = false, capturedNs = null, captureOnly = false) {
    const memory = new Map();
    function write(address, bytes) {
        for (const [offset, byte] of bytes.entries()) memory.set(number(address) + offset, byte);
    }
    function read(address, length) {
        return Buffer.from(Array.from({ length }, (_, offset) => number(memory.get(address + offset))));
    }
    function int(address, value, bytes = 8) {
        if (value === undefined) return;
        const data = Buffer.alloc(bytes);
        if (bytes === 8) data.writeBigUInt64LE(BigInt(value));
        else data.writeUIntLE(value >>> 0, 0, bytes);
        write(address, data);
    }
    function ptr(value) {
        const address = number(value);
        return {
            address, add: n => ptr(address + n), sub: other => ptr(address - (other.address ?? other)),
            equals: other => address === other?.address, compare: other => address - other.address,
            isNull: () => address === 0, toInt32: () => address | 0, toUInt32: () => address >>> 0,
            toString: (radix = 16) => radix === 16 ? `0x${address.toString(16)}` : address.toString(radix),
            readU8: () => read(address, 1)[0], readU16: () => read(address, 2).readUInt16LE(),
            readU32: () => read(address, 4).readUInt32LE(), readS16: () => read(address, 2).readInt16LE(),
            readS32: () => read(address, 4).readInt32LE(), readFloat: () => read(address, 4).readFloatLE(),
            readU64: () => {
                const value = read(address, 8).readBigUInt64LE();
                return { toNumber: () => Number(value), compare: other => Math.sign(Number(value - BigInt(other))),
                    toString: () => value.toString() };
            },
            readS64: () => read(address, 8).readBigInt64LE(),
            readPointer: () => ptr(read(address, 8).readBigUInt64LE()),
            readByteArray: length => Uint8Array.from(read(address, length)).buffer,
            readVolatile: length => Uint8Array.from(read(address, length)).buffer,
            readUtf8String: length => new TextDecoder("utf-8", { fatal: true }).decode(read(address, length)),
        };
    }
    for (const [ret, callee] of calls) {
        int(at(ret - 5), 0xe8, 1);
        int(at(ret - 4), callee - ret, 4);
    }
    write(at(0x489239), [0x89, 0x83, 0xb0, 0, 0, 0]);
    write(at(0x48a2a0), [0x89, 0xbb, 0xb0, 0, 0, 0]);
    write(at(0x3e758c), [0x48, 0x81, 0xc2, 0x68, 0x9b, 0x20, 0]);
    write(at(0x3e75f8), [0x83, 0x8f, 0xe8, 0xf8, 0xff, 0xff, 0x10]);
    write(at(0x301d94), [0x44, 0x8b, 0x85, 0x58, 0x05, 0, 0]);
    write(at(0x304e0c), [0x48, 0x8b, 0x8d, 0x90, 0x03, 0, 0]);
    write(at(systemClose), [0x89, 0x81, 0xb0, 0, 0, 0]);
    write(at(systemReset), [0x48, 0x89, 0xbb, 0xb0, 0, 0, 0]);
    const callbacks = new Map(), timers = new Map(), intervals = new Map(), events = [];
    let timerId = 0;
    const timer = (collection, callback) => { collection.set(++timerId, callback); return timerId; };
    // Use the recorded display stamp in a modeled 1 GHz QPC when one is supplied.
    const qpc = {
        QueryPerformanceFrequency: 1000000000n, QueryPerformanceCounter: capturedNs,
    };
    vm.runInNewContext(captureOnly ? captureSource : source, {
        SHIZURU_PREFIX_COMPOSITIONS: prefixCompositions,
        SHIZURU_OCR: ocr,
        Process: {
            arch: "x64",
            mainModule: { name: "ed8_3_pc_jp.exe", base: ptr(base), enumerateRanges: () => [{ base, size: 1 }] },
            findRangeByAddress: stack => ({ base: stack, size: 0x10000, protection: "rw-" }),
            getModuleByName: () => ({ getExportByName: name => qpc[name] }),
        },
        Instruction: { parse: site => ({ mnemonic: site.address === at(parser) ? "mov" : "movss" }) },
        Checksum: { compute: (algorithm, data) => createHash(algorithm).update(Buffer.from(data)).digest("hex") },
        Memory: {
            alloc: () => ptr(0x38ff00),
            scanSync: (_, __, pattern) => [{
                address: ptr(at(pattern.startsWith("0f b6") ? displaySite :
                    pattern.endsWith("2b") ? systemPrepare : popupPrepare)),
            }],
        },
        NativeFunction: function (value) {
            return target => {
                if (capturedNs === null) return 0;
                int(target.address, value);
                return 1;
            };
        },
        Interceptor: {
            attach(address, callback) {
                const key = address.address ?? address;
                callbacks.set(key, callback);
                return { detach: () => callbacks.delete(key) };
            },
            flush() {},
        },
        setTimeout: callback => timer(timers, callback), clearTimeout: id => timers.delete(id),
        setInterval: callback => timer(intervals, callback), clearInterval: id => intervals.delete(id),
        send: value => events.push(JSON.parse(JSON.stringify(value))),
    });

    function tick() {
        const [id, run] = timers.entries().next().value;
        timers.delete(id);
        run();
    }
    function textbox(owner) {
        if (!owner) return;
        const object = number(owner.object);
        int(object, owner.vtable ?? 0);
        int(object + 0xb0, owner.flags ?? 0, 4);
        int(object + 0x7b8, owner.external_source ?? owner.source ?? 0);
        int(object + 0x7c8, owner.input_offset ?? 0);
    }
    function parserMemory(invocation) {
        const frame = number(invocation.parser_base);
        textbox(invocation.binding);
        // Body/draw return chain for typed recorded bindings. The collector
        // records the binding result, rather than those individual return slots.
        int(frame + 0x488, at(invocation.caller_rva));
        int(frame + 0x588, invocation.binding?.typed ? at(0x48ca09) : 0);
        int(frame + 0x6b8, at(0x48a7ac));
        int(frame + 0x478, invocation.binding?.object ?? 0);
    }
    function display(invocation, cursor, frame = invocation.parser_base, threadId = invocation.thread_id) {
        callbacks.get(at(displaySite)).call({ threadId, context: { rsi: ptr(cursor), rbp: ptr(frame) } });
    }
    function begin(record, initial, cursor = record.display.cursor, afterPrepare) {
        const prep = record.preparation;
        const system = record.system === true;
        if (record.sourceHead) write(prep.source, record.sourceHead);
        write(record.prepared.address, Buffer.concat([Buffer.from(record.prepared.hex, "hex"), Buffer.from([0])]));
        callbacks.get(at(system ? systemPrepare : popupPrepare)).call({
            threadId: prep?.thread_id ?? prep?.thread ?? -1,
            context: { r8: ptr(system || record.sourceHead ? prep.source : record.prepared.address),
                rdi: ptr(prep?.manager ?? 0), rip: ptr(at(prep?.site_rva ?? 0)),
                ...Object.fromEntries(Object.entries(prep?.execution ?? {}).map(([reg, value]) => [reg, ptr(value)])) },
        });
        afterPrepare?.();
        if (initial) {
            parserMemory(initial);
            if (system) int(number(initial.parser_base) - 0x20, record.display.manager);
            display(initial, cursor);
        } else {
            // The recorder retained no display frame. For system pages, the
            // saved manager was read even though no owner passed the caller guard.
            const frame = 0x380800;
            if (system) {
                int(frame + 0x488, 0);
                int(frame - 0x20, record.display.manager);
            }
            display({ parser_base: frame, thread_id: -1 }, cursor);
        }
        if (timers.size) tick();
    }
    function drawContext(d, invocation) {
        const c = Object.fromEntries(Object.entries(d.registers).map(([name, value]) => [name, ptr(value)]));
        const stack = c.r11.address;
        int(stack, d.native_callers || d.rejectOuter ? at(0x29e9e3) : 0);
        int(stack + 0x4c0, d.rejectOuter ? 0 : at(0x305ddd));
        if (!d.native_callers) return c;
        const route = d.route ?? {};
        if (route.shared_return_rva !== undefined) int(stack + 0x6a0, at(route.shared_return_rva));
        if (route.wrapper_return_rva !== undefined) int(stack + 0x720, at(route.wrapper_return_rva));
        int(stack + 0x698, route.saved_frame);
        int(stack + 0x858, invocation.parser_base);
        if (route.flush_return_rva !== undefined) int(stack + 0x860, at(route.flush_return_rva));
        int(stack + 0x878, route.saved_cursor);
        if (d.parser_locals_hex) write(number(invocation.parser_base) - 0x80, Buffer.from(d.parser_locals_hex, "hex"));
        if (d.native_callers) int(number(invocation.command_owner) + 0x2452, d.command_flag ?? 0xff, 1);
        if (d.scratch?.state !== "observed") return c;
        const scratch = Buffer.from(d.scratch.hex, "hex");
        write(c.rdi.address, scratch);
        int(c.rdi.address + scratch.length, d.terminatedScratch === false ? 1 : 0, 1); // Trailing NUL is modeled.
        const m = d.metrics;
        for (const [field, offset] of [["height_bits", 0x190], ["stretch_bits", 0x198],
            ["x_bits", -0x60], ["y_bits", -0x68]]) int(c.rbp.address + offset, m[field], 4);
        int(c.rbp.address - 0x38, m.transform);
        for (const [field, offset] of [["table", 0x48], ["header", 0x50], ["keys", 0x58]]) {
            int(c.r15.address + offset, m[field]);
        }
        int(c.r15.address + 0x60, m.fixed, 4);
        int(c.r15.address + 0x64, m.half, 4);
        int(number(m.table) + 8, m.count, 4);
        int(number(m.header) + 2, m.units, 2);
        int(number(m.header) + 8, m.key_count, 4);
        for (const [index, glyph] of d.glyphs.entries()) {
            int(c.r10.address + index * 4, glyph.id, 4);
            if (glyph.id >= 0) {
                int(number(m.keys) + glyph.id * 8, glyph.key, 4);
                int(number(m.table) + 0x44 + glyph.id * 8, glyph.metric_offset, 4);
                if (glyph.metric_hex) write(number(m.table) + glyph.metric_offset, Buffer.from(glyph.metric_hex, "hex"));
            }
        }
        int(c.r10.address + d.glyphs.length * 4, d.glyph_state === "terminated" ? -1 : 0, 4);
        return c;
    }
    function invoke(record, invocation, beforeExit, {
        modelFirstCursor = false, recordedPrefixOwner = false, recordedPrefixScratch = false, beforeWrapper,
    } = {}) {
        const frame = number(invocation.parser_base);
        const command = number(invocation.command_owner);
        const rsp = number(invocation.stack);
        const threadId = invocation.thread_id;
        const offsetPointer = invocation.input_pointer ?? 0x380000;
        int(rsp + 0x28, invocation.source);
        int(rsp + 0x88, offsetPointer);
        int(offsetPointer, invocation.input_offset);
        int(rsp + 0xd0, invocation.mode, 4);
        const commandFlag = command + 0x2452;
        int(commandFlag, invocation.entry_command_flag ?? 0xff, 1);
        int(frame - 0x30, command); // Before first draw, reconstruct the saved RCX.
        parserMemory(invocation);
        if (invocation.system) {
            textbox(invocation.entry_owner);
            int(command + 0x1ce8, invocation.entry_owner?.manager);
            int(frame + 0x528, invocation.owner_argument);
            int(frame + 0x4f8, invocation.traversal, 1);
        }
        const observed = invocation.active_source;
        if (observed?.state === "observed") write(invocation.effective_source, Buffer.from(observed.hex, "hex"));
        const handler = callbacks.get(at(parser));
        const state = { returnAddress: ptr(at(invocation.caller_rva)), threadId,
            context: { rsp: ptr(rsp), rcx: ptr(command),
                rbx: ptr(invocation.entry_object ?? invocation.entry_owner?.object ?? invocation.binding?.object ?? 0) } };
        handler?.onEnter.call(state);
        const dispatch = invocation.dispatch ?? [];
        if (!dispatch.length && modelFirstCursor) display(invocation, invocation.effective_source);
        const actions = [
            ...dispatch.map(event => ({ seq: event.seq, run() {
                // The recorder retains no wrapper-time command byte. The VM
                // leaves the last observed byte in place until another observation.
                int(commandFlag, event.command_flag ?? 0xff, 1);
                if (invocation.system) {
                    textbox(event.owner);
                    const locals = Buffer.from(event.parser_locals_hex ?? "", "hex");
                    int(frame - 0x30, 0);
                    int(frame - 0x20, 0);
                    write(frame - 0x80, locals);
                    int(frame + 0x478, event.saved_owner ?? 0);
                } else if (recordedPrefixOwner) {
                    const locals = Buffer.from(event.parser_locals_hex ?? "", "hex");
                    // Missing owner bytes must not inherit the previous callback's value.
                    int(frame - 0x30, 0);
                    write(frame - 0x30, locals.subarray(0x50, 0x58));
                }
                if (recordedPrefixScratch || invocation.system) {
                    memory.delete(frame + 0x190);
                    write(frame + 0x190, Buffer.from(event.scratch_prefix_hex ?? "", "hex"));
                }
                event.beforeDispatch?.(frame);
                display(invocation, event.cursor, event.frame, event.threadId);
            } })),
            ...invocation.wrappers.map(w => ({ seq: w.seq, run() {
                beforeWrapper?.(w);
                const rsp = ptr(w.registers.rsp);
                int(rsp.address, at(w.return_rva));
                const context = Object.fromEntries(Object.entries(w.registers).map(([name, value]) => [name, ptr(value)]));
                callbacks.get(at(wrapper))?.call({ threadId, context });
            } })),
            ...invocation.draws.map(d => ({ seq: d.seq, run() {
                if (callbacks.has(at(draw))) callbacks.get(at(draw)).call({ threadId, context: drawContext(d, invocation) });
            } })),
        ];
        for (const { run } of actions.sort((a, b) => a.seq - b.seq)) run();
        beforeExit?.();
        if (!invocation.exit) return () => handler?.onLeave.call(state);
        if (invocation.exit_owner) textbox(invocation.exit_owner);
        else if (invocation.binding) int(number(invocation.binding.object), 0);
        if (invocation.system) state.context.rbx = ptr(invocation.exit_object ?? invocation.exit_owner?.object ?? 0);
        int(command + 0x2452, invocation.exit_command_flag ?? 0xff, 1);
        handler?.onLeave.call(state);
    }
    function lifecycleEnter(frame, source, input, threadId = 1) {
        callbacks.get(at(0x301d94))?.call({ threadId, context: { rbp: ptr(frame), rsi: ptr(source + input) } });
    }
    function lifecycleLeave(frame, threadId = 1) {
        callbacks.get(at(0x304e0c))?.call({ threadId, context: { rbp: ptr(frame) } });
    }
    function relayout(frameOwner, start, threadId = 1) {
        callbacks.get(at(start ? 0x3e758c : 0x3e75f8))?.call({ threadId, context: {
            rbp: ptr(frameOwner), rdi: ptr(frameOwner + 0x7c8), rsp: ptr(0x382000),
        } });
    }
    return { events, timers, intervals, callbacks, int, write, textbox, begin, display, invoke, tick,
        lifecycleEnter, lifecycleLeave, relayout,
        noise(count) {
            for (let i = 0; i < count; i++) callbacks.get(at(draw))?.call({ threadId: 99, context: {} });
        },
        finish() { while (timers.size) tick(); },
        result() { return events.findLast(event => event.type === "page-runs"); },
        dismiss(invocation, reset = false) {
            callbacks.get(at(reset ? 0x48a2a0 : 0x489239)).call({ context: {
                rbx: ptr(invocation.binding.object), rax: ptr(4), rdi: ptr(0),
            } });
        },
        systemWrite(kind, owner, operand, after = operand) {
            const reset = kind === "reset";
            const site = reset ? systemReset : systemClose;
            const width = reset ? 8 : 4;
            const context = reset ? { rbx: ptr(owner), rdi: ptr(operand) } : { rcx: ptr(owner), rax: ptr(operand) };
            callbacks.get(at(site))?.call({ context, threadId: 1 });
            int(number(owner) + 0xb0, Number(after), width);
            callbacks.get(at(site + (reset ? 7 : 6)))?.call({ context, threadId: 1 });
        },
    };
}

function example(tag = "#4K", prefixOffsets = [0]) {
    const text = "𠮷字\n次";
    const cursor = 0x300000, frame = 0x200000, command = 0x350000;
    const owner = { object: 0x360000, typed: true, vtable: at(0x814de8), flags: 1, source: cursor, input_offset: 0 };
    const record = { prepared: { address: cursor,
        hex: Buffer.from(tag + text.replace("\n", "\x01") + "\x02").toString("hex") }, display: { cursor } };
    const pass = { thread_id: 1, caller_rva: 0x3019c5, mode: 3, stack: frame + 0x488, parser_base: frame,
        source: cursor, input_offset: 0, effective_source: cursor, command_owner: command, binding: owner,
        exit_owner: { ...owner }, entry_command_flag: 0, exit_command_flag: 0, exit: {}, wrappers: [], draws: [],
        dispatch: prefixOffsets.map((offset, index) => ({ seq: index, cursor: cursor + offset, command_flag: 0 })) };
    let rowEnd = tag.length;
    const firstWrapper = Math.max(3, prefixOffsets.length);
    for (const [index, row] of text.split("\n").entries()) {
        const bytes = Buffer.from(row);
        rowEnd += bytes.length + 1;
        const stack = frame - 0x900;
        pass.wrappers.push({ seq: firstWrapper + index * 2, return_rva: 0x304fc5,
            registers: { rsp: stack + 0x720, rbp: stack + 0x828, r9: frame + 0x190 } });
        pass.draws.push({ seq: firstWrapper + 1 + index * 2, native_callers: true, command_flag: 0,
            registers: { r11: stack, rbp: frame - 0xa00, rdi: frame + 0x190, rbx: bytes.length,
                r10: 0x370000, r15: 0x390000 },
            route: { shared_return_rva: 0x305a94, wrapper_return_rva: 0x304fc5, saved_frame: stack + 0x828,
                flush_return_rva: index ? 0x301fc2 : 0x3021df, saved_cursor: cursor + rowEnd },
            scratch: { state: "observed", hex: bytes.toString("hex") }, glyph_state: "terminated",
            metrics: { transform: 0, units: 32, height_bits: 0x42000000, stretch_bits: 0x3f800000,
                x_bits: 0x44200000, y_bits: index ? 0x446c0000 : 0x44600000, fixed: 30, half: 15,
                table: 0x3a0000, header: 0x3b0000, keys: 0x3c0000, count: 16, key_count: 16 },
            glyphs: Array.from(row, (char, i) => ({ id: i, key: char.codePointAt(0),
                metric_offset: 0xf0 + i * 16, metric_hex: i ? "2200000000000000000000" : "1f00000000000000000000" })),
        });
    }
    return { record, pass };
}

test("exact #4K publishes measured multiline runs through the normal sampler and retains OCR binding", () => {
    const { record, pass } = example();
    const h = harness(true);
    h.begin(record, pass);
    h.invoke(record, pass);
    h.finish();
    assert.equal(h.events.find(event => event.type === "dialogue").text, "𠮷字\n次");
    assert.equal(h.events.filter(event => event.type === "page-lookup-bound").length, 1);
    assert.deepEqual(h.result().runs.map(run => run.advances), [[31, 34], [31]]);
    assert.deepEqual(h.result().presentation, { family: "K", value: "4", entry: "exact-start" });
    assert.equal(h.result().dismissalBound, true);
    assert.equal(h.result().measuredAdvances, true);
    h.dismiss(pass);
    assert.equal(h.events.at(-1).reason, "native-close");
    assert.equal(h.intervals.size, 0);
});

test("#4K admission rejects other starts, commands, rows and boundaries without gating #3K", () => {
    const { record, pass } = example();
    for (const text of ["\x03#4K字\x02", "\x11\x01\x02\0\0#4K字\x02", "字#4K\x02",
        "#4K#k字\x02", "#4K字#1U\x02", "#04K字\x02", "#4Kx字\x02", "#8K字\x02",
        "#4K字\x03", "#4K字\x01 \x01次\x02", "#4K字\\n次\x02"]) {
        const h = harness();
        h.begin({ ...record, prepared: { ...record.prepared, hex: Buffer.from(text).toString("hex") } }, pass,
            record.display.cursor + Number(text.startsWith("\x03")));
        h.finish();
        assert.ok(h.result().error, JSON.stringify(text));
        assert.equal(h.result().visits, 0);
    }
    const late = harness();
    late.begin(record, pass, record.display.cursor + 3);
    assert.match(late.result().error, /exact start/);
    const control = example("#3K");
    const previous = harness();
    previous.begin(control.record, control.pass);
    previous.invoke(control.record, { ...control.pass, wrappers: [], entry_command_flag: 1 });
    previous.finish();
    assert.equal(previous.result().error, null);
    assert.equal(previous.result().presentation.value, undefined);
});

test("a later #4K failure or in-flight pass withholds an earlier complete candidate", () => {
    for (const mutate of [
        pass => { pass.entry_command_flag = 1; },
        pass => { delete pass.entry_command_flag; },
        pass => { pass.exit_command_flag = 1; },
        pass => { pass.mode = 2; },
        pass => { pass.exit = null; },
        pass => { pass.draws.pop(); },
        pass => { pass.wrappers.pop(); },
        pass => { pass.wrappers.push({ ...pass.wrappers[0], seq: 7 }); },
        pass => { pass.draws.push({ ...pass.draws[0], seq: 7 }); },
        pass => { pass.draws[0].command_flag = 1; },
        pass => { pass.draws[0].route.saved_cursor--; },
        pass => { pass.draws[0].metrics.transform = 1; },
        pass => { pass.draws[0].metrics.x_bits = 0x7f800000; },
        pass => { pass.draws[0].glyphs[0].key++; },
        pass => { pass.draws[0].glyph_state = "truncated"; },
    ]) {
        const { record, pass } = example();
        const h = harness();
        h.begin(record, pass);
        h.invoke(record, pass);
        const bad = structuredClone(pass);
        mutate(bad);
        const late = h.invoke(record, bad);
        h.finish();
        late?.();
        assert.ok(h.result().error, mutate.toString());
        assert.deepEqual(h.result().runs, []);
    }
});

test("#4K can recover only with a fresh complete pass and rejects conflicting complete layouts", () => {
    for (const conflict of [false, true]) {
        const { record, pass } = example();
        const h = harness();
        h.begin(record, pass);
        h.invoke(record, pass);
        h.invoke(record, { ...pass, draws: pass.draws.slice(0, 1) });
        const next = structuredClone(pass);
        if (conflict) for (const d of next.draws) d.metrics.x_bits++;
        h.invoke(record, next);
        h.finish();
        if (conflict) assert.match(h.result().error, /conflicting geometry/);
        else assert.equal(h.result().error, null);
    }
});

test("#4K stops at a safe parser boundary or withholds at a hard draw cutoff", () => {
    const { record, pass } = example();
    const safe = harness();
    safe.begin(record, pass);
    safe.noise(63);
    safe.invoke(record, pass);
    assert.equal(safe.result().visits, 65);
    assert.equal(safe.result().error, null);

    const cutoff = harness();
    cutoff.begin(record, pass);
    cutoff.invoke(record, pass);
    cutoff.noise(125);
    cutoff.invoke(record, pass);
    cutoff.finish();
    assert.equal(cutoff.result().visits, 128);
    assert.match(cutoff.result().error, /in-flight/);
});

test("#4K retires on binding, byte or generation changes and rejects delayed callbacks", () => {
    for (const retire of [
        (h, record, pass) => h.dismiss(pass, true),
        (h, record, pass) => {
            const next = { ...pass, binding: { ...pass.binding, object: 0x361000 } };
            h.invoke(record, next);
        },
        (h, record) => h.int(record.prepared.address + 1, 0x33, 1),
        (h, record, pass) => h.int(pass.binding.object + 0x7c8, 3),
        (h, record, pass) => h.begin(record, pass),
    ]) {
        const { record, pass } = example();
        const h = harness();
        h.begin(record, pass);
        h.invoke(record, pass);
        const late = h.invoke(record, { ...pass, exit: null });
        retire(h, record, pass);
        for (const poll of h.intervals.values()) poll();
        h.finish();
        late();
        assert.equal(h.events.some(event => event.type === "page-runs" && event.pageId === 1 && !event.error), false);
        assert.ok(h.events.some(event => event.type === "page-invalidated" && event.pageId === 1), retire.toString());
    }
    const { record, pass } = example();
    const h = harness();
    h.begin(record, pass);
    h.invoke(record, pass);
    h.finish();
    assert.equal(h.result().error, null);
    h.int(pass.binding.object + 0xb0, 0, 4);
    for (const poll of h.intervals.values()) poll();
    assert.equal(h.events.at(-1).reason, "textbox-binding-lost");
});

const voice = "\x11\x20\x21\0\0";
const newForms = [
    ["#K", [0, 2]], ["#1K", [0, 3]], ["#2K", [0, 3]], [voice + "#K", [0, 5, 7]],
];

test("the four new forms publish measured body runs through the native-only route and retire", () => {
    for (const [prefix, offsets] of newForms) {
        const { record, pass } = example(prefix, offsets);
        const h = harness();
        h.begin(record, pass);
        h.invoke(record, pass);
        h.finish();
        const result = h.result();
        assert.equal(h.events.find(event => event.type === "dialogue").text, "𠮷字\n次");
        assert.equal(result.error, null, prefix);
        assert.equal(result.dismissalBound, true);
        assert.equal(result.measuredAdvances, true);
        assert.deepEqual(result.runs.map(run => [run.text, run.advances]), [["𠮷字", [31, 34]], ["次", [31]]]);
        assert.equal(result.voiceEntry, prefix.startsWith(voice) ? "exact-start" : undefined);
        assert.equal(result.presentation.value, prefix.endsWith("#K") ? "" : prefix[1]);
        h.dismiss(pass);
        assert.equal(h.events.at(-1).reason, "native-close");
        assert.equal(h.intervals.size, 0);
    }
});

test("added K forms require exact prepared framing and qualified voice operands", () => {
    const { record, pass } = example("#K");
    for (const source of [
        "\x03#K字\x02", "\x03" + voice + "#K字\x02", "\x11\0\0\0\0#K字\x02",
        "\x11\x20\x21\x01\0#K字\x02", "\x11\x20\x21\0\x01#K字\x02", voice + "#2K字\x02",
        "#01K字\x02", "#0K字\x02", "#K_name字\x02", "#2K#4S字\x02", "字#K\x02", "#K字\x03",
        "#K字\x01\x01次\x02", "#K字\x01字\x02", "#2K字\x01 \x02", "#K字\\n次\x02",
        "#K字\x0b次\x02", "#K字#18W次\x02", voice + "#K字#1P\x02",
    ]) {
        const h = harness();
        h.begin({ ...record, prepared: { ...record.prepared, hex: Buffer.from(source).toString("hex") } }, pass,
            record.display.cursor + Number(source.startsWith("\x03")));
        h.finish();
        assert.ok(h.result().error, JSON.stringify(source));
        assert.equal(h.result().visits, 0);
    }
    const late = harness();
    late.begin(record, pass, record.display.cursor + 2);
    assert.match(late.result().error, /missed exact start/);
});

test("only ordered enabled prefix dispatches on the current frame can qualify before the first wrapper", () => {
    for (const mutate of [
        pass => { pass.source = 0; },
        pass => { pass.dispatch.pop(); },
        pass => { pass.dispatch[0].cursor += 5; },
        pass => { pass.dispatch[1].cursor++; },
        pass => { [pass.dispatch[1].seq, pass.dispatch[2].seq] = [2, 1]; },
        pass => { pass.dispatch[2].seq = 3.5; },
        pass => { pass.dispatch[1].command_flag = 1; },
        pass => { delete pass.dispatch[1].command_flag; },
        pass => { pass.dispatch[2].frame = pass.parser_base + 0x1000; },
        pass => { pass.dispatch[2].threadId = 2; },
    ]) {
        const { record, pass } = example(voice + "#K", [0, 5, 7]);
        const h = harness();
        h.begin(record, pass);
        h.invoke(record, pass);
        const bad = structuredClone(pass);
        mutate(bad);
        h.invoke(record, bad);
        h.finish();
        assert.match(h.result().error, /prefix dispatch/, mutate.toString());
        assert.deepEqual(h.result().runs, []);
    }
});

test("an added form withholds interrupted work, recovers on a consistent pass and rejects conflicts", () => {
    const { record, pass } = example("#2K", [0, 3]);
    const h = harness();
    h.begin(record, pass);
    h.invoke(record, pass);
    h.invoke(record, { ...pass, dispatch: pass.dispatch.slice(0, 1) });
    h.invoke(record, pass);
    h.finish();
    assert.equal(h.result().error, null);

    const conflict = harness();
    conflict.begin(record, pass);
    conflict.invoke(record, pass);
    const shifted = structuredClone(pass);
    shifted.draws[0].metrics.x_bits++;
    conflict.invoke(record, shifted);
    assert.match(conflict.result().error, /conflicting geometry/);

    for (const retire of [
        h => h.dismiss(pass, true),
        h => h.begin(record, pass),
        h => h.int(record.prepared.address + 1, 0x31, 1),
        h => h.int(pass.binding.object + 0x7c8, 3),
        h => h.invoke(record, { ...pass, binding: { ...pass.binding, object: 0x361000 } }),
    ]) {
        const pending = harness();
        pending.begin(record, pass);
        pending.invoke(record, pass);
        const late = pending.invoke(record, { ...pass, exit: null });
        retire(pending);
        for (const poll of pending.intervals.values()) poll();
        pending.finish();
        late();
        assert.ok(pending.events.some(event => event.type === "page-invalidated" && event.pageId === 1));
        assert.ok(!pending.events.some(event => event.type === "page-runs" && event.pageId === 1 && !event.error));
    }
    const cutoff = harness();
    cutoff.begin(record, pass);
    cutoff.invoke(record, pass);
    cutoff.invoke(record, { ...pass, exit: null });
    cutoff.finish();
    assert.match(cutoff.result().error, /in-flight/);
});

function separatorExample(expression = "#E_0", motion = "0", voiced = true) {
    const voicePrefix = voiced ? voice : "";
    const motionOffset = 1 + voicePrefix.length + expression.length;
    const offsets = voiced ? [0, 1, 1 + voice.length] : [0, 1];
    offsets.push(motionOffset, motionOffset + 4, motionOffset + 8);
    const { record, pass } = example(`\x03${voicePrefix}${expression}#M_${motion}#B_0`, offsets);
    record.display.cursor++;
    return { record, pass };
}

test("the source gate admits exactly the new voice-sensitive separator pairings and preserves legacy policies", () => {
    const body = "𠮷字\x01次\x02";
    const entry = source => decodePages(pointer(Buffer.from(source + "\0"))).at(-1).preparedEntry;
    const allowed = [
        ["#E_0", ["2"], ["0"]],
        ["#E_2", ["2", "4"], []],
        ["#E_4", ["0"], ["0", "4"]],
        ["#E_8", ["0", "4"], ["0", "2", "4"]],
        ["#E[1]", ["0"], ["0", "2", "4"]],
        ["#E[3]", ["0", "2"], ["4"]],
        ["#E[5]", ["0", "4"], []],
        ["#E[9]", ["0", "4"], ["0", "2"]],
        ["#E_6", [], []],
        ["#E[01]", [], []],
    ];
    for (const [expression, unvoiced, voiced] of allowed) {
        for (const [leadingVoice, motions] of [["", unvoiced], [voice, voiced]]) {
            for (const motion of ["0", "1", "2", "3", "4", "9", "A"]) {
                const prefix = `${expression}#M_${motion}#B_0`;
                const group = `separator:${leadingVoice ? 'voiced' : 'unvoiced'}`;
                const decoded = entry("\x03" + leadingVoice + prefix + body);
                if (motions.includes(motion)) {
                    assert.deepEqual(decoded.presentation, { family: "E/M/B", entry: "separator", expression, motion });
                    assert.equal(decoded.measuredBody.start, 1 + leadingVoice.length + prefix.length);
                    assert.equal(decoded.voiceEntry, leadingVoice ? "separator" : undefined);
                } else if (!leadingVoice && (prefix === "#E_0#M_0#B_0" ||
                    prefix === "#E_2#M_0#B_0" || prefix === "#E_2#M_A#B_0")) {
                    assert.deepEqual(decoded.presentation, { family: "E/M/B", entry: "separator" });
                    assert.equal(decoded.measuredBody, undefined);
                } else if (prefixCompositions[group].includes(prefix) || prefixCompositions['popup:' + group].includes(prefix)) {
                    assert.deepEqual(decoded.presentation, { family: "prefix-composition", entry: "separator", prefix });
                } else assert.equal(decoded, undefined, prefix);
            }
        }
    }
    assert.equal(entry("\x03#E[5]" + body).presentation.family, "E[]");
    const prefix = "#E_0#M_0#B_0";
    for (const source of [
        voice + prefix + body, "\x02" + voice + prefix + body,
        "\x03\x11\0\0\0\0" + prefix + body, "\x03\x11\x01\0\x01\0" + prefix + body,
        "\x03\x11\x01\0\0\x01" + prefix + body,
        "\x03" + voice + "#M_0#E_0#B_0" + body, "\x03" + voice + "#E_0#B_0#M_0" + body,
        "\x03" + voice + "#E_0#M_0#B_1" + body, "\x03" + voice + prefix + "#K" + body,
        "\x03" + voice + prefix + "字#k次\x02", "\x03" + voice + prefix + "字\x0b次\x02",
        "\x03" + voice + prefix + "字\x01字\x02", "\x03" + voice + prefix + "字\x01 \x02",
        "\x03" + voice + prefix + "字\\n次\x02", "\x03" + voice + prefix + "字\x03",
    ]) assert.equal(entry(source), undefined, JSON.stringify(source));
});

test("separator display and parser entry checks permit a fresh typed binding with independent OCR", () => {
    const { record, pass } = separatorExample();
    for (const ocr of [false, true]) {
        const h = harness(ocr);
        h.begin(record, null);
        assert.equal(h.events.some(event => event.type === "page-lookup-bound"), false);
        h.invoke(record, pass);
        h.finish();
        assert.equal(h.result().error, null);
        assert.deepEqual(h.result().presentation, { family: "E/M/B", entry: "separator", expression: "#E_0", motion: "0" });
        assert.equal(h.result().voiceEntry, "separator");
        assert.equal(h.result().dismissalBound, true);
        assert.equal(h.result().measuredAdvances, true);
        assert.deepEqual(h.result().runs.map(run => run.text), ["𠮷字", "次"]);
        assert.equal(h.events.filter(event => event.type === "page-lookup-bound").length, Number(ocr));
        assert.ok(!h.events.some(event => event.type === "page-shadow"));
        h.dismiss(pass);
        assert.equal(h.events.at(-1).reason, "native-close");
    }
    const ocr = harness(true);
    ocr.begin(record, { ...pass, binding: { ...pass.binding, input_offset: 1 } });
    assert.equal(ocr.events.filter(event => event.type === "page-lookup-bound").length, 1);
    ocr.invoke(record, pass);
    ocr.finish();
    assert.equal(ocr.result().error, null);
    for (const poll of ocr.intervals.values()) poll();
    assert.equal(ocr.events.filter(event => event.type === "page-lookup-bound").length, 1);
    assert.ok(!ocr.events.some(event => event.type === "page-invalidated"));

    const lateDisplay = harness();
    lateDisplay.begin(record, null, record.display.cursor + 1);
    assert.match(lateDisplay.result().error, /display missed verified page start/);
    const earlyDisplay = harness();
    earlyDisplay.begin(record, null, record.display.cursor - 1);
    assert.ok(!earlyDisplay.events.some(event => event.type === "dialogue"));

    // The old separator remains readable, but the new preparation starts
    // after it and cannot reuse its entry or recover through the delayed pass.
    const reused = harness();
    reused.begin(record, null);
    reused.begin({ ...record, prepared: { address: record.display.cursor, hex: record.prepared.hex.slice(2) } }, null);
    assert.equal(reused.result().error, "page uses controls outside the ordinary geometry path");
    reused.invoke(record, pass);
    reused.finish();
    assert.ok(!reused.events.some(event => event.type === "page-runs" && !event.error));
});

test("separator geometry requires one complete, enabled and current parser pass", () => {
    for (const mutate of [
        pass => { pass.input_offset = 1; },
        pass => { pass.binding.input_offset = 1; },
        pass => { pass.mode = 2; },
        pass => { delete pass.entry_command_flag; },
        pass => { pass.dispatch.shift(); },
        pass => { pass.dispatch.splice(1, 1); },
        pass => { pass.dispatch.pop(); },
        pass => { [pass.dispatch[2].seq, pass.dispatch[3].seq] = [3, 2]; },
        pass => { pass.dispatch[3].cursor++; },
        pass => { pass.dispatch[3].command_flag = 1; },
        pass => { delete pass.dispatch[3].command_flag; },
        pass => { pass.dispatch[3].frame = pass.parser_base + 0x1000; },
        pass => { pass.dispatch[3].threadId = 2; },
        pass => { pass.wrappers.pop(); },
        pass => { pass.draws.pop(); },
        pass => { pass.draws.at(-1).route.saved_cursor--; },
        pass => { pass.draws.at(-1).route.flush_return_rva = 0x3021df; },
        pass => { pass.draws.at(-1).scratch.hex = Buffer.from("外").toString("hex"); },
        pass => { pass.draws.at(-1).glyphs[0].key++; },
        pass => { pass.draws.at(-1).glyph_state = "truncated"; },
        pass => { pass.draws.at(-1).metrics.transform = 1; },
        pass => { pass.draws.at(-1).metrics.x_bits = 0x7f800000; },
        pass => { pass.exit = null; },
        pass => { pass.exit_command_flag = 1; },
        pass => { pass.exit_owner.input_offset = 1; },
    ]) {
        const { record, pass } = separatorExample();
        const h = harness();
        h.begin(record, null);
        h.invoke(record, pass);
        const bad = structuredClone(pass);
        mutate(bad);
        const late = h.invoke(record, bad);
        h.finish();
        late?.();
        assert.ok(!h.events.some(event => event.type === "page-runs" && !event.error), mutate.toString());
        assert.ok(h.result()?.error || h.events.at(-1).type === "page-invalidated", mutate.toString());
    }
});

test("separator sampling withholds at cutoff and publishes only a fresh consistent pass", () => {
    const { record, pass } = separatorExample("#E[5]", "4", false);
    for (const conflict of [false, true]) {
        const h = harness();
        h.begin(record, null);
        h.invoke(record, pass);
        h.invoke(record, { ...pass, dispatch: pass.dispatch.slice(0, 1) });
        const next = structuredClone(pass);
        if (conflict) next.draws[0].metrics.x_bits++;
        h.invoke(record, next);
        h.finish();
        if (conflict) assert.match(h.result().error, /conflicting geometry/);
        else assert.equal(h.result().error, null);
    }
    const cutoff = harness();
    cutoff.begin(record, null);
    cutoff.invoke(record, pass);
    cutoff.noise(125);
    cutoff.invoke(record, pass);
    cutoff.finish();
    assert.match(cutoff.result().error, /in-flight/);
    assert.equal(cutoff.result().visits, 128);

    const disabled = harness();
    disabled.begin(record, null);
    disabled.invoke(record, pass);
    disabled.int(pass.command_owner + 0x2452, 1, 1);
    disabled.finish();
    assert.match(disabled.result().error, /command state changed before publication/);

    for (const retire of [
        h => h.dismiss(pass, true),
        h => h.begin(record, null),
        h => h.int(record.prepared.address, 2, 1),
        h => h.int(pass.binding.object + 0x7c8, 1),
        h => h.invoke(record, { ...pass, binding: { ...pass.binding, object: 0x361000 } }),
    ]) {
        const h = harness();
        h.begin(record, null);
        h.invoke(record, pass);
        const late = h.invoke(record, { ...pass, exit: null });
        retire(h);
        for (const poll of h.intervals.values()) poll();
        h.finish();
        late();
        assert.ok(h.events.some(event => event.type === "page-invalidated" && event.pageId === 1), retire.toString());
        assert.ok(!h.events.some(event => event.type === "page-runs" && event.pageId === 1 && !event.error));
    }
});

function pExample(value = "1", voiced = false) {
    return example(`${voiced ? voice : ""}#${value}P`, voiced ? [0, 5, 8] : [0, 3]);
}

test("P plans qualify only the retained exact-start spellings and ordinary rows", () => {
    const body = "𠮷字\x01次\x02";
    const decode = source => decodePages(pointer(Buffer.from(source + "\0"))).at(-1);
    for (const leading of ["", voice]) {
        for (const value of ["", "0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "01", "12"]) {
            const tag = `#${value}P`;
            const page = decode(leading + tag + body);
            assert.equal(page.text, tag + "𠮷字\n次");
            if ((leading ? ["1", "2", "4", "7"] : ["1", "2"]).includes(value)) {
                assert.deepEqual(page.preparedEntry.presentation, { family: "P", entry: "exact-start", value });
                assert.equal(page.preparedEntry.voiceEntry, leading ? "exact-start" : undefined);
                assert.deepEqual(page.preparedEntry.measuredBody, {
                    start: leading ? 8 : 3, capturePrefix: 3, dispatchOffsets: leading ? [5, 8] : [3],
                });
            } else assert.equal(page.preparedEntry, undefined, tag);
        }
    }
    for (const source of [
        "\x03#1P" + body, "\x03" + voice + "#1P" + body,
        "\x11\0\0\0\0#1P" + body, "\x11\x01\0\x01\0#1P" + body, "\x11\x01\0\0\x01#1P" + body,
        "字#1P" + body, " #1P" + body, "#1p" + body, "#1P_" + body, "#1P2" + body, "#1Px" + body,
        "#1P#2P" + body, "#K#1P" + body, "#1P#K" + body, "#1P字#1P次\x02", "#1P字\x0b次\x02",
        "#1P字\\n次\x02", "#1P字\x01字\x02", "#1P字\x01 \x02", "#1P字\x01\x02",
        "#1P\x01字\x02", "#1P字\x03", "#1P字", "#1P\x02",
    ]) assert.equal(decode(source).preparedEntry?.presentation?.family === "P", false, JSON.stringify(source));
});

test("P dispatch and body evidence stays in one current parser invocation", () => {
    const { record, pass } = pExample("7", true);
    for (const mutate of [
        p => { p.input_offset = 5; },
        p => { p.entry_object = p.binding.object + 0x1000; },
        p => { p.binding.vtable = 0; },
        p => { p.binding.input_offset = 5; },
        p => { p.mode = 2; },
        p => { delete p.entry_command_flag; },
        p => { p.dispatch.shift(); },
        p => { p.dispatch.splice(1, 1); },
        p => { p.dispatch.pop(); },
        p => { [p.dispatch[1].seq, p.dispatch[2].seq] = [2, 1]; },
        p => { p.dispatch[1].cursor++; },
        p => { p.dispatch[1].command_flag = 1; },
        p => { delete p.dispatch[1].command_flag; },
        p => { p.dispatch[1].frame = p.parser_base + 0x1000; },
        p => { p.dispatch[1].threadId = 2; },
        p => { p.wrappers.pop(); },
        p => { p.wrappers.push({ ...p.wrappers.at(-1), seq: 10 }); },
        p => { p.wrappers[0].registers.rsp += 8; },
        p => { p.draws.pop(); },
        p => { p.draws.push({ ...p.draws.at(-1), seq: 10 }); },
        p => { p.draws[0].route.saved_cursor--; },
        p => { p.draws[0].route.flush_return_rva = 0x304aa4; },
        p => { p.draws[0].scratch.hex = Buffer.from("外").toString("hex"); },
        p => { p.draws[0].glyphs[0].key++; },
        p => { p.draws[0].glyph_state = "truncated"; },
        p => { p.draws[0].metrics.transform = 1; },
        p => { p.draws[0].metrics.x_bits = 0x7f800000; },
        p => { p.exit = null; },
        p => { p.exit_command_flag = 1; },
        p => { p.exit_owner.input_offset = 5; },
    ]) {
        const h = harness();
        h.begin(record, null);
        h.invoke(record, pass);
        const bad = structuredClone(pass);
        mutate(bad);
        const late = h.invoke(record, bad);
        h.finish();
        late?.();
        assert.ok(!h.events.some(event => event.type === "page-runs" && !event.error), mutate.toString());
        assert.ok(h.result()?.error || h.events.at(-1).type === "page-invalidated", mutate.toString());
        assert.equal(h.result()?.invisibleSpans, undefined);
    }
});

test("P display, publication and retirement require the current preparation and typed owner", () => {
    const { record, pass } = pExample();
    for (const ocr of [false, true]) {
        const h = harness(ocr);
        h.begin(record, null);
        assert.equal(h.events.some(e => e.type === "page-lookup-bound"), false);
        h.invoke(record, pass);
        h.finish();
        assert.equal(h.result().error, null);
        assert.equal(h.events.find(e => e.type === "dialogue").text, "#1P𠮷字\n次");
        assert.deepEqual(h.result().invisibleSpans, [[0, 3]]);
        assert.deepEqual(h.result().runs.map(run => run.text), ["𠮷字", "次"]);
        assert.equal(h.events.some(e => e.type === "page-lookup-bound"), ocr);
        h.dismiss(pass);
        assert.equal(h.events.at(-1).reason, "native-close");
    }

    const wrongDisplay = harness();
    wrongDisplay.begin(record, null, record.display.cursor + 1);
    assert.match(wrongDisplay.result().error, /display missed exact start/);
    const changedDisplay = harness();
    changedDisplay.begin(record, null, record.display.cursor, () => changedDisplay.int(record.prepared.address + 1, 50, 1));
    assert.match(changedDisplay.result().error, /display missed exact start/);
    const wrongOwner = harness();
    wrongOwner.begin(record, { ...pass, binding: { ...pass.binding, object: 0x361000 } });
    wrongOwner.invoke(record, pass);
    wrongOwner.finish();
    assert.match(wrongOwner.result().error, /unqualified/);

    const disabled = harness();
    disabled.begin(record, null);
    disabled.invoke(record, pass);
    disabled.int(pass.command_owner + 0x2452, 1, 1);
    disabled.finish();
    assert.match(disabled.result().error, /command state changed before publication/);

    for (const retire of [
        h => h.dismiss(pass, true), h => h.begin(record, null),
        h => h.int(record.prepared.address + 1, 50, 1), h => h.int(pass.binding.object + 0x7c8, 1),
    ]) {
        const h = harness();
        h.begin(record, null);
        h.invoke(record, pass);
        retire(h);
        for (const poll of h.intervals.values()) poll();
        h.finish();
        assert.ok(h.events.some(e => e.type === "page-invalidated" && e.pageId === 1), retire.toString());
        assert.ok(!h.events.some(e => e.type === "page-runs" && e.pageId === 1 && !e.error));
    }
});

test("P passes withhold a buffered candidate, recover consistently and reject conflicting layouts", () => {
    const { record, pass } = pExample("2");
    const partial = { ...pass, dispatch: pass.dispatch.slice(0, 1) };
    for (const next of [null, pass, structuredClone(pass)]) {
        const h = harness();
        h.begin(record, null);
        h.invoke(record, pass);
        h.invoke(record, partial);
        if (next) {
            if (next !== pass) next.draws[0].metrics.x_bits++;
            h.invoke(record, next);
        }
        h.finish();
        if (!next) assert.match(h.result().error, /prefix dispatch incomplete/);
        else if (next === pass) assert.equal(h.result().error, null);
        else assert.match(h.result().error, /conflicting geometry/);
    }
    const cutoff = harness();
    cutoff.begin(record, null);
    cutoff.invoke(record, pass);
    cutoff.noise(125);
    cutoff.invoke(record, pass);
    cutoff.finish();
    assert.match(cutoff.result().error, /in-flight/);
    assert.equal(cutoff.result().visits, 128);
});

const store = process.env.SHIZURU_K4_SPECIMENS;
test("retained exact-start #4K and #3K operands through the production sampler", { skip: !store }, t => {
    const counts = {};
    for (const name of fs.readdirSync(store).filter(name => name.endsWith(".json.gz"))) {
        const packet = JSON.parse(gunzipSync(fs.readFileSync(path.join(store, name))));
        const record = packet.native;
        const prepared = record.prepared;
        const hex = prepared?.hex ?? "";
        const tag = hex.startsWith("23344b") ? "#4K" : hex.startsWith("23334b") ? "#3K" : null;
        if (!tag || !record.capture_text || record.capture_text.includes("#") || prepared.span?.separator !== null ||
            prepared.span?.sourceControl !== null || record.display?.source_offset !== prepared.start ||
            hex !== Buffer.from(tag + record.capture_text.replaceAll("\n", "\x01") + "\x02").toString("hex")) continue;
        const tally = counts[tag] ??= { pages: 0, passes: 0, observed: {} };
        tally.pages++;
        for (const pass of record.invocations) {
            tally.passes++;
            const outcomes = tally.observed[pass.result] ??= { admitted: 0, published: 0, skipped: 0, failed: {} };
            // A dropped row/route cannot be replayed as though it never ran.
            if (pass.dropped || pass.errors || pass.wrapper_visits !== pass.wrappers.length ||
                pass.draw_visits !== pass.draws.length || pass.draws.some(d => typeof d.native_callers !== "boolean") ||
                (pass.active_source?.state !== "observed" && pass.active_source?.state !== "matches-prepared")) {
                outcomes.skipped++;
                continue;
            }
            const h = harness();
            h.begin(record, pass);
            if (h.callbacks.has(at(parser))) outcomes.admitted++;
            h.invoke(record, pass, undefined, { modelFirstCursor: true });
            h.finish();
            const result = h.result();
            if (result && !result.error) {
                assert.equal(result.runs.map(run => run.text).join("\n"), record.capture_text);
                outcomes.published++;
            } else {
                const reason = result?.error ?? h.events.at(-1)?.reason ?? "no result";
                outcomes.failed[reason] = (outcomes.failed[reason] ?? 0) + 1;
            }
        }
    }
    t.diagnostic(JSON.stringify(counts));
    for (const tag of ["#4K", "#3K"]) {
        assert.ok(counts[tag]?.observed["terminal-body-draw"].published > 0, JSON.stringify(counts));
    }
});

const chapter2 = process.env.SHIZURU_K_PREFIX_SPECIMENS;
test("retained separator entries through the production sampler with recorded prefix callbacks", { skip: !chapter2 }, t => {
    const names = fs.readdirSync(chapter2);
    const expected = new Map([[42, [27533]], [59, []], [185, [128393]], [343, [236240, 236552, 236564]], [368, []]]);
    let emittedPasses = 0, totalPasses = 0, emittedOccurrences = 0;
    for (const [page, expectedPasses] of expected) {
        const key = `-b9b6c97688e34a6fb841ff68dae63f2f-${String(page).padStart(6, "0")}-`;
        const matches = names.filter(name => name.includes(key) && name.endsWith(".json.gz"));
        assert.equal(matches.length, 1);
        const { native: record } = JSON.parse(gunzipSync(fs.readFileSync(path.join(chapter2, matches[0]))));
        assert.equal(record.display.invocation_seq, null);
        assert.equal(number(record.display.cursor), number(record.prepared.address) + 1);
        const bytes = Buffer.concat([Buffer.from(record.prepared.hex, "hex"), Buffer.from([0])]);
        const entry = decodePages(pointer(bytes)).at(-1).preparedEntry;
        assert.equal(entry.presentation.family, "E/M/B");
        assert.equal(entry.presentation.entry, "separator");
        assert.equal(entry.measuredBody?.displayOffset, page === 343 ? undefined : 1);
        const passes = record.invocations.filter(pass => record.display.seq < pass.entry.seq && pass.nested_under === null);
        const published = [];
        for (const pass of passes) {
            const h = harness();
            h.begin(record, null);
            assert.equal(h.events.find(event => event.type === "dialogue").text, record.capture_text);
            h.invoke(record, pass, undefined, { recordedPrefixOwner: page !== 343 });
            h.finish();
            const result = h.result();
            if (result?.error === null) {
                assert.equal(pass.dropped, 0);
                assert.equal(pass.errors, 0);
                assert.equal(pass.draw_visits, pass.draws.length);
                assert.equal(pass.wrapper_visits, pass.wrappers.length);
                assert.equal(result.dismissalBound, true);
                assert.equal(result.measuredAdvances, true);
                assert.equal(result.runs.map(run => run.text).join("\n"), record.capture_text);
                published.push(pass.entry.seq);
            }
        }
        assert.deepEqual(published, expectedPasses);
        if (page === 59) {
            const h = harness();
            h.begin(record, null);
            for (const pass of passes) h.invoke(record, pass, undefined, { recordedPrefixOwner: true });
            h.finish();
            assert.ok(!h.events.some(event => event.type === "page-runs" && !event.error));
        }
        totalPasses += passes.length;
        emittedPasses += published.length;
        emittedOccurrences += Number(published.length > 0);
        t.diagnostic(`p${page}: source admitted, ${published.length}/${passes.length} isolated passes emitted bound runs`);
    }
    t.diagnostic(`${expected.size} admitted occurrences, ${emittedOccurrences} with runs, ${emittedPasses}/${totalPasses} passes emitted runs`);
});

test("retained Chapter 2 dispatches and body operands through the production sampler", { skip: !chapter2 }, t => {
    const session = "b9b6c97688e34a6fb841ff68dae63f2f";
    const names = fs.readdirSync(chapter2);
    const expected = new Map([
        [26, 3], [90, 1], [93, 0], [97, 1], [151, 0], [153, 0], [198, 0], [200, 1],
        [201, 1], [205, 1], [346, 3], [351, 3], [369, 1], [370, 1],
    ]);
    for (const [page, count] of expected) {
        const key = `-${session}-${String(page).padStart(6, "0")}-`;
        const matches = names.filter(name => name.includes(key) && name.endsWith(".json.gz"));
        assert.equal(matches.length, 1, `page ${page}`);
        const { native: record } = JSON.parse(gunzipSync(fs.readFileSync(path.join(chapter2, matches[0]))));
        const initial = record.invocations.find(pass => pass.entry.seq === record.display.invocation_seq);
        assert.ok(initial, `page ${page} initial display`);
        function replay(pass) {
            const h = harness();
            h.begin(record, initial);
            h.invoke(record, pass);
            h.finish();
            assert.equal(h.events.find(event => event.type === "dialogue").text, record.capture_text);
            return h.result();
        }
        const passes = record.invocations.filter(pass =>
            record.display.seq < pass.entry.seq && pass.nested_under === null);
        let published = 0;
        let capped = 0;
        let prefixMissing = 0;
        for (const pass of passes) {
            // Feed only retained callbacks, including the available prefix of
            // capped packets. A production result needs full recorded operands.
            const result = replay(pass);
            if (pass.dropped) {
                capped++;
                assert.ok(pass.draw_visits > pass.draws.length);
                assert.ok(result?.error);
            }
            if (result?.error === "exact-start K prefix dispatch incomplete") prefixMissing++;
            if (result?.error === null) {
                assert.equal(pass.dropped, 0);
                assert.equal(pass.errors, 0);
                assert.equal(pass.draw_visits, pass.draws.length);
                assert.equal(pass.wrapper_visits, pass.wrappers.length);
                assert.equal(result.dismissalBound, true);
                assert.equal(result.measuredAdvances, true);
                assert.equal(result.runs.map(run => run.text).join("\n"), record.capture_text);
                published++;
            }
        }
        assert.equal(published, count, `page ${page}`);
        if (page === 93) assert.equal(capped, 2);
        if (page === 198) {
            const terminal = passes.filter(pass => pass.result === "terminal-body-draw");
            assert.equal(terminal.length, 3);
            assert.ok(prefixMissing >= terminal.length);
            for (const pass of terminal) {
                assert.equal(pass.dispatch.length, 1);
                assert.equal(pass.dispatch[0].offset, 0);
                assert.equal(replay(pass).error, "exact-start K prefix dispatch incomplete");
                const modeled = { ...pass, dispatch: [...pass.dispatch, {
                    seq: pass.dispatch[0].seq + 0.5, cursor: number(pass.effective_source) + 3, command_flag: 0,
                }] };
                assert.equal(replay(modeled).error, null);
            }
            t.diagnostic("p198 separately modeled extra dispatch: 3/3 terminal passes emitted runs");
        }
        t.diagnostic(`p${page}: ${published}/${passes.length} emitted runs, ${capped} capped, ${prefixMissing} missing prefix`);
    }
});

const hostPython = process.env.SHIZURU_TEST_PYTHON;
test('#63 frozen popup receipts through hooks and host', {
    skip: !process.env.SHIZURU_POPUP_SPECIMENS || !hostPython,
}, t => require('../docs/investigations/cs3-popup-geometry/replay.cjs')(
    process.env.SHIZURU_POPUP_SPECIMENS, harness, hostPositions, t));

function hostPositions(events) {
    const result = spawnSync(hostPython, ["-c", `
import json
import sys
from shizuru.engines.phyre.sen3.sen3_active import ActivePageDiagnostics

events = []
active = ActivePageDiagnostics(events.append)
for payload in json.load(sys.stdin):
    active.handle(payload)
json.dump(events, sys.stdout)
`], { cwd: path.join(__dirname, ".."), input: JSON.stringify(events), encoding: "utf8",
        env: { ...process.env, PYTHONIOENCODING: "utf-8" } });
    assert.equal(result.status, 0, result.error?.message ?? result.stderr);
    return JSON.parse(result.stdout);
}

test("P VM output maps through the host and selects the projected dictionary index", { skip: !hostPython }, () => {
    checkProjectedLookup(pExample("4", true), "#4P");
});

test("composition VM output maps through the host and selects the projected dictionary index", {
    skip: !hostPython,
}, () => {
    checkProjectedLookup(compositionExample(), "#B[7]#H[2]", compositionScratch);
});

function checkProjectedLookup({ record, pass }, prefix, options) {
    const h = harness();
    if (record.preparation?.site_rva === popupPrepare) h.textbox(pass.binding);
    h.begin(record, null);
    h.invoke(record, pass, undefined, options);
    h.finish();
    h.dismiss(pass);
    const [pending, sampled, retired] = hostPositions(h.events);
    const start = prefix.length;
    assert.deepEqual([pending.text, sampled.text, retired.text], Array(3).fill(prefix + "𠮷字\n次"));
    assert.deepEqual(sampled.lookup_indices, start ? [start, start + 1, start + 2, start + 3] : undefined);
    assert.equal(sampled.lookup_text, "𠮷字\n次");
    assert.equal(sampled.dismissal_bound, true);
    assert.deepEqual(sampled.cells.map(cell => cell.char_index), [start, start + 1, start + 3]);
    assert.equal(sampled.position_source, "native-qualified");

    const state = new OverlayState({ fullClient: true, lookup: true, testTarget: 'prefix-composition' });
    const lookup = new LookupState();
    state.backend({ type: "session-start", session_id: pending.session_id, pid: 123 });
    state.viewport({ pid: 123, revision: state.revision, epoch: 1, epoch_ns: "100",
        State: "fullscreen-window", Width: 1920, Height: 1080, X: -1920, Y: 0 });
    state.backend({ ...pending, captured_ns: "101" });
    state.backend(sampled);
    if (pending.native_admission === 'prefix-composition') {
        assert.ok(state.testTarget()?.endsWith(pending.presentation.prefix));
    }
    lookup.setPage(state.lookupPage());
    const select = (keys = [], pointer) => lookup.input({ lookupInput: lookup.gate, shift: true, keys,
        pointer, pointerActive: Boolean(pointer) });
    const indices = ({ box }) => [box.index, box.lookupIndex ?? box.index];
    select([], [641, 897]); // Client-local physical point from the presenter's pointer path.
    const first = lookup.selection();
    assert.equal(first.text, "𠮷字\n次");
    assert.deepEqual(indices(first), [start, 0]);
    select(["right"]);
    assert.deepEqual(indices(lookup.selection()), [start + 1, 1]);
    select(["right"]);
    assert.deepEqual(indices(lookup.selection()), [start + 3, 3]);
    select([], [641, 945]);
    assert.deepEqual(indices(lookup.selection()), [start + 3, 3]);
    assert.equal(lookup.setPopup(first.id, true), false);
    state.backend(retired);
    lookup.setPage(state.lookupPage());
    assert.equal(lookup.selection(), null);
}

function retainedRecord(directory, session, page) {
    const key = `-${session}-${String(page).padStart(6, "0")}-`;
    const names = fs.readdirSync(directory).filter(name => name.includes(key) && name.endsWith(".json.gz"));
    assert.equal(names.length, 1, key);
    return JSON.parse(gunzipSync(fs.readFileSync(path.join(directory, names[0])))).native;
}

test("retained P dispatches and complete body observations through the production sampler", { skip: !chapter2 }, t => {
    const session = "b9b6c97688e34a6fb841ff68dae63f2f";
    const cases = [
        [227, "1", false, 157965, 16], [87, "2", false, 57985, 20],
        [74, "1", true, 50135, 17], [12, "2", true, 8443, 27],
        [6, "4", true, 4084, 24], [67, "7", true, 45870, 28],
        [178, "1", false, null, 0],
    ];
    let total = 0;
    const hostCases = [];
    for (const [page, value, voiced, expected, cells] of cases) {
        const record = retainedRecord(chapter2, session, page);
        const initial = record.invocations.find(pass => pass.entry.seq === record.display.invocation_seq);
        const passes = record.invocations.filter(pass => record.display.seq < pass.entry.seq && pass.nested_under === null);
        const published = [];
        const sequential = harness();
        sequential.begin(record, initial);
        assert.ok(sequential.callbacks.has(at(parser)), `p${page} source admission`);
        for (const pass of passes) {
            const h = harness();
            h.begin(record, initial);
            h.invoke(record, pass, undefined, { recordedPrefixOwner: true });
            h.finish();
            assert.equal(h.events.find(e => e.type === "dialogue").text, record.capture_text);
            const result = h.result();
            if (result?.error === null) {
                assert.deepEqual(result.presentation, { family: "P", entry: "exact-start", value });
                assert.equal(result.voiceEntry, voiced ? "exact-start" : undefined);
                assert.equal(result.dismissalBound, true);
                assert.equal(result.measuredAdvances, true);
                assert.deepEqual(result.invisibleSpans, [[0, 3]]);
                assert.equal(result.runs.map(run => run.text).join("\n"), record.capture_text.slice(3));
                assert.equal(result.runs.reduce((sum, run) => sum + run.advances.length, 0), cells);
                assert.deepEqual([pass.dropped, pass.errors, pass.wrapper_visits, pass.draw_visits],
                    [0, 0, pass.wrappers.length, pass.draws.length]);
                assert.deepEqual(pass.dispatch.slice(0, voiced ? 3 : 2).map(event => event.offset), voiced ? [0, 5, 8] : [0, 3]);
                published.push(pass.entry.seq);
                hostCases.push({ cells, events: h.events });
            }
            if (page === 178) sequential.invoke(record, pass, undefined, { recordedPrefixOwner: true });
        }
        assert.deepEqual(published, expected ? [expected] : [], `p${page}`);
        if (page === 178) {
            const rowsOnly = passes.filter(pass => pass.result === "terminal-body-draw");
            assert.equal(rowsOnly.length, 3);
            assert.ok(rowsOnly.every(pass => pass.dispatch.length === 1 && pass.dispatch[0].offset === 0));
            sequential.finish();
            assert.ok(sequential.result().error);
        }
        total += passes.length;
        t.diagnostic(`p${page}: admitted, ${published.length}/${passes.length} isolated passes emitted bound runs, ${cells} corresponding body cells`);
    }
    if (hostPython) {
        // Assign distinct fixture IDs so each archived occurrence takes the real host path.
        const positions = hostPositions(hostCases.flatMap(({ events }, i) => events.map(e => ({ ...e, pageId: i + 1 }))));
        const sampled = positions.filter(event => event.state === "sampled");
        assert.deepEqual(sampled.map(event => event.cells.length), hostCases.map(({ cells }) => cells));
        for (const event of sampled) assert.equal(event.cells[0].char_index, 3);
        assert.deepEqual(sampled[0].cells.map(cell => cell.char_index), [3, 4, 5, 6, 7, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19]);
    }
    t.diagnostic(`${cases.length} admitted occurrences, ${hostCases.length} with bound runs, ${hostCases.length}/${total} passes emitted runs`);
});

test("capped retained P observations cannot supply complete native evidence", { skip: !store }, () => {
    const record = retainedRecord(store, "aa8c0e777f7744ada72a2a92d7040c5b", 72);
    const initial = record.invocations.find(pass => pass.entry.seq === record.display.invocation_seq);
    const capped = record.invocations.find(pass => pass.entry.seq === 48716);
    assert.equal(capped.dropped, 6);
    assert.ok(capped.draw_visits > capped.draws.length);
    const h = harness();
    h.begin(record, initial);
    assert.ok(h.callbacks.has(at(parser)));
    h.invoke(record, capped, undefined, { recordedPrefixOwner: true });
    h.finish();
    assert.ok(h.result().error);
    assert.equal(h.result().invisibleSpans, undefined);
});

function compositionExample(prefix = '#E_8#M_2#B[7]#H[2]', { separator = true, voiced = true } = {}) {
    const entry = (separator ? '\x03' : '') + (voiced ? voice : '');
    const offsets = [...entry.matchAll(/[\x03\x11]/g)].map(match => match.index);
    offsets.push(...Array.from(prefix.matchAll(/#/g), match => entry.length + match.index), entry.length + prefix.length);
    const fixture = example(entry + prefix, offsets);
    fixture.record.display.cursor += Number(separator);
    for (const dispatch of fixture.pass.dispatch) dispatch.scratch_prefix_hex = '00';
    return fixture;
}

const compositionScratch = { recordedPrefixScratch: true };

function popupExample(prefix = '', { separator = true, voiced = false, direct = false } = {}) {
    const { record, pass } = compositionExample(prefix, { separator, voiced });
    record.preparation = { site_rva: popupPrepare, source: pass.source, manager: pass.binding.object };
    if (direct) {
        pass.dispatch.shift();
        pass.effective_source++;
        pass.input_offset = pass.binding.input_offset = pass.exit_owner.input_offset = 1;
    }
    return { record, pass };
}

test('#63 listed commands are popup-only, voice-sensitive and dispatch every token through the first body byte', () => {
    let count = 0;
    for (const [group, forms] of Object.entries(prefixCompositions)) {
        if (!group.startsWith('popup:')) continue;
        const [, entry, voiceState] = group.split(':');
        const voiced = voiceState === 'voiced', separator = entry === 'separator';
        for (const prefix of forms) {
            count++;
            const { record, pass } = popupExample(prefix, { separator, voiced });
            const { preparedEntry: plan, text } = preparedCapture(record);
            assert.deepEqual(plan.presentation, { family: 'prefix-composition', entry, prefix });
            assert.equal(plan.voiceEntry, voiced ? entry : undefined);
            assert.deepEqual(plan.measuredBody, {
                start: Number(separator) + (voiced ? 5 : 0) + prefix.length,
                dispatchOffsets: pass.dispatch.slice(1).map(d => d.cursor - pass.source),
                capturePrefix: Array.from(text).length - 4, displayOffset: Number(separator), emptyPrefixScratch: true,
            });
            const other = preparedCapture(record, false);
            assert.equal(other.text, text);
            assert.equal(other.preparedEntry, undefined, prefix);
            const h = harness();
            h.textbox(pass.binding);
            h.begin(record, null);
            h.invoke(record, pass, undefined, compositionScratch);
            h.finish();
            assert.equal(sampledPage(h)?.measuredAdvances, true, prefix);
        }
    }
    assert.equal(count, 67);
    const sep = '\x03';
    for (const raw of [
        '#E[9]#M_2#B_0', sep + '#E_4#M_2#B_0x', sep + '#E[9]]', sep + '#E[9][0]', sep + '#E[09]',
        sep + '#E_0#M_A_1', sep + '#E[1]#M_A#B_0#0U#T', sep + '#E[9]#M_A#B[03]',
        sep + voice + '#E[111111111111111111111111111111119]#M_A#B_0',
        sep + voice + '#E[CCCCCC8]#M_A#B_0#2C', sep + '#E_2#M_2#B[3]',
        '#K#2C#2P', voice + '#K#2P#2C', voice + '#K#2C#2P1', voice + '#K#2C#2P[1]',
        '\x11\0\0\0\0#K#2C#2P', '\x11\x01\0\x01\0#K#2C#2P', voice + '#k#1U',
    ]) {
        const page = preparedCapture(example(raw).record);
        assert.equal(page.preparedEntry, undefined, JSON.stringify(raw));
    }
});

test('#63 host and mouse/keyboard lookup retain captured scalar indices after cleanup', { skip: !hostPython }, () => {
    for (const [prefix, retained, voiced, separator] of [
        ['#E_4#M_2#B_0', '', false, true], ['#E[9]#M_A#B[3]', '#B[3]', false, true],
        ['#E[D]#M_A#B_0', '#E[D]#M_A', false, true], ['#E[1]#M_A#B_0#0U', '', false, true],
        ['#K#2C#2P', '#2C#2P', true, false], ['#k', '', true, false], ['#k#1U', '', false, false],
    ]) {
        checkProjectedLookup(popupExample(prefix, { voiced, separator }), retained, compositionScratch);
    }
});

test('#63 direct and separator inputs require one enabled measured pass from the prepared popup', () => {
    for (const factory of [
        () => popupExample(), () => popupExample('', { direct: true }),
        () => popupExample('#E[9]#M_2#B_0'), () => popupExample('#E[5]#M_A#B_0'),
        () => popupExample('#K#2C#2P', { separator: false, voiced: true }),
    ]) {
        const { record, pass } = factory();
        const alias = owner => ({ ...owner, source: owner.source - 1, input_offset: owner.input_offset + 1 });
        for (const condition of ['complete', 'split', 'partial', 'mode', 'glyph', 'scratch', 'command',
            'owner', 'alias', 'dispatch', 'exit', 'publication', 'poll', 'mixed entry']) {
            const h = harness(true);
            h.textbox(pass.binding);
            h.begin(record, null);
            const candidate = structuredClone(pass);
            const invoke = frame => h.invoke(record, frame, undefined, compositionScratch);
            if (condition === 'split') {
                invoke({ ...pass, draws: [], wrappers: [] });
                candidate.dispatch.pop();
            } else if (condition === 'partial') candidate.draws.pop();
            else if (condition === 'mode') candidate.mode = 1;
            else if (condition === 'glyph') candidate.draws[0].glyphs[0].key++;
            else if (condition === 'scratch') candidate.dispatch.at(-1).scratch_prefix_hex = '23';
            else if (condition === 'command') candidate.dispatch[0].command_flag = 1;
            else if (condition === 'owner') {
                candidate.binding.object += 0x10000;
                candidate.exit_owner.object = candidate.binding.object;
            } else if (condition === 'alias') {
                Object.assign(candidate, alias(candidate));
                candidate.binding = alias(pass.binding);
                candidate.exit_owner = alias(pass.exit_owner);
            } else if (condition === 'dispatch') {
                candidate.dispatch.at(-1).beforeDispatch = () => h.textbox(alias(pass.binding));
            } else if (condition === 'exit') candidate.exit_owner = alias(pass.exit_owner);
            else if (condition === 'mixed entry') {
                invoke(pass);
                candidate.dispatch[0].cursor += candidate.input_offset === 1 ? -1 : 1;
            }
            invoke(candidate);
            if (condition === 'publication') h.textbox(alias(pass.binding));
            h.finish();
            const valid = condition === 'complete' || condition === 'poll';
            assert.equal(Boolean(sampledPage(h)?.dismissalBound), valid, condition);
            const bound = h.events.some(e => e.type === 'page-lookup-bound');
            if (condition === 'command' || valid) assert.ok(bound, condition);
            if (condition === 'owner' || condition === 'alias') assert.equal(bound, false, condition);
            if (condition === 'poll') {
                h.textbox(alias(pass.binding));
                for (const poll of h.intervals.values()) poll();
                assert.equal(h.events.at(-1).reason, 'textbox-binding-lost');
            }
        }
    }
});

test('#63 a plain continuation rejects clipped rows, missing starts and retired callbacks', () => {
    const { record, pass } = popupExample();
    assert.deepEqual(preparedCapture(record).preparedEntry.measuredBody, {
        start: 1, displayOffset: 1, dispatchOffsets: [1], emptyPrefixScratch: true,
    });
    for (const condition of ['left', 'right', 'bottom', 'late display', 'close', 'reset', 'reuse']) {
        const h = harness(true);
        h.textbox(pass.binding);
        h.begin(record, null, record.display.cursor + Number(condition === 'late display'));
        const candidate = structuredClone(pass);
        if (condition === 'left') candidate.draws[0].metrics.x_bits = 0xbf800000;
        if (condition === 'right') candidate.draws[0].metrics.x_bits = 0x44ed8000;
        if (condition === 'bottom') candidate.draws[1].metrics.y_bits = 0x44860000;
        if (['close', 'reset', 'reuse'].includes(condition)) candidate.exit = null;
        const late = h.invoke(record, candidate, undefined, compositionScratch);
        if (condition === 'reuse') h.begin(record, null);
        if (condition === 'close' || condition === 'reset') h.dismiss(pass, condition === 'reset');
        late?.();
        h.finish();
        assert.equal(sampledPage(h), undefined, condition);
        assert.equal(sampledPage(h, 2), undefined, condition);
        if (['left', 'right', 'bottom'].includes(condition)) {
            assert.ok(h.events.some(e => e.type === 'page-lookup-bound'));
            assert.match(h.result().error, /outside native viewport/);
        }
    }
});

test('#63 missing preparation proof keeps typed OCR independent, a different known owner cannot bind', () => {
    for (const prefix of ['', '#E[9]#M_2#B_0']) {
        for (const condition of ['missing', 'unreadable', 'conflict']) {
            const { record, pass } = popupExample(prefix);
            const h = harness(true);
            if (condition === 'missing') delete record.preparation.manager;
            if (condition === 'conflict') record.preparation.manager += 0x10000;
            // No preparation-time object bytes. The later typed pass has a
            // current source, enabled commands and complete measured rows.
            h.begin(record, null);
            h.invoke(record, pass, undefined, compositionScratch);
            h.finish();
            assert.equal(sampledPage(h), undefined);
            assert.equal(h.events.some(e => e.type === 'page-lookup-bound'), condition !== 'conflict');
        }
    }
});

// The two IDs in each #41 split receipt are a no-draw prefix observation
// and a separate terminal invocation which retains only the first dispatch.
const splitPopups = [
    [false, "#2K#F", "#F", [["b9b6c976", 286, 196257, 196406], ["b9b6c976", 287, 196808, 196963]]],
    [true, "#T", "#T", [["b9b6c976", 1, 23, 204], ["aa8c0e77", 1, 23, 207]]],
    [true, "#T#3C", "#T#3C", [["b9b6c976", 105, 70453, 70709], ["aa8c0e77", 105, 69784, 70035]]],
    [true, "#3C#1P", "#3C#1P", [
        ["b9b6c976", 28, 18717, 18956], ["aa8c0e77", 28, 18155, 18389], ["fed2ed38", 1, 6, 246],
    ]],
    [true, "#4K#F", "#F", [["b9b6c976", 229, 158930, 159084]]],
    [true, "#4S", "", [["b9b6c976", 152, 103265, 103518], ["1164cce1", 15, 10439, 10702]]],
];

const addedPopups = [
    [false, "#0T", "#0T"], [false, "#T", "#T"], [false, "#0T#2C", "#0T#2C"],
    [false, "#4K#4S", "#4S"], [false, "#4S#T", "#T"], [true, "#4S#0T", "#0T"],
    ...splitPopups,
];

test("#41 exact popup plans keep source and capture starts independent", () => {
    for (const [voiced, prefix, retained] of addedPopups) {
        const { record, pass } = compositionExample(prefix, { separator: false, voiced });
        const page = preparedCapture(record);
        assert.equal(page.text, retained + "𠮷字\n次");
        assert.equal(page.ordinary, false);
        assert.deepEqual(page.preparedEntry.presentation, { family: "prefix-composition", entry: "exact-start", prefix });
        assert.equal(page.preparedEntry.voiceEntry, voiced ? "exact-start" : undefined);
        assert.deepEqual(page.preparedEntry.measuredBody, {
            start: (voiced ? 5 : 0) + prefix.length, capturePrefix: retained.length,
            dispatchOffsets: pass.dispatch.slice(1).map(d => d.cursor - record.prepared.address),
            displayOffset: 0, emptyPrefixScratch: true,
        });
    }
    for (const raw of ["#T_name", "#0T1", "#00T", "#T#3C", "#3C#1P", "#2K#F#T",
        voice + "#00T", voice + "#0T#2C", voice + "#2K#F", voice + "#T#3C#1P",
        "\x03#T", "\x03#0T#2C", "\x03" + voice + "#3C#1P"]) {
        assert.equal(preparedCapture(example(raw).record).preparedEntry, undefined, raw);
    }
});

test("#41 modeled complete popup passes project through the host and mouse and keyboard lookup", {
    skip: !hostPython,
}, () => {
    // Synthetic callbacks and rows throughout, including the six split forms.
    for (const [voiced, prefix, retained] of addedPopups) {
        checkProjectedLookup(compositionExample(prefix, { separator: false, voiced }), retained, compositionScratch);
    }
});

test("#41 voiced size requires fresh enabled dispatches and preserves independent OCR binding", () => {
    const { record, pass } = compositionExample("#4S#0T", { separator: false });
    for (const condition of ["missing flag", "nonempty scratch", "reset", "source change"]) {
        const h = harness(true);
        h.begin(record, pass);
        h.invoke(record, pass, undefined, compositionScratch);
        const late = [...h.timers.values()][0];
        if (condition === "reset") h.dismiss(pass, true);
        else if (condition === "source change") h.int(record.prepared.address + 5, 0, 1);
        else {
            const failed = structuredClone(pass);
            if (condition === "missing flag") delete failed.dispatch[1].command_flag;
            else failed.dispatch[2].scratch_prefix_hex = "23";
            h.invoke(record, failed, undefined, compositionScratch);
        }
        h.finish();
        assert.equal(h.events.filter(e => e.type === "page-lookup-bound").length, 1);
        if (condition === "reset") {
            late();
            assert.equal(h.events.at(-1).reason, "native-reset");
        } else if (condition !== "source change") {
            assert.match(h.result().error, /prefix dispatch/);
            assert.equal(h.result().invisibleSpans, undefined);
            h.dismiss(pass);
            assert.equal(h.events.at(-1).reason, "native-close");
        }
        assert.equal(sampledPage(h), undefined, condition);
    }
});

test('composition admission is bounded by framing, voice, exact ordered tokens and ordinary body rows', () => {
    const { record } = compositionExample();
    const read = raw => decodePages(pointer(Buffer.from(raw + '\0'))).at(-1);
    const raw = Buffer.from(record.prepared.hex, 'hex').toString('utf8');
    const admitted = read(raw);
    assert.equal(admitted.text, '#B[7]#H[2]𠮷字\n次');
    assert.deepEqual(admitted.preparedEntry.measuredBody, {
        start: 24, capturePrefix: 10, dispatchOffsets: [1, 6, 10, 14, 19, 24],
        displayOffset: 1, emptyPrefixScratch: true,
    });
    for (const bad of [raw.slice(1), raw.replace('\x03', '\x02'), raw.replace(voice, ''),
        raw.replace(voice, '\x11\0\0\0\0'), raw.replace(voice, '\x11\x01\0\x01\0'),
        raw.replace('#M_2#B[7]', '#B[7]#M_2'), raw.replace('#B[7]', '#B[8]'),
        raw.replace('#H[2]', '#H[2]#K'), raw.replace('#H[2]', '#H[2]x'),
        raw.replace('字', '字\\n'), raw.replace('字', '\x0b字'), raw.replace('次', '𠮷字'),
        raw.replace('次', ' '), raw.replace('\x02', '\x03')]) {
        assert.equal(read(bad).preparedEntry, undefined, JSON.stringify(bad));
    }
    const fixture = compositionExample();
    for (const afterPrepare of [undefined, h => h.int(fixture.record.prepared.address, 2, 1)]) {
        const h = harness();
        h.begin(fixture.record, null, fixture.record.display.cursor + Number(!afterPrepare), () => afterPrepare?.(h));
        assert.match(h.result().error, /display missed verified page start/);
    }
});

test('composition requires one complete current invocation with enabled empty-scratch prefix transitions', () => {
    for (const [label, mutate] of [
        ['nonempty scratch at first and later steps', pass => { pass.dispatch[0].scratch_prefix_hex = '23'; }],
        ['nonempty scratch at color/presentation step', pass => { pass.dispatch[3].scratch_prefix_hex = '22'; }],
        ['missing scratch at first body byte', pass => { delete pass.dispatch.at(-1).scratch_prefix_hex; }],
        ['missing scratch read', pass => { delete pass.dispatch[2].scratch_prefix_hex; }],
        ['disabled command', pass => { pass.dispatch[2].command_flag = 1; }],
        ['missing command read', pass => { delete pass.dispatch[2].command_flag; }],
        ['wrong parser frame', pass => { pass.dispatch[2].frame = pass.parser_base + 8; }],
        ['missing callback', pass => { pass.dispatch.splice(1, 1); }],
        ['reordered callbacks', pass => { [pass.dispatch[2].seq, pass.dispatch[3].seq] = [3, 2]; }],
        ['wrong saved command owner', pass => { pass.dispatch[2].parser_locals_hex = '00'.repeat(128); }],
        ['wrong entry owner', pass => { pass.entry_object = pass.binding.object + 8; }],
        ['wrong parser offset', pass => { pass.input_offset = 1; }],
        ['wrong parser mode', pass => { pass.mode = 2; }],
        ['unmatched wrapper', pass => { pass.wrappers[0].registers.r9 += 1; }],
        ['missing draw', pass => { pass.draws.pop(); }],
        ['wrong flush', pass => { pass.draws[0].route.flush_return_rva = 0x303ee6; }],
        ['in-flight pass', pass => { pass.exit = null; }],
    ]) {
        const { record, pass } = compositionExample('#E_0#M_A#B_0#1C');
        const h = harness();
        h.begin(record, null);
        const bad = structuredClone(pass);
        mutate(bad);
        const options = { ...compositionScratch, recordedPrefixOwner: label === 'wrong saved command owner' };
        if (options.recordedPrefixOwner) {
            const locals = Buffer.alloc(128);
            locals.writeBigUInt64LE(BigInt(pass.command_owner), 0x50);
            for (const step of bad.dispatch) step.parser_locals_hex ??= locals.toString('hex');
        }
        h.invoke(record, pass, undefined, compositionScratch);
        h.invoke(record, bad, undefined, options);
        h.finish();
        assert.ok(h.result().error, label);
        assert.deepEqual(h.result().runs, [], label);
        assert.equal(h.result().invisibleSpans, undefined, label);
    }
    for (const condition of ['split', 'cutoff', 'conflict', 'changed command', 'stale source', 'close', 'replacement', 'recovery']) {
        const { record, pass } = compositionExample();
        const h = harness();
        h.begin(record, null);
        const invoke = frame => h.invoke(record, frame, undefined, compositionScratch);
        if (condition === 'split') {
            invoke({ ...pass, wrappers: [], draws: [] });
            invoke({ ...pass, dispatch: pass.dispatch.slice(0, 1) });
        } else {
            invoke(pass);
        }
        if (condition === 'cutoff') {
            h.noise(125);
            invoke(pass);
        } else if (condition === 'conflict') {
            const moved = structuredClone(pass);
            for (const draw of moved.draws) draw.metrics.x_bits += 2;
            invoke(moved);
        } else if (condition === 'changed command') {
            h.int(pass.command_owner + 0x2452, 1, 1);
        } else if (condition === 'stale source') {
            h.int(record.prepared.address, 2, 1);
        } else if (condition === 'close') {
            h.dismiss(pass);
        } else if (condition === 'replacement') {
            h.begin(record, null);
        } else if (condition === 'recovery') {
            invoke({ ...pass, dispatch: pass.dispatch.slice(0, 1) });
            invoke(pass);
        }
        h.finish();
        const result = h.events.find(event => event.type === 'page-runs' && event.pageId === 1);
        assert.equal(result?.error === null, condition === 'recovery', condition);
    }
});

test('composition reconciles display and parser ownership and preserves OCR after prefix withholding', () => {
    const { record, pass } = compositionExample();
    for (const replaceOwner of [false, true]) {
        const h = harness(true);
        const initial = { ...pass, binding: { ...pass.binding, input_offset: 1 } };
        h.begin(record, initial);
        const next = structuredClone(pass);
        if (replaceOwner) {
            next.binding.object += 0x10000;
            next.exit_owner.object = next.binding.object;
        } else next.dispatch[0].scratch_prefix_hex = '31';
        h.invoke(record, next, undefined, compositionScratch);
        h.finish();
        assert.equal(h.events.filter(event => event.type === 'page-lookup-bound').length, 1);
        assert.equal(h.events.some(event => event.type === 'page-runs' && !event.error), false);
        if (replaceOwner) assert.equal(h.events.at(-1).reason, 'textbox-binding-changed');
        else {
            assert.match(h.result().error, /initial dispatch, owner or scratch/);
            for (const poll of h.intervals.values()) poll();
            assert.equal(h.events.some(event => event.type === 'page-invalidated'), false);
            h.dismiss(pass);
            assert.equal(h.events.at(-1).reason, 'native-close');
        }
    }
});

// Short session ID, displayed page, invocation, source-byte body start,
// retained capture scalars, measured cells. One joint #34 receipt per form.
const compositionReceipts = [
    ["b9b6c976", 239, 165423, 5, 2, 21], // exact-start unvoiced #1K#F
    ["fed2ed38", 5, 2351, 8, 5, 26], // exact-start unvoiced #1K#F#0T
    ["b9b6c976", 330, 226047, 6, 3, 21], // exact-start unvoiced #1P#1U
    ["b9b6c976", 254, 176243, 3, 0, 29], // exact-start unvoiced #1U
    ["b9b6c976", 196, 136794, 6, 3, 24], // exact-start unvoiced #2K#0T
    ["b9b6c976", 215, 149646, 6, 3, 6], // exact-start unvoiced #3K#2F
    ["b9b6c976", 263, 181394, 6, 3, 5], // exact-start unvoiced #4K#2F
    ["b9b6c976", 306, 210155, 5, 2, 34], // exact-start unvoiced #4K#F
    ["d04c2b9d", 4, 2830, 8, 6, 19], // exact-start unvoiced #K#0T#2F
    ["d04c2b9d", 17, 12351, 4, 2, 28], // exact-start unvoiced #K#F
    ["aa8c0e77", 125, 83865, 10, 5, 16], // exact-start voiced #3P#T
    ["b9b6c976", 150, 102276, 17, 0, 20], // exact-start voiced #E_2#M_2#B_0
    ["aa8c0e77", 100, 66406, 10, 3, 27], // exact-start voiced #K#1C
    ["b9b6c976", 318, 217763, 12, 5, 6], // exact-start voiced #K#F#0T
    ["b9b6c976", 132, 89065, 10, 5, 22], // exact-start voiced #T#1C
    ["b9b6c976", 331, 226649, 19, 10, 24], // separator unvoiced #E[1]#M[0]#B[0]#1U
    ["d04c2b9d", 5, 3702, 14, 0, 31], // separator unvoiced #E[1]#M_A#B_0
    ["b9b6c976", 310, 212972, 14, 0, 28], // separator unvoiced #E[3]#M_A#B_0
    ["b9b6c976", 180, 124630, 19, 5, 28], // separator unvoiced #E[5]#M_4#B_0#H[2]
    ["b9b6c976", 291, 199812, 14, 0, 31], // separator unvoiced #E[8]#M_A#B_0
    ["d04c2b9d", 15, 11173, 14, 5, 29], // separator unvoiced #E[A]#M_4#B_0
    ["b9b6c976", 384, 259857, 5, 0, 27], // separator unvoiced #E_0
    ["b9b6c976", 332, 227507, 18, 10, 30], // separator unvoiced #E_0#M[A]#B[0]#1U
    ["d04c2b9d", 13, 9600, 14, 5, 27], // separator unvoiced #E_0#M_0#B[3]
    ["b9b6c976", 271, 186263, 14, 5, 24], // separator unvoiced #E_0#M_0#B[7]
    ["aa8c0e77", 76, 50754, 16, 3, 11], // separator unvoiced #E_0#M_0#B_0#2C
    ["b9b6c976", 251, 173986, 14, 5, 27], // separator unvoiced #E_0#M_A#B[7]
    ["b9b6c976", 285, 196082, 13, 0, 28], // separator unvoiced #E_0#M_A#B_0
    ["b9b6c976", 334, 228791, 18, 10, 36], // separator unvoiced #E_2#M[0]#B[3]#1U
    ["b9b6c976", 194, 135393, 14, 5, 29], // separator unvoiced #E_2#M_2#B[7]
    ["b9b6c976", 255, 177056, 17, 5, 28], // separator unvoiced #E_8#M[A]#B_0#1U
    ["b9b6c976", 184, 127742, 14, 5, 23], // separator unvoiced #E_8#M_0#B[3]
    ["d04c2b9d", 10, 7943, 14, 5, 31], // separator unvoiced #E_8#M_A#B[3]
    ["b9b6c976", 204, 142454, 13, 0, 28], // separator unvoiced #E_8#M_A#B_0
    ["aa8c0e77", 48, 31734, 24, 5, 28], // separator voiced #E[9]#M_0#B_0#H[0]
    ["aa8c0e77", 98, 64815, 19, 0, 25], // separator voiced #E[9]#M_A#B_0
    ["aa8c0e77", 123, 82318, 19, 5, 30], // separator voiced #E[A]#M_0#B_0
    ["aa8c0e77", 96, 63271, 21, 3, 20], // separator voiced #E_0#M_0#B_0#1C
    ["aa8c0e77", 94, 61799, 18, 0, 24], // separator voiced #E_0#M_A#B_0
    ["b9b6c976", 92, 60822, 21, 3, 32], // separator voiced #E_0#M_A#B_0#1C
    ["b9b6c976", 134, 90525, 18, 0, 23], // separator voiced #E_2#M_A#B_0
    ["aa8c0e77", 21, 13598, 19, 5, 28], // separator voiced #E_8#M_0#B[7]
    ["aa8c0e77", 61, 41258, 19, 5, 29], // separator voiced #E_8#M_2#B[3]
    ["735dc264", 3, 2030, 19, 5, 21], // separator voiced #E_8#M_2#B[7]
    ["b9b6c976", 46, 30670, 24, 10, 23], // separator voiced #E_8#M_2#B[7]#H[2]
    ["aa8c0e77", 104, 69342, 18, 0, 23], // separator voiced #E_8#M_A#B_0
    ["fed2ed38", 13, 7751, 24, 5, 28], // separator voiced #e[4]#E[5]#M_0#B_0

    // #41 retains nine joint occurrences of six additional exact popup forms.
    ["aa8c0e77", 22, 14451, 6, 3, 19], // #4K#4S
    ["aa8c0e77", 75, 50337, 6, 6, 22], // #0T#2C
    ["aa8c0e77", 79, 52355, 2, 2, 4], // #T
    ["b9b6c976", 22, 14969, 6, 3, 19], // #4K#4S
    ["b9b6c976", 75, 50680, 6, 6, 22], // #0T#2C
    ["b9b6c976", 79, 52718, 2, 2, 4], // #T
    ["b9b6c976", 166, 115706, 11, 3, 4], // voice + #4S#0T
    ["b9b6c976", 212, 147817, 3, 3, 4], // #0T
    ["b9b6c976", 279, 191719, 5, 2, 4], // #4S#T
];

function readCompositionArchive() {
    const records = new Map();
    for (const name of fs.readdirSync(store).filter(name => name.endsWith('.json.gz'))) {
        const packet = JSON.parse(gunzipSync(fs.readFileSync(path.join(store, name))));
        const record = packet.native;
        const id = `${packet.session.session_id.slice(0, 8)}:${record.page_id}`;
        assert.ok(!records.has(id), id);
        records.set(id, record);
    }
    return records;
}

function preparedCapture(record, popup = true) {
    const bytes = Buffer.concat([Buffer.from(record.prepared.hex, 'hex'), Buffer.from([0])]);
    return decodePages(pointer(bytes), false, null, popup).at(-1);
}

function replayCompositionPasses(record, passes) {
    const initial = record.invocations.find(invocation => invocation.entry.seq === record.display.invocation_seq);
    const h = harness();
    h.begin(record, initial);
    assert.equal(h.events.find(event => event.type === 'dialogue').text, record.capture_text);
    for (const pass of passes) {
        h.invoke(record, pass, undefined, { recordedPrefixOwner: true, recordedPrefixScratch: true });
    }
    h.finish();
    return h;
}

test('joint #35 and #41 composition receipts through source, production hooks and host', {
    skip: !store || !hostPython,
}, t => {
    const records = readCompositionArchive();
    let admitted = 0, compositions = 0;
    for (const record of records.values()) {
        // Freeze the historical #35/#41 inventory, then check that enabling
        // the new popup-only groups keeps every previously admitted plan.
        const decoded = preparedCapture(record, false);
        const popup = preparedCapture(record);
        assert.equal(popup.text, record.capture_text);
        if (decoded.ordinary || decoded.preparedEntry) assert.ok(popup.ordinary || popup.preparedEntry);
        if (decoded.preparedEntry) assert.deepEqual(popup.preparedEntry.presentation, decoded.preparedEntry.presentation);
        assert.equal(decoded.text, record.capture_text);
        admitted += Number(Boolean(decoded.ordinary || decoded.preparedEntry));
        compositions += Number(decoded.preparedEntry?.presentation?.family === 'prefix-composition');
    }
    // decodePages runs before the separate #40 system preparation gate.
    assert.deepEqual([records.size, admitted, compositions], [492, 456, 128]);
    const expectedForms = Object.entries(prefixCompositions).filter(([group]) => !group.startsWith('popup:'))
        .flatMap(([group, forms]) => forms.map(form => `${group}:${form}`));
    const replays = [];
    const testedForms = [];
    for (const [session, page, seq, bodyStart, prefixLength, cells] of compositionReceipts) {
        const receipt = `${session}:${page}`;
        const record = records.get(receipt);
        const { preparedEntry: entry } = preparedCapture(record);
        const { presentation, measuredBody, voiceEntry } = entry;
        assert.equal(presentation.family, 'prefix-composition', receipt);
        assert.equal(measuredBody.start, bodyStart, receipt);
        assert.equal(measuredBody.capturePrefix, prefixLength, receipt);
        testedForms.push(`${presentation.entry}:${voiceEntry ? 'voiced' : 'unvoiced'}:${presentation.prefix}`);
        const pass = record.invocations.find(invocation => invocation.entry.seq === seq);
        assert.ok(record.display.seq < seq && pass.nested_under === null && pass.exit, receipt);
        assert.deepEqual([pass.dropped, pass.errors, pass.wrapper_visits, pass.draw_visits],
            [0, 0, pass.wrappers.length, pass.draws.length], receipt);
        const offsets = [0, ...measuredBody.dispatchOffsets];
        assert.deepEqual(pass.dispatch.slice(0, offsets.length).map(event => event.offset), offsets, receipt);
        const h = replayCompositionPasses(record, [pass]);
        const result = h.result();
        assert.equal(result?.error, null, `${receipt}/${seq}: ${JSON.stringify(h.events.map(e => e.error ?? e.reason ?? e.type))}`);
        assert.equal(result.dismissalBound, true, receipt);
        assert.equal(result.measuredAdvances, true, receipt);
        assert.deepEqual(result.presentation, presentation, receipt);
        if (presentation.prefix.includes('#4S')) {
            assert.ok(result.runs.every(run => run.height === 48), receipt);
        }
        h.dismiss(pass);
        replays.push({ receipt, events: h.events, cells, prefixLength, capture: record.capture_text });
    }
    const splitForms = splitPopups.map(([voiced, prefix]) => `exact-start:${voiced ? 'voiced' : 'unvoiced'}:${prefix}`);
    assert.deepEqual([...new Set(testedForms), ...splitForms].sort(), expectedForms.sort());
    const host = hostPositions(replays.flatMap(({ events }, i) => events.map(e => ({ ...e, pageId: i + 1 }))));
    const sampled = host.filter(event => event.state === 'sampled');
    assert.equal(sampled.length, replays.length);
    for (const [i, { receipt, cells, prefixLength, capture }] of replays.entries()) {
        const position = sampled[i];
        assert.equal(position.text, capture, receipt);
        assert.equal(position.lookup_text, capture.slice(prefixLength), receipt);
        assert.equal(position.presentation.capture_prefix, prefixLength, receipt);
        const expected = Array.from(capture).flatMap((char, index) => char === '\n' || index < prefixLength ? [] : [index]);
        assert.equal(expected.length, cells, receipt);
        assert.deepEqual(position.cells.map(cell => cell.char_index), expected, receipt);
        assert.equal(position.lookup_indices?.[0] ?? 0, prefixLength, receipt);
        assert.equal(host.find(event => event.page_id === i + 1 && event.state === 'invalidated')?.reason, 'native-close');
        if (receipt === 'b9b6c976:46') {
            assert.deepEqual(expected, [...Array.from({ length: 11 }, (_, j) => j + 10), ...Array.from({ length: 12 }, (_, j) => j + 22)]);
            assert.equal(position.lookup_indices[11], 21);
        }
    }
    t.diagnostic(`${records.size} unchanged captures, ${admitted} before system preparation including ${compositions} compositions; ` +
        `${replays.length} selected joint passes emitted bound runs and host cells (${replays.reduce((sum, row) => sum + row.cells, 0)} cells)`);
});

test('#41 split popup receipts never combine prefix and rows across invocations', { skip: !store }, t => {
    const records = readCompositionArchive();
    for (const [voiced, prefix, retained, receipts] of splitPopups) {
        for (const [session, page, noDrawSeq, terminalSeq] of receipts) {
            const receipt = `${session}:${page}`;
            const record = records.get(receipt);
            const { preparedEntry: entry } = preparedCapture(record);
            assert.equal(entry.presentation.prefix, prefix, receipt);
            assert.equal(entry.voiceEntry, voiced ? 'exact-start' : undefined, receipt);
            assert.equal(entry.measuredBody.capturePrefix, retained.length, receipt);
            const offsets = [0, ...entry.measuredBody.dispatchOffsets];
            const before = record.invocations.find(p => p.entry.seq === noDrawSeq);
            const terminal = record.invocations.find(p => p.entry.seq === terminalSeq);
            assert.equal(before.draw_visits, 0, receipt);
            const steps = before.dispatch.slice(0, offsets.length);
            assert.deepEqual(steps.map(e => e.offset), offsets, receipt);
            assert.ok(steps.every(e => e.scratch_prefix_hex.startsWith('00')), receipt);
            assert.ok(steps.every(e => prefix === '#3C#1P' ? e.command_flag == null : e.command_flag === 0), receipt);
            assert.equal(terminal.result, 'terminal-body-draw', receipt);
            assert.deepEqual(terminal.dispatch.map(e => e.offset), [0], receipt);
            const h = replayCompositionPasses(record, [before, terminal]);
            assert.ok(h.result().error, receipt);
            assert.deepEqual(h.result().runs, [], receipt);
            assert.equal(h.result().invisibleSpans, undefined, receipt);
            t.diagnostic(`${receipt} ${noDrawSeq}/${terminalSeq}: ${h.result().error}`);
        }
    }
});

test('retained split, missing, capped, unfinished, alternate-owner and long-operand controls withhold geometry', {
    skip: !store,
}, t => {
    const records = readCompositionArchive();
    for (const [receipt, ids, admitted] of [
        ['b9b6c976:95', [63203], true], ['b9b6c976:371', [252433], false],
        ['b9b6c976:336', [229911], false], ['b9b6c976:165', [115147], false],
        ['b9b6c976:178', [123467, 123712, 123721], true],
    ]) {
        const record = records.get(receipt);
        const passes = ids.map(seq => record.invocations.find(p => p.entry.seq === seq));
        assert.ok(passes.every(Boolean), receipt);
        assert.equal(Boolean(preparedCapture(record).preparedEntry), admitted, receipt);
        if (receipt.endsWith(':95')) assert.ok(passes[0].draw_visits > passes[0].draws.length);
        if (receipt.endsWith(':371')) assert.ok(!passes[0].exit);
        const h = replayCompositionPasses(record, passes);
        assert.ok(h.result().error, receipt);
        assert.deepEqual(h.result().runs, [], receipt);
        assert.equal(h.result().invisibleSpans, undefined, receipt);
        t.diagnostic(`${receipt}: ${h.result().error}`);
    }
});

const systemPlan = { family: "system-color", entry: "exact-start" };

function parserLocals(command, manager) {
    const locals = Buffer.alloc(128);
    locals.writeBigUInt64LE(BigInt(command), 0x50);
    locals.writeBigUInt64LE(BigInt(manager), 0x60);
    return locals.toString("hex");
}

function systemExample() {
    const { record, pass } = example("\x0b", [0, 1]);
    const manager = 0x400000;
    const owner = { ...pass.binding, object: manager + 0x42870, manager, vtable: at(0x7f7e90) };
    const locals = parserLocals(pass.command_owner, manager);
    Object.assign(record, { system: true, preparation: { source: pass.source, manager, site_rva: systemPrepare } });
    record.display.manager = manager;
    Object.assign(pass, { system: true, entry_owner: owner, binding: owner, exit_owner: { ...owner } });
    for (const dispatch of pass.dispatch) {
        Object.assign(dispatch, { owner: { ...owner }, saved_owner: owner.object,
            parser_locals_hex: locals, scratch_prefix_hex: "00" });
    }
    pass.wrappers.forEach(w => { w.seq *= 2; });
    pass.draws = pass.draws.flatMap(d => [
        { seq: d.seq * 2 - 1, registers: d.registers, native_callers: false, rejectOuter: true },
        { ...d, seq: d.seq * 2, parser_locals_hex: locals },
    ]);
    return { record, pass };
}

// Model VM registers and loaded-resource provenance with the same operand
// at two different PCs. These fields are absent from the #37 receipts.
function modelScript(h, source, operand, opcode, pc = 0x40) {
    const prefix = opcode === 0x24 ? 7 : 3;
    const script = source - pc - prefix;
    const scriptVM = 0x700000, loader = 0x710000;
    const data = Buffer.alloc(0x240);
    data.writeUInt32LE(32, 0);
    data.writeUInt32LE(32, 24);
    data.writeUInt32LE(0xabcdef00, 28);
    for (const offset of [0x40, 0x140]) {
        data.set([opcode, 0xff, 0xff], offset);
        data.set(operand, offset + prefix);
    }
    h.write(script, data);
    h.int(script - 0x28, at(0x80d2e0));
    h.int(script - 0x20, 0x2c2, 4);
    h.int(script - 0x10, data.length + 1);
    h.int(script - 8, script - 0x38);
    h.int(scriptVM + 0x68, loader);
    h.int(scriptVM + 0x70, script);
    h.int(scriptVM + 0x78, pc, 4);
    h.int(scriptVM + 0x84, opcode, 1);
    h.int(loader + 0x6b8, script);
    h.int(loader + 0x6c0, script);
    const evidence = { pc, opcode, size: data.length, sha256: createHash("sha256").update(data).digest("hex"),
        start: 0, end: operand.length - 1, boundary: 2 };
    return { script, scriptVM, loader, evidence };
}

function modelSystemScript(h, record, pass, pc = 0x40) {
    const source = number(record.preparation.source);
    const operand = Buffer.concat([record.sourceHead ?? Buffer.alloc(0),
        Buffer.from(record.prepared.hex, "hex"), Buffer.from([0])]);
    const model = modelScript(h, source, operand, 0x22, pc);
    h.textbox(pass.entry_owner);
    record.preparation.execution = { rbp: model.scriptVM, r15: model.script + pc, rsi: source + operand.length };
    model.evidence.start = record.sourceHead?.length ?? 0;
    return model;
}

function identityUpdates(h) {
    return h.events.filter(e => e.type === "script-identity").map(e => [e.pageId, e.scriptEvidence]);
}

function sampledPage(h, pageId = 1) {
    return h.events.find(e => e.type === "page-runs" && e.pageId === pageId && e.error === null);
}

const readingForms = {
    "separator-color": "\x03\x0b𠮷字\x01次\x02",
    "separator-1C": "\x03#1C𠮷字\x01次\x02",
    "inline-color": "\x0c𠮷字#1C次\x01#3C後#1C日\x06\x02",
    "trailing-color": "\x0b𠮷字\x06\x02",
};

// Model the VM, loader, typed window and explicit input arguments missing
// from #36. The update caller's saved RBX is not a guarded drawing owner.
function readingExample(form, { bytes = Buffer.from(readingForms[form]), first, ocr = true, pc, captureOnly } = {}) {
    const h = harness(ocr, 100n, captureOnly);
    const { record, pass: prior } = systemExample();
    const continuation = form.startsWith("separator");
    const head = continuation ? first ?? Buffer.from(record.prepared.hex, "hex") : Buffer.alloc(0);
    const offset = head.length;
    const id = continuation ? 2 : 1;
    const owner = { ...prior.binding, input_offset: offset };
    const address = owner.source + offset, frame = 0x380800;
    const pass = { ...prior, entry_owner: owner, binding: owner, exit_owner: { ...owner },
        input_offset: offset, effective_source: address, input_pointer: owner.object + 0x7c8,
        traversal: 0, owner_argument: owner.object, wrappers: [], draws: [], dispatch: [] };
    function dispatches(bytes, cursor, slot) {
        const dispatch = [];
        for (let i = 0; i < bytes.length;) {
            dispatch.push({ ...prior.dispatch[0], seq: i, cursor: cursor + i, owner: { ...slot } });
            const text = bytes.toString("utf8", i);
            i += bytes[i] === 0x11 ? 5 : bytes[i] === 0x10 ? 3 : /^#(?:[0-9]+[CW]|T)/.exec(text)?.[0].length ??
                Buffer.byteLength(String.fromCodePoint(text.codePointAt(0)));
        }
        return dispatch;
    }
    pass.dispatch = dispatches(bytes, address, owner);
    record.prepared.hex = Buffer.concat([head, bytes]).toString("hex");
    const { evidence, script } = modelSystemScript(h, record, prior, pc);
    evidence.start = offset + Number(continuation);
    function setup(slot = owner) {
        h.textbox(slot);
        h.int(frame - 0x20, owner.manager);
        h.int(frame + 0x488, at(0x30182a));
        h.int(frame + 0x558, 3, 4);
        h.int(frame + 0x4f8, 0, 1);
        h.int(frame + 0x4b0, owner.source);
        h.int(frame + 0x510, pass.input_pointer);
        h.int(frame + 0x528, owner.object);
    }
    function predecessor() {
        if (head[0] === 7) {
            h.begin(record, null, owner.source, () => setup(prior.binding));
            h.invoke(record, { ...prior, input_pointer: pass.input_pointer, traversal: 0, owner_argument: owner.object,
                dispatch: dispatches(head, owner.source, prior.binding), wrappers: [], draws: [] });
            return;
        }
        h.begin(record, null);
        h.invoke(record, { ...prior, wrappers: [], draws: [] });
        h.finish();
    }
    const display = (delta = 0) => h.display({ thread_id: 1, parser_base: frame }, address + Number(continuation) + delta);
    function begin(change = () => {}) {
        if (continuation) {
            predecessor();
            setup();
            change();
            display();
            if (h.timers.size) h.tick();
        } else {
            h.begin(record, null, address, () => { setup(); change(); });
        }
    }
    const bound = () => h.events.filter(e => e.pageId === id && e.type === "page-lookup-bound");
    const updates = () => identityUpdates(h).filter(([pageId]) => pageId === id);
    return { h, record, pass, prior, id, frame, owner, evidence, script, address,
        setup, predecessor, display, begin, bound, updates };
}

function itemSource(ids) {
    return Buffer.concat([...ids.flatMap((id, i) => [
        Buffer.from([...(i ? [1] : []), 0x0c, 0x10, id & 255, id >> 8, 7]), Buffer.from("次"),
    ]), Buffer.from([6, 2])]);
}

// Model the primary item slots and tagged name pointers. The source contains
// only the u16 operands and literals. Equal names must remain distinct runs.
function itemExample(ids = [0], options = {}) {
    const f = readingExample("item-notice", { bytes: itemSource(ids), ...options });
    const { h, pass, prior, address, frame, owner } = f;
    const app = pass.command_owner, table = 0x800000, first = 0x810000, names = 0x820000;
    const selection = owner.manager + 0x5a6c0;
    const entries = [0, 0x01d3, 0x021f, 0x1001, 4999];
    h.int(at(0xc3d290), app);
    h.int(app + 0x1ce8, owner.manager);
    h.int(app + 0x2452, 0, 1);
    h.int(app + 0x20d920, table);
    h.int(table, at(0x7fdbf8));
    h.int(table + 0x38, entries.length, 4);
    h.int(table + 0x40, first);
    h.int(selection, 0, 2);
    h.int(frame - 0x30, app);
    for (const [i, id] of entries.entries()) {
        const entry = first + 0xd0 * i, name = names + 0x200 * i;
        h.int(table + 0x58 + id * 8, entry);
        h.int(entry + 0x18, id, 2);
        h.int(entry + 0x28, name + (i % 2));
        h.write(name, Buffer.from(id === 4999 ? "花\0" : "𠮷字\0"));
    }
    for (let row = 0; row < ids.length; row++) {
        const start = 9 * row;
        const last = row === ids.length - 1;
        for (const suffix of [false, true]) {
            const seq = start + (suffix ? last ? 9 : 8 : 1);
            pass.wrappers.push({ ...prior.wrappers[0], seq: seq + 0.1 });
            const d = structuredClone(prior.draws[suffix ? 3 : 1]);
            d.seq = seq + 0.2;
            d.route.saved_cursor = address + start + (suffix ? last ? 10 : 9 : 4);
            d.route.flush_return_rva = suffix ? last ? 0x301fc2 : 0x3021df : 0x302606;
            d.metrics.x_bits = suffix ? 0x44304000 : 0x44200000; // 640 + 31 + 34
            d.metrics.y_bits = 0x44600000 + row * 0xc0000;
            pass.draws.push(d);
        }
    }
    const dialogues = () => h.events.filter(e => e.type === "dialogue");
    return { ...f, app, table, first, names, selection, dialogues };
}

test("#67 whole u16 items, repeated names and authored suffixes preserve the exact script span", () => {
    for (const ids of [[0x01d3], [0x021f, 0], [0, 0x1001, 0x270e]]) {
        const { h, record, pass, begin, dialogues, bound, updates, evidence, owner } = itemExample(ids);
        begin();
        const [capture] = dialogues();
        assert.equal(capture?.text, ids.map(() => "𠮷字次").join("\n"));
        assert.deepEqual(capture.nativePlan, { family: "system-notice", form: "item-notice", splits: ids.map(() => 2) });
        assert.equal(capture.scriptEvidence.status, "awaiting-textbox");
        h.invoke(record, pass, () => {
            assert.deepEqual(bound(), []);
            assert.deepEqual(updates(), []);
        });
        h.finish();
        assert.equal(dialogues().length, 1);
        assert.deepEqual(bound().map(e => e.systemReading), ["item-notice"]);
        assert.deepEqual(updates(), [[1, evidence]]);
        assert.equal(evidence.end, itemSource(ids).length);
        const sampled = sampledPage(h);
        assert.deepEqual(sampled?.presentation, capture.nativePlan);
        assert.deepEqual(sampled.runs.map(r => r.text), ids.flatMap(() => ["𠮷字", "次"]));
        assert.equal(sampled.measuredAdvances, true);
        h.systemWrite("close", owner.object, 5);
        assert.equal(h.events.at(-1).reason, "native-close");
        assert.equal(h.intervals.size, 0);
    }
});

test("#67 measured name and literal cells select the captured scalar on either side of every join",
    { skip: !hostPython }, () => {
    const { h, record, pass, begin, owner } = itemExample([0x01d3, 0x021f, 0]);
    begin();
    h.invoke(record, pass);
    h.finish();
    h.systemWrite("close", owner.object, 5);
    const [pending, sampled, retired] = hostPositions(h.events);
    assert.equal(sampled.lookup_text, "𠮷字次\n𠮷字次\n𠮷字次");
    assert.deepEqual(sampled.cells.map(cell => cell.char_index), [0, 1, 2, 4, 5, 6, 8, 9, 10]);
    const state = new OverlayState({ fullClient: true, lookup: true });
    const lookup = new LookupState();
    state.backend({ type: "session-start", session_id: pending.session_id, pid: 123 });
    state.viewport({ pid: 123, revision: state.revision, epoch: 1, epoch_ns: "99",
        State: "fullscreen-window", Width: 1920, Height: 1080, X: 0, Y: 0 });
    state.backend(pending);
    state.backend(sampled);
    lookup.setPage(state.lookupPage());
    for (const row of [0, 1, 2]) {
        for (const [x, column] of [[640, 0], [704, 1], [705, 2]]) {
            lookup.input({ lookupInput: lookup.gate, shift: true, keys: [],
                pointer: [x, 897 + row * 48], pointerActive: true });
            assert.equal(lookup.selection()?.box.index, 4 * row + column);
        }
        if (row < 2) {
            lookup.input({ lookupInput: lookup.gate, shift: true, keys: ["right"] });
            assert.equal(lookup.selection()?.box.index, 4 * row + 4);
        }
    }
    state.backend(retired);
    lookup.setPage(state.lookupPage());
    assert.equal(lookup.selection(), null);
});

test("#67 console and positioned display resolve the selection on entry, independently of resource identity", () => {
    for (const captureOnly of [true, false]) {
        const { h, record, owner, frame, selection, dialogues, begin, setup, display } =
            itemExample([0x270e], { captureOnly });
        record.preparation.execution.r15++; // No qualified resource.
        begin(() => h.int(frame + 0x4f8, 1, 1));
        assert.deepEqual(dialogues(), []); // Traversal is provisional.
        setup();
        h.int(selection, 4999, 2);
        display();
        display();
        assert.equal(dialogues()[0].scriptEvidence.status, "execution-conflict");
        for (let i = 0; i < 2; i++) begin(() => h.int(selection, 0, 2));
        assert.deepEqual(dialogues().map(e => [e.pageId, e.text]), [[1, "花次"], [2, "𠮷字次"], [3, "𠮷字次"]]);
        if (!captureOnly) {
            h.systemWrite("reset", owner.object, 0);
            assert.equal(h.events.at(-1).reason, "native-reset");
        }
        assert.equal(h.intervals.size, 0);
    }
});

test("#67 malformed or unsupported sources cannot emit a partial notice or bogus page", () => {
    const row = itemSource([0]).subarray(0, -2);
    for (const bytes of [
        [12, 16], [12, 16, 0], [12, 16, 2, 0, 7, 6, 2], [12, 16, 0, 0, 7, 0xff, 6, 2],
        [...row, 2], [...row, 6], [...row, 6, 2, 3, 65, 2], [...row, 1, 65, 6, 2],
        [...row, 7, 65, 6, 2], [...row, 16, 1, 0, 6, 2], [...row, 35, 6, 2],
        [65, 16, 0, 0, 7, 66, 2], [65, 2, ...row, 6, 2], itemSource([0, 0, 0, 0]),
    ]) {
        const { h, begin, dialogues } = itemExample([0], { bytes: Buffer.from(bytes) });
        begin();
        assert.deepEqual(dialogues(), []);
        assert.equal(h.events.at(-1).type, "decode-error");
    }
    const f = itemExample();
    f.record.preparation.execution.rsi--;
    f.begin();
    assert.deepEqual(f.dialogues(), []);
    const popup = itemExample();
    popup.record.system = false;
    popup.record.preparation.site_rva = popupPrepare;
    popup.begin();
    assert.deepEqual(popup.dialogues(), []);
});

test("#67 unverified names, IDs and display states withhold the whole notice", () => {
    for (const [label, change] of [
        ["wrong manager", ({ record }) => record.display.manager = 0],
        ["wrong command owner", ({ h, frame }) => h.int(frame - 0x30, 0)],
        ["disabled command", ({ h, app }) => h.int(app + 0x2452, 1, 1)],
        ["source changed", ({ h, address }) => h.int(address + 2, 1, 1)],
        ["table type", ({ h, table }) => h.int(table, 0)],
        ["unreadable slot", ({ h, selection }) => h.int(selection, 9, 2)],
        ["out of range", ({ h, selection }) => h.int(selection, 5000, 2)],
        ["reset sentinel", ({ h, selection }) => h.int(selection, 0x270f, 2)],
        ["empty slot", ({ h, table }) => h.int(table + 0x58, 0)],
        ["not in array", ({ h, table, first }) => h.int(table + 0x40, first + 1)],
        ["wrong key", ({ h, first }) => h.int(first + 0x18, 1, 2)],
        ["null name", ({ h, first }) => h.int(first + 0x28, 1)],
        ["empty name", ({ h, names }) => h.int(names, 0, 1)],
        ["invalid name", ({ h, names }) => h.write(names, [0xd3, 0])],
        ["name control", ({ h, names }) => h.write(names, [65, 1, 66, 0])],
        ["truncated name", ({ h, names }) => h.write(names, Buffer.alloc(255, 65))],
    ]) {
        const f = itemExample([0x01d3, 0x270e]);
        f.begin(() => change(f));
        f.display();
        assert.deepEqual(f.dialogues(), [], label);
        assert.equal(f.h.intervals.size, 0, label);
        assert.equal(f.h.events.at(-1).type, "decode-error", label);
    }
});

test("#67 item evidence cannot be joined across passes or substituted with an ordinary color flush", () => {
    for (const [label, change, reading] of [
        ["operand cursor", p => p.dispatch[2].cursor--, false],
        ["no terminal", p => p.dispatch.pop(), false],
        ["no 07", p => p.dispatch.splice(2, 1), false],
        ["missing owner", p => p.exit_object = 0, false],
        ["not generated", p => p.draws[0].route.flush_return_rva = 0x30274b, true],
        ["wrong suffix", p => p.draws[1].route.flush_return_rva = 0x302606, true],
        ["saved cursor", p => p.draws[0].route.saved_cursor--, true],
        ["wrong glyph", p => p.draws[2].glyphs[0].key++, true],
        ["stale scratch", p => p.dispatch[6].scratch_prefix_hex = "31", true],
        ["conflicting name", p => p.draws[0].scratch.hex = Buffer.from("𠮷名").toString("hex"), false],
    ]) {
        const { h, record, pass, begin, bound, updates } = itemExample([0, 0]);
        change(pass);
        begin();
        h.invoke(record, pass);
        h.finish();
        assert.equal(sampledPage(h), undefined, label);
        assert.equal(bound().length, Number(reading), label);
        assert.equal(updates().length, Number(reading), label);
    }
    const { h, record, pass, begin, bound } = itemExample();
    begin();
    h.invoke(record, { ...pass, draws: pass.draws.slice(0, 1) });
    h.invoke(record, { ...pass, draws: pass.draws.slice(1) });
    h.tick();
    assert.equal(bound().length, 1);
    assert.equal(sampledPage(h), undefined);
    h.tick();
    h.invoke(record, pass);
    h.finish();
    assert.equal(sampledPage(h)?.runs.length, 2);
});

test("#67 a changed name or selected slot retires pending and published evidence", () => {
    for (const when of ["dispatch", "publication", "redraw", "poll"]) {
        const { h, record, pass, begin, bound, updates, names, selection, display } = itemExample([0x270e]);
        begin();
        if (when === "dispatch") pass.dispatch[2].beforeDispatch = () => h.int(selection, 0x01d3, 2); // Same name.
        h.invoke(record, pass);
        if (when === "publication") h.write(names, Buffer.from("𠮷名\0"));
        h.finish();
        const published = when === "redraw" || when === "poll";
        assert.equal(Boolean(sampledPage(h)), published, when);
        assert.equal(bound().length, Number(when !== "dispatch"), when);
        assert.equal(updates().length, Number(when !== "dispatch"), when);
        if (published) {
            h.int(selection, 4999, 2);
            if (when === "redraw") display();
            else for (const check of h.intervals.values()) check();
        }
        h.int(selection, 0, 2);
        display();
        assert.equal(h.events.at(-1).reason, "textbox-binding-lost", when);
        assert.equal(h.intervals.size, 0);
        assert.equal(h.timers.size, 0);
    }
});

test("#42 four guarded system entries support late identity and OCR without any geometry", () => {
    for (const form of Object.keys(readingForms)) for (const ocr of [false, true]) {
        const { h, record, pass, evidence, id, begin, bound, updates } = readingExample(form, { ocr });
        begin();
        const capture = h.events.find(e => e.pageId === id && e.type === "dialogue");
        assert.equal(capture?.systemReading, form);
        const optionalDraw = form === "trailing-color";
        assert.deepEqual(capture.nativePlan, optionalDraw ? { family: "system-notice", form } : undefined);
        assert.equal(capture.scriptEvidence.status, "awaiting-textbox");
        assert.equal(h.callbacks.has(at(wrapper)), optionalDraw);
        assert.equal(h.callbacks.has(at(draw)), optionalDraw);
        const unbound = () => { assert.deepEqual(bound(), []); assert.deepEqual(updates(), []); };
        unbound();
        h.invoke(record, pass, unbound);
        h.finish();
        assert.deepEqual(updates(), [[id, evidence]], form);
        assert.deepEqual(bound().map(e => e.systemReading), ocr ? [form] : []);
        assert.equal(sampledPage(h, id), undefined);
        assert.equal(h.result().dismissalBound, true);
        assert.ok(!h.callbacks.has(at(parser)));
        h.systemWrite("close", pass.binding.object, 5);
        assert.equal(h.events.at(-1).reason, "native-close");
        assert.equal(h.intervals.size, 0);
    }
});

const noticeForms = {
    "quest-notice": "\x0c𠮷字\x07次\x06\x02",
    "voiced-notice": "\x07\x11\x01\x02\0\0#T#8C#800W𠮷字\x01次\x02",
    "separator-voiced-notice": "\x03\x11\x03\x04\0\0#8C#800W𠮷字\x01次\x02",
    "trailing-color": readingForms["trailing-color"],
    "paired-colors": "\x0b日#3C町#1C野\x01本#3C森#1C川\x01次\x02",
};

function noticeExample(form, options = {}) {
    const bytes = Buffer.from(noticeForms[form]);
    const f = readingExample(form, { first: Buffer.from(noticeForms["voiced-notice"]), bytes, ...options });
    const { pass, prior, address } = f;
    if (form !== "paired-colors") {
        const quest = form === "quest-notice";
        const after = form === "trailing-color" ? [bytes.length] : [bytes.indexOf(quest ? 7 : 1, 7) + 1, bytes.length];
        // Model the two flushes in their own dispatch intervals.
        for (const [i, end] of after.entries()) {
            const seq = end - 1;
            pass.wrappers.push({ ...prior.wrappers[i], seq: seq + 0.1 });
            const d = structuredClone(prior.draws[2 * i + 1]);
            d.seq = seq + 0.2;
            d.route.saved_cursor = address + end;
            d.route.flush_return_rva = end === bytes.length ? 0x301fc2 : quest ? 0x30274b : 0x3021df;
            if (quest && i) {
                d.metrics.y_bits = prior.draws[1].metrics.y_bits;
                d.metrics.x_bits = 0x44304000; // 640 + 31 + 34
            }
            pass.draws.push(d);
        }
    }
    return f;
}

test("#66 guarded notices publish only complete measured runs and use the executed duplicate PC", () => {
    for (const [form, source] of Object.entries(noticeForms)) for (const pc of [0x40, 0x140]) {
        const { h, record, pass, id, evidence, begin, bound, updates } = noticeExample(form, { pc, ocr: pc === 0x40 });
        begin();
        const capture = h.events.find(e => e.type === "dialogue" && e.pageId === id);
        assert.equal(capture?.systemReading, form);
        assert.equal(capture.text, preparedCapture({ prepared: { hex: Buffer.from(source).toString("hex") } }).text);
        assert.equal(capture.scriptEvidence.status, "awaiting-textbox");
        h.invoke(record, pass, () => {
            assert.deepEqual(bound(), []);
            assert.deepEqual(updates(), []);
        });
        h.finish();
        assert.deepEqual(updates(), [[id, evidence]]);
        assert.deepEqual(bound().map(e => e.systemReading), pc === 0x40 ? [form] : []);
        const result = sampledPage(h, id);
        if (form === "paired-colors") {
            assert.equal(result, undefined);
            assert.equal(h.result().dismissalBound, true);
        } else {
            assert.deepEqual(result?.presentation, capture.nativePlan);
            assert.equal(result.measuredAdvances, true);
            assert.equal(result.dismissalBound, true);
            assert.deepEqual(result.runs.map(run => run.text), form === "trailing-color" ? ["𠮷字"] : ["𠮷字", "次"]);
            if (form === "quest-notice") assert.equal(result.presentation.split, 2);
        }
        h.systemWrite("close", pass.binding.object, 5);
        assert.equal(h.events.at(-1).reason, "native-close");
        assert.equal(h.intervals.size, 0);
    }
});

test("#66 a partial reveal can bind early but needs a fresh complete pass for positions", () => {
    const { h, record, pass, begin, bound, updates } = noticeExample("voiced-notice");
    begin();
    h.invoke(record, { ...pass, wrappers: [], draws: [] });
    assert.equal(bound().length, 1);
    assert.equal(updates().length, 1);
    h.invoke(record, { ...pass, dispatch: pass.dispatch.slice(0, 1) }); // terminal draws in a different pass
    h.tick();
    assert.equal(sampledPage(h), undefined);
    h.tick();
    h.invoke(record, { ...pass, draws: pass.draws.slice(0, 1) });
    h.tick();
    assert.equal(sampledPage(h), undefined);
    h.tick();
    h.invoke(record, pass);
    h.finish();
    assert.equal(sampledPage(h)?.runs.length, 2);
    assert.equal(bound().length, 1);
    assert.equal(updates().length, 1);
});

test("#66 draw failures do not substitute for or suppress guarded quest reading", () => {
    for (const [key, change] of [
        ["missing callsite", (p, h) => h.int(at(0x302746), 0, 1)],
        ["wrong seam caller", p => p.draws[0].route.flush_return_rva = 0x3021df],
        ["saved cursor", p => p.draws[1].route.saved_cursor--],
        ["missing wrapper", p => p.wrappers.shift()],
        ["extra pre-dispatch wrapper", p => p.wrappers.unshift({ ...p.wrappers[0], seq: -1 })],
        ["early flush", p => p.wrappers[0].seq = 0.1],
        ["wrong key", p => p.draws[1].glyphs[0].key++],
        ["stale scratch", p => p.dispatch[4].scratch_prefix_hex = "31"],
        ["scratch mismatch", p => p.draws[0].scratch.hex = Buffer.from("𠮷次").toString("hex")],
        ["draw cap", (p, h) => p.dispatch[1].beforeDispatch = () => h.noise(128)],
    ]) {
        const { h, record, pass, begin, bound, updates } = noticeExample("quest-notice");
        change(pass, h);
        begin();
        h.invoke(record, pass);
        h.finish();
        assert.equal(sampledPage(h), undefined, key);
        assert.equal(bound().length, 1, key);
        assert.equal(updates().length, 1, key);
        assert.equal(h.result().dismissalBound, true, key);
    }
});

test("#66 system entry rejects unsupported control variants and mixed preparations", () => {
    const voice = noticeForms["voiced-notice"], quest = noticeForms["quest-notice"];
    for (const bytes of [
        voice.replace("#T", ""), voice.replace("#800W", "#80W"), voice.replace("#8C", "#1C"),
        voice.replace("\x01\x02", "\0\0"), voice.replace("\0\0", "\0\x01"), voice.replace("次", "#1C次"),
        voice + noticeForms["separator-voiced-notice"].replace("#8C", "#T#8C"),
        quest.replace("\x07", "\x07\x07"), quest.replace("\x06", "\x06\x08"), quest.replace("次", "#3C次"),
        noticeForms["paired-colors"].replace("\x02", "\x06\x08\x02"),
        "日#1C#0G次#0C末\x06\x02", "\x0b#180I次#160I末\x02",
    ]) {
        const { h, begin } = readingExample("quest-notice", { bytes: Buffer.from(bytes) });
        begin();
        const capture = h.events.find(e => e.type === "dialogue");
        assert.ok(capture?.text);
        assert.equal(capture.systemReading, undefined);
        assert.equal(capture.nativePlan, undefined);
    }
});

test("#66 voiced handoff retires on advance and rejects stale or incomplete parser returns", () => {
    for (const key of ["success", "traversal", "prefix", "command", "owner", "predecessor", "close", "reset"]) {
        const { h, record, pass, owner, predecessor, frame, setup, display, bound, updates } =
            noticeExample("separator-voiced-notice");
        predecessor();
        assert.equal(identityUpdates(h).length, 1);
        h.int(frame + 0x4f8, 1, 1);
        display();
        assert.equal(h.events.filter(e => e.type === "dialogue").length, 1);
        setup();
        for (const check of h.intervals.values()) check();
        assert.equal(h.events.at(-1).reason, "page-replaced");
        display();
        h.tick();
        if (key === "traversal") pass.traversal = 1;
        if (key === "prefix") pass.dispatch.splice(3, 1);
        if (key === "command") pass.dispatch[3].command_flag = 1;
        if (key === "owner") pass.exit_object = 0;
        if (key === "predecessor") h.int(owner.source + 3, 0, 1);
        h.invoke(record, pass, () => {
            if (key === "close" || key === "reset") h.systemWrite(key, owner.object, key === "close" ? 5 : 0);
        });
        h.finish();
        assert.equal(bound().length, Number(key === "success"), key);
        assert.equal(updates().length, Number(key === "success"), key);
        assert.equal(Boolean(sampledPage(h, 2)), key === "success", key);
    }
});

test("#42 system traversal keeps the first occurrence and the poll can see a genuine advance before display", () => {
    for (const poll of [false, true]) for (const fromFirst of [false, true]) {
        const { h, record, pass, prior, frame, evidence, predecessor, setup, display, updates } =
            readingExample("separator-1C");
        predecessor();
        setup();
        if (fromFirst) h.textbox(prior.binding);
        h.int(frame + 0x4f8, 1, 1);
        display();
        display(1);
        assert.equal(h.events.filter(e => e.type === "dialogue").length, 1);
        assert.ok(!h.events.some(e => e.type === "page-invalidated"));
        setup();
        if (poll) {
            for (const check of h.intervals.values()) check();
            assert.equal(h.events.at(-1).type, "page-invalidated");
            assert.equal(h.events.at(-1).pageId, 1);
            assert.deepEqual(updates(), []);
        }
        display();
        h.tick();
        h.invoke(record, pass);
        assert.deepEqual(h.events.filter(e => e.type === "page-invalidated").map(e => e.pageId), [1]);
        assert.deepEqual(updates(), [[2, evidence]]);
    }
});

test("#42 loss before the first parser bind and a changed predecessor invalidate the occurrence", () => {
    for (const key of ["flags", "external_source", "vtable", "input_offset"]) {
        const { h, record, pass, begin, owner, bound, updates } = readingExample("inline-color");
        begin();
        assert.equal(h.intervals.size, 1);
        h.textbox({ ...owner, [key]: key === "input_offset" ? 1 : 0 });
        for (const check of h.intervals.values()) check();
        h.invoke(record, pass); // Restored fields cannot revive a lost binding.
        h.finish();
        assert.equal(h.events.at(-1).reason, "textbox-binding-lost", key);
        assert.deepEqual(bound(), [], key);
        assert.deepEqual(updates(), [], key);
        assert.equal(h.intervals.size, 0);
    }
    const { h, record, pass, begin, owner, bound, updates } = readingExample("separator-color");
    begin(() => h.int(owner.source + 3, 0, 1));
    h.invoke(record, pass);
    h.finish();
    assert.equal(h.events.at(-1).reason, "textbox-binding-lost");
    assert.deepEqual(bound(), []);
    assert.deepEqual(updates(), []);
});

test("#42 a changed owner argument, input pointer or traversal flag during dispatch revokes the pass", () => {
    for (const [field, size] of [[0x528, 8], [0x510, 8], [0x4f8, 1]]) {
        const { h, record, pass, begin, bound, updates } = readingExample("trailing-color");
        begin();
        pass.dispatch[2].beforeDispatch = frame => h.int(frame + field, 1, size);
        h.invoke(record, pass);
        h.finish();
        assert.equal(h.events.at(-1).reason, "textbox-binding-changed");
        assert.deepEqual(bound(), []);
        assert.deepEqual(updates(), []);
        assert.equal(h.intervals.size, 0);
    }
});

test("#42 conflicting or unavailable continuation display cannot be repaired by a later draw", () => {
    for (const [label, change] of [
        ["guarded owner", ({ h, frame, owner }) => {
            h.int(frame + 0x488, at(0x3019c5));
            h.int(frame + 0x588, at(0x48ca09));
            h.int(frame + 0x6b8, at(0x48a7ac));
            h.int(frame + 0x478, owner.object + 8);
        }],
        ["manager", ({ h, frame }) => h.int(frame - 0x20, 0)],
        ["owner argument", ({ h, frame }) => h.int(frame + 0x528, 0)],
        ["wrong source", ({ h, frame }) => h.int(frame + 0x4b0, 0)],
        ["missing input", ({ h, frame }) => h.int(frame + 0x510, 0)],
        ["stale input", ({ h, prior }) => h.textbox(prior.binding)],
        ["wrong mode", ({ h, frame }) => h.int(frame + 0x558, 2, 4)],
        ["close before entry", ({ h, owner }) => {
            for (const check of h.intervals.values()) check();
            h.systemWrite("close", owner.object, 5);
            h.textbox(owner);
        }],
    ]) {
        const f = readingExample("separator-color");
        f.begin(() => change(f));
        f.h.invoke(f.record, f.pass);
        f.h.finish();
        assert.deepEqual(f.bound(), [], label);
        assert.deepEqual(f.updates(), [], label);
    }
});

test("#42 a single qualified return must account for controls, body and boundary in order", () => {
    for (const [label, mutate] of [
        ["caller", p => p.caller_rva = 0x30182a],
        ["saved command", p => p.dispatch[4].parser_locals_hex = parserLocals(0, p.binding.manager)],
        ["saved manager", p => p.dispatch[2].parser_locals_hex = parserLocals(p.command_owner, 0)],
        ["disabled color", p => p.dispatch[3].command_flag = 1],
        ["wrong type", p => p.dispatch[4].owner.vtable = at(0x814de8)],
        ["saved owner", p => p.dispatch[4].saved_owner += 8],
        ["restored owner", p => p.exit_object = 0],
        ["traversal", p => p.traversal = 1],
        ["input alias", p => p.input_pointer = 0x380000],
        ["mode", p => p.mode = 2],
        ["wrong offset", p => p.entry_owner.input_offset++],
        ["wrong frame", p => p.dispatch[4].frame = 0x380800],
        ["skipped inline command", p => p.dispatch.splice(3, 1)],
        ["skipped trailing control", p => p.dispatch.splice(-2, 1)],
        ["skipped boundary", p => p.dispatch.pop()],
        ["extra dispatch", p => p.dispatch.push(p.dispatch.at(-1))],
        ["command at exit", p => p.exit_command_flag = 1],
    ]) {
        const { h, record, pass, begin, bound, updates } = readingExample("inline-color");
        begin();
        mutate(pass);
        h.invoke(record, pass);
        h.finish();
        assert.deepEqual(bound(), [], label);
        assert.deepEqual(updates(), [], label);
    }
    const { h, record, pass, begin, bound, updates } = readingExample("separator-1C");
    begin();
    h.invoke(record, { ...pass, dispatch: pass.dispatch.slice(0, 2) });
    h.invoke(record, { ...pass, dispatch: pass.dispatch.slice(2) });
    assert.deepEqual(bound(), []);
    assert.deepEqual(updates(), []);
    h.invoke(record, pass);
    assert.equal(bound().length, 1);
});

test("#42 retirement prevents a late return, including on identical preparation and binding loss", () => {
    for (const kind of ["close", "reset", "replace", "lost", "changed", "timeout"]) {
        const { h, record, pass, owner, begin, bound, updates } = readingExample("trailing-color");
        begin();
        const leave = h.invoke(record, { ...pass, exit: null });
        if (kind === "replace") begin();
        else if (kind === "timeout") h.finish();
        else if (kind === "lost" || kind === "changed") {
            if (kind === "lost") h.int(owner.object + 0x7b8, 0);
            else h.int(owner.source + 1, 0, 1);
            for (const check of h.intervals.values()) check();
        } else h.systemWrite(kind, owner.object, kind === "reset" ? 0 : 5);
        leave();
        h.finish();
        assert.deepEqual(bound(), [], kind);
        assert.deepEqual(updates(), [], kind);
        if (kind !== "timeout") assert.ok(h.events.some(e => e.type === "page-invalidated"), kind);
    }
});

test("#42 a changed loaded digest blocks English while retaining an independently qualified OCR bind", () => {
    const { h, record, pass, script, begin, bound, updates } = readingExample("trailing-color");
    begin();
    h.invoke(record, pass, () => h.int(script + 32, 0xff, 1));
    assert.deepEqual(updates(), [[1, { status: "resource-changed" }]]);
    assert.equal(bound().length, 1);
});

test("#42 retained system dispatches qualify with modeled current ownership, display and loader", {
    skip: !chapter2,
}, t => {
    const get = page => retainedRecord(chapter2, "b9b6c97688e34a6fb841ff68dae63f2f", page);
    for (const [page, seq, form] of [[161, 111253, "separator-color"], [163, 112929, "separator-1C"],
        [336, 229911, "inline-color"], [340, 233917, "trailing-color"]]) {
        const archive = get(page);
        const inv = archive.invocations.find(i => i.entry.seq === seq);
        assert.equal(archive.preparation.site_rva, systemPrepare);
        assert.equal(inv.source, archive.preparation.source);
        assert.equal(inv.binding.object, inv.exit_owner.object);
        assert.equal(inv.binding.typed, false); // Original popup check, no system fields retained.
        assert.equal(inv.dispatch_skipped, 0);
        const { start, end, separator } = archive.prepared.span;
        assert.equal(archive.display.source_offset, start);
        assert.equal(inv.input_offset, separator ?? start);
        const previous = separator === null ? null : get(page - 1);
        if (previous) assert.equal(previous.preparation.generation, archive.preparation.generation);
        const { h, record, pass, begin, id, evidence, bound, updates, address } = readingExample(form, {
            bytes: Buffer.from(archive.prepared.hex, "hex"),
            first: previous && Buffer.from(previous.prepared.hex, "hex"),
        });
        assert.equal(evidence.start, start);
        assert.equal(evidence.end, end);
        // Rebase recorded cursors, manager and command owner into the modeled
        // VM. Do not substitute a terminal draw from another invocation.
        pass.dispatch = inv.dispatch.map(d => {
            const locals = Buffer.from(d.parser_locals_hex, "hex");
            assert.equal(Number(locals.readBigUInt64LE(0x60)) + 0x42870, number(inv.binding.object));
            assert.equal(Number(locals.readBigUInt64LE(0x50)), number(inv.command_owner));
            assert.equal(number(d.cursor) - number(inv.effective_source), d.offset);
            return { ...pass.dispatch[0], seq: d.seq, cursor: address + d.offset, command_flag: d.command_flag };
        });
        Object.assign(pass, { mode: inv.mode, caller_rva: inv.caller_rva, entry_command_flag: inv.entry_command_flag,
            exit_command_flag: inv.exit_command_flag, exit: inv.exit });
        begin();
        const capture = h.events.find(e => e.type === "dialogue" && e.pageId === id);
        assert.ok(capture.text === archive.capture_text);
        h.invoke(record, pass);
        h.finish();
        assert.deepEqual(updates(), [[id, evidence]]);
        assert.equal(bound().length, 1);
        assert.equal(sampledPage(h, id), undefined);
        t.diagnostic("p" + page + " #" + seq + " qualified " + inv.dispatch.length + " dispatches with modeled binding");
    }
});

// Synthetic ChrTalk. The recorded predecessor walks end at the separator.
// The traversal flag, following cursor visits and the real entry are modeled.
function popupWalk({ ocr = false, captureOnly = false, identity = true, active = true,
    first = "前頁", motion = "0", site = popupPrepare } = {}) {
    const h = harness(ocr, null, captureOnly);
    const { record, pass } = separatorExample("#E_2", motion, false);
    const { source, binding: owner } = pass;
    const prior = Buffer.from(first + "\x02");
    const separator = prior.length;
    const operand = Buffer.concat([prior, Buffer.from(record.prepared.hex, "hex"), Buffer.of(0)]);
    const { scriptVM, evidence } = modelScript(h, source, operand, 0x24);
    const previous = { ...pass, dispatch: [{ seq: 0, cursor: source, command_flag: 0 }], draws: [], wrappers: [] };
    pass.input_offset = separator;
    pass.effective_source += separator;
    pass.binding = { ...owner, input_offset: separator };
    pass.exit_owner = { ...pass.binding };
    for (const step of pass.dispatch) step.cursor += separator;
    for (const draw of pass.draws) draw.route.saved_cursor += separator;
    record.prepared.hex = operand.subarray(0, -1).toString("hex");
    record.display.cursor = source;
    record.preparation = { site_rva: site, source, execution: { rdi: owner.object,
        ...(identity ? { r14: scriptVM, r13: source, rbp: source + operand.length } : {}) } };
    h.textbox({ ...owner, flags: Number(active) });
    h.begin(record, null);
    const frame = 0x280000, offset = 0x381000;
    h.int(frame + 0x558, 3, 4);
    h.int(frame + 0x4b0, source);
    h.int(frame + 0x4f8, 1, 1);
    h.int(frame + 0x510, offset);
    h.int(offset, 0);
    h.int(frame + 0x588, 0); // Layout walk, without the guarded draw caller.
    const visit = delta => h.display(pass, source + separator + delta, frame);
    const walk = () => {
        for (const delta of [-1, 0, 1, 5, 9, 13, 17]) visit(delta);
    };
    const enter = () => {
        h.int(offset, separator);
        visit(0);
        visit(1);
    };
    const dialogues = () => h.events.filter(e => e.type === "dialogue");
    return { h, record, pass, previous, owner, source, separator, evidence, frame, offset, walk, enter, dialogues };
}

test("#41 a prior ChrTalk traversal cannot spend the continuation's five sampling windows", () => {
    for (const ocr of [false, true]) {
        const { h, record, pass, previous, separator, evidence, walk, enter, dialogues } = popupWalk({ ocr });
        walk();
        h.invoke(record, previous);
        for (let i = 0; i < 5; i++) {
            walk();
            h.noise(128);
            if (i < 4) h.tick();
        }
        assert.deepEqual(dialogues().map(e => e.text), ["前頁"]);
        assert.deepEqual([h.result().pageId, h.result().visits], [1, 640]);
        assert.deepEqual(identityUpdates(h), [[1, { ...evidence, end: separator }]]);
        enter();
        h.tick();
        h.invoke(record, pass);
        h.finish();
        assert.deepEqual(dialogues().map(e => e.text), ["前頁", "𠮷字\n次"]);
        assert.deepEqual(identityUpdates(h).at(-1), [2, { ...evidence, start: separator + 1 }]);
        assert.deepEqual(h.events.filter(e => e.type === "page-lookup-bound").map(e => e.pageId), ocr ? [1, 2] : []);
        assert.equal(sampledPage(h, 2).dismissalBound, true);
        assert.deepEqual(sampledPage(h, 2).runs.map(r => r.text), ["𠮷字", "次"]);
        h.dismiss(pass);
        assert.equal(h.events.at(-1).reason, "native-close");
        if (hostPython) {
            const result = hostPositions(h.events).find(e => e.page_id === 2 && e.state === "sampled");
            assert.deepEqual(result.cells.map(c => c.char_index), [0, 1, 3]);
        }
    }
});

test("#41 unknown and genuine frames capture normally, including without positioning or identity", () => {
    for (const [label, setup, options] of [
        ["unknown offset", f => f.h.int(f.frame + 0x510, 0x1234)],
        ["different source", f => f.h.int(f.frame + 0x4b0, f.source + 1)],
        ["different mode", f => f.h.int(f.frame + 0x558, 2, 4)],
        ["single page", f => f.h.int(f.frame + 0x4f8, 0, 1)],
        ["separator entry", f => f.h.int(f.offset, f.separator)],
        ["body entry", f => f.h.int(f.offset, f.separator + 1)],
        ["other site", () => {}, { site: systemPrepare }],
        ["measured separator", () => {}, { motion: "2" }],
    ]) {
        const f = popupWalk({ ...options, captureOnly: true });
        setup(f);
        f.walk();
        assert.deepEqual(f.dialogues().map(e => e.text), ["前頁", "𠮷字\n次"], label);
    }
    const f = popupWalk({ captureOnly: true, identity: false, active: false, first: "#1U#K前頁" });
    f.h.int(f.frame + 0x510, 0); // A null input offset starts at zero.
    f.walk();
    f.walk();
    assert.deepEqual(f.dialogues().map(e => e.text), ["前頁"]);
    f.h.textbox(f.owner);
    f.h.int(f.frame + 0x510, f.offset);
    f.enter();
    f.enter();
    assert.deepEqual(f.dialogues().map(e => e.text), ["前頁", "𠮷字\n次"]);
});

test("#41 a deferred continuation cannot outlive its popup, preparation or source", () => {
    for (const [label, retire] of [
        ["close", f => f.h.dismiss(f.previous)],
        ["reset", f => f.h.dismiss(f.previous, true)],
        ["inactive", f => f.h.int(f.owner.object + 0xb0, 0, 4)],
        ["wrong type", f => f.h.int(f.owner.object, at(0x7f7e90))],
        ["changed source", f => f.h.int(f.owner.object + 0x7b8, f.source + 1)],
        ["changed predecessor", f => f.h.int(f.source, 0, 1)],
        ["changed continuation", f => f.h.int(f.source + f.separator + 2, 0, 1)],
        ["changed separator", f => f.h.int(f.source + f.separator, 2, 1)],
        ["conflicting owner", f => {
            f.h.int(f.frame + 0x588, at(0x48ca09));
            f.h.int(f.frame + 0x6b8, at(0x48a7ac));
            f.h.int(f.frame + 0x478, f.owner.object + 8);
        }],
    ]) {
        const f = popupWalk({ identity: false });
        f.walk();
        retire(f);
        f.enter();
        f.h.textbox(f.owner);
        f.h.write(f.source, Buffer.from(f.record.prepared.hex, "hex"));
        f.enter();
        assert.deepEqual(f.dialogues().map(e => e.text), ["前頁"], label);
    }
    const f = popupWalk();
    f.walk();
    f.h.begin(f.record, null);
    f.walk();
    assert.deepEqual(f.dialogues().map(e => e.text), ["前頁", "前頁"]);
    f.h.dismiss({ binding: { object: f.owner.object + 8 } });
    f.enter();
    assert.deepEqual(f.dialogues().map(e => e.pageId), [1, 2, 3]);
});

function requireSystemRuns(h) {
    const dialogue = h.events.find(e => e.type === "dialogue");
    assert.deepEqual(dialogue?.nativePlan, systemPlan);
    const result = sampledPage(h);
    assert.ok(result, h.result()?.error ?? "missing native result");
    assert.deepEqual(result.presentation, systemPlan);
    assert.deepEqual(result.invisibleSpans, []);
    assert.equal(result.dismissalBound, true);
    assert.equal(result.measuredAdvances, true);
    return result;
}

test("system color permits a missing initial guarded owner and rejects conflicting display evidence", () => {
    for (const display of ["missing", "matching", "wrong-owner", "wrong-manager", "late-cursor"]) {
        const { record, pass } = systemExample();
        const h = harness(true);
        const { evidence } = modelSystemScript(h, record, pass);
        const conflicting = display === "wrong-owner" ? { ...pass.binding, object: pass.binding.object + 0x10000 } : pass.binding;
        if (display === "wrong-manager") record.display.manager += 8;
        const initial = ["matching", "wrong-owner"].includes(display) ? { ...pass, binding: conflicting } : null;
        h.begin(record, initial, record.display.cursor + Number(display === "late-cursor"));
        const admitted = ["missing", "matching"].includes(display);
        assert.equal(h.events.find(e => e.type === "dialogue").scriptEvidence.status,
            admitted ? "awaiting-textbox" : "textbox-conflict", display);
        h.display(pass, pass.source); // A display retry cannot substitute for a fresh parser bind.
        assert.deepEqual(identityUpdates(h), [], display);
        h.invoke(record, pass);
        h.finish();
        assert.deepEqual(identityUpdates(h), admitted ? [[1, evidence]] : [], display);
        if (admitted) {
            const result = requireSystemRuns(h);
            assert.equal(result.visits, 4, "include rejected visits in the budget");
            assert.deepEqual(result.runs.map(run => run.advances), [[31, 34], [31]]);
            assert.equal(h.events.filter(e => e.type === "page-lookup-bound").length, 1);
        } else assert.equal(sampledPage(h), undefined, display);
    }
});

test("system script identity uses the executed PC and fresh parser return without draws or OCR", () => {
    const h = harness();
    const expected = [];
    for (const pc of [0x40, 0x140]) {
        const { record, pass } = systemExample();
        const { evidence } = modelSystemScript(h, record, pass, pc);
        h.begin(record, null);
        const noDraw = { ...pass, wrappers: [], draws: [] };
        const leave = h.invoke(record, { ...noDraw, exit: null });
        assert.deepEqual(identityUpdates(h), expected);
        leave();
        expected.push([expected.length + 1, evidence]);
        assert.deepEqual(identityUpdates(h), expected);
        h.invoke(record, noDraw);
        h.finish();
        assert.deepEqual(identityUpdates(h), expected);
        assert.equal(sampledPage(h, expected.length), undefined);
        h.systemWrite("close", pass.binding.object, 5);
    }
    assert.equal(expected[0][1].sha256, expected[1][1].sha256);
    assert.equal(h.events.some(e => e.type === "page-lookup-bound"), false);
    assert.deepEqual(h.events.filter(e => e.type === "page-invalidated").map(e => e.pageId), [1, 2]);
});

test("system VM, opcode, walker and script provenance failures withhold identity independently of native rows", () => {
    for (const [label, mutate, late = false] of [
        ["same bytes at a different PC", (h, s) => h.int(s.scriptVM + 0x78, 0x140, 4)],
        ["VM opcode", (h, s) => h.int(s.scriptVM + 0x84, 0x24, 1)],
        ["loaded opcode", (h, s) => h.int(s.script + 0x40, 0x24, 1)],
        ["opcode pointer", (_, __, r) => { r.preparation.execution.r15++; }],
        ["walker", (_, __, r) => { r.preparation.execution.rsi--; }],
        ["wrong type", (h, _, __, p) => h.int(p.binding.object, at(0x814de8))],
        ["preparation source", (h, _, __, p) => h.int(p.binding.object + 0x7b8, p.source + 1)],
        ["allocation tag", (h, s) => h.int(s.script - 0x20, 0, 4)],
        ["current loader", (h, s) => h.int(s.loader + 0x6b8, 0)],
        ["successful load", (h, s) => h.int(s.loader + 0x6c0, 0), true],
        ["resource length", (h, s) => h.int(s.script - 0x10, 0x220), true],
        ["digest outside the command", (h, s) => h.int(s.script + 0x230, 1, 1), true],
    ]) {
        const { record, pass } = systemExample();
        const h = harness();
        const script = modelSystemScript(h, record, pass);
        if (!late) mutate(h, script, record, pass);
        h.begin(record, null);
        if (late) mutate(h, script, record, pass);
        h.invoke(record, pass);
        h.finish();
        requireSystemRuns(h);
        const first = h.events.find(e => e.type === "dialogue").scriptEvidence;
        if (late) assert.equal(first.status, "awaiting-textbox", label);
        else assert.ok(["execution-conflict", "unproven-resource"].includes(first.status), label);
        assert.deepEqual(identityUpdates(h), late ? [[1, { status: "resource-changed" }]] : [], label);
    }
});

test("system identity rejects conflicting and unqualified parser bindings", () => {
    for (const [label, mutate] of [
        ["wrong caller", p => { p.caller_rva++; }],
        ["wrong mode", p => { p.mode = 2; }],
        ["wrong entry RBX", p => { p.entry_object = p.binding.object + 8; }],
        ["wrong saved owner", p => { p.dispatch[0].saved_owner += 8; }],
        ["wrong command manager", p => { p.entry_owner.manager += 8; }],
        ["wrong saved manager", p => { p.dispatch[1].parser_locals_hex = parserLocals(p.command_owner, 0); }],
        ["wrong saved command", p => { p.dispatch[0].parser_locals_hex = parserLocals(0, p.binding.manager); }],
        ["equal effective cursor", p => { p.source--; p.input_offset++; }],
        ["wrong exit RBX", p => { p.exit_object = p.binding.object + 8; }],
        ["changed exit source", p => { p.exit_owner.source++; }],
    ]) {
        const { record, pass } = systemExample();
        const h = harness();
        modelSystemScript(h, record, pass);
        h.begin(record, null);
        mutate(pass);
        h.invoke(record, pass);
        h.finish();
        assert.deepEqual(identityUpdates(h), [], label);
    }
});

test("a geometry miss cannot hide a contradictory system owner on the second dispatch", () => {
    for (const miss of ["scratch", "cursor"]) {
        for (const conflict of [null, "owner", "manager", "command"]) {
            const { record, pass } = systemExample();
            const h = harness(true);
            const { evidence } = modelSystemScript(h, record, pass);
            h.begin(record, null);
            const [color, body] = pass.dispatch;
            if (miss === "scratch") color.scratch_prefix_hex = "41";
            else body.cursor++;
            if (conflict === "owner") body.saved_owner += 8;
            if (conflict === "manager") body.parser_locals_hex = parserLocals(pass.command_owner, pass.binding.manager + 8);
            if (conflict === "command") body.parser_locals_hex = parserLocals(pass.command_owner + 8, pass.binding.manager);
            h.invoke(record, { ...pass, wrappers: [], draws: [] });
            h.finish();
            const label = `${miss} / ${conflict ?? "geometry only"}`;
            assert.equal(sampledPage(h), undefined, label);
            assert.equal(h.events.filter(e => e.type === "page-lookup-bound").length, 1, label);
            assert.deepEqual(identityUpdates(h), conflict ? [] : [[1, evidence]], label);
            assert.deepEqual(h.events.filter(e => e.type === "page-invalidated").map(e => e.reason),
                conflict ? ["textbox-binding-changed"] : [], label);
            assert.equal(h.intervals.size, conflict ? 0 : 1, label);
        }
    }
});

test("system source gate excludes the wrong preparation, separator and extra body controls", () => {
    for (const [label, bytes] of [
        ["ordinary preparation", "\x0b字\x02"], ["wrong site", "\x0b字\x02"], ["separator", "\x03\x0b字\x02"],
        ["retained prefix", "\x0b#0T字\x02"], ["inline flush", "\x0b字\x0b次\x02"],
        ["trailing control", "\x0b字\x06\x02"], ["duplicate rows", "\x0b字\x01字\x02"],
        ["blank row", "\x0b字\x01 \x02"], ["unterminated", "\x0b字"],
    ]) {
        const { record, pass } = systemExample();
        const h = harness();
        record.prepared.hex = Buffer.from(bytes).toString("hex");
        if (label === "ordinary preparation") {
            record.system = false;
            record.preparation.site_rva = 0x3e0408;
        }
        if (label === "wrong site") record.preparation.site_rva++;
        if (label === "separator") {
            record.preparation.source--;
            record.sourceHead = Buffer.from("A");
            record.display.cursor++;
        }
        modelSystemScript(h, record, pass);
        h.begin(record, null);
        h.finish();
        const expected = preparedCapture(record).text;
        const dialogue = h.events.find(e => e.type === "dialogue");
        assert.equal(dialogue?.text, expected, label);
        assert.notDeepEqual(dialogue?.nativePlan, systemPlan, label);
        assert.ok(dialogue?.scriptEvidence.status, label);
        assert.deepEqual(identityUpdates(h), [], label);
        assert.equal(sampledPage(h), undefined, label);
    }
});

test("system color after a terminal page uses the original source and nonzero exact offset", () => {
    const { record, pass } = systemExample();
    record.sourceHead = Buffer.from("前\x02");
    record.preparation.source -= record.sourceHead.length;
    pass.source = record.preparation.source;
    pass.input_offset = record.sourceHead.length;
    for (const owner of [pass.binding, pass.exit_owner, ...pass.dispatch.map(step => step.owner)]) {
        owner.source = pass.source;
        owner.input_offset = pass.input_offset;
    }
    const h = harness();
    const { evidence } = modelSystemScript(h, record, pass);
    h.begin(record, null);
    h.invoke(record, pass);
    h.finish();
    requireSystemRuns(h);
    assert.deepEqual(identityUpdates(h), [[1, evidence]]);
});

test("a later incomplete or stale system invocation withholds a prior candidate", () => {
    for (const [label, mutate] of [
        ["wrong mode", p => { p.mode = 2; }],
        ["wrong entry object", p => { p.entry_owner = { ...p.entry_owner, object: p.entry_owner.object + 8 }; }],
        ["wrong saved object", p => { p.dispatch[1].saved_owner += 8; }],
        ["wrong command manager", p => { p.entry_owner = { ...p.entry_owner, manager: p.entry_owner.manager + 8 }; }],
        ["wrong parser manager", p => { p.dispatch[0].parser_locals_hex = parserLocals(p.command_owner, p.binding.manager + 8); }],
        ["wrong saved command owner", p => { p.dispatch[1].parser_locals_hex = parserLocals(p.command_owner + 8, p.binding.manager); }],
        ["changed raw source with equal effective cursor", p => { p.source--; p.input_offset++; }],
        ["changed external source", p => { p.dispatch[1].owner.external_source = p.source + 8; }],
        ["wrong exit RBX", p => { p.exit_object = p.exit_owner.object + 8; }],
        ["missing first dispatch", p => { p.dispatch.shift(); }],
        ["missing body dispatch", p => { p.dispatch.pop(); }],
        ["nonempty color scratch", p => { p.dispatch[0].scratch_prefix_hex = "41"; }],
        ["unreadable body scratch", p => { delete p.dispatch[1].scratch_prefix_hex; }],
        ["disabled body dispatch", p => { p.dispatch[1].command_flag = 1; }],
        ["disabled draw", p => { p.draws[1].command_flag = 1; }],
        ["disabled exit", p => { p.exit_command_flag = 1; }],
        ["incomplete reveal", p => { p.wrappers.pop(); p.draws.splice(2); }],
        ["missing qualified draw", p => { p.draws.pop(); }],
        ["extra qualified draw", p => { p.draws.push({ ...p.draws[1], seq: 9 }); }],
        ["mismatched wrapper", p => { p.wrappers[0].registers.r9++; }],
        ["unterminated scratch", p => { p.draws[1].terminatedScratch = false; }],
        ["unanchored body", p => { p.draws[1].route.saved_cursor--; }],
        ["wrong glyph", p => { p.draws[1].glyphs[0].key++; }],
        ["nonfinite metric", p => { p.draws[1].metrics.x_bits = 0x7f800000; }],
        ["conflicting layout", p => { p.draws[1].metrics.x_bits++; }],
        ["in-flight invocation", p => { p.exit = null; }],
    ]) {
        const { record, pass } = systemExample();
        const h = harness();
        h.begin(record, null);
        h.invoke(record, pass);
        const bad = structuredClone(pass);
        mutate(bad);
        const late = h.invoke(record, bad);
        h.finish();
        const count = h.events.length;
        late?.();
        assert.equal(h.events.length, count, label);
        assert.equal(sampledPage(h), undefined, label);
    }
});

test("system publication rechecks operands and withholds at the draw visit cutoff", () => {
    for (const [label, interrupt] of [
        ["command", (h, p) => h.int(p.command_owner + 0x2452, 1, 1)],
        ["command manager", (h, p) => h.int(p.command_owner + 0x1ce8, p.binding.manager + 8)],
        ["owner type", (h, p) => h.int(p.binding.object, at(0x814de8))],
        ["external source", (h, p) => h.int(p.binding.object + 0x7b8, p.source + 8)],
        ["prepared bytes", (h, p) => h.int(p.source, 0x0c, 1)],
    ]) {
        const { record, pass } = systemExample();
        const h = harness();
        h.begin(record, null);
        h.invoke(record, pass);
        interrupt(h, pass);
        h.finish();
        assert.equal(sampledPage(h), undefined, label);
    }
    for (const change of ["wrapper command", "cutoff"]) {
        const { record, pass } = systemExample();
        const h = harness();
        h.begin(record, null);
        if (change === "cutoff") h.noise(124);
        h.invoke(record, pass, undefined, {
            beforeWrapper: () => {
                if (change === "wrapper command") h.int(pass.command_owner + 0x2452, 1, 1);
            },
        });
        h.finish();
        assert.equal(sampledPage(h), undefined, change);
        if (change === "cutoff") assert.equal(h.result()?.visits, 128);
    }
});

test("system close, modeled wide reset, binding loss and replacement retire pending work", () => {
    for (const kind of ["close", "reset", "binding loss", "replacement"]) {
        const { record, pass } = systemExample();
        const h = harness(true);
        modelSystemScript(h, record, pass);
        h.begin(record, null);
        assert.equal(h.events.find(e => e.type === "dialogue").scriptEvidence.status, "awaiting-textbox");
        const late = h.invoke(record, { ...pass, exit: null });
        if (kind === "binding loss") {
            h.int(pass.binding.object + 0x7b8, pass.source + 8);
            for (const check of h.intervals.values()) check();
        } else if (kind === "replacement") h.begin(record, null);
        else {
            h.dismiss(pass, kind === "reset"); // Ordinary stores cannot dismiss a system owner.
            h.systemWrite(kind, pass.binding.object + 8, kind === "reset" ? 0 : 5);
            h.systemWrite(kind, pass.binding.object, kind === "reset" ? 0x100000000 : 4, pass.binding.flags);
            assert.equal(h.events.filter(e => e.type === "page-invalidated").length, 0, kind);
            h.systemWrite(kind, pass.binding.object, kind === "reset" ? 0 : 5);
        }
        h.finish();
        const count = h.events.length;
        late();
        assert.equal(h.events.length, count, kind);
        assert.deepEqual(identityUpdates(h), [], kind);
        const retired = h.events.filter(e => e.type === "page-invalidated" && e.pageId === 1);
        assert.equal(retired.length, 1, kind);
        if (kind === "close" || kind === "reset") assert.equal(retired[0].reason, `native-${kind}`);
        assert.equal(sampledPage(h), undefined, kind);
    }
});

test("a retired system preparation cannot identify another page in the old operand", () => {
    for (const kind of ["close", "reset", "binding loss", "continuation"]) {
        const { record, pass } = systemExample();
        const firstSize = record.prepared.hex.length / 2;
        record.prepared.hex += record.prepared.hex;
        const h = harness();
        const { evidence } = modelSystemScript(h, record, pass);
        h.begin(record, null);
        h.invoke(record, pass);
        const expected = [[1, { ...evidence, end: firstSize }]];
        assert.deepEqual(identityUpdates(h), expected, kind);
        if (kind === "binding loss") {
            h.int(pass.binding.object + 0x7b8, 0);
            for (const check of h.intervals.values()) check();
        } else if (kind !== "continuation") h.systemWrite(kind, pass.binding.object, kind === "reset" ? 0 : 5);
        h.display(pass, pass.source + firstSize);
        h.tick();
        pass.input_offset = firstSize;
        for (const owner of [pass.binding, pass.exit_owner, ...pass.dispatch.map(step => step.owner)]) {
            owner.input_offset = firstSize;
        }
        for (const step of pass.dispatch) step.cursor += firstSize;
        h.invoke(record, { ...pass, wrappers: [], draws: [] });
        h.finish();
        if (kind === "continuation") expected.push([2, { ...evidence, start: firstSize }]);
        assert.deepEqual(identityUpdates(h), expected, kind);
        assert.deepEqual(h.events.filter(e => e.type === "page-invalidated").map(e => e.pageId), [1]);
    }
});

test("a conflicting system exit owner revokes OCR binding while a missing draw retains it until close", () => {
    for (const conflictingOwner of [true, false]) {
        const { record, pass } = systemExample();
        const h = harness(true);
        h.begin(record, null);
        h.invoke(record, pass);
        assert.equal(h.events.filter(e => e.type === "page-lookup-bound").length, 1);
        assert.equal(h.intervals.size, 1);
        const later = structuredClone(pass);
        if (conflictingOwner) later.exit_object = pass.binding.object + 8;
        else later.draws.pop();
        h.invoke(record, later);
        const retirements = () => h.events.filter(e => e.type === "page-invalidated").map(e => e.reason);
        assert.deepEqual(retirements(), conflictingOwner ? ["textbox-binding-changed"] : []);
        h.finish();
        assert.equal(sampledPage(h), undefined);
        assert.equal(h.intervals.size, conflictingOwner ? 0 : 1);
        if (!conflictingOwner) {
            for (const poll of h.intervals.values()) poll();
            assert.deepEqual(retirements(), []);
            h.systemWrite("close", pass.binding.object, 5);
            assert.deepEqual(retirements(), ["native-close"]);
            assert.equal(h.intervals.size, 0);
        }
    }
});

const systemReceipt = process.env.SHIZURU_SYSTEM_RECEIPT;

function liveSystemPass(inv) {
    const owner = receipt => ({ ...receipt, vtable: at(receipt.vtable_rva), typed: true });
    // The private record does not store parser thread IDs. Each retained pass
    // is a synchronous, unnested callback sequence, modeled on one VM thread.
    return { ...inv, system: true, thread_id: 1, entry_object: inv.entry_owner.object,
        entry_owner: owner(inv.entry_owner), binding: owner(inv.binding), exit_owner: owner(inv.exit_owner),
        dispatch: inv.dispatch.map(step => ({ ...step, owner: owner(step.owner) })) };
}

test("#37 first no-draw invocation binds a system identity with modeled execution and loader inputs", {
    skip: !systemReceipt,
}, () => {
    const receipts = fs.readFileSync(systemReceipt, "utf8").trimEnd().split(/\r?\n/).map(line => JSON.parse(line));
    const candidate = receipts.find(e => e.event === "candidate");
    const record = { ...candidate.record, system: true };
    const { inv } = receipts.find(e => e.event === "pass");
    assert.equal(inv.entry.seq, 4);
    assert.equal(inv.result, "observed-no-draw");
    assert.deepEqual([inv.draw_visits, inv.wrapper_visits, inv.dropped, inv.errors], [0, 0, 0, 0]);
    const pass = liveSystemPass(inv);
    const h = harness(false, record.display.captured_ns);
    const { evidence } = modelSystemScript(h, record, pass);
    h.begin(record, null);
    assert.equal(h.events.find(e => e.type === "dialogue").scriptEvidence.status, "awaiting-textbox");
    h.invoke(record, pass);
    assert.deepEqual(identityUpdates(h), [[1, evidence]]);
    assert.equal(sampledPage(h), undefined);
    const { pre } = receipts.find(e => e.event === "pre-write");
    // The actual close occurred after additional passes and flag changes.
    assert.equal(pre.owner.object, inv.exit_owner.object);
    h.int(number(pre.owner.object) + 0xb0, Number(pre.old), 4);
    h.systemWrite(pre.kind, pre.owner.object, Number(pre.operand));
    assert.equal(h.events.at(-1).reason, "native-close");
});

test("independent #37 passes and observed close through production hooks and the host", {
    skip: !systemReceipt || !hostPython,
}, t => {
    const receipts = fs.readFileSync(systemReceipt, "utf8").trimEnd().split(/\r?\n/).map(line => JSON.parse(line));
    const candidate = receipts.find(e => e.event === "candidate");
    const record = { ...candidate.record, system: true };
    const { pre } = receipts.find(e => e.event === "pre-write");
    const retired = receipts.find(e => e.event === "retired");
    assert.equal(record.display.saved_owner, "null");
    assert.equal(pre.kind, "close");
    assert.equal(pre.width, 4);
    assert.equal(retired.after, pre.operand);
    assert.deepEqual(retired.pre, pre);
    assert.equal(retired.reason, "post-close");
    assert.equal(retired.inflight, 0);
    assert.equal(pre.owner.flags & 5, 1);
    assert.equal(retired.owner.flags & 5, 5);
    assert.ok(receipts.every(e => e.session_id === candidate.session_id && e.generation === candidate.generation &&
        e.host_page_id === candidate.host_page_id && e.viewport.epoch === candidate.viewport.epoch));

    let previousCells;
    for (const seq of [466, 477]) {
        const event = receipts.find(e => e.event === "pass" && e.inv.entry.seq === seq);
        const { inv } = event;
        assert.ok(candidate.seq < seq && seq < inv.exit.seq && inv.exit.seq < event.seq && event.seq < pre.seq);
        assert.equal(inv.entry_owner.object, pre.owner.object);
        assert.equal(inv.nested_under, null);
        assert.deepEqual(inv.dispatch.map(step => step.offset), [0, 1]);
        assert.deepEqual(inv.draws.map(d => d.native_callers), [false, true, false, true]);
        assert.deepEqual([inv.dropped, inv.errors, inv.wrapper_visits, inv.draw_visits], [0, 0, 2, 4]);

        const h = harness(false, record.display.captured_ns);
        h.begin(record, null);
        assert.equal(sampledPage(h), undefined);
        h.invoke(record, liveSystemPass(inv));
        h.finish();
        const result = requireSystemRuns(h);
        assert.equal(result.visits, 4);
        assert.deepEqual(result.runs.map(run => run.advances.length), [10, 14]);
        h.int(number(pre.owner.object) + 0xb0, Number(pre.old), 4);
        h.systemWrite(pre.kind, pre.owner.object, Number(pre.operand), Number(retired.after));
        const positions = hostPositions(h.events);
        assert.deepEqual(positions.map(e => e.state), ["pending", "sampled", "invalidated"]);
        const [pending, sampled, invalidated] = positions;
        assert.equal(pending.captured_ns, record.display.captured_ns);
        assert.ok(positions.every(e => e.text === record.capture_text), "captured text changed");
        assert.ok((sampled.lookup_text ?? sampled.text) === record.capture_text, "lookup text changed");
        assert.equal(sampled.lookup_indices, undefined);
        assert.equal(sampled.position_source, "native-qualified");
        assert.equal(sampled.dismissal_bound, true);
        assert.deepEqual(sampled.cells.map(cell => cell.char_index), Array.from({ length: 25 }, (_, i) => i).filter(i => i !== 10));
        assert.ok(sampled.cells.every(({ left, top, right, bottom }) =>
            0 <= left && left < right && right <= 1920 && 0 <= top && top < bottom && bottom <= 1080));
        assert.equal(invalidated.reason, "native-close");
        assert.deepEqual(invalidated.cells, []);
        if (previousCells) assert.deepEqual(sampled.cells, previousCells);
        previousCells = sampled.cells;
        t.diagnostic(`Pass ${seq} alone produced 24 identity cells from two guarded draws; the recorded close retired the page.`);
    }
    t.diagnostic("Modeled sparse memory, verified caller stack relationships, a failed immediate return for the observed null display guard, parser thread, " +
        "wrapper-time state from last read, draw NUL, readable ranges, QPC, timer scheduling and publication-time persistence. " +
        "The paired low-level visits retained only their rejected guard outcome. The original strict comparator is unchanged.");
});

test("#36 archived system exclusions and ordinary popup control through production hooks", { skip: !chapter2 }, t => {
    for (const [page, seq] of [[22, 14969], [153, 104665], [161, 112098], [163], [336], [340]]) {
        const [file, ...duplicates] = fs.readdirSync(chapter2).filter(name =>
            name.includes(`-b9b6c976`) && name.endsWith(`-${String(page).padStart(6, "0")}-failure.json.gz`));
        assert.ok(file && !duplicates.length, `p${page} receipt`);
        const { native: record } = JSON.parse(gunzipSync(fs.readFileSync(path.join(chapter2, file))));
        const h = harness(page === 22);
        const pass = record.invocations.find(inv => inv.entry.seq === seq);
        if (seq) assert.ok(pass, `p${page} pass ${seq}`);
        if (page !== 22) {
            record.system = true;
            // Where the body/slot pass is absent, model a non-null agreeing
            // manager so source exclusion cannot be caused by missing context.
            record.preparation.manager = record.display.manager = 0x400000;
            if (record.prepared.start) {
                // Archived separator pages retain the displayed slice, not the
                // preceding page. Fill the preceding bytes with invented text.
                record.sourceHead = Buffer.alloc(record.prepared.start, "A");
            }
            if (pass) {
                const guarded = pass.draws.find(d => d.native_callers);
                const manager = Number(Buffer.from(guarded.parser_locals_hex, "hex").readBigUInt64LE(0x60));
                assert.equal(number(pass.binding.object) - manager, 0x42870);
                assert.equal(pass.binding.typed, false);
                record.preparation.manager = record.display.manager = manager;
            }
        }
        h.begin(record, null);
        if (page === 22) h.invoke(record, pass, undefined, { recordedPrefixOwner: true, recordedPrefixScratch: true });
        else if (pass) h.invoke(record, { ...pass, system: true, entry_object: 0 });
        h.finish();
        const capture = h.events.find(e => e.type === "dialogue");
        assert.ok(capture?.text === record.capture_text, `p${page} capture`);
        if (page === 22) {
            assert.deepEqual(capture.nativePlan, { family: "prefix-composition", entry: "exact-start", prefix: "#4K#4S" });
            assert.equal(h.events.filter(e => e.type === "page-lookup-bound").length, 1);
            assert.equal(sampledPage(h).dismissalBound, true);
            assert.deepEqual(sampledPage(h).invisibleSpans, [[0, 3]]);
            h.dismiss(pass);
            assert.equal(h.events.at(-1).reason, "native-close");
        } else {
            if (page === 153) assert.deepEqual(capture.nativePlan, systemPlan, "body shape can be admitted pending owner proof");
            else assert.notDeepEqual(capture.nativePlan, systemPlan, `p${page} unexpectedly admitted as system color`);
            assert.equal(sampledPage(h), undefined, `p${page} unexpectedly published geometry`);
        }
        t.diagnostic(`p${page} ${page === 22 ? "retained popup binding and close" : "withheld system geometry"}`);
    }
});

// Compact synthetic ChrTalk. The default successors use an unsupported #K entry.
// The parser frames model the route fields described in the #61 investigation.
function lifecycle62({ ocr = false, identity = false, bindInitial = false, successors } = {}) {
    const { record, pass } = example();
    const h = harness(ocr);
    const source = pass.source, popup = pass.binding.object;
    const parts = [Buffer.from('#K一\x02'), ...(successors ?? [Buffer.from('\x03#K二\x02'), Buffer.from('\x03#K三\x02')])];
    const offsets = [0, parts[0].length, parts[0].length + parts[1].length];
    const operand = Buffer.concat([...parts, Buffer.of(0)]);
    record.prepared.hex = operand.subarray(0, -1).toString('hex');
    const model = identity ? modelScript(h, source, operand, 0x24) : null;
    record.preparation = { site_rva: popupPrepare, source, execution: { rdi: popup,
        ...(model ? { r14: model.scriptVM, r13: source, rbp: source + operand.length } : {}) } };
    h.textbox(pass.binding);
    h.begin(record, bindInitial ? pass : null);
    function frame(input, { traversal = 1, update = false, draw = false, owner = popup, frameSource = source } = {}) {
        const f = 0x280000;
        h.int(f + 0x478, owner);
        h.int(f + 0x488, at(draw ? 0x3019c5 : 0x30182a));
        h.int(f + 0x4b0, frameSource);
        h.int(f + 0x4f8, traversal, 1);
        h.int(f + 0x500, Number(update), 1);
        h.int(f + 0x510, popup + 0x7c8);
        h.int(popup + 0x7c8, input);
        h.int(f + 0x518, update ? popup + 0x7c0 : 0);
        h.int(f + 0x528, owner);
        h.int(f + 0x558, 3, 4);
        h.int(f + 0x588, draw ? at(0x48ca09) : 0);
        h.int(f + 0x6b8, draw ? at(0x48a7ac) : 0);
        h.int(f + 0x6a8, update ? at(0x30128a) : 0);
        h.int(f + 0x848, update ? at(0x49428f) : 0);
        return f;
    }
    function visit(index, options = {}) {
        const f = frame(options.input ?? 0, options);
        options.alter?.(f);
        if (!options.noEnter) h.lifecycleEnter(f, source, options.enterInput ?? options.input ?? 0);
        options.afterEnter?.(f);
        const deltas = options.traversal === 0 ? [0, 1, 2] : [-1, 0, 1, 2];
        for (const delta of deltas) h.display(pass, source + offsets[index] + delta, f);
        if (!options.noEnter) h.lifecycleLeave(f);
    }
    const dialogues = () => h.events.filter(e => e.type === 'dialogue');
    return { h, record, pass, source, popup, offsets, frame, visit, dialogues, model };
}

test('#63 identical adjacent continuations wait for actual entry and cannot reuse a previous pass', () => {
    for (const prefix of ['', '#E_4#M_2#B_0']) {
        const { record, pass } = popupExample(prefix);
        const row = Buffer.from(record.prepared.hex, 'hex');
        const f = lifecycle62({ ocr: true, identity: true, successors: [row, row] });
        f.visit(1);
        f.visit(2);
        assert.deepEqual(f.dialogues().map(e => e.text), ['一']);
        let late;
        for (const i of [1, 2]) {
            const offset = f.offsets[i];
            f.visit(i, { input: offset, traversal: 0, update: true });
            f.h.tick();
            const frame = structuredClone(pass);
            frame.input_offset = frame.binding.input_offset = frame.exit_owner.input_offset = offset;
            frame.effective_source += offset;
            for (const step of frame.dispatch) step.cursor += offset;
            for (const draw of frame.draws) draw.route.saved_cursor += offset;
            if (i === 1) {
                frame.exit = null;
                late = f.h.invoke(f.record, frame, undefined, compositionScratch);
            } else {
                late();
                assert.equal(sampledPage(f.h, 2), undefined);
                f.h.invoke(f.record, frame, undefined, compositionScratch);
            }
        }
        f.h.finish();
        assert.deepEqual(f.dialogues().map(e => [e.pageId, e.text]), [[1, '一'], [2, '𠮷字\n次'], [3, '𠮷字\n次']]);
        assert.deepEqual(identityUpdates(f.h).map(([id, e]) => [id, e.start]), [[2, f.offsets[1] + 1], [3, f.offsets[2] + 1]]);
        assert.equal(sampledPage(f.h, 2), undefined);
        assert.equal(sampledPage(f.h, 3)?.dismissalBound, true);
        f.h.dismiss(pass);
        assert.equal(f.h.events.at(-1).reason, 'native-close');
    }
});

test('#62 repeated layout through a third ineligible page waits for each genuine entry', () => {
    for (const route of ['update', 'draw']) {
        const f = lifecycle62();
        for (let n = 0; n < 4; n++) { f.visit(1); f.visit(2); }
        assert.deepEqual(f.dialogues().map(e => e.text), ['一'], route);
        for (const index of [1, 2]) {
            const options = { input: f.offsets[index], traversal: 0, [route]: true };
            f.visit(index, options);
            f.visit(index, options);
            if (index === 1) f.visit(2, { input: f.offsets[1] });
        }
        assert.deepEqual(f.dialogues().map(e => e.text), ['一', '二', '三'], route);
        assert.deepEqual(f.dialogues().map(e => e.pageId), [1, 2, 3], route);
        assert.ok(f.dialogues().every(e => e.nativePlan === undefined), route);
    }
});

test('#62 a genuine forward skip publishes only the entered target', () => {
    const f = lifecycle62();
    f.visit(1);
    f.visit(2);
    f.visit(2, { input: f.offsets[2], traversal: 0, update: true });
    f.visit(2, { input: f.offsets[2], traversal: 0, update: true });
    assert.deepEqual(f.dialogues().map(e => e.text), ['一', '三']);
});

test('#62 absent positive inspection evidence preserves ordinary capture', () => {
    const f = lifecycle62();
    f.visit(1, { input: f.offsets[1], traversal: 0, draw: true });
    assert.deepEqual(f.dialogues().map(e => e.text), ['一', '二']);
});

test('#62 close, reset, conflicting owner and changed bytes discard held pages', () => {
    for (const kind of ['close', 'reset', 'owner', 'bytes']) {
        const f = lifecycle62();
        f.visit(1);
        if (kind === 'close' || kind === 'reset') f.h.dismiss(f.pass, kind === 'reset');
        if (kind === 'owner') f.visit(1, { owner: f.popup + 8 });
        if (kind === 'bytes') f.h.int(f.source + f.offsets[1] + 2, 0x41, 1);
        f.visit(1, { input: f.offsets[1], traversal: 0, update: true });
        assert.deepEqual(f.dialogues().map(e => e.text), ['一'], kind);
    }
});

test('#62 repeated proven inspection does not exhaust current identity retries', () => {
    const f = lifecycle62({ identity: true });
    for (let i = 0; i < 20; i++) {
        const frame = f.frame(0);
        f.h.lifecycleEnter(frame, f.source, 0);
        f.h.display(f.pass, f.source, frame);
        f.h.lifecycleLeave(frame);
        f.visit(1);
    }
    assert.deepEqual(identityUpdates(f.h), []);
    const frame = f.frame(0, { traversal: 0, draw: true });
    f.h.lifecycleEnter(frame, f.source, 0);
    f.h.display(f.pass, f.source, frame);
    f.h.lifecycleLeave(frame);
    assert.deepEqual(identityUpdates(f.h), [[1, { ...f.model.evidence, end: f.offsets[1] }]]);
});

test('#62 old genuine entry cannot publish after identical preparation and address reuse', () => {
    for (const route of ['update', 'draw']) {
        const f = lifecycle62();
        f.visit(1);
        const stale = f.frame(f.offsets[1], { traversal: 0, [route]: true });
        f.h.lifecycleEnter(stale, f.source, f.offsets[1]);
        f.h.begin(f.record, null);
        f.h.display(f.pass, f.source + f.offsets[1] + 1, stale);
        f.h.lifecycleLeave(stale);
        assert.deepEqual(f.dialogues().map(e => e.text), ['一', '一'], route);
        f.visit(1, { input: f.offsets[1], traversal: 0, [route]: true });
        assert.deepEqual(f.dialogues().map(e => e.text), ['一', '一', '二'], route);
    }
});

test('#62 input advance across a 75 ms poll and bracketed relayout still releases successor', () => {
    for (const relayout of [false, true]) {
        const f = lifecycle62({ ocr: true, bindInitial: true });
        assert.deepEqual(f.h.events.filter(e => e.type === 'page-lookup-bound').map(e => e.pageId), [1]);
        f.visit(1);
        assert.deepEqual(f.dialogues().map(e => e.text), ['一']);
        assert.equal(f.h.events.filter(e => e.type === 'page-invalidated').length, 0);
        assert.equal(f.h.intervals.size, 1);
        f.h.int(f.popup + 0x7c8, f.offsets[1]);
        if (relayout) {
            f.h.relayout(f.popup, true);
            f.h.int(f.popup + 0xb0, 0, 4);
        }
        for (const poll of Array.from(f.h.intervals.values())) poll();
        assert.deepEqual(f.h.events.filter(e => e.type === 'page-invalidated').map(e => e.pageId), [1]);
        if (relayout) {
            f.h.int(f.popup + 0xb0, 1, 4);
            f.h.relayout(f.popup, false);
        }
        f.visit(1, { input: f.offsets[1], traversal: 0, update: true });
        assert.deepEqual(f.dialogues().map(e => e.text), ['一', '二'], `relayout=${relayout}`);
        assert.deepEqual(f.h.events.filter(e => e.type === 'page-invalidated').map(e => e.pageId), [1]);
    }
});

test('#62 close prevents an in-flight layout callback and late return from reviving a held page', () => {
    for (const reset of [false, true]) {
        const f = lifecycle62();
        const frame = f.frame(0);
        f.h.lifecycleEnter(frame, f.source, 0);
        f.h.display(f.pass, f.source + f.offsets[1] + 1, frame);
        f.h.dismiss(f.pass, reset);
        f.h.display(f.pass, f.source + f.offsets[1] + 1, frame);
        f.h.lifecycleLeave(frame);
        f.visit(1, { input: f.offsets[1], traversal: 0, update: true });
        assert.deepEqual(f.dialogues().map(e => e.text), ['一'], `reset=${reset}`);
    }
});

test('#62 held page needs a genuine entry after input advances', () => {
    const f = lifecycle62();
    f.visit(1);
    f.visit(1, { input: f.offsets[1], traversal: 0 }); // Neither update nor draw provenance.
    f.visit(1, { input: f.offsets[1], traversal: 1 }); // Still a layout traversal.
    assert.deepEqual(f.dialogues().map(e => e.text), ['一']);
    f.visit(1, { input: f.offsets[1], traversal: 0, update: true });
    assert.deepEqual(f.dialogues().map(e => e.text), ['一', '二']);
});

test('#62 a held page rejects incomplete or mismatched entry proof but can enter later', () => {
    for (const [label, change] of [
        ['missing invocation', f => ({ noEnter: true })],
        ['wrong mode', f => ({ alter: frame => f.h.int(frame + 0x558, 2, 4) })],
        ['wrong input at invocation', f => ({ enterInput: 0 })],
        ['wrong input pointer', f => ({ alter: frame => f.h.int(frame + 0x510, f.popup + 0x7c0) })],
        ['wrong update output', f => ({ alter: frame => f.h.int(frame + 0x518, f.popup + 0x7c8) })],
        ['missing update caller', f => ({ alter: frame => f.h.int(frame + 0x848, 0) })],
        ['caller changed before dispatch', f => ({ afterEnter: frame => f.h.int(frame + 0x848, 0) })],
        ['caller missing at entry only', f => ({
            alter: frame => f.h.int(frame + 0x848, 0),
            afterEnter: frame => f.h.int(frame + 0x848, at(0x49428f)),
        })],
    ]) {
        const f = lifecycle62();
        f.visit(1);
        f.visit(1, { input: f.offsets[1], traversal: 0, update: true, ...change(f) });
        assert.deepEqual(f.dialogues().map(e => e.text), ['一'], label);
        f.visit(1, { input: f.offsets[1], traversal: 0, update: true });
        assert.deepEqual(f.dialogues().map(e => e.text), ['一', '二'], label);
    }
});

test('#62 conflict on a later held page cannot revive after ownership or bytes are restored', () => {
    for (const kind of ['owner', 'source', 'bytes']) {
        const f = lifecycle62();
        f.visit(1);
        f.visit(2);
        f.visit(1, { input: f.offsets[1], traversal: 0, update: true });
        f.visit(2, { input: f.offsets[1] });
        if (kind === 'owner') f.visit(2, { input: f.offsets[1], owner: f.popup + 8 });
        if (kind === 'source') f.h.int(f.popup + 0x7b8, f.source + 8);
        if (kind === 'bytes') f.h.int(f.source + f.offsets[2] + 2, 0x41, 1);
        f.visit(2, { input: f.offsets[2], traversal: 0, update: true });
        f.h.textbox({ ...f.pass.binding, input_offset: f.offsets[2] });
        f.h.write(f.source, Buffer.from(f.record.prepared.hex, 'hex'));
        f.visit(2, { input: f.offsets[2], traversal: 0, update: true });
        assert.deepEqual(f.dialogues().map(e => e.text), ['一', '二'], kind);
    }
});

test('#62 genuine entries independently bind lookup and script spans without native geometry', () => {
    const f = lifecycle62({ ocr: true, identity: true, bindInitial: true });
    f.visit(1);
    f.visit(2);
    for (const index of [1, 2]) {
        const options = { input: f.offsets[index], traversal: 0 };
        f.visit(index, { ...options, update: true });
        if (f.h.timers.size) f.h.tick();
        const owner = { ...f.pass.binding, input_offset: f.offsets[index] };
        const pass = { ...f.pass, input_offset: f.offsets[index], input_pointer: f.popup + 0x7c8,
            effective_source: f.source + f.offsets[index], binding: owner, exit_owner: owner,
            dispatch: [{ seq: 0, cursor: f.source + f.offsets[index], command_flag: 0 }],
            wrappers: [], draws: [] };
        f.h.invoke(f.record, pass);
    }
    assert.deepEqual(f.h.events.filter(e => e.type === 'page-lookup-bound').map(e => e.pageId), [1, 2, 3]);
    const evidence = f.h.events.filter(e => ['dialogue', 'script-identity'].includes(e.type) &&
        e.scriptEvidence && !e.scriptEvidence.status).map(e => [e.pageId, e.scriptEvidence.start, e.scriptEvidence.end]);
    assert.deepEqual(evidence, [[1, 0, f.offsets[1]], [2, f.offsets[1] + 1, f.offsets[2]],
        [3, f.offsets[2] + 1, Buffer.from(f.record.prepared.hex, 'hex').length]]);
    assert.ok(f.dialogues().every(e => e.nativePlan === undefined));
});

test('#62 a changing input slot cannot turn an ongoing layout walk into entry', () => {
    const f = lifecycle62({ ocr: true, bindInitial: true });
    const frame = f.frame(0);
    f.h.lifecycleEnter(frame, f.source, 0);
    f.h.display(f.pass, f.source + f.offsets[1] - 1, frame);
    f.h.display(f.pass, f.source + f.offsets[1], frame);
    f.h.int(f.popup + 0x7c8, f.offsets[1]);
    f.h.display(f.pass, f.source + f.offsets[1] + 1, frame);
    f.h.lifecycleLeave(frame);
    assert.deepEqual(f.dialogues().map(e => e.text), ['一']);
    f.visit(1, { input: f.offsets[1], traversal: 0, update: true });
    assert.deepEqual(f.dialogues().map(e => e.text), ['一', '二']);
});

for (const kind of ['saved owner', 'external source']) {
    test(`#62 ${kind} conflict at current entry cannot be repaired by restoration`, () => {
        const f = lifecycle62({ ocr: true, bindInitial: true });
        f.visit(1);
        const frame = f.frame(0, { traversal: 0, draw: true });
        if (kind === 'saved owner') f.h.int(frame + 0x478, f.popup + 8);
        else f.h.int(f.popup + 0x7b8, f.source + 8);
        f.h.lifecycleEnter(frame, f.source, 0);
        f.h.display(f.pass, f.source, frame);
        f.h.lifecycleLeave(frame);
        f.h.int(f.popup + 0x7b8, f.source);
        f.visit(1, { input: f.offsets[1], traversal: 0, update: true });
        assert.deepEqual(f.dialogues().map(e => e.text), ['一'], kind);
    });
}

for (const direct of [false, true]) {
    test(`#62 an unproven skip after ${direct ? 'direct third' : 'middle'} inspection cannot publish`, () => {
        const f = lifecycle62();
        f.visit(direct ? 2 : 1);
        if (direct) {
            // Traversal reached the third page from the first without a middle display callback.
            f.visit(1, { noEnter: true });
        } else {
            // The middle is held, but the third-page update lacks its outer caller.
            f.visit(2, { input: f.offsets[2], traversal: 0, update: true,
                alter: frame => f.h.int(frame + 0x848, 0) });
        }
        assert.deepEqual(f.dialogues().map(e => e.text), ['一'], `direct=${direct}`);
        f.visit(2, { input: f.offsets[2], traversal: 0, update: true });
        assert.deepEqual(f.dialogues().map(e => e.text), ['一', '三'], `direct=${direct}`);
    });
}
