const assert = require("node:assert/strict");
const test = require("node:test");
const vm = require("node:vm");
const { descriptionFixture, frames, script, image, app, field, cursor, text, rsp, rbp, keys } =
    require("./sen3-description-fixture.cjs");

const observer = ["sen3_sample", "sen3_battle", "sen3"].map(script).join("\n") + "\ninstallBattle";
const guards = new Map([
    [0x20261c, "e8efed0f00"], [0x202621, "f3440f101d72705e00"], [0x20253f, "e89c331000"],
    [0x2063d1, "48899168080000"], [0x2008c0, "40534883ec60"], [0x204849, "898770080000"],
    [0x2e2a50, "488bc4574154"],
]);
const battle = 0x20000, panel = 0x24000, actor = 0x28000, row = actor + 0x18, box = 0x30000, key = 0x31000;
const { parser, scratch, stack, frame } = frames(0x6b0);

function fixture({ mode = 2, ...options } = {}) {
    const f = descriptionFixture({ observer, guards, parser, scratch, stack, frame,
        x: 100, y: 728, height: 36, pitch: 40 }, options);
    const { write, word, int, float, memory, fire } = f;
    for (const [a, v] of [
        [field, image + 0x801a20], [field + 0x5a778, battle], [battle, image + 0x7f07f0],
        [battle + 0x2d80, panel], [panel, image + 0x7f8218], [panel + 0x868, actor],
        [actor, image + 0x7ebb58], [actor + 8, battle], [row, key + 1], [row + 0xa8, cursor + 1],
        [panel + 0x14d8, box], [box, image + 0x80f668], [rbp + 0x98, row], [rbp + 0xa8, actor],
        [rsp + 0x1d8, image + 0x48a7ac], [rsp + 0x208, image + 0x2e1f4a], [rsp + 0x248, image + 0x2e3068],
    ]) write(a, v);
    memory[field + 0x5a774] = memory[panel + 0x13e2] = 1;
    int(actor + 0x360, 1);
    int(panel + 0x870, mode);
    memory[panel + 0xb0] = 9;
    memory[panel + 0x13d1] = 127;
    memory.write("test-key", key);
    memory.write("test-key", panel + 0x13b0);
    float(panel + 0x5c, 1);
    float(panel + 0x13e4, -0.016);
    word(box + 0x2b0, 32);
    word(box + 0x2b4, 16);
    float(rbp + 0x90, 76);
    float(rbp + 0x94, 716);
    int(rsp + 0x20, -1);
    int(rsp + 0x48, 0xa0201000 | 0);
    float(rsp + 0x30, 1);
    float(rsp + 0x38, 36);
    float(rsp + 0x40, 1);
    float(rsp + 0xb8, 1);

    const enter = (owner = field, thread = 1) => fire(0x2e2a50, { rcx: owner }, thread, "onEnter");
    const finish = () => fire(0x2e2a50, { rax: 0x80000001 }, 1, "onLeave");
    const regs = { rsp, rbp, rdi: panel, r13: actor, r12: row, rbx: box };
    const before = changes => fire(0x20261c, { ...regs, rcx: app, r9: cursor, ...changes });
    const after = changes => fire(0x202621, { ...regs, ...changes });
    const shadow = (i, alter) => f.run(i, () => {
        write(stack + 0x4c0, image + 0x305c64);
        float(frame - 0x60, 101);
        float(frame - 0x68, 729 + 40 * i);
        float(frame + 0x188, 160 / 255);
        alter?.();
    });
    const body = (i, alter) => f.run(i, () => {
        write(stack + 0x4c0, image + 0x305ddd);
        float(frame - 0x60, 100);
        float(frame + 0x188, 1);
        alter?.();
    });
    const rows = () => { for (const i of [0, 1]) { f.wrap(); shadow(i); body(i); } };
    return { ...f, enter, finish, before, after, shadow, body, rows };
}

