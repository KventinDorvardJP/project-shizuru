const assert = require("node:assert/strict");
const test = require("node:test");
const { descriptionFixture, frames, script, image, app, field, rsp, rbp, cursor, keys, metrics } =
    require("./sen3-description-fixture.cjs");

const observer = ["sen3", "sen3_sample", "sen3_book"].map(script).join("\n") + "\ninstallBook";
const guards = new Map([
    [0x458a93, "410fb7def3440f582528c73900"], [0x458bca, "4c39b720030000"], [0x458bad, "e8de82eaff"],
    [0x446b2c, "664489812a030000"], [0x475ad6, "483991b8020000"], [0x447dba, "6683bbea07000001"],
    [0x398120, "668951580fb7ea"], [0x398475, "48896c2410"], [0x398710, "48895c2408"],
    [0x2e31dd, "498be3415f"],
]);
const { parser, scratch, stack, frame } = frames(0x850);
const menu = 0x1000, panel = 0x1400, list = 0x1900, entries = 0x2300, item = 0x2400;
const table = 0x2600, record = 0x2800, archive = 0x2900, rows = 0x6000;
const x = 784, y = 348, height = 36, pitch = 48;
const pointer = i => cursor + 512 * i;
const permanent = guards.size - 1;

function fixture(lines = ["原文", "原文"], options = {}) {
    const f = descriptionFixture({ observer, guards, parser, scratch, stack, frame, x, y, height, pitch },
        { ...options, source: "" });
    const { write, word, int, float, memory, fire } = f;
    const book = options.event ? menu + 0x88 : item, rec = options.event ? menu + 0xa8 : record;
    for (const [a, v] of [
        [field + 0x5a730, menu], [menu, image + 0x80b0a8], [menu + 0x218, list], [menu + 0x258, panel],
        [list, image + 0x807068], [panel, image + 0x807120], [list + 0x2c0, entries], [entries + 8, item],
        [panel + 0x2b8, book], [book + 0x18, rec], [rec + 0x28, archive],
        [app + 0x20da08, table], [table, image + 0x7fddf8], [table + 0x50, record], [table + 0x58, archive],
        [panel + 0x2d8, rows], [rsp + 0x278, image + 0x450f10], [rsp + 0x358, image + 0x39af69],
    ]) write(a, v);
    for (const [a, v] of [
        [menu + 0x58, options.event ? 10 : 7], [list + 0x7ea, 1], [list + 0x800, 1], [book + 0x12, 9],
        [panel + 0x2c2, 14], [panel + 0x2c4, 15], [panel + 0x328, 7],
    ]) word(a, v);
    int(list + 0x2b8, 2);
    int(table + 0x48, 1);
    int(panel + 0x2d0, lines.length);
    float(panel + 0x144, 1);
    float(rbp - 0x64, 1);
    float(rbp - 0x50, x - 128);
    float(rbp - 0x4c, y - 136);
    for (const [k, v] of [[0x30, 1], [0x38, 36], [0x40, 1], [0x50, 16], [0xb8, 1]]) float(rsp + k, v);
    function page(n) {
        word(panel + 0x32a, n);
        word(panel + 0x32c, n);
    }
    page(1);
    lines.forEach((text, i) => {
        const row = rows + i * 40;
        float(row + 4, pitch * i);
        int(row + 8, text === null ? 0 : 0xff5e5e5e | 0);
        float(row + 12, 1);
        write(row + 16, pointer(i) + 1);
        memory.write((text ?? "") + "\0", pointer(i));
    });
    const common = { rsp, rbp, rdi: panel };
    const begin = () => fire(0x458a93, common);
    const end = () => fire(0x458bca, common);
    const finish = () => fire(0x2e31dd);
    function row(i, change = {}) {
        fire(0x458bad, { ...common, rcx: app, rbx: i, rdx: x, r8: y + pitch * i, r9: pointer(i), ...change });
    }
    function run(i, text = lines[i], { ruby = false, caller = 0x301fc2, prefix, dx = 0, dy = 0, alter } = {}) {
        const source = pointer(i), baseY = y + pitch * i;
        const buffer = ruby ? parser + 0x290 : scratch;
        const n = Buffer.byteLength(text);
        memory.write(text + "\0", buffer);
        write(parser, source);
        float(parser - 0x64, baseY);
        write(stack + 0x720, image + (ruby ? 0x303c70 : 0x304fc5));
        write(stack + 0x698, ruby ? parser : stack + 0x828);
        write(stack + 0x860, image + caller);
        write(stack + 0x878, source + (prefix ? Buffer.byteLength(prefix) : Buffer.byteLength(lines[i]) + 1));
        fire(0x305970, { rsp: stack + 0x720, rbp: ruby ? parser : stack + 0x828, r9: buffer });
        float(frame - 0x60, x + dx);
        float(frame - 0x68, baseY + dy - (ruby ? 15 : 0));
        float(frame + 0x190, ruby ? 21 : height);
        const glyphs = 0x50000;
        Array.from(text).forEach((ch, j) => {
            int(glyphs + 4 * j, j);
            int(keys + 8 * j, ch.codePointAt(0));
            int(metrics + 0x44 + 8 * j, 0x400 + 16 * j);
            word(metrics + 0x400 + 16 * j, 37);
        });
        int(glyphs + 4 * Array.from(text).length, -1);
        alter?.(f);
        fire(0x29d8b6, { rbp: frame, r11: stack, rdi: buffer, rbx: n, r10: glyphs, r15: 0x51000 });
    }
    const draw = () => {
        begin();
        lines.forEach((line, i) => { row(i); if (line) run(i); });
        end();
        finish();
    };
    return { ...f, page, begin, row, run, end, finish, draw };
}

