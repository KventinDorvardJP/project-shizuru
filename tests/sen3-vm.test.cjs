const assert = require("node:assert/strict");
const test = require("node:test");
const { descriptionFixture, frames, script, image, app, field, rsp, rbp } = require("./sen3-description-fixture.cjs");

const guards = new Map([
    [0x2e2a60, "48c740b8feffffff"], [0x3750fa, "488982b8020000"],
    [0x388d0d, "e87ea9ebffe984060000"], [0x38939b, "488b83b8020000"], [0x2e31dd, "498be3415f"],
]);
const game = app + 0x36f448;
const owner = 0x80000, info = 0x81000, panel = 0x82000, texture = 0x83000, item = 0x84000;
const table = 0x86000, row = 0x87078, strings = 0x88000;
const fieldStack = rsp + 0x380;
const setter = { rdi: owner, rdx: panel, rax: row, rsi: item, rbp: 0 };
const normal = { rsp, rbp, rbx: panel, rcx: texture, rsi: 7 };
const states = f => f.events.filter(e => e.type === "vm").map(e => e.state);

function fixture({ shared = false, ...options } = {}) {
    const sites = new Map(guards);
    let observer = script("sen3_vm") + "\ninstallVm";
    if (shared) {
        const book = script("sen3_book");
        for (const [, rva, bytes] of book.matchAll(/(?:\[|guard\()(0x[0-9a-f]+), "([a-f0-9 ]+)"/g)) {
            sites.set(Number(rva), bytes.replaceAll(" ", ""));
        }
        observer = [book, script("sen3_vm"), "(image, clock) => installVm(image, clock, installBook(image, clock))"].join("\n");
    }
    const f = descriptionFixture({ ...frames(0x590), observer, guards: sites, x: 1, y: 2, height: 32, pitch: 36 }, options);
    const { memory, write, word, int, float, fire } = f;
    function select(key = 7, card = item, flag = 0) {
        word(row, key);
        word(panel + 0x2c0, key);
        word(card + 0x2b0, key);
        fire(0x3750fa, { ...setter, rsi: card, rbp: flag });
        memory[panel + 0x2d7] = flag;
        const u = key % 6 * 300, v = 2576 + Math.floor(key / 6) * 160;
        [u, v, u + 300, v + 160].forEach((n, i) => float(rsp + 0x38 + i * 8, n / 4096));
    }
    for (const [a, v] of [
        [field + 0x8d8, app], [game + 0x48, owner], [owner + 0x118, table], [owner + 0x1a8, info],
        [info, image + 0x809660], [info + 0x290, panel], [panel, image + 0x8095a8], [panel + 0x290, texture],
        [panel + 0x2b8, row], [table + 0x40, row - 0x78], [rsp + 0x208, image + 0x3877e4],
        [rsp + 0x240, owner], [rsp + 0x248, image + 0x35c8ce], [rsp + 0x298, image + 0x35c46c],
        [rsp + 0x378, image + 0x2e2fad], [rsp + 0x60, rbp - 0x70], [rsp + 0x68, rbp - 0x60],
    ]) write(a, v);
    memory[game] = 1;
    int(game + 8, 8);
    int(table + 0x38, 45);
    word(panel + 0x2c2, 2);
    int(texture + 0x28, 4096);
    int(texture + 0x2c, 4096);
    int(texture + 0x9c, 1);
    for (const [a, n] of [
        [panel + 0x144, 1], [rbp - 0x64, 1], [rbp - 0x80, 1645], [rbp - 0x7c, 580], [rsp + 8, 1645],
        [rsp + 0x20, -80], [rsp + 0x28, 150], [rsp + 0x30, 80],
    ]) float(a, n);
    [8, 32, 48, 64, 80, 96, 112].forEach((offset, n) => {
        const p = strings + 0x400 * n;
        write(row + offset, p + (n & 1));
        memory.write("例𠮷\n　" + n + "\0", p);
    });
    select(); // Values alone cannot replace an observed setter.
    const begin = () => fire(0x2e2a60, { rsp: fieldStack, rcx: field });
    const draw = (changes, t) => fire(0x388d0d, { ...normal, ...changes }, t);
    const returned = (changes, t) => fire(0x38939b, { rsp, rbx: panel, rax: 0, ...changes }, t);
    const finish = (stack = fieldStack, t) => fire(0x2e31dd, { rsp: stack }, t);
    const pass = (key = 7) => { begin(); draw({ rsi: key }); returned(); finish(); };
    return { ...f, select, begin, draw, returned, finish, pass };
}

test("VM requires the observed setter, matching sprite return and complete field pass", () => {
    for (const shared of [false, true]) {
        const f = fixture({ shared });
        f.install();
        f.pass();
        assert.deepEqual(f.events, []);
        f.select();
        f.begin();
        f.draw();
        f.returned();
        assert.deepEqual(f.events, []);
        f.finish();
        const [event] = f.events;
        assert.deepEqual(event, {
            type: "vm", game: "sen3", state: "displayed", occurrenceId: 1, capturedNs: "123456789", key: 7,
            strip: [1495, 660, 1795, 820], uv: [300, 2736, 600, 2896],
            fields: { name: "例𠮷\n　0", range: "例𠮷\n　1", flight: "例𠮷\n　2", skill: "例𠮷\n　3",
                body: "例𠮷\n　4", ability: "例𠮷\n　5", magic: "例𠮷\n　6" },
        });
        f.select();
        f.pass();
        assert.deepEqual(f.events[1], { type: "vm", game: "sen3", occurrenceId: 1, state: "redraw", capturedNs: "123456789" });
        assert.equal(f.timers.size, 1);
        f.select(7, item + 0x1000);
        f.pass();
        f.select(0);
        f.pass(0);
        assert.deepEqual(states(f), ["displayed", "redraw", "invalidated", "displayed", "invalidated", "displayed"]);
        assert.deepEqual(f.events.map(e => e.occurrenceId), [1, 1, 1, 2, 2, 3]);
        assert.deepEqual(f.events.at(-1).uv, [0, 2576, 300, 2736]);
        f.select(0, item, 1);
        f.pass(0);
        assert.equal(f.events.at(-1).reason, "selection-changed");
        assert.equal(f.timers.size, 0);
    }
});

test("opening hand, deck, thumbnails, enlarged and mismatched sprite calls never lend targets", () => {
    for (const change of [
        f => f.write(rsp + 0x248, image + 0x35c8b3), f => f.write(rsp + 0x248, image + 0x38768c),
        f => f.write(rsp + 0x208, image + 1), f => f.write(rsp + 0x378, image + 1),
        f => f.write(rsp + 0x240, owner + 8), f => f.write(rsp + 0x298, image + 1),
        f => f.int(game + 8, 3), f => f.write(game + 0x48, 0), f => f.write(info + 0x290, panel + 8),
        f => f.write(panel, 0), f => f.write(owner + 0x118, 0), f => f.write(table + 0x40, row - 0x79),
        f => f.int(table + 0x38, 1), f => f.word(item + 0x2b0, 1), f => f.word(panel + 0x2c0, 1),
        f => f.word(panel + 0x2c2, 1), f => f.word(row, 1), f => f.write(panel + 0x2b8, row + 0x78),
        f => f.word(panel + 0x2d7, 1), f => f.int(texture + 0x28, 2048), f => f.int(texture + 0x9c, 0),
        f => f.int(panel + 0x28, 1), f => f.float(panel + 0x144, 0.75), f => f.float(rbp - 0x64, 0.4),
        f => { f.int(panel + 0x28, 0x10000); f.write(panel + 0x278, owner); f.float(owner + 0x144, 0.9); },
        f => f.float(rbp - 0x80, 1644), f => f.float(rbp - 0x7c, NaN), f => f.float(rsp + 8, 1644),
        f => f.float(rsp + 0x20, -81), f => f.float(rsp + 0x28, 149), f => f.float(rsp + 0x30, 81),
        f => f.float(rsp + 0x58, 0.1), f => f.write(rsp + 0x60, 0), f => f.int(rsp + 0x70, 1),
        ...[0x38, 0x40, 0x48, 0x50].map(offset => f => f.float(rsp + offset, 0.5)),
        f => f.write(row + 64, 0), f => f.memory.fill(1, strings, strings + 512),
    ]) {
        const f = fixture();
        f.install();
        f.select();
        change(f);
        f.pass();
        assert.deepEqual(states(f), [], String(change));
    }
});

test("only a selected normal draw can report bounded binding diagnostics", () => {
    const f = fixture();
    f.install();
    f.begin();
    f.finish();
    f.pass();
    f.select();
    for (const site of [0x35c8b3, 0x38768c]) {
        f.write(rsp + 0x248, image + site);
        f.pass();
    }
    f.write(rsp + 0x248, image + 0x35c8ce);
    f.select(7, item, 1);
    f.begin();
    f.returned();
    f.finish();
    f.select();
    f.float(panel + 0x144, 0.9);
    f.pass();
    assert.deepEqual(f.events, []);
    f.float(panel + 0x144, 1);
    for (let i = 0; i < 10; i++) {
        f.begin();
        f.draw();
        f.returned({ rax: 17 });
        f.finish();
    }
    assert.deepEqual(f.events, [{ type: "vm-hook", game: "sen3", state: "warning", reason: "vm-return" }]);
    f.pass();
    assert.deepEqual(states(f), ["displayed"]);
});

test("missed, duplicate, torn and cross-thread draws retire even on identical selection", () => {
    for (const badPass of [
        f => { f.begin(); f.finish(); },
        f => { f.begin(); f.draw(); f.finish(); },
        f => { f.begin(); f.draw(); f.returned(); f.draw(); f.returned(); f.finish(); },
        f => { f.begin(); f.draw(); f.returned(); f.finish(fieldStack + 8); },
        f => { f.begin(); f.draw(); f.returned({}, 2); f.finish(); },
        f => { f.begin(); f.draw(); f.returned({ rax: 17 }); f.finish(); },
        f => { f.begin(); f.draw(); f.returned(); f.finish(fieldStack, 2); },
        f => { f.begin(); f.draw(); f.returned(); f.begin(); f.finish(); },
        f => { f.begin(); f.draw(); f.select(6); f.returned(); f.finish(); },
        f => { f.begin(); f.draw(); f.returned(); f.word(panel + 0x2c0, 8); f.finish(); },
        f => { f.begin(); f.draw(); f.returned(); f.memory[strings] ^= 1; f.finish(); },
        f => { f.memory[strings + 0xc00] ^= 1; f.pass(); },
        f => { f.write(row + 0x40, strings); f.pass(); },
        f => { f.select(99); f.pass(99); },
        f => { f.fire(0x3750fa, { ...setter, rax: 0 }); f.pass(); },
        f => { for (const expire of f.timers) expire(); },
    ]) {
        const f = fixture();
        f.install();
        f.select();
        f.pass();
        badPass(f);
        assert.deepEqual(states(f), ["displayed", "invalidated"], String(badPass));
        assert.equal(f.timers.size, 0);
    }
});

test("VM install guards and rolls back failed hooks, preserving an installed book observer", () => {
    for (const option of [{ clock: () => null }, { flushFailure: 1 }, { fail: 0x38939b },
        ...[...guards.keys()].map(mismatch => ({ mismatch }))]) {
        const f = fixture(option);
        assert.throws(f.install);
        assert.equal(f.callbacks.size, 0);
    }
    const f = fixture({ shared: true, fail: 0x38939b });
    assert.throws(f.install);
    assert.equal(f.callbacks.has(0x2e31dd), true);
    assert.equal(f.callbacks.has(0x458a93), true);
    assert.equal(f.callbacks.has(0x3750fa), false);
});