test("the battle panel binds exact Japanese and key once, measuring only each unshifted body", () => {
    const f = fixture();
    f.install();
    f.enter();
    f.before();
    assert.equal(f.callbacks.size, guards.size + 2);
    f.fire(0x305970, {}, 2);
    f.fire(0x29d8b6, {}, 2);
    f.rows();
    f.after();
    assert.equal(f.finish().rax.a, 0x80000001);
    for (let i = 0; i < 4; i++) {
        f.fire(0x2063d1, { rcx: panel, rdx: actor });
        f.enter(); f.before(); f.after(); f.finish();
    }
    const base = { type: "battle", game: "sen3", occurrenceId: 1 };
    const advances = [27.75, 29.25, 27.75];
    assert.deepEqual(f.events, [
        { ...base, state: "pending", capturedNs: "123456789", text, identity: { key: "test-key" },
            origin: { x: 100, y: 728 } },
        { ...base, state: "sampled", runs: [
            { text: " 仮𠮷", x: 100, y: 728, height: 36, advances },
            { text: "表示。", x: 100, y: 768, height: 36, advances },
        ] },
    ]);
    assert.equal(f.callbacks.size, guards.size);
    assert.equal(f.timers.size, 0);
});

test("an action reveal binds the full panel, with a fresh lifetime on each change of mode", () => {
    const f = fixture({ mode: 3 });
    f.install();
    for (const mode of [3, 3, 2, 3]) {
        f.int(panel + 0x870, mode);
        f.enter(); f.before(); f.rows(); f.after(); f.finish();
    }
    f.fire(0x2008c0, { rcx: panel });
    assert.deepEqual(f.events.map(e => [e.occurrenceId, e.reason ?? e.state]), [
        [1, "pending"], [1, "sampled"], [1, "replaced"],
        [2, "pending"], [2, "sampled"], [2, "replaced"],
        [3, "pending"], [3, "sampled"], [3, "panel-close"],
    ]);
    assert.deepEqual(f.events[0].identity, { key: "test-key" });
    assert.equal(f.events[0].text, text);
    assert.deepEqual(f.events[1].runs.map(r => [r.x, r.y, r.height]), [[100, 728, 36], [100, 768, 36]]);
});

test("mode changes during measurement and the action placeholder retire pending rows", () => {
    const f = fixture({ mode: 3 });
    f.install(); f.enter(); f.before(); f.rows();
    f.int(panel + 0x870, 2);
    f.after(); f.finish();
    f.int(panel + 0x870, 3);
    f.enter(); f.before(); f.rows();
    f.fire(0x20253f, { rdi: panel });
    f.after(); f.finish();
    assert.deepEqual(f.events.map(e => e.reason ?? e.state), ["pending", "binding-lost", "pending", "placeholder"]);
    assert.equal(f.timers.size, 0);
    assert.equal(f.callbacks.size, guards.size);
});

test("both modes require a verified pass, direct selection and opaque full panel", () => {
    const outside = fixture();
    outside.install();
    outside.before();
    outside.enter(field + 8); outside.before(); outside.finish();
    outside.enter(field, 2); outside.before(); outside.finish();
    assert.deepEqual(outside.events, []);
    for (const change of [
        () => ({ rcx: app + 8 }), () => ({ r13: actor + 8 }), () => ({ r12: row + 8 }),
        () => ({ r9: cursor + 1 }), () => ({ rbx: box + 8 }),
        ...[field, field + 0x5a778, battle, battle + 0x2d80, panel, panel + 0x868, panel + 0x14d8,
            box, actor, actor + 8, row, row + 0xa8, rbp + 0x98, rbp + 0xa8, rsp + 0x1d8, rsp + 0x208, rsp + 0x248]
            .map(address => f => { f.write(address, 0); }),
        ...[field + 0x5a774, panel + 0xb0, panel + 0x13e2, panel + 0x13d1, panel + 0x13b0, key]
            .map(address => f => { f.memory[address] = 0; }),
        f => { f.memory[panel + 0x13b0] ^= 1; }, f => { f.memory[panel + 0x1688] = 1; },
        f => { f.int(panel + 0x870, 1); }, f => { f.int(panel + 0x870, 4); },
        f => { f.int(actor + 0x360, 0x4001); }, f => { f.int(actor + 0x360, 0x200001); },
        f => { f.float(panel + 0x13e4, 0.05); }, f => { f.float(panel + 0x5c, 0.5); },
        f => { f.float(rbp + 0x94, NaN); }, f => { f.int(rsp + 0x20, 0); },
        ...[0x30, 0x38, 0x40, 0x48, 0x50, 0x58, 0xb8, 0xc0].map(n => f => { f.float(rsp + n, 2); }),
    ]) {
        for (const mode of [2, 3]) {
            const f = fixture({ mode });
            f.install(); f.enter(); f.before(); f.after(); f.finish();
            const regs = change(f);
            f.enter(); f.before(regs); f.before(regs);
            assert.deepEqual(f.events.map(e => e.reason ?? e.state), ["pending", "binding-lost"], String(change));
        }
    }
});