test("books bind complete row calls once, preserving raw indices and a distinct measured title", () => {
    const lines = ["#003c𠮷野", "", "　", "#000c", "𠮷野", ...Array(7).fill(""), "#-656y書名", null, null];
    const f = fixture(lines);
    f.install();
    f.begin();
    assert.equal(f.callbacks.size, permanent + 3);
    f.fire(0x458bad, {}, 2);
    f.fire(0x305970, {}, 2);
    f.fire(0x29d8b6, {}, 2);
    lines.forEach((line, i) => {
        f.row(i);
        if (i === 0 || i === 4) f.run(i, "𠮷野");
        if (i === 12) f.run(i, "書名", { dy: -656 });
    });
    assert.deepEqual(f.events, []);
    f.end();
    f.finish();
    f.int(menu + 0x78, 1);
    f.draw();
    assert.equal(f.callbacks.size, permanent);
    assert.equal(f.timers.size, 0);
    const id = { type: "book", game: "sen3", occurrenceId: 1 };
    const advances = [27.75, 27.75];
    assert.deepEqual(f.events, [
        { ...id, state: "pending", capturedNs: "123456789", blocks: [
            { text: "#-656y書名", hidden: [[0, 6]], rows: [{ start: 0, end: 8, x, y: 268, height, width: 58.5 }] },
            { text: lines.slice(0, 12).join("\n"), hidden: [[0, 5], [11, 16]], rows: [
                { start: 0, end: 7, x, y, height, width: 58.5 },
                { start: 17, end: 19, x, y: 540, height, width: 58.5 },
            ] },
        ] },
        { ...id, state: "sampled", blockIndex: 0, runs: [{ text: "書名", x, y: 268, height, advances }] },
        { ...id, state: "sampled", blockIndex: 1, runs: [
            { text: "𠮷野", x, y, height, advances }, { text: "𠮷野", x, y: 540, height, advances },
        ] },
    ]);
});

test("inline ruby and color draws use verified flush roles and measured integer joins", () => {
    const f = fixture(["春#2Rはる#山#003c川"]);
    f.install();
    f.begin();
    f.row(0);
    f.run(0, "春", { caller: 0x3039a5, prefix: "春#2" });
    f.run(0, "はる", { ruby: true });
    f.run(0, "山", { caller: 0x303d65, prefix: "春#2Rはる#山#003", dx: 27 });
    f.run(0, "川", { dx: 54 });
    f.end();
    assert.deepEqual(f.events[0].blocks[0].hidden, [[1, 7], [8, 13]]);
    assert.deepEqual(f.events[1].runs, [{ text: "春山川", x, y, height, advances: [27, 27, 27.75] }]);
});

test("identical prose across page turns, backtracking, changed selections and reopening is fresh", () => {
    const f = fixture();
    f.install();
    f.draw();
    f.page(2);
    f.draw();
    f.fire(0x446b2c, { rcx: panel });
    f.page(1);
    f.draw();
    f.fire(0x475ad6, { rcx: panel, rdx: item });
    f.draw();
    f.fire(0x475ad6, { rcx: panel, rdx: item + 8 });
    f.draw();
    f.fire(0x398475, { rcx: menu });
    f.draw();
    f.finish();
    assert.deepEqual(f.events.filter(e => e.state === "pending").map(e => e.occurrenceId), [1, 2, 3, 4, 5]);
    assert.deepEqual(f.events.filter(e => e.state === "invalidated").map(e => e.reason),
        ["replaced", "page-changed", "selection-changed", "menu-close", "not-drawn"]);
});

