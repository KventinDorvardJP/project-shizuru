const assert = require("node:assert/strict");
const test = require("node:test");
const { questFixture, menu, list, panel, sheet, table, subject, body, rows, row, items, source } =
    require("./sen3-quest-fixture.cjs");
const { app, image, keys } = require("./sen3-description-fixture.cjs");

const states = f => f.events.map(e => e.state);
const displays = f => f.events.filter(e => e.state === "pending");
const roles = f => displays(f).at(-1)?.blocks.map(b => b.role);
const runs = (f, index) => f.events.findLast(e => e.state === "sampled" && e.blockIndex === index).runs;

test("quest notebook preserves visible Japanese, blank offsets, partial bullets and the real saved order", () => {
    const f = questFixture();
    f.install();
    const baseline = f.callbacks.size;
    const parts = [[31, "依頼𠮷\n　\n補足"], [1, "#666c◆\n・前\n　中\n　次\n・別"],
        [0, "#666c◆\n・後\n　奥\n・続\n　末\n　終\n　外"]];
    f.notebook({ parts });
    f.finish();
    assert.deepEqual(roles(f), ["title", "description", "progress", "progress"]);
    assert.deepEqual(displays(f)[0].blocks.map(b => b.text), ["仮題𠮷", "依頼𠮷\n　\n補足", "・前\n　中\n　次", "・別"]);
    assert.deepEqual(runs(f, 1).map(r => [r.start, r.end, r.x, r.y]), [[0, 3, 736, 498], [6, 8, 736, 594]]);
    assert.equal(f.callbacks.size, baseline);
    assert.equal(f.timers.size, 0);
    f.fire(0x472941, { rbx: panel });
    assert.equal(f.events.at(-1).reason, "scroll");
    f.notebook({ parts, prepare: false, top: 5 });
    f.finish();
    const shown = displays(f)[1];
    assert.deepEqual(shown.blocks.map(b => b.text), ["仮題𠮷", "　中\n　次", "・別", "・後\n　奥", "・続\n　末\n　終"]);
    assert.equal(shown.occurrenceId, 2);
    assert.equal(shown.key, 5);
    assert.equal(shown.surface, "notebook");
    assert.equal(runs(f, 1)[0].y, 498);
    assert.equal(runs(f, 4).at(-1).y, 882);
});

test("no preparation, relocked slots, reordered unlocks and mismatched records never expose notebook rows", () => {
    for (const variant of [
        { prepare: false }, { mask: -2147483648 },
        { change: (f, { store }) => { f.memory[store + 4] = 0; f.memory[store + 5] = 31; } },
        { change: f => f.word(body, 22) }, { change: f => f.int(table + 0x88, 1) },
    ]) {
        const f = questFixture();
        f.install();
        f.notebook({ ...variant, change: args => variant.change?.(f, args) });
        assert.deepEqual(roles(f), ["title"]);
        assert.equal(f.events[0].title, "仮題𠮷");
    }
    const f = questFixture();
    f.install();
    f.notebook();
    f.finish();
    f.notebook({ prepare: false, mask: -2147483648 });
    assert.deepEqual(roles(f), ["title"]);
    assert.equal(f.events.at(-3).state, "invalidated");
});

test("an unchanged pointer cannot preserve a modified source or visible copy", () => {
    const f = questFixture();
    f.install();
    f.notebook();
    f.finish();
    f.notebook({ prepare: false, name: "改題", parts: [[31, "更新\n　\n追記"], [0, "#666c◆\n・一\n　続\n・二"]] });
    f.finish();
    const display = displays(f)[1];
    assert.equal(display.title, "改題");
    assert.equal(display.blocks[1].text, "更新\n　\n追記");
    f.notebook({ prepare: false, name: "改題", parts: [[31, "更新\n　\n追記"], [0, "#666c◆\n・一\n　続\n・二"]],
        before(site, c) { if (site === 0x46636a && !c.rbx) f.text(c.r9, "不一致"); } });
    f.finish();
    assert.equal(f.events.at(-1).state, "invalidated");
    assert.equal(displays(f).length, 2);
    f.envelope();
    f.finish();
    const changed = { quests: [[5, "黄"], [6, "赤"]] };
    f.envelope(changed);
    f.finish();
    assert.equal(f.events.at(-1).state, "invalidated");
    f.envelope(changed);
    assert.equal(displays(f).at(-1).title, "黄");
});

test("notebook selection, window, scroll interpolation, caller and source must agree", () => {
    for (const change of [
        f => f.word(menu + 0x58, 2), f => f.word(list + 0x7ea, 0), f => f.word(list + 0x7ec, 1),
        f => f.word(list + 0x800, 1), f => f.float(panel + 0x310, 12), f => f.float(panel + 0x314, 1),
        f => f.float(panel + 0x144, 0.5), f => f.int(table + 0x68, 0), f => f.text(subject, "差替"),
        f => f.write(panel + 0x2d8, rows + 40), f => f.text(source(0), "別文"),
    ]) {
        const f = questFixture();
        f.install();
        f.notebook({ change: () => change(f) });
        f.finish();
        assert.deepEqual(f.events, []);
        assert.equal(f.timers.size, 0);
    }
});