test("a real visibility bonus can expose Japanese, with identity only for a corroborated key", () => {
    for (const copied of [true, false]) {
        const f = fixture();
        f.memory[panel + 0x13d1] = 0;
        f.memory[panel + 0x13e0] = 1;
        if (!copied) f.memory[panel + 0x13b0] = 0;
        f.int(rsp + 0x20, 0xffff6f33 | 0);
        f.install(); f.enter(); f.before(); f.rows(); f.after(); f.finish();
        assert.deepEqual(f.events.map(e => e.state), ["pending", "sampled"]);
        assert.equal("identity" in f.events[0], copied);
        f.memory[panel + 0x13b0] = 1;
        f.enter(); f.before();
        assert.equal(f.events.at(-1).reason, "binding-lost");
    }
});

test("placeholder, target changes and close/reopen retire before same-text reselection", () => {
    for (const [site, register, reason] of [
        [0x20253f, "rdi", "placeholder"], [0x2063d1, "rcx", "selection-changed"],
        [0x2008c0, "rcx", "panel-close"], [0x204849, "rdi", "panel-open"],
    ]) {
        const f = fixture();
        f.install(); f.enter(); f.before();
        f.fire(site, { [register]: panel + 8, rdx: 0 });
        assert.equal(f.events.length, 1);
        f.fire(site, { [register]: panel, rdx: actor + 0x1000 });
        assert.equal(f.timers.size, 0);
        f.after(); f.finish();
        f.enter(); f.before(); f.after(); f.finish();
        f.enter(); f.finish();
        assert.deepEqual(f.events.map(e => [e.occurrenceId, e.reason ?? e.state]), [
            [1, "pending"], [1, reason], [2, "pending"], [2, "not-drawn"],
        ]);
    }
});

test("a new actor with the same key, layout changes and changed bytes cannot reuse an occurrence", () => {
    const f = fixture({ lookup: false });
    f.install(); f.enter(); f.before(); f.after(); f.finish();
    const other = actor + 0x1000;
    f.memory.copy(f.memory, other, actor, actor + 0x400);
    f.write(panel + 0x868, other);
    f.write(rbp + 0x98, other + 0x18);
    f.write(rbp + 0xa8, other);
    const selection = { r13: other, r12: other + 0x18 };
    f.enter(); f.before(selection); f.after(selection); f.finish();
    f.float(rbp + 0x90, 79);
    f.enter(); f.before(selection);
    f.memory[cursor] ^= 1;
    f.after(selection); f.finish();
    assert.deepEqual(f.events.map(e => [e.occurrenceId, e.reason ?? e.state]), [
        [1, "pending"], [1, "replaced"], [2, "pending"], [2, "replaced"], [3, "pending"], [3, "binding-lost"],
    ]);
    assert.equal(f.events[4].origin.x, 103);
    assert.equal(f.events[2].identity.key, "test-key");
});