test("category and tab exits retire immediately, scripted books use the embedded selection", () => {
    for (const [site, register, owner] of [[0x447dba, "rbx", list], [0x398120, "rcx", menu], [0x398710, "rcx", menu]]) {
        const f = fixture(["文"], { event: site === 0x398710 });
        f.install();
        f.draw();
        f.fire(site, { [register]: owner + 8 });
        assert.equal(f.events.length, 2);
        f.fire(site, { [register]: owner });
        assert.equal(f.events.at(-1).state, "invalidated");
    }
});

test("previews, help, hidden or shifted rows and stale page bindings revoke lookup", () => {
    for (const change of [
        f => f.write(rsp + 0x358, image + 0x3273e9), f => f.write(rsp + 0x278, 0),
        f => f.word(menu + 0x58, 3), f => f.word(menu + 0x58, 10), f => f.write(menu + 0x258, 0),
        f => f.word(panel + 0x2c0, 1), f => f.word(panel + 0x2c2, 16), f => f.word(item + 0x12, 11),
        f => f.word(list + 0x7ea, 0), f => f.word(list + 0x7ec, 1), f => f.int(list + 0x2b8, 1),
        f => f.write(entries + 8, item + 8), f => f.int(table + 0x48, 0), f => f.write(table + 0x58, archive + 8),
        f => f.word(panel + 0x32c, 2), f => f.page(0), f => f.page(8), f => f.page(99),
        f => f.float(panel + 0x310, 24), f => f.float(panel + 0x144, 0.5), f => f.float(rbp - 0x64, 0),
        f => f.int(panel + 0x2d0, 16), f => f.float(rows + 12, 0), f => f.float(rows + 4, 1),
        f => f.write(rows + 16, cursor + 8), f => { f.memory[cursor] ^= 1; },
    ]) {
        const f = fixture();
        f.install();
        f.draw();
        change(f);
        f.begin();
        assert.deepEqual(f.events.map(e => e.state), ["pending", "sampled", "invalidated"], String(change));
    }
});

test("unaccounted source, conflicting row calls and interrupted loops cannot publish", () => {
    for (const line of ["", "　", "#003c", "#1C不明", "章\\頁", "章\x01頁", "章#-656y頁", "x".repeat(512)]) {
        const f = fixture([line]);
        f.install();
        f.draw();
        assert.deepEqual(f.events, []);
    }
    for (const fault of [
        f => f.row(1), f => f.row(0, { rdx: x - 1 }), f => f.row(0, { r9: cursor + 2 }),
        f => { f.float(rsp + 0x30, 0); f.row(0); }, f => f.fire(0x446b2c, { rcx: panel }),
        f => [...f.timers][0](), f => f.finish(), f => { f.row(0); f.row(1); f.memory[cursor] ^= 1; },
        f => { f.row(0); f.row(1); f.page(2); }, f => { f.row(0); f.row(1); f.float(rbp - 0x4c, 213); },
    ]) {
        const f = fixture();
        f.install();
        f.begin();
        fault(f);
        f.end();
        assert.deepEqual(f.events, [], String(fault));
        assert.equal(f.callbacks.size, permanent);
        assert.equal(f.timers.size, 0);
    }
});

test("native measurement failure leaves independently verified row bounds eligible for OCR", () => {
    for (const options of [{ native: false }, { fail: 0x29d8b6 }, { fail: 0x305970 },
        { fault: f => f.int(keys, 0) }, { fault: f => f.write(stack + 0x878, cursor + 1) },
        { fault: f => f.write(stack + 0x860, image + 0x3039a5) }, { fault: f => f.int(parser - 0x80, 1) },
        { fault: f => f.float(frame + 0x188, 0.5) }, { fault: f => f.float(frame - 0x60, 0) }, { missing: true }]) {
        const f = fixture(["本文"], options);
        f.install();
        f.begin();
        f.row(0);
        if (!options.missing) f.run(0, "本文", { alter: options.fault });
        f.end();
        f.finish();
        assert.deepEqual(f.events.map(e => e.state), ["pending"]);
        assert.equal(f.callbacks.size, permanent);
        assert.equal(f.timers.size, 0);
    }
});

test("failed book installation rolls back only its own hooks", () => {
    for (const options of [{ mismatch: 0x458bad }, { mismatch: 0x2e31dd }, { fail: 0x398475 },
        { flushFailure: 1 }, { clock: () => null }]) {
        const f = fixture(undefined, options);
        const other = () => {};
        f.callbacks.set(0x2e31d5, other);
        assert.throws(f.install, /site mismatch|mock (attach|flush) failed|clock unavailable/);
        assert.deepEqual([...f.callbacks], [[0x2e31d5, other]]);
    }
});