test("list top, highlight, open copy and Back own one title in the same quest sequence", () => {
    const f = questFixture();
    f.install();
    f.notebook();
    f.finish();
    const quests = [[1, "隠"], [2, "同名"], [3, "同名"], [4, "別件"], [5, "隠"]];
    const options = { quests, top: 1, cap: 3 };
    for (const [mode, selected] of [[1, 0], [1, 1], [2, 1], [1, 1]]) {
        f.envelope({ ...options, mode, selected, change() {
            if (mode === 1) f.write(sheet + 0x290, 0x500000); // retained, not visible
            else f.write(sheet + 0x290, 0x6000);
        } });
        f.finish();
        const pending = displays(f).at(-1);
        assert.deepEqual(pending.blocks.slice(0, 3).map(b => b.text), ["同名", "同名", "別件"]);
        if (mode === 2) {
            assert.deepEqual(roles(f), ["row", "row", "row", "title", "request"]);
            assert.equal(pending.blocks[1].text, pending.blocks[3].text);
            assert.notEqual(runs(f, 1)[0].x, runs(f, 3)[0].x);
            assert.deepEqual(runs(f, 4).map(r => [r.start, r.end, r.y]), [[0, 2, 346], [6, 9, 442]]);
        }
    }
    assert.deepEqual(displays(f).map(e => [e.occurrenceId, e.surface, e.key, e.title]), [
        [1, "notebook", 5, "仮題𠮷"], [2, "envelope", 2, "同名"], [3, "envelope", 3, "同名"],
        [4, "sheet", 3, "同名"], [5, "envelope", 3, "同名"],
    ]);
    f.finish();
    assert.equal(f.events.at(-1).reason, "not-drawn");
    assert.equal(f.callbacks.has(0x4414e9), false);
});

test("envelope transitions, occlusion, dim or incomplete draws and changed keys retire the view", () => {
    for (const change of [
        { mode: 0 }, { mode: 3 }, { mode: 4 },
        { change(f) { f.word(app + 0x20a2e8, 1); f.int(app + 0x20a3a0, 8); } },
        { change: f => f.float(sheet + 0x144, 0.5) }, { change: f => f.int(list + 0x28, 1) },
        { change: f => f.float(list + 0x468, 0.8) }, { change: f => f.word(body, 7) },
        { change: f => f.int(items + 8, 7) }, { change: f => f.text(source(0), "別文") },
        { before(f, site, c) { if (site === 0x4414e9) f.float(c.rsp + 0x30, 0.5); } },
        { before(f, site, c) { if (site === 0x4414e9) c.r12 = 0x80; } },
        { before(f, site, c) { if (site === 0x3b5fbc && c.rbx === 3) c.r9 = row(0); } },
        { before: (_, site) => site !== 0x3b5bc0 },
    ]) {
        const f = questFixture();
        f.install();
        const baseline = f.callbacks.size;
        f.envelope({ mode: 2 });
        f.finish();
        f.envelope({ mode: change.mode ?? 2, change: () => change.change?.(f),
            before: (...args) => change.before?.(f, ...args) });
        f.finish();
        assert.equal(displays(f).length, 1);
        assert.equal(f.events.at(-1).state, "invalidated");
        assert.equal(f.callbacks.size, baseline);
        assert.equal(f.timers.size, 0);
    }
});

test("badges require the split cursor, actual suffix, glyph keys, origin and terminal call", () => {
    for (const flags of [2, 4]) {
        const f = questFixture();
        f.install();
        f.notebook({ name: "例", flags });
        const run = runs(f, 0)[0];
        assert.equal(run.text, "例");
        assert.deepEqual(run.advances, [27]); // cap 27.75 at actual badge
    }
    for (const fault of ["cursor", "caller", "badge", "glyph", "absent", "origin", "parser"]) {
        const f = questFixture();
        f.install();
        f.envelope({ mode: 2, flags: 2, adjust({ stack, frame, parser, scratch, value }) {
            if (value !== "【必須】") return;
            if (fault === "cursor") f.write(stack + 0x878, 0);
            if (fault === "caller") f.write(stack + 0x860, image + 0x303d65);
            if (fault === "badge") f.text(scratch, "【不可】");
            if (fault === "glyph") f.int(keys, 42);
            if (fault === "absent") return false;
            if (fault === "origin") f.float(frame - 0x60, 1283);
            if (fault === "parser") f.write(parser + 0x488, image + 0x3016be);
        } });
        assert.equal(f.events[0].title, "青");
        assert.deepEqual(roles(f), ["row", "row", "request"], fault);
    }
});

