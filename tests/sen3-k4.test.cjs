const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");
const { gunzipSync } = require("node:zlib");

const source = ["sen3_sample", "sen3_active", "sen3"].map(name =>
    fs.readFileSync(require.resolve("../shizuru/" + name + ".js"), "utf8")).join("\n");
const parser = 0x301b20, wrapper = 0x305970, draw = 0x29d8b6;
const calls = [
    [0x3019c5, parser], [0x29e9e3, 0x29d830], [0x305ddd, 0x29e890],
    [0x305a94, 0x305aa0], [0x304fc5, wrapper], [0x3021df, 0x304ef0], [0x301fc2, 0x304ef0],
];
const base = 0x140000000;
const at = rva => base + rva;
const number = value => {
    if (value === undefined || value === null) throw new Error("unrecorded operand");
    return Number(value);
};

// Sparse process memory lets the real hooks and metric reader consume the
// recorded operands. Unrecorded values throw unless modeled explicitly below.
function harness(ocr = false) {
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
            readU8: () => read(address, 1)[0], readU16: () => read(address, 2).readUInt16LE(),
            readU32: () => read(address, 4).readUInt32LE(), readS16: () => read(address, 2).readInt16LE(),
            readS32: () => read(address, 4).readInt32LE(), readFloat: () => read(address, 4).readFloatLE(),
            readU64: () => ({ toNumber: () => Number(read(address, 8).readBigUInt64LE()) }),
            readPointer: () => ptr(read(address, 8).readBigUInt64LE()),
            readByteArray: length => Uint8Array.from(read(address, length)).buffer,
            readUtf8String: length => new TextDecoder("utf-8", { fatal: true }).decode(read(address, length)),
        };
    }
    for (const [ret, callee] of calls) {
        int(at(ret - 5), 0xe8, 1);
        int(at(ret - 4), callee - ret, 4);
    }
    write(at(0x489239), [0x89, 0x83, 0xb0, 0, 0, 0]);
    write(at(0x48a2a0), [0x89, 0xbb, 0xb0, 0, 0, 0]);
    const callbacks = new Map(), timers = new Map(), intervals = new Map(), events = [];
    let timerId = 0;
    const timer = (collection, callback) => { collection.set(++timerId, callback); return timerId; };
    vm.runInNewContext(source, {
        SHIZURU_OCR: ocr,
        Process: {
            arch: "x64",
            mainModule: { name: "ed8_3_pc_jp.exe", base: ptr(base), enumerateRanges: () => [{ base, size: 1 }] },
            findRangeByAddress: stack => ({ base: stack, size: 0x10000, protection: "rw-" }),
        },
        Instruction: { parse: site => ({ mnemonic: site.address === at(parser) ? "mov" : "movss" }) },
        Memory: { scanSync: (_, __, pattern) => [{
            address: pattern.startsWith("0f b6") ? "display" : pattern.endsWith("2b") ? "system" : "prepare",
        }] },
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
        int(object + 0x7b8, owner.source ?? 0);
        int(object + 0x7c8, owner.input_offset ?? 0);
    }
    function display(invocation, cursor) {
        const frame = number(invocation.parser_base);
        textbox(invocation.binding);
        // Body/draw return chain for typed recorded bindings. The collector
        // records the binding result, rather than those individual return slots.
        int(frame + 0x488, at(invocation.caller_rva));
        int(frame + 0x588, invocation.binding?.typed ? at(0x48ca09) : 0);
        int(frame + 0x6b8, at(0x48a7ac));
        int(frame + 0x478, invocation.binding?.object ?? 0);
        callbacks.get("display").call({ threadId: invocation.thread_id, context: { rsi: ptr(cursor), rbp: ptr(frame) } });
    }
    function begin(record, initial, cursor = record.display.cursor) {
        write(record.prepared.address, Buffer.concat([Buffer.from(record.prepared.hex, "hex"), Buffer.from([0])]));
        callbacks.get("prepare").call({ context: { r8: ptr(record.prepared.address) } });
        display(initial, cursor);
        if (timers.size) tick();
    }
    function drawContext(d, invocation) {
        const c = Object.fromEntries(Object.entries(d.registers).map(([name, value]) => [name, ptr(value)]));
        const stack = c.r11.address;
        int(stack, d.native_callers ? at(0x29e9e3) : 0);
        int(stack + 0x4c0, at(0x305ddd));
        if (!d.native_callers) return c;
        const route = d.route ?? {};
        if (route.shared_return_rva !== undefined) int(stack + 0x6a0, at(route.shared_return_rva));
        if (route.wrapper_return_rva !== undefined) int(stack + 0x720, at(route.wrapper_return_rva));
        int(stack + 0x698, route.saved_frame);
        int(stack + 0x858, invocation.parser_base);
        if (route.flush_return_rva !== undefined) int(stack + 0x860, at(route.flush_return_rva));
        int(stack + 0x878, route.saved_cursor);
        if (d.parser_locals_hex) write(number(invocation.parser_base) - 0x80, Buffer.from(d.parser_locals_hex, "hex"));
        int(number(invocation.command_owner) + 0x2452, d.command_flag, 1);
        if (d.scratch?.state !== "observed") return c;
        const scratch = Buffer.from(d.scratch.hex, "hex");
        write(c.rdi.address, scratch);
        int(c.rdi.address + scratch.length, 0, 1); // Scratch's trailing NUL is modeled.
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
    function invoke(record, invocation, beforeExit) {
        const frame = number(invocation.parser_base);
        const command = number(invocation.command_owner);
        const rsp = number(invocation.stack);
        const threadId = invocation.thread_id;
        const offsetPointer = 0x380000;
        int(rsp + 0x28, invocation.source);
        int(rsp + 0x88, offsetPointer);
        int(offsetPointer, invocation.input_offset);
        int(rsp + 0xd0, invocation.mode, 4);
        int(command + 0x2452, invocation.entry_command_flag ?? 0xff, 1);
        int(frame - 0x30, command); // Before first draw, reconstruct the saved RCX.
        const observed = invocation.active_source;
        if (observed?.state === "observed") write(invocation.effective_source, Buffer.from(observed.hex, "hex"));
        const handler = callbacks.get(at(parser));
        const state = { returnAddress: ptr(at(invocation.caller_rva)), threadId,
            context: { rsp: ptr(rsp), rcx: ptr(command), rbx: ptr(invocation.binding?.object ?? 0) } };
        handler?.onEnter.call(state);
        // The later pass's first cursor is modeled from its effective source.
        display(invocation, invocation.cursor ?? invocation.effective_source);
        const actions = [
            ...invocation.wrappers.map(w => ({ seq: w.seq, run() {
                const rsp = ptr(w.registers.rsp);
                int(rsp.address, at(w.return_rva));
                callbacks.get(at(wrapper))?.call({ threadId, context: { rsp } });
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
        int(command + 0x2452, invocation.exit_command_flag ?? 0xff, 1);
        handler?.onLeave.call(state);
    }
    return { events, timers, intervals, callbacks, int, begin, invoke, tick,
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
    };
}

function example(tag = "#4K") {
    const text = "𠮷字\n次";
    const cursor = 0x300000, frame = 0x200000, command = 0x350000;
    const owner = { object: 0x360000, typed: true, vtable: at(0x814de8), flags: 1, source: cursor, input_offset: 0 };
    const record = { prepared: { address: cursor,
        hex: Buffer.from(tag + text.replace("\n", "\x01") + "\x02").toString("hex") }, display: { cursor } };
    const pass = { thread_id: 1, caller_rva: 0x3019c5, mode: 3, stack: frame + 0x488, parser_base: frame,
        source: cursor, input_offset: 0, effective_source: cursor, command_owner: command, binding: owner,
        exit_owner: { ...owner }, entry_command_flag: 0, exit_command_flag: 0, exit: {}, wrappers: [], draws: [] };
    let rowEnd = tag.length;
    for (const [index, row] of text.split("\n").entries()) {
        const bytes = Buffer.from(row);
        rowEnd += bytes.length + 1;
        const stack = frame - 0x900;
        pass.wrappers.push({ seq: index * 2, return_rva: 0x304fc5, registers: { rsp: stack + 0x720 } });
        pass.draws.push({ seq: index * 2 + 1, native_callers: true, command_flag: 0,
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
        pass => { pass.wrappers.push({ ...pass.wrappers[0], seq: 4 }); },
        pass => { pass.draws.push({ ...pass.draws[0], seq: 4 }); },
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
            h.invoke(record, pass);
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
