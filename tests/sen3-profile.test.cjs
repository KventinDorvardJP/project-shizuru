const assert = require("node:assert/strict");
const test = require("node:test");
const { descriptionFixture, frames, script, image, app, field, rsp, rbp, cursor, keys, metrics } =
    require("./sen3-description-fixture.cjs");

const observer = ["sen3", "sen3_sample", "sen3_profile"].map(script).join("\n") + "\ninstallProfile";
const guards = new Map([
    [0x45ada5, "e8c6abeaff"], [0x45adaa, "488b8b90020000"], [0x45b1d0, "e8ab66eaff"],
    [0x45b1d5, "f30f100563f53800"], [0x45b297, "e87461eaff"], [0x45b29c, "440fb7abc4020000"],
    [0x45b70a, "0fb644fe38"], [0x45b984, "e8875aeaff"], [0x45b989, "0fb716488b0dfd187e00"],
    [0x45ba72, "e89959eaff"], [0x45ba77, "440f28def30f107584"], [0x45bbf3, "440f28bc2450020000"],
    [0x46feae, "f30f101d66c63700"], [0x475aea, "41be00010000"], [0x447dd0, "4883c4205b"],
    [0x398105, "48896c2410"], [0x39847a, "4889742418"], [0x398715, "4889742410"],
    [0x2e31e2, "415e415d415c"],
]);
const permanent = 9;
const menu = 0x1000, panel = 0x1400, list = 0x1900, entries = 0x2300, item = 0x2400;
const table = 0x2600, record = 0x2800, state = app + 0x364c3c + 8;
const pointer = offset => cursor + offset * 64;
const sources = new Map([
    [0x18, "名𠮷"], [0x20, "#147c仮題"], [0x28, "#147c別題"], [0x30, "同じ\n同じ\n末尾"],
    [0x38, "見出し\n後段"], [0x40, "あいうえおかき"], [0x48, "三"], [0x50, "四"],
    [0x58, "甲\n乙\n丙"], [0x60, "甲\n乙\n丙"], [0x68, "三行目"], [0x70, "四行目"],
]);