test("qualified 99-byte lines use actual advances and never bridge a clipped or unmeasured line", () => {
    const wide = "あ".repeat(33);
    const f = questFixture();
    f.install();
    f.envelope({ mode: 2, prose: "前\n" + wide + "\n後", flags: 2 });
    assert.deepEqual(roles(f), ["row", "row", "title", "request"]);
    const title = runs(f, 2)[0];
    assert.equal(title.x + title.advances[0], 1282);
    assert.equal(runs(f, 3)[1].advances.length, 33);
    f.finish();
    for (const [x, text] of [[1270, wide], [1260, wide + "a"]]) {
        f.envelope({ mode: 2, x, prose: "前\n" + text + "\n後" });
        f.finish();
        assert.deepEqual(displays(f).at(-1).blocks.map(b => b.text), ["青", "赤", "青", "前", "後"]);
    }
    f.notebook({ parts: [[31, wide]] });
    assert.equal(runs(f, 1)[0].advances.length, 33);
});

test("a badge or sheet occluding a row excludes it without merging locations", () => {
    const f = questFixture();
    f.install();
    f.envelope({ mode: 2, quests: [[5, "青"], [6, "赤".repeat(15)]] });
    assert.deepEqual(roles(f), ["row", "title", "request"]);
    f.finish();
    f.finish();
    f.envelope({ mode: 2, x: 865 });
    assert.deepEqual(roles(f), ["title", "request"]);
});

test("direct exits, interrupted samples, lost returns and late callback delivery", () => {
    for (const [site, c, reason] of [
        [0x39810a, { rcx: menu }, "tab-changed"], [0x39847f, { rcx: menu }, "menu-close"],
        [0x398722, { rcx: menu }, "menu-exit"], [0x447db5, { rbx: list }, "list-exit"],
        [0x475af0, { rdi: panel }, "selection-changed"], [0x2e31d5, {}, "not-drawn"],
    ]) {
        const f = questFixture();
        f.install();
        const baseline = f.callbacks.size;
        f.notebook();
        f.finish();
        if (c.rcx) f.fire(site, { rcx: menu + 8 });
        assert.equal(states(f).at(-1), "sampled");
        f.fire(site, c);
        assert.equal(f.events.at(-1).reason, reason);
        const n = f.events.length;
        f.notebook({ before(q, arg) {
            if (q !== 0x46636a || arg.rbx) return;
            const late = f.callbacks.get(0x29d8b6);
            f.fire(0x466415, arg, 2); // unrelated thread
            assert.equal(f.timers.size, 1);
            f.fire(site, c);
            late.call({ threadId: 1 });
        } });
        assert.equal(f.timers.size, 0);
        assert.equal(f.callbacks.size, baseline);
        assert.equal(f.events.length, n);
    }
    const f = questFixture();
    f.install();
    const baseline = f.callbacks.size;
    f.envelope({ mode: 2, end: () => [...f.timers][0]() });
    assert.equal(f.callbacks.size, baseline);
    assert.deepEqual(f.events, []);
});

test("shared pass exit, English-only and failed metrics preserve exactly the proven selected identity", () => {
    for (const variant of [{ lookup: false }, { native: false }, { fail: 0x29d8b6 }, { fail: 0x4414ee }]) {
        const f = questFixture({ ...variant, shared: true });
        f.install();
        const baseline = f.callbacks.size;
        assert.equal(f.callbacks.has(0x2e31d5), true);
        f.envelope({ mode: 2, selected: 1 });
        f.finish();
        assert.deepEqual(states(f), ["pending"]);
        assert.deepEqual(f.events[0].blocks, []);
        assert.equal(f.events[0].title, "赤");
        assert.equal(f.events[0].key, 6);
        f.finish();
        assert.equal(f.events.at(-1).reason, "not-drawn");
        assert.equal(f.callbacks.size, baseline);
    }
});

test("stable views do not reattach the hot renderer or publish another occurrence", () => {
    for (const mode of ["notebook", "envelope"]) {
        const f = questFixture();
        f.install();
        f[mode]({ mode: 2 });
        f.finish();
        let measurements = 0;
        for (let i = 0; i < 60; i++) {
            f[mode]({ mode: 2, prepare: false, adjust() { measurements++; } });
            f.finish();
        }
        assert.equal(measurements, 0);
        assert.equal(displays(f).length, 1);
        assert.equal(f.callbacks.has(0x29d8b6), false);
        assert.equal(f.timers.size, 0);
        f.finish();
        assert.equal(f.events.at(-1).reason, "not-drawn");
    }
});

test("failed installs roll back static and temporary hooks without touching siblings", () => {
    for (const variant of [{ mismatch: 0x4414e9 }, { fail: 0x3b54b6 }, { flushFailure: 1 }, { clock: () => null }]) {
        const f = questFixture(variant);
        const sibling = () => {};
        f.callbacks.set(0x2e31cc, sibling);
        assert.throws(f.install, /site mismatch|mock (attach|flush) failed|clock unavailable/);
        assert.deepEqual([...f.callbacks], [[0x2e31cc, sibling]]);
    }
    for (const variant of [{ fail: 0x441983 }, { flushFailure: 2 }]) {
        const f = questFixture(variant);
        f.install();
        const baseline = f.callbacks.size;
        f.envelope({ mode: 2 });
        assert.equal(f.timers.size, 0);
        assert.equal(f.callbacks.size, baseline);
        assert.deepEqual(f.events, []);
    }
});