test("unexpected shadow, body, flush or glyph evidence never yields an approximate or partial sample", () => {
    for (const fault of [
        f => f.body(0), f => { f.shadow(0); f.shadow(0); f.body(0); },
        f => { f.shadow(0); f.body(1); }, f => { f.shadow(0); f.body(0); f.body(0); },
        ...[
            f => f.write(stack + 0x4c0, image + 0x305ce8), f => f.float(frame - 0x60, 100),
            f => f.float(frame + 0x188, 1), f => f.write(stack + 0x878, cursor + 2),
        ].map(alter => f => { f.shadow(0, () => alter(f)); f.body(0); }),
        ...[
            f => f.float(frame + 0x188, 0.5), f => f.write(stack + 0x4c0, image + 0x305c64),
            f => f.int(keys, 0), f => f.float(frame - 0x68, 729), f => f.write(parser, cursor + 1),
        ].map(alter => f => { f.shadow(0); f.body(0, () => alter(f)); }),
    ]) {
        const f = fixture();
        f.install(); f.enter(); f.before(); f.wrap(); fault(f);
        f.wrap(); f.shadow(1); f.body(1); f.after(); f.finish();
        assert.deepEqual(f.events.map(e => e.state), ["pending"], String(fault));
        assert.equal(f.callbacks.size, guards.size);
        assert.equal(f.timers.size, 0);
    }
});

test("English only and unavailable native runs keep a bounded current binding without a hot listener", () => {
    for (const options of [{ lookup: false }, { native: false }, { fail: 0x29d8b6 }, { source: "仮\n仮" }]) {
        const f = fixture(options);
        f.install(); f.enter(); f.before();
        assert.equal(f.callbacks.size, guards.size);
        assert.equal(f.timers.size, 0);
        f.after(); f.finish(); f.enter(); f.finish();
        assert.deepEqual(f.events.map(e => e.reason ?? e.state), ["pending", "not-drawn"]);
        assert.deepEqual(f.events[0].identity, { key: "test-key" });
    }
});

test("guard or install failure detaches only battle hooks", () => {
    for (const options of [{ mismatch: 0x202621 }, { fail: 0x2e2a50 }, { flushFailure: 1 }, { clock: () => null }]) {
        const f = fixture(options);
        const siblings = [[0x2e31cc, () => {}], [0x2e31d5, () => {}]];
        for (const [site, callback] of siblings) f.callbacks.set(site, callback);
        assert.throws(f.install, /site mismatch|mock (attach|flush) failed|clock unavailable/);
        assert.deepEqual([...f.callbacks], siblings);
    }
});

test("optional observers report independent installation results after ordinary readiness", () => {
    for (const status of [undefined, "ready", "unavailable"]) {
        const events = [];
        const pointer = offset => ({ offset, equals: other => other?.offset === offset,
            readByteArray: () => Uint8Array.from([0x89, offset === 0x489239 ? 0x83 : 0xbb, 0xb0, 0, 0, 0]).buffer });
        const mainModule = {
            name: "ed8_3_PC_JP.exe", enumerateRanges: () => [{ base: 0, size: 1 }],
            base: { add: pointer },
        };
        const clock = () => "123456789";
        vm.runInNewContext(script("sen3"), {
            Process: { arch: "x64", mainModule },
            Memory: { scanSync: (_, __, signature) => [{ address: pointer(signature) }] },
            Interceptor: { attach() {}, flush() {} },
            createActiveSampler: () => ({ captureTime: clock }),
            installNotebook() { throw new Error("mock notebook failure"); },
            installBattle: status && ((image, captureTime) => {
                assert.equal(image, mainModule);
                assert.equal(captureTime, clock);
                if (status === "unavailable") throw new Error("mock private details");
            }),
            installBook: status && (() => {
                if (status === "ready") throw new Error("mock book failure");
            }),
            installProfile: status && (() => {
                if (status === "unavailable") throw new Error("mock profile failure");
            }),
            send: e => events.push(structuredClone(e)),
        });
        assert.deepEqual(events, [
            { type: "ready" }, { type: "notebook-hook", game: "sen3", state: "unavailable" },
            ...(status ? [
                { type: "battle-hook", game: "sen3", state: status },
                { type: "book-hook", game: "sen3", state: status === "ready" ? "unavailable" : "ready" },
                { type: "profile-hook", game: "sen3", state: status },
            ] : []),
        ]);
    }
});