function fixture({ flags = 0x301, count = 4, ...options } = {}) {
    const f = descriptionFixture({ observer, guards, ...frames(0x6b0), x: 1024, y: 394, height: 36, pitch: 44 },
        { ...options, source: "" });
    const { memory, write, int, word, float, fire } = f;
    for (const [a, v] of [
        [field + 0x5a730, menu], [menu, image + 0x80b0a8], [menu + 0x1f8, list], [menu + 0x238, panel],
        [list, image + 0x807068], [panel, image + 0x807120], [list + 0x2c0, entries], [entries + 8, item],
        [panel + 0x2b8, item], [item + 0x18, record], [app + 0x20d9d8, table],
        [table, image + 0x7fdda8], [table + 0x50, record], [rsp + 0x318, image + 0x450e84],
        [rsp + 0x3f8, image + 0x39af69],
    ]) write(a, v);
    for (const [a, v] of [
        [menu + 0x58, 3], [list + 0x7ea, 1], [list + 0x800, 1], [item + 0x12, 5],
        [panel + 0x2c2, 7], [panel + 0x2c4, count], [record, 12], [record + 4, 0x80 << count],
        [state, 12], [state + 2, flags],
    ]) word(a, v);
    int(table + 0x48, 2);
    int(list + 0x2b8, 2);
    float(panel + 0x144, 1);
    float(rbp - 0x6c, 1);
    float(rbp - 0x20, 656);
    float(rbp - 0x1c, 212);
    for (const [offset, text] of sources) {
        write(record + offset, pointer(offset) + 1);
        memory.write(text + "\0", pointer(offset));
    }
    const registers = { rsp, rbp, rbx: panel, rsi: record };
    function scroll(top) {
        word(panel + 0x2c8, top);
        float(panel + 0x310, -176 * top);
    }

    function native({ name, title, source, text, x, y, height, stretch, pitch }, alter) {
        const { parser, scratch, stack, frame } = frames(name ? -0x1e8 : title ? 0x590 : 0x6b0);
        const wrapper = stack + 0x720, buffer = name ? source : scratch;
        const glyphs = 0x50000;
        if (!name) {
            write(parser, source);
            int(parser - 0x80, 3);
            memory[parser - 0x78] = 1;
            float(parser - 0x24, x);
            float(parser - 0x64, y);
            write(stack + 0x698, stack + 0x828);
            write(stack + 0x858, parser);
            write(wrapper, image + 0x304fc5);
        }
        write(stack, image + 0x29e9e3);
        write(stack + 0x4c0, image + 0x305ddd);
        write(stack + 0x6a0, image + 0x305a94);
        const lines = text.replace(/^#147c/, "").split("\n");
        let saved = source + (title ? 5 : 0);
        lines.forEach((line, i) => {
            const n = Buffer.byteLength(line);
            if (!name) {
                memory.write(line + "\0", buffer);
                write(stack + 0x860, image + (i === lines.length - 1 ? 0x301fc2 : 0x3021df));
                saved += n + 1;
                write(stack + 0x878, saved);
            }
            fire(0x305970, { rsp: wrapper, rbp: name ? rbp : wrapper + 0x108, r9: buffer });
            float(frame - 0x60, x);
            float(frame - 0x68, y + pitch * i);
            write(frame - 0x38, 0);
            float(frame + 0x188, 1);
            float(frame + 0x190, height);
            float(frame + 0x198, stretch);
            Array.from(line).forEach((letter, j) => {
                int(glyphs + 4 * j, j);
                int(keys + 8 * j, letter.codePointAt(0));
                int(metrics + 0x44 + 8 * j, 0x400 + 16 * j);
                word(metrics + 0x400 + 16 * j, 37);
            });
            int(glyphs + 4 * Array.from(line).length, -1);
            alter?.({ stack, frame, parser, i });
            fire(0x29d8b6, { rbp: frame, r11: stack, rdi: buffer, rbx: n, r10: glyphs, r15: 0x51000 });
        });
    }

    function call(kind, i = 0, { change, alter, skipUnlock, skipNative } = {}) {
        const name = kind === "name", title = kind === "title", heading = kind === "heading";
        const flags = memory.readUInt16LE(state + 2), top = memory.readUInt16LE(panel + 0x2c8);
        const origin = 574 + 176 * (i - top);
        const [site, offset, x, y, spacing] = {
            name: [0x45ada5, 0x18, 744, 262, 0], title: [0x45b1d0, flags & 0x1000 ? 0x28 : 0x20, 1024, 350, 1],
            body: [0x45b297, 0x30, 1024, 394, 4], heading: [0x45b984, 0x38 + 8 * i, 802, origin, 0],
            detail: [0x45ba72, 0x58 + 8 * i, 1026, origin, 4],
        }[kind];
        const source = heading ? rbp + 0x70 : pointer(offset);
        const unlocked = flags & (0x100 << i);
        const text = heading && !unlocked ? "？？？" : sources.get(offset);
        const height = name ? 40 : 36;
        const width = heading && i === 1 ? 194 : 80;
        const stretch = heading ? Math.min(1, 180 / width) : 1;
        const c = { ...registers, rdi: i, r15: 0x100 << i, rax: flags, rcx: app, r9: source };
        if (heading) {
            if (unlocked && !skipUnlock) fire(0x45b70a, c);
            int(rbp - 0x48, width);
            memory.write(text + "\0", source);
        }
        [1, height, stretch, 0, spacing, 0].forEach((v, j) => float(rsp + 0x30 + 8 * j, v));
        if (name) int(rsp + 0x58, 3);
        int(rsp + 0xc0, 3);
        change?.(c);
        fire(site, c);
        if (!skipNative && f.callbacks.has(0x29d8b6)) {
            native({ name, title, source, text, x, y, height, stretch, pitch: 40 + spacing }, alter);
        }
        fire(site + 5, c);
    }

    const end = () => fire(0x45bbf3, registers);
    const finish = () => fire(0x2e31e2);
    function draw(changePrior) {
        call("name");
        call("title");
        call("body");
        const top = memory.readUInt16LE(panel + 0x2c8);
        for (let i = 0; i < top; i++) {
            // The caller still submits earlier slots with negative opacity.
            // Poison R9 outside fixture memory so reading their text fails.
            const prior = { skipNative: true, change(c) {
                c.r9 = 0x500000;
                float(rsp + 0x30, (30 - 176 * (top - i)) / 30);
                changePrior?.(c);
            } };
            call("heading", i, prior);
            if (memory.readUInt16LE(state + 2) & (0x100 << i)) call("detail", i, prior);
        }
        for (let i = top; i < top + 2; i++) {
            call("heading", i);
            if (memory.readUInt16LE(state + 2) & (0x100 << i)) call("detail", i);
        }
        end();
        finish();
    }
    return { ...f, call, scroll, registers, draw, end, finish };
}

test("profile blocks keep independent measured names, titles, repeated rows, headings and details", () => {
    const f = fixture();
    f.install();
    f.draw();
    f.draw();
    assert.equal(f.callbacks.size, permanent);
    assert.equal(f.timers.size, 0);
    const [pending, ...sampled] = f.events;
    assert.deepEqual([pending.type, pending.game, pending.state, pending.occurrenceId, pending.capturedNs],
        ["profile", "sen3", "pending", 1, "123456789"]);
    assert.deepEqual(pending.blocks.map(b => b.text), [0x18, 0x20, 0x30, 0x38, 0x58, 0x40, 0x60].map(k => sources.get(k)));
    assert.deepEqual(pending.blocks[1].hidden, [[0, 5]]);
    assert.deepEqual(pending.blocks[1].rows[0], { start: 5, end: 7, x: 1024, y: 350, height: 36, width: 58.5 });
    assert.deepEqual(pending.blocks[2].rows.map(r => [r.start, r.end, r.y]), [[0, 2, 394], [3, 5, 438], [6, 8, 482]]);
    assert.equal(pending.blocks[5].rows[0].width, 180);
    assert.deepEqual(sampled.map(e => e.blockIndex), [0, 1, 2, 3, 4, 5, 6]);
    assert.ok(sampled.every(e => e.occurrenceId === 1 && e.state === "sampled"));
    assert.deepEqual(sampled[0].runs[0].advances, [37 * 40 / 48, 37 * 40 / 48]);
    assert.equal(sampled[1].runs[0].text, "仮題");
    assert.deepEqual(sampled[3].runs.map(r => [r.x, r.y]), [[802, 574], [802, 614]]);
    assert.equal(sampled[5].runs[0].advances[0], 37 * 36 * Math.fround(180 / 194) / 48);
    assert.deepEqual(sampled[6].runs.map(r => [r.x, r.y]), [[1026, 750], [1026, 794], [1026, 838]]);
});

test("only the two settled slots and actual unlocked calls qualify, never placeholders or off-page entries", () => {
    const f = fixture({ flags: 0x1d01 });
    f.install();
    f.write(record + 0x40, 0);
    f.write(record + 0x60, 0);
    f.draw();
    f.fire(0x46feae, { rcx: panel });
    f.scroll(1);
    f.float(panel + 0x310, -175.99995);
    f.draw();
    f.scroll(1);
    f.draw();
    f.scroll(2);
    f.draw();
    f.scroll(0);
    f.draw();
    const displays = f.events.filter(e => e.state === "pending");
    assert.deepEqual(displays.map(e => e.occurrenceId), [1, 2, 3, 4]);
    assert.deepEqual(displays.map(e => e.blocks.slice(3).map(b => b.text)), [
        ["見出し\n後段", "甲\n乙\n丙"], ["三", "三行目"], ["三", "三行目", "四", "四行目"], ["見出し\n後段", "甲\n乙\n丙"],
    ]);
    assert.equal(displays[0].blocks[1].text, "#147c別題");
    assert.equal(displays[1].blocks[3].rows[0].y, 750);
    assert.equal(displays[2].blocks[3].rows[0].y, 574);
    assert.deepEqual(f.events.filter(e => e.state === "invalidated").map(e => e.reason),
        ["scroll", "replaced", "replaced"]);
});

test("prior slots cannot leak text or excuse visible, nonfinite or malformed calls", () => {
    const f = fixture({ flags: 0xf01 });
    f.install();
    f.scroll(2);
    for (const offset of [0x38, 0x40, 0x58, 0x60]) f.write(record + offset, 0x500001);
    f.draw();
    assert.deepEqual(f.events[0].blocks.map(b => b.text), [0x18, 0x20, 0x30, 0x48, 0x68, 0x50, 0x70].map(k => sources.get(k)));
    assert.deepEqual(f.events.slice(1).map(e => e.blockIndex), [0, 1, 2, 3, 4, 5, 6]);
    for (const change of [
        ...[0, 0.5, 1, NaN, -Infinity].map(opacity => f => f.float(rsp + 0x30, opacity)),
        (f, c) => { c.rdi = -1; }, (f, c) => { c.r15 = 0x200; }, (f, c) => { c.rcx = 0; },
    ]) {
        const bad = fixture();
        bad.install();
        bad.scroll(1);
        bad.draw(c => change(bad, c));
        assert.deepEqual(bad.events, []);
        assert.equal(bad.callbacks.size, permanent);
    }
});

test("a new selection with identical text and a fresh visit each receive a separate occurrence", () => {
    const f = fixture({ flags: 1, count: 2 });
    f.install();
    f.draw();
    f.memory.copy(f.memory, record + 0x78, record, record + 0x78);
    f.registers.rsi += 0x78;
    f.write(item + 0x18, f.registers.rsi);
    f.draw();
    f.finish();
    f.draw();
    f.word(state + 2, 0x101);
    f.draw();
    assert.deepEqual(f.events.filter(e => e.state === "pending").map(e => [e.occurrenceId, e.blocks.length]),
        [[1, 3], [2, 3], [3, 3], [4, 5]]);
    assert.deepEqual(f.events.filter(e => e.state === "invalidated").map(e => e.reason),
        ["replaced", "not-drawn", "replaced"]);
});

test("profile scroll, selection, list, tab and menu exits retire only the matching owner", () => {
    for (const [site, register, owner] of [
        [0x46feae, "rcx", panel], [0x475aea, "rcx", panel], [0x447dd0, "rbx", list],
        [0x398105, "rcx", menu], [0x39847a, "rcx", menu], [0x398715, "rcx", menu],
    ]) {
        const f = fixture({ native: false });
        f.install();
        f.draw();
        f.fire(site, { [register]: owner + 8 });
        assert.equal(f.events.length, 1);
        f.fire(site, { [register]: owner });
        f.draw();
        assert.deepEqual(f.events.map(e => [e.occurrenceId, e.state]), [[1, "pending"], [1, "invalidated"], [2, "pending"]]);
    }
});

test("wrong dispatch, preview, stale selection, variant, visibility and transition all lose binding", () => {
    for (const fault of [
        f => f.write(rsp + 0x318, 0), f => f.write(rsp + 0x3f8, 0), f => f.word(menu + 0x58, 4),
        f => f.write(menu + 0x238, panel + 8), f => f.word(list + 0x7ea, 0), f => f.word(list + 0x7ec, 3),
        f => f.word(list + 0x800, 2), f => f.write(entries + 8, 0), f => f.word(item + 0x12, 4),
        f => f.word(panel + 0x2c2, 5), f => f.float(panel + 0x144, 0.8), f => f.float(rbp - 0x6c, 0.9),
        f => f.int(table + 0x48, 0), f => f.write(table, 0), f => f.write(table + 0x50, record + 2 ** 32),
        f => f.word(state, 11), f => f.word(state + 2, 0), f => f.word(state + 2, 0x2001),
        f => f.word(record + 6, 2), f => f.word(record + 4, 0x200), f => f.float(panel + 0x314, 2),
        f => f.scroll(3), f => f.float(rbp - 0x20, NaN), f => { f.memory[app + 0x2452] = 1; },
    ]) {
        const f = fixture({ native: false });
        f.install();
        f.draw();
        fault(f);
        f.call("name");
        assert.deepEqual(f.events.map(e => e.state), ["pending", "invalidated"], String(fault));
    }
});

test("incomplete, conflicting, locked or changed source calls never publish a display", () => {
    for (const fault of [
        f => f.call("heading", 0, { skipUnlock: true }),
        f => f.call("heading", 2),
        f => f.call("heading", 0, { change: () => f.memory[rbp + 0x70] ^= 1 }),
        f => f.call("heading", 0, { change: () => f.float(rsp + 0x30, 0.5) }),
        f => f.call("detail", 0),
        f => f.call("heading", 0, { change: c => { c.r15 = 0x200; } }),
        f => { f.call("heading"); f.call("detail"); f.memory[pointer(0x30)] ^= 1; },
        f => { f.call("heading"); f.call("detail"); f.word(state + 2, 1); },
    ]) {
        const f = fixture({ flags: 0x101 });
        f.install();
        f.call("name");
        f.call("title");
        f.call("body");
        fault(f);
        f.end();
        f.finish();
        assert.deepEqual(f.events, [], String(fault));
        assert.equal(f.callbacks.size, permanent);
    }
});

test("a failed native row leaves its OCR envelope and independently measured siblings intact", () => {
    for (const alter of [
        (f, { stack }) => f.write(stack + 0x878, pointer(0x30) + 1),
        (f, { frame }) => f.float(frame + 0x188, 0.5),
        (f, { frame }) => f.float(frame - 0x60, 1025),
        (f, { parser }) => f.write(parser, pointer(0x20)),
        f => f.int(keys, 1),
    ]) {
        const f = fixture({ flags: 1 });
        f.install();
        f.call("name");
        f.fire(0x45b297, {}, 2);
        f.call("title");
        f.call("body", 0, { alter: info => alter(f, info) });
        f.end();
        assert.equal(f.events[0].blocks[2].rows.length, 3);
        assert.deepEqual(f.events.slice(1).map(e => e.blockIndex), [0, 1]);
    }
});

test("profile installation rolls back, lost returns expire, failed native hooks retain source alone", () => {
    for (const options of [...Array.from(guards.keys(), mismatch => ({ mismatch })),
        { fail: 0x39847a }, { flushFailure: 1 }, { clock: () => null }]) {
        const f = fixture(options);
        assert.throws(f.install);
        assert.equal(f.callbacks.size, 0);
    }
    for (const options of [{ fail: 0x45b297 }, { flushFailure: 2 }, {}]) {
        const f = fixture(options);
        f.install();
        f.call("name");
        for (const timer of f.timers) timer();
        f.end();
        assert.equal(f.callbacks.size, permanent);
        assert.equal(f.timers.size, 0);
        assert.deepEqual(f.events, []);
    }
    for (const options of [{ fail: 0x29d8b6 }, { fail: 0x305970 }, { native: false }]) {
        const f = fixture(options);
        f.install();
        f.draw();
        assert.equal(f.callbacks.size, permanent);
        assert.deepEqual(f.events.map(e => e.state), ["pending"]);
    }
});
