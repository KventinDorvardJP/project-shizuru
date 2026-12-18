const assert = require("node:assert/strict");
const fs = require("node:fs");
const test = require("node:test");
const vm = require("node:vm");
const { decodePages, takeDisplayedPage, findHook } = require("../shizuru/engines/phyre/sen3/sen3.js");

let nextAddress = 0;
function pointer(parts, { snapshotReadable = true, mutateSnapshot } = {}) {
    const bytes = Buffer.concat(parts.map(part => Buffer.from(part)));
    const base = nextAddress;
    nextAddress += bytes.length + 1;
    const utf8 = new TextDecoder("utf-8", { fatal: true });
    function at(offset) {
        return {
            offset,
            address: base + offset,
            add: count => at(offset + count),
            compare: other => base + offset - other.address,
            equals: other => base + offset === other.address,
            readU8: () => bytes.readUInt8(offset),
            writeU8: value => bytes.writeUInt8(value, offset),
            readByteArray(length) {
                if (!snapshotReadable) throw new Error("unreadable snapshot");
                const snapshot = Uint8Array.from(bytes.subarray(offset, offset + length));
                mutateSnapshot?.(snapshot);
                return snapshot.buffer;
            },
            readUtf8String: length => utf8.decode(bytes.subarray(offset, offset + length)),
        };
    }
    return at(0);
}

test("preserves Japanese, supplementary characters, whitespace and authored newlines", () => {
    const address = pointer([" 日本語……", [1, 0x0e, 0, 2], "𠮷！ ", [2], "次。", [3],
        "漢#1Rかん#字", [0x11, 0, 0, 0, 0], "。", [0]]);
    const pages = decodePages(address);
    assert.deepEqual(pages.map(page => page.text), [" 日本語……\n𠮷！ ", "次。", "漢字。"]);
    assert.equal(pages[1].start.offset, pages[0].end.offset + 1);
});

test("removes reported inline tags while preserving literal punctuation and identifiers", () => {
    const address = pointer(["#K「台詞」#8K", [1], "#4K#1U次の行。#E[1]#M_2", [2],
        "#E_2#M_2#B_0［注］[1] file_name #Key #8KHz #M_2suffix／＃K", [0]]);
    const pages = decodePages(address);
    assert.deepEqual(pages.map(page => page.text), [
        "「台詞」\n次の行。",
        "［注］[1] file_name #Key #8KHz #M_2suffix／＃K",
    ]);
    assert.equal(takeDisplayedPage(pages, pages[0].start).text, "「台詞」\n次の行。");
    assert.equal(takeDisplayedPage(pages, pages[0].end), null);
});

test("removes standalone lowercase #k and preserves longer literal hashtags", () => {
    const address = pointer(["#k日本語", [1], "𠮷 #keep #k_1 #8k #u ＃k", [0]]);
    assert.equal(decodePages(address)[0].text, "日本語\n𠮷 #keep #k_1 #8k #u ＃k");
});

test("cleans the observed #M_A prefix without permitting native geometry", () => {
    const body = "その、お目にかかれて";
    const secondLine = "本当に光栄です。";
    const page = pointer(["#M_A" + body, [1], secondLine, [0]]);
    const capture = activeCapture();
    capture.prepare(page);
    capture.display(page);
    capture.display(page);
    const [, dialogue, result] = capture.events;
    assert.equal(dialogue.text, body + "\n" + secondLine);
    assert.equal(result.pageId, dialogue.pageId);
    assert.match(result.error, /renderer correspondence for #M_A/);
    assert.equal(result.visits, 0);
    assert.equal(result.dismissalBound, true);
    assert.deepEqual(result.runs, []);
    assert.equal(capture.events.length, 3);
    for (const prefix of ["#E[12]", "#k", "  "]) {
        const decoded = decodePages(pointer([prefix + "#M_A" + body, [0]]))[0];
        assert.equal(decoded.text, (prefix.trim() ? "" : prefix) + body);
        assert.equal(decoded.ordinary, false);
    }
    for (const literal of ["#M_ABC", "#M_A1", "#M_A_name", "#m_A日本語", "#M_B日本語", "本文 #M_A日本語"]) {
        assert.equal(decodePages(pointer([literal, [0]]))[0].text, literal);
    }
});

test("only emits the displayed byte interval and allows a newly prepared identical line", () => {
    const address = pointer(["同じ。", [2], "同じ。", [0]]);
    const pages = decodePages(address);
    assert.equal(takeDisplayedPage(pages, pages[0].start), pages[0]);
    assert.equal(takeDisplayedPage(pages, pages[0].start), null);
    assert.equal(takeDisplayedPage(pages, pages[0].end), null);
    assert.equal(takeDisplayedPage(pages, pages[1].start), pages[1]);
    assert.equal(takeDisplayedPage(pages, pages[1].start), null);
    assert.equal(takeDisplayedPage(decodePages(address), address).text, "同じ。");
});

test("system textbox preparation shares display timing and repeated-dialogue behavior", () => {
    const callbacks = new Map();
    const events = [];
    vm.runInNewContext(fs.readFileSync(require.resolve("../shizuru/engines/phyre/sen3/sen3.js"), "utf8"), {
        Process: {
            arch: "x64",
            mainModule: { name: "ed8_3_PC_JP.exe", enumerateRanges: () => [{ base: 0, size: 1 }] },
        },
        Memory: {
            scanSync: (base, size, pattern) => {
                if (pattern.startsWith("0f b6")) return [{ address: "display" }];
                return [{ address: pattern.endsWith("2b") ? "system" : "dialogue" }];
            },
        },
        Interceptor: {
            attach: (address, callback) => callbacks.set(address, callback),
            flush: () => {},
        },
        send: event => events.push(event),
    });

    const buffer = pointer([[0x0b], "緑の説明。", [1], "二行目。", [2], "次の箱。", [0]]);
    const nextPage = buffer.add(3 + Buffer.byteLength("緑の説明。二行目。"));
    function fire(hook, context) {
        callbacks.get(hook).call({ context });
    }
    fire("system", { r8: buffer });
    assert.deepEqual(events.map(event => event.type), ["ready"]);
    fire("display", { rsi: buffer.add(1) });
    fire("display", { rsi: buffer.add(1) });
    assert.deepEqual(events.slice(1).map(event => event.text), ["緑の説明。\n二行目。"]);
    fire("display", { rsi: nextPage });
    fire("dialogue", { r8: buffer });
    fire("display", { rsi: buffer.add(1) });
    assert.deepEqual(events.slice(1).map(event => event.text), [
        "緑の説明。\n二行目。", "次の箱。", "緑の説明。\n二行目。",
    ]);
    assert.deepEqual(events.slice(1).map(event => event.pageId), [1, 2, 3]);
});

test("rejects the entire buffer for unknown controls or malformed UTF-8", () => {
    assert.throws(() => decodePages(pointer(["先。", [2, 0x05, 0]])), /unknown control 0x05/);
    assert.throws(() => decodePages(pointer([[0xc0, 0]])), /encoded data/);
});

test("requires a terminator within 4096 bytes, including after control arguments", () => {
    assert.equal(decodePages(pointer(["a".repeat(4095), [0]]))[0].text.length, 4095);
    assert.throws(() => decodePages(pointer(["a".repeat(4096), [0]])), /4096 bytes/);
    assert.throws(() => decodePages(pointer(["a".repeat(4095), [0x11]])), /4096 bytes/);
});

test("requires exactly one signature across all executable ranges", () => {
    const ranges = [{ base: 1, size: 50 }, { base: 2, size: 100 }];
    assert.equal(findHook(ranges, "display", "pattern", base =>
        base === 2 ? [{ address: 21 }] : []), 21);
    assert.throws(() => findHook(ranges, "prepare", "pattern", () => []), /prepare.*found 0/);
    assert.throws(() => findHook(ranges, "display", "pattern", base =>
        [{ address: base }]), /display.*found 2/);
});

test("native sampler requires an ordered page and rejects conflicting repeats", () => {
    function sample(draws) {
        let visit;
        let expire;
        let detached = 0;
        const events = [];
        const source = fs.readFileSync(require.resolve("../shizuru/engines/phyre/sen3/sen3_sample.js"), "utf8");
        vm.runInNewContext(source + `
            readNativeRun = (context, text) => ({text, x: context.x});
            sampleRuns(["一", "二"]);
        `, {
            Process: { arch: "x64", mainModule: { name: "ed8_3_PC_JP.exe", base: { add: n => n } } },
            Instruction: { parse: () => ({ mnemonic: "movss" }) },
            Interceptor: {
                attach: (_, callback) => {
                    visit = callback;
                    return { detach: () => detached++ };
                },
            },
            setTimeout: (callback, ms) => {
                assert.equal(ms, 400);
                expire = callback;
            },
            clearTimeout: () => {},
            send: event => events.push(JSON.parse(JSON.stringify(event))),
        });
        for (const [text, x, eligible = true] of draws) {
            visit.call({ context: {
                x,
                r11: {
                    readPointer: () => ({ equals: () => eligible }),
                    add: () => ({ readPointer: () => ({ equals: () => true }) }),
                },
                rbx: { toInt32: () => 3 },
                rdi: { readUtf8String: () => text },
            } });
        }
        expire();
        assert.equal(detached, 1);
        assert.equal(events.length, 1);
        return events[0];
    }
    assert.deepEqual(sample([["一", 1], ["別", 1], ["二", 1]]).runs, []);
    assert.equal(sample([["一", 1], ["別", 1, false], ["二", 1]]).runs.length, 2);
    assert.match(sample([["一", 1], ["二", 1], ["一", 2]]).error, /conflicting geometry/);
    assert.equal(sample(Array.from({ length: 129 }, () => ["別", 1])).visits, 128);
});

function activeCapture({ runSite = "movss", rubyFixture = false, ocr = false, installActiveVoice } = {}) {
    const parser = 0x301b20;
    const draw = 0x29d8b6;
    const callbacks = new Map();
    const timers = new Map();
    const intervals = new Map();
    const events = [];
    let nextTimer = 0;
    function instruction(offset) {
        return {
            offset, equals: other => offset === other.offset,
            readByteArray: () => Uint8Array.from([0x89, offset === 0x489239 ? 0x83 : 0xbb, 0xb0, 0, 0, 0]).buffer,
        };
    }
    let sourceCursor;
    function textbox(identity, type = 0x814de8) {
        return {
            identity, equals: other => identity === other.identity,
            isNull: () => false,
            readPointer: () => instruction(type),
            add: offset => ({
                readU32: () => 1,
                readPointer: () => ({ ...sourceCursor, isNull: () => false }),
                readU64: () => ({ compare: () => -1, toNumber: () => 0 }),
            }),
        };
    }
    const activeTextbox = textbox(1);
    const source = ["sen3_sample", "sen3_active", "sen3"].map(name =>
        fs.readFileSync(require.resolve("../shizuru/engines/phyre/sen3/" + name + ".js"), "utf8")).join("\n");
    const metricFixture = `
        readNativeRun = (context, text, measured) => {
            const advances = context.advances ?? Array.from(text, () => 32.375);
            if (advances.length !== Array.from(text).length) throw new Error("glyph count");
            if (advances.some(width => !Number.isFinite(width) || width <= 0)) throw new Error("invalid advance");
            if (!measured && advances.some(width => width !== advances[0])) throw new Error("fixed advance");
            return {text, x: context.x, advances};
        };
    `;
    const roleFixture = rubyFixture ? "\nrubyDrawRoles = () => stack => stack.role ?? null;" : "";
    vm.runInNewContext(source + metricFixture + roleFixture, {
        SHIZURU_OCR: ocr,
        installActiveVoice: installActiveVoice && ((image, clock) => installActiveVoice(image, clock, events.length)),
        Process: {
            arch: "x64",
            mainModule: {
                name: "ed8_3_PC_JP.exe", base: { add: instruction },
                enumerateRanges: () => [{ base: 0, size: 1 }],
            },
        },
        Memory: { scanSync: (_, __, pattern) => [{
            address: pattern.startsWith("0f b6") ? "display" :
                pattern.endsWith("2b") ? "system" : "prepare",
        }] },
        Instruction: { parse: site => ({ mnemonic: site.offset === parser ? "mov" : runSite }) },
        Interceptor: {
            attach(address, callback) {
                const key = address.offset ?? address;
                callbacks.set(key, callback);
                return { detach: () => callbacks.delete(key) };
            },
            flush() {},
        },
        setTimeout(callback, delay) {
            timers.set(++nextTimer, { callback, delay });
            return nextTimer;
        },
        clearTimeout: id => timers.delete(id),
        setInterval(callback) {
            intervals.set(++nextTimer, callback);
            return nextTimer;
        },
        clearInterval: id => intervals.delete(id),
        send: event => events.push(JSON.parse(JSON.stringify(event))),
    });

    function display(rsi, threadId = 1, body = true, source = rsi, object = activeTextbox) {
        sourceCursor = source;
        const pointers = new Map([
            [0x488, instruction(callbacks.has(parser) ? 0 : 0x3019c5)],
            [0x588, instruction(body ? 0x48ca09 : 0)],
            [0x6b8, instruction(0x48a7ac)], [0x478, object],
        ]);
        const rbp = { add: offset => ({ readPointer: () => pointers.get(offset) }) };
        callbacks.get("display").call({ context: { rsi, rbp }, threadId });
    }
    function render(text, { x = 40, threadId = 1, eligible = true, advances, role } = {}) {
        callbacks.get(draw)?.call({ threadId, context: {
            x, advances,
            r11: {
                role,
                readPointer: () => instruction(eligible ? 0x29e9e3 : 0),
                add: () => ({ readPointer: () => instruction(0x305ddd) }),
            },
            rbx: { toInt32: () => Buffer.byteLength(text) },
            rdi: { readUtf8String: () => text },
        } });
    }
    function parse(cursor, renders, { caller = 0x3019c5, threadId = 1, body = true, source = cursor, object } = {}) {
        const callback = callbacks.get(parser);
        const invocation = { threadId, returnAddress: instruction(caller) };
        callback?.onEnter.call(invocation);
        display(cursor, threadId, body, source, object);
        renders();
        callback?.onLeave.call(invocation);
    }
    function tick() {
        const [id, timer] = timers.entries().next().value;
        timers.delete(id);
        timer.callback();
        return timer.delay;
    }
    return {
        events, timers, intervals, callbacks, display, render, parse, tick,
        prepare: r8 => callbacks.get("prepare").call({ context: { r8 } }),
        dismiss(site, { object = activeTextbox, value = 4 } = {}) {
            callbacks.get(site).call({ context: {
                rbx: object, rax: { toInt32: () => value }, rdi: { toInt32: () => value },
            } });
        },
        textbox,
    };
}

test("optional Active Voice setup runs before ready and failure leaves ordinary display intact", () => {
    for (const state of ["ready", "unavailable"]) {
        let installed;
        const capture = activeCapture({ installActiveVoice(image, captureTime, eventCount) {
            installed = [image.name, typeof captureTime, eventCount];
            if (state === "unavailable") throw new Error("private observer details");
        } });
        assert.deepEqual(installed, ["ed8_3_PC_JP.exe", "function", 0]);
        assert.deepEqual(capture.events, [
            { type: "ready" }, { type: "active-voice-hook", game: "sen3", state },
        ]);
        const text = pointer(["普通", [2, 0]]);
        capture.prepare(text);
        capture.display(text);
        assert.equal(capture.events[2].type, "dialogue");
    }
});

test("OCR observes exact textbox ownership before native geometry and retires it when the bytes change", () => {
    const capture = activeCapture({ ocr: true });
    const source = pointer(["#M_A北海道", [2, 0]]);
    capture.prepare(source);
    capture.display(source, 1, false);
    assert.equal(capture.events.some(event => event.type === "page-lookup-bound"), false);
    capture.tick();
    capture.parse(source, () => {});
    assert.equal(capture.events.at(-1).type, "page-lookup-bound");
    const check = [...capture.intervals.values()][0];
    check();
    assert.equal(capture.events.at(-1).type, "page-lookup-bound");
    source.writeU8(0x41);
    check();
    assert.equal(capture.events.at(-1).reason, "textbox-binding-lost");
    assert.equal(capture.intervals.size, 0);
});

test("only the ordinary exact-start source with a single authored 01 02 ending qualifies", () => {
    const buffer = pointer(["#k𠮷字", [1, 2, 0]]);
    const [page] = decodePages(buffer);
    assert.equal(page.text, "𠮷字\n");
    assert.ok(page.preparedEntry.cursor.equals(buffer));
    assert.deepEqual([...page.preparedEntry.bytes], [...Buffer.from("#k𠮷字"), 1, 2]);
    assert.equal(page.preparedEntry.trailingEmptyLine, true);
    for (const parts of [
        ["𠮷字", [1, 2]], ["#k𠮷字\\n", [2]], ["#k𠮷字", [1, 1, 2]],
        ["#k𠮷字", [1], "次", [1, 2]], ["#k", [1], "𠮷字", [2]],
        ["#k𠮷字", [1, 1], "次", [2]], ["#k　 ", [1, 2]],
        ["#k𠮷字", [1], "　", [2]], ["#k𠮷字", [1], "#E[5]", [2]],
        [[3], "#k𠮷字", [1, 2]], ["#k𠮷字", [1, 3]], ["#k𠮷字", [1]],
        ["#k𠮷字#18W", [1, 2]], ["#3K𠮷字", [1, 2]], [[0x11, 1, 0, 0, 0], "𠮷字", [1, 2]],
    ]) {
        const [negative] = decodePages(pointer([...parts, [0]]));
        assert.equal(negative?.preparedEntry?.trailingEmptyLine, undefined, JSON.stringify(parts));
    }
});

test("trailing empty row samples only repeated complete bound draws and rejects stale or mutated results", () => {
    const capture = activeCapture();
    const source = pointer(["#k𠮷字", [1, 2, 0]]);
    const terminalBreak = source.add(Buffer.byteLength("#k𠮷字"));
    const draw = () => capture.render("𠮷字", { advances: [34.125, 32.375] });
    capture.prepare(source);
    capture.display(source);
    capture.tick();
    capture.parse(source, draw, { source: source.add(2) });
    capture.parse(source, draw, { caller: 0x30182a });
    capture.parse(source, () => {});
    capture.parse(source, () => capture.render("𠮷"));
    capture.parse(source, () => { draw(); draw(); });
    capture.parse(source, () => { draw(); capture.render(""); });
    capture.parse(source, draw);
    capture.tick();
    assert.equal(capture.events.at(-1).type, "dialogue");
    assert.equal(capture.tick(), 300);
    capture.parse(source, draw);
    capture.parse(source, () => capture.render("𠮷字", { advances: [32.375, 34.125] }));
    assert.match(capture.events.at(-1).error, /conflicting geometry/);

    for (const outcome of ["mutation", "retirement", "sampled"]) {
        capture.prepare(source);
        capture.display(source);
        capture.tick();
        capture.parse(source, draw);
        capture.parse(source, draw);
        if (outcome === "mutation") terminalBreak.writeU8(3);
        if (outcome === "retirement") {
            const late = [...capture.timers.values()][0].callback;
            capture.dismiss(0x489239);
            late();
            assert.equal(capture.events.at(-1).reason, "native-close");
            continue;
        }
        capture.tick();
        const result = capture.events.at(-1);
        if (outcome === "mutation") {
            assert.match(result.error, /prepared page changed/);
            terminalBreak.writeU8(1);
        } else {
            assert.equal(result.pageId, 4);
            assert.equal(result.trailingEmptyLine, true);
            assert.equal(result.measuredAdvances, true);
            assert.equal(result.dismissalBound, true);
            assert.deepEqual(result.runs[0].advances, [34.125, 32.375]);
        }
    }
});

test("active sampling requires the page start, caller and thread in one parser invocation", () => {
    const capture = activeCapture();
    const page = pointer(["#k𠮷", [1], "次", [0]]);
    const body = () => { capture.render("𠮷"); capture.render("次"); };
    capture.prepare(page);
    capture.display(page, 1, false);
    assert.equal(capture.tick(), 0);
    capture.parse(page.add(1), body); // Same text, different effective cursor.
    capture.parse(page, body, { caller: 0x30182a });
    capture.parse(page, () => { capture.render("𠮷", { threadId: 2 }); capture.render("次"); });
    capture.parse(page, () => capture.render("𠮷"));
    capture.parse(page, () => capture.render("次"));
    capture.parse(page, () => { body(); capture.render("余分"); });
    assert.equal(capture.tick(), 400);
    assert.equal(capture.events.filter(event => event.type === "page-runs").length, 0);
    assert.equal(capture.tick(), 300);
    capture.parse(page, () => {
        capture.render("𠮷");
        capture.render("影", { eligible: false });
        capture.render("次");
    });
    assert.equal(capture.tick(), 400);
    assert.deepEqual(capture.events.at(-1), {
        type: "page-runs", pageId: 1, error: null, visits: 14, dismissalBound: true,
        runs: [{ text: "𠮷", x: 40, advances: [32.375] }, { text: "次", x: 40, advances: [32.375] }],
    });
    assert.equal(capture.events.filter(event => event.type === "dialogue").length, 1);
    assert.equal(capture.callbacks.size, 5);
    assert.equal(capture.timers.size, 0);
});

test("page replacement cancels old windows even for identical text and addresses", () => {
    const capture = activeCapture();
    const buffer = pointer(["一", [1], "二", [2], "一", [1], "二", [0]]);
    const second = buffer.add(Buffer.byteLength("一\n二") + 1);
    const body = x => { capture.render("一", { x }); capture.render("二", { x }); };
    capture.prepare(buffer);
    capture.display(buffer);
    capture.tick();
    capture.parse(buffer, () => body(40));
    const stale = [...capture.timers.values()][0].callback;
    capture.display(second);
    stale();
    assert.deepEqual(capture.events.map(event => event.type), ["ready", "dialogue", "dialogue"]);
    capture.tick();
    capture.parse(second, () => body(80));
    capture.tick();
    capture.prepare(buffer);
    capture.display(buffer);
    capture.tick();
    capture.parse(buffer, () => body(100));
    capture.tick();
    assert.deepEqual(capture.events.filter(event => event.type === "dialogue").map(event => event.pageId),
        [1, 2, 3]);
    assert.deepEqual(capture.events.filter(event => event.type === "page-runs").map(event =>
        [event.pageId, event.runs[0].x]), [[2, 80], [3, 100]]);
    assert.deepEqual(capture.events.filter(event => event.type === "page-invalidated"),
        [{ type: "page-invalidated", pageId: 2 }]);
});

test("conflicting complete draws fail without stopping later text capture", () => {
    const capture = activeCapture();
    const page = pointer(["一", [1], "二", [0]]);
    capture.prepare(page);
    capture.display(page);
    capture.tick();
    for (const x of [40, 80]) {
        capture.parse(page, () => { capture.render("一", { x }); capture.render("二", { x }); });
    }
    assert.match(capture.events.at(-1).error, /conflicting geometry/);
    assert.deepEqual(capture.events.at(-1).runs, []);
    assert.equal(capture.timers.size, 0);
    assert.equal(capture.callbacks.size, 5);
    capture.prepare(page);
    capture.display(page);
    assert.equal(capture.events.at(-1).text, "一\n二");
});

test("sampling exhausts a bounded budget and an unsupported setup preserves text", () => {
    const capture = activeCapture();
    const page = pointer(["一", [1], "二", [0]]);
    capture.prepare(page);
    capture.display(page);
    for (const delay of [0, 300, 700, 1400, 2300]) {
        assert.equal(capture.tick(), delay);
        for (let i = 0; i < 128; i++) capture.render("別");
    }
    assert.match(capture.events.at(-1).error, /no complete/);
    assert.equal(capture.events.at(-1).visits, 640);
    assert.equal(capture.timers.size, 0);
    assert.equal(capture.callbacks.size, 5);

    const unavailable = activeCapture({ runSite: "nop" });
    unavailable.prepare(page);
    unavailable.display(page);
    assert.deepEqual(unavailable.events.map(event => event.type), ["ready", "dialogue", "page-runs"]);
    assert.match(unavailable.events.at(-1).error, /run site mismatch/);
});

test("only the bound instance can dismiss a page, and reopen samples a new occurrence", () => {
    const capture = activeCapture();
    const page = pointer(["一", [1], "二", [0]]);
    const render = () => { capture.render("一"); capture.render("二"); };
    capture.prepare(page);
    capture.display(page);
    capture.tick();
    capture.parse(page, render);
    const stale = [...capture.timers.values()][0].callback;
    capture.dismiss(0x489239, { object: capture.textbox(2) });
    capture.dismiss(0x489239, { object: capture.textbox(1, 0x123) });
    capture.dismiss(0x489239, { value: 0 });
    assert.equal(capture.events.at(-1).type, "dialogue");
    capture.dismiss(0x489239);
    stale();
    capture.dismiss(0x48a2a0, { value: 0 });
    assert.deepEqual(capture.events.at(-1), { type: "page-invalidated", pageId: 1, reason: "native-close" });
    assert.equal(capture.events.filter(event => event.type === "page-runs").length, 0);
    assert.equal(capture.timers.size, 0);

    capture.prepare(page);
    capture.display(page);
    capture.tick();
    capture.parse(page, render);
    capture.tick();
    assert.equal(capture.events.at(-1).pageId, 2);
    assert.equal(capture.events.at(-1).runs.length, 2);
    capture.dismiss(0x48a2a0, { value: 0 });
    assert.deepEqual(capture.events.at(-1), { type: "page-invalidated", pageId: 2, reason: "native-reset" });
});

test("geometry remains diagnostic when the textbox instance cannot be bound", () => {
    const capture = activeCapture();
    const page = pointer(["一", [1], "二", [0]]);
    capture.prepare(page);
    capture.display(page, 1, false);
    capture.tick();
    capture.parse(page, () => { capture.render("一"); capture.render("二"); }, { body: false });
    capture.tick();
    assert.equal(capture.events.at(-1).runs.length, 2);
    assert.equal(capture.events.at(-1).dismissalBound, false);
    capture.dismiss(0x489239);
    assert.equal(capture.events.at(-1).type, "page-runs");
});

const separatorPrefix = "#E_2#M_A#B_0";

function separatorPage(delimiter = 3, prefix = separatorPrefix) {
    const buffer = pointer(["前", [2, delimiter], prefix + "𠮷文", [1], "次", [2], "後", [0]]);
    return {
        buffer,
        separator: buffer.add(4),
        start: buffer.add(5),
        next: buffer.add(5 + Buffer.byteLength(separatorPrefix + "𠮷文\n次") + 1),
    };
}

function separatorDraw(capture) {
    capture.render("𠮷文");
    capture.render("次");
}

test("only the exact control combination after a decoded separator is eligible", () => {
    const { buffer, separator } = separatorPage();
    const page = decodePages(buffer)[1];
    assert.equal(page.text, "𠮷文\n次");
    assert.equal(page.ordinary, false);
    assert.ok(page.preparedEntry.cursor.equals(separator));
    assert.equal(page.preparedEntry.bytes[0], 3);
    assert.equal(decodePages(separatorPage(2).buffer)[1].preparedEntry, undefined);
    for (const parts of [
        [separatorPrefix + "文"], [[3], "#E_0#M_A#B_0文"], [[3], separatorPrefix + "#k文"],
        [[3], " " + separatorPrefix + "文"], [[3], separatorPrefix + "文#6R読み#"],
        [[3], separatorPrefix, [0x0b], "文"], [[3], separatorPrefix + "文#未知"],
        [[0x0e, 0, 3], separatorPrefix + "文"],
    ]) {
        assert.equal(decodePages(pointer([...parts, [0]]))[0].preparedEntry, undefined);
    }
    assert.throws(() => decodePages(pointer([[3], separatorPrefix, [9], "文", [0]])), /unknown control/);
    const unreadable = decodePages(pointer([[3], separatorPrefix + "文", [0]], { snapshotReadable: false }))[0];
    assert.equal(unreadable.text, "文");
    assert.equal(unreadable.preparedEntry, undefined);
    assert.match(unreadable.geometryDetail, /could not verify/);
});

test("separator geometry requires the first qualified cursor, matching textbox source and current bytes", () => {
    const capture = activeCapture();
    const { buffer, start, separator, next } = separatorPage();
    const other = separatorPage();
    const draw = () => separatorDraw(capture);
    capture.prepare(buffer);
    capture.display(start);
    capture.tick();
    capture.parse(start, draw);
    capture.parse(separator, draw, { source: start });
    capture.parse(separator, draw, { source: next });
    capture.parse(separator, draw, { source: other.separator });
    capture.parse(other.separator, draw);
    capture.parse(separator, draw, { caller: 0x30182a });
    capture.parse(separator, draw, { body: false });
    capture.parse(separator, draw, { object: capture.textbox(2, 0x123) });
    capture.parse(start, () => { capture.display(separator); draw(); });
    separator.writeU8(2);
    capture.parse(separator, draw);
    capture.tick();
    assert.ok(!capture.events.some(event => event.type === "page-runs"));
    separator.writeU8(3);
    capture.tick();
    capture.parse(separator, () => capture.render("𠮷"));
    capture.parse(separator, draw);
    capture.tick();
    const result = capture.events.at(-1);
    assert.equal(result.pageId, 1);
    assert.equal(result.dismissalBound, true);
    assert.deepEqual(result.runs.map(run => run.text), ["𠮷文", "次"]);
    assert.equal(capture.events.filter(event => event.type === "dialogue").length, 1);
    capture.dismiss(0x489239);
    assert.deepEqual(capture.events.at(-1), { type: "page-invalidated", pageId: 1, reason: "native-close" });
});

test("changed and retired separator occurrences cannot publish a buffered sample", () => {
    const capture = activeCapture();
    const { buffer, start, separator } = separatorPage();
    capture.prepare(buffer);
    capture.display(start);
    capture.tick();
    capture.parse(separator, () => separatorDraw(capture));
    start.add(3).writeU8(0x30);
    capture.tick();
    assert.match(capture.events.at(-1).error, /changed during sampling/);
    assert.deepEqual(capture.events.at(-1).runs, []);
    start.add(3).writeU8(0x32);

    for (const retire of [
        () => capture.prepare(buffer),
        () => capture.dismiss(0x489239),
        () => capture.dismiss(0x48a2a0, { value: 0 }),
    ]) {
        capture.prepare(buffer);
        capture.display(start);
        capture.tick();
        capture.parse(separator, () => separatorDraw(capture));
        const late = [...capture.timers.values()][0].callback;
        retire();
        assert.equal(capture.events.at(-1).type, "page-invalidated");
        late();
        assert.equal(capture.events.at(-1).type, "page-invalidated");
    }
    capture.prepare(buffer);
    capture.display(start);
    capture.tick();
    capture.parse(separator, () => separatorDraw(capture));
    capture.tick();
    assert.equal(capture.events.at(-1).pageId, 5);
    assert.equal(capture.events.at(-1).dismissalBound, true);
});

const voice = (low = 0x03, high = 0x02) => [0x11, low, high, 0, 0];

function voicedPage({ afterSeparator = false, key = 0x03 } = {}) {
    const prefix = afterSeparator ? ["前", [2, 3]] : [];
    const buffer = pointer([...prefix, voice(key), "𠮷文", [1], "次", [2, 0]]);
    return { buffer, start: buffer.add(afterSeparator ? 5 : 0), entry: buffer.add(afterSeparator ? 4 : 0) };
}

test("voice operands are consumed before delimiters and kept in the prepared entry", () => {
    for (const [low, high] of [[0, 1], [1, 0], [2, 3], [3, 2], [0xff, 0xff]]) {
        const instruction = voice(low, high);
        const source = pointer([instruction, "𠮷文", [1], "次", [2, 0]]);
        const [page] = decodePages(source);
        assert.equal(page.text, "𠮷文\n次");
        assert.equal(page.ordinary, false);
        assert.ok(page.preparedEntry.cursor.equals(source));
        assert.equal(page.preparedEntry.voiceEntry, "exact-start");
        assert.equal(page.preparedEntry.measuredAdvances, true);
        assert.deepEqual([...page.preparedEntry.bytes], [
            ...instruction, ...Buffer.from("𠮷文"), 1, ...Buffer.from("次"), 2,
        ]);
    }
    const { buffer, entry, start } = voicedPage({ afterSeparator: true });
    const page = decodePages(buffer)[1];
    assert.ok(page.start.equals(start));
    assert.ok(page.preparedEntry.cursor.equals(entry));
    assert.equal(page.preparedEntry.voiceEntry, "separator");
    assert.deepEqual([...page.preparedEntry.bytes.slice(0, 6)], [3, ...voice()]);
});

test("unsupported voice layouts keep text capture and fail geometry qualification", () => {
    for (const parts of [
        [voice(0, 0), "文", [2]], [[0x11, 1, 0, 1, 0], "文", [2]],
        [[0x11, 1, 0, 0, 1], "文", [2]], [voice(), voice(1), "文", [2]],
        ["文", voice(), [2]], [voice(), "#k#1U文", [2]], [voice(), "#8K文", [2]],
        [voice(), "#E_0#M_0#B_0文", [2]], [voice(), "文#4R読み#", [2]],
        [voice(), "文#18W", [2]], [voice(), "#4S#4S文", [2]], [voice(), "#1U文", [2]],
        [voice(), "#未知 文", [2]], [voice(), [0x0b], "文", [2]],
        [voice(), [0x0e, 0, 3], "文", [2]], [voice(), "文", [3]], [voice(), "文"],
        [voice(), "文\\n次", [2]],
    ]) {
        const [page] = decodePages(pointer([...parts, [0]]));
        assert.ok(page.text.includes("文"));
        assert.equal(page.preparedEntry, undefined);
    }
    assert.throws(() => decodePages(pointer([[0x11, 1, 0, 2]])));
    assert.throws(() => decodePages(pointer([Buffer.alloc(4093, 0x61), [0x11, 1, 0]])), /no terminator/);
    assert.throws(() => decodePages(pointer([voice(), "文", [2]])));
    assert.throws(() => decodePages(pointer([voice(), [0xff, 2, 0]])));
    const [unreadable] = decodePages(pointer([voice(), "文", [2, 0]], { snapshotReadable: false }));
    assert.equal(unreadable.text, "文");
    assert.equal(unreadable.preparedEntry, undefined);

    for (const [parts, detail] of [[["文", [1, 1], "次"], /empty line/], [["文", [1], "文"], /repeated lines/]]) {
        const capture = activeCapture();
        const page = pointer([voice(), ...parts, [2, 0]]);
        capture.prepare(page);
        capture.display(page);
        assert.match(capture.events.at(-1).error, detail);
        assert.equal(capture.events.at(-1).visits, 0);
    }
});

test("voiced sampling requires the qualified cursor, caller, thread and current bound textbox", () => {
    const capture = activeCapture();
    const { buffer, start, entry } = voicedPage({ afterSeparator: true });
    const draw = () => separatorDraw(capture);
    capture.prepare(buffer);
    capture.display(start.add(5));
    capture.tick();
    capture.parse(start, draw);
    capture.parse(entry, draw, { source: start });
    capture.parse(entry, draw, { caller: 0x30182a });
    capture.parse(entry, draw, { body: false });
    capture.parse(entry, draw, { threadId: 2 });
    capture.parse(start.add(2), () => { capture.display(entry); draw(); });
    entry.writeU8(2);
    capture.parse(entry, draw);
    entry.writeU8(3);
    capture.parse(entry, () => {});
    capture.parse(entry, draw, { object: capture.textbox(2) });
    capture.tick();
    assert.equal(capture.events.at(-1).type, "dialogue");
    assert.equal(capture.tick(), 300);
    capture.parse(entry, draw);
    capture.display(start, 1, true, start);
    capture.tick();
    assert.match(capture.events.at(-1).error, /bound textbox changed/);
    assert.deepEqual(capture.events.at(-1).runs, []);
});

test("voice runs must be complete and ordered with stable measured vectors", () => {
    const capture = activeCapture();
    const { buffer } = voicedPage();
    const draw = () => {
        capture.render("𠮷文", { advances: [33.25, 32.375] });
        capture.render("次");
    };
    capture.prepare(buffer);
    capture.display(buffer);
    capture.tick();
    capture.parse(buffer, () => capture.render("𠮷"));
    capture.parse(buffer, () => capture.render("𠮷文"));
    capture.parse(buffer, () => { capture.render("次"); capture.render("𠮷文"); });
    capture.parse(buffer, () => { draw(); capture.render("別"); });
    capture.tick();
    assert.equal(capture.events.at(-1).type, "dialogue");
    capture.tick();
    capture.parse(buffer, draw);
    capture.parse(buffer, draw);
    capture.tick();
    assert.equal(capture.events.at(-1).voiceEntry, "exact-start");
    assert.equal(capture.events.at(-1).measuredAdvances, true);
    assert.equal(capture.events.at(-1).dismissalBound, true);
    assert.deepEqual(capture.events.at(-1).runs.map(run => run.advances), [[33.25, 32.375], [32.375]]);

    for (const [advances, error] of [
        [[32.375, 33.25], /conflicting geometry/], [[32.375], /glyph count/],
        [[0, 32.375], /invalid advance/], [[-1, 32.375], /invalid advance/],
        [[Infinity, 32.375], /invalid advance/],
    ]) {
        capture.prepare(buffer);
        capture.display(buffer);
        capture.tick();
        capture.parse(buffer, draw);
        capture.parse(buffer, () => { capture.render("𠮷文", { advances }); capture.render("次"); });
        assert.match(capture.events.at(-1).error, error);
        assert.deepEqual(capture.events.at(-1).runs, []);
    }
});

test("identical voiced text retains distinct byte proofs and rejects late samples after retirement", () => {
    const capture = activeCapture();
    const first = voicedPage({ key: 1 });
    const second = voicedPage({ afterSeparator: true, key: 2 });
    const draw = () => separatorDraw(capture);
    assert.equal(decodePages(first.buffer)[0].text, decodePages(second.buffer)[1].text);
    capture.prepare(first.buffer);
    capture.display(first.start);
    capture.tick();
    first.start.add(1).writeU8(2);
    capture.parse(first.entry, draw);
    capture.tick();
    assert.equal(capture.events.at(-1).type, "dialogue");
    first.start.add(1).writeU8(1);
    capture.tick();
    capture.parse(first.entry, draw);
    first.start.add(1).writeU8(2);
    capture.tick();
    assert.match(capture.events.at(-1).error, /prepared page changed/);
    first.start.add(1).writeU8(1);

    capture.prepare(first.buffer);
    capture.display(first.start);
    capture.tick();
    capture.parse(first.entry, draw);
    const late = [...capture.timers.values()][0].callback;
    capture.prepare(second.buffer);
    capture.display(second.start.add(5));
    late();
    assert.equal(capture.events.at(-1).type, "dialogue");
    assert.equal(capture.events.at(-1).pageId, 3);
    capture.tick();
    capture.parse(first.entry, draw);
    capture.parse(second.entry, draw);
    capture.tick();
    assert.equal(capture.events.at(-1).pageId, 3);
    assert.equal(capture.events.at(-1).voiceEntry, "separator");
    assert.equal(capture.events.at(-1).dismissalBound, true);
    capture.dismiss(0x489239);
    assert.deepEqual(capture.events.at(-1), { type: "page-invalidated", pageId: 3, reason: "native-close" });
    late();
    assert.equal(capture.events.at(-1).type, "page-invalidated");

    capture.prepare(second.buffer);
    capture.display(second.start.add(5));
    capture.tick();
    capture.parse(second.entry, draw);
    const lateAfterReset = [...capture.timers.values()][0].callback;
    capture.dismiss(0x48a2a0, { value: 0 });
    lateAfterReset();
    assert.deepEqual(capture.events.at(-1), { type: "page-invalidated", pageId: 4, reason: "native-reset" });
});

const presentationCases = [
    { prefix: "#E_2#M_0#B_0", family: "E/M/B", entry: "separator" },
    { prefix: "#E[5]", family: "E[]", entry: "separator" },
    { prefix: "#3K", family: "K", entry: "exact-start" },
];

test("evidenced presentation policies keep exact entry and body bytes separate from cleaned text", () => {
    for (const { prefix, family, entry } of presentationCases) {
        const leading = entry === "separator" ? [3] : [];
        const source = [leading, prefix + "𠮷㈱", [1], "次", [2, 0]];
        const buffer = pointer(source);
        const [page] = decodePages(buffer);
        assert.equal(page.text, "𠮷㈱\n次");
        assert.equal(page.ordinary, false);
        assert.ok(page.preparedEntry.cursor.equals(buffer));
        assert.deepEqual(page.preparedEntry.presentation, { family, entry });
        assert.equal(page.preparedEntry.measuredAdvances, true);
        assert.deepEqual([...page.preparedEntry.bytes], [...leading, ...Buffer.from(prefix + "𠮷㈱"),
            1, ...Buffer.from("次"), 2]);

        for (const index of [leading.length + 1, leading.length + prefix.length, page.preparedEntry.bytes.length - 1]) {
            const changed = pointer(source, { mutateSnapshot: bytes => { bytes[index] ^= 1; } });
            const [decoded] = decodePages(changed);
            assert.equal(decoded.text, page.text);
            assert.equal(decoded.preparedEntry, undefined);
        }
    }
});

test("presentation rules reject unqualified values, placements, compositions and literal lookalikes", () => {
    for (const parts of [
        ["#E_2#M_0#B_0文"], ["#E[5]文"], [[3], "#3K文"], [[3], "#E_2#M_0#B_0文", [3]],
        [[3], "#E_2#M_0#B_0文", [0]], [[3], "#E[5]文", [0]], ["#3K文", [3]],
        [[3], "#E_2#M_0文"], [[3], "#M_0#E_2#B_0文"], [[3], "#E_2#E_2#M_0#B_0文"],
        [[3], "#E_4#M_3#B_0文"], [[3], "#E_2#M_1#B_0文"], [[3], "#E_2#M_0#B_1文"],
        [[3], "#E_0#M_A#B[0]文"], [[3], "#E_6#M_0#B_0文"], [[3], "#E_02#M_0#B_0文"],
        [[3], "#E[05]文"], [[3], "#E[55]文"], [[3], "#E[I]文"], [[3], "#E[[5]]文"], [[3], "#E[5文"],
        ["#04K文"], ["#03K文"], ["#3文"], ["#3K_name文"], [" #3K文"], ["文#3K"],
        [[3], "#E[5]name文"], [[3], "#E[5]#M_2#B_0文"], [[3], "#E[5]#E[5]文"],
        [[3], "#E[5]文#4S"], ["#3K文#18W"], ["#3K#1U文"], ["#3K文#未知"], ["#3K#k文"],
        ["#3K文", [1], "#3K次"], ["#3K", [0x0b], "文"], [voice(), "#03K文"],
        [[3], voice(), "#E[5]文"], [[0x0e, 0, 3], "#E[5]文"],
    ]) {
        const [page] = decodePages(pointer([...parts, [2, 0]]));
        assert.ok(page.text.includes("文"));
        assert.equal(page.preparedEntry, undefined, JSON.stringify(parts));
    }
    assert.equal(decodePages(pointer(["#3K_name文#4S#18W_name#E[I]", [2, 0]]))[0].text,
        "#3K_name文#4S#18W_name#E[I]");
});

test("only the measured size spellings admit leading #4S cleanup, including after voice", () => {
    const key = voice(0x72, 0x7d);
    const [page] = decodePages(pointer([key, "#4S㈱の文字", [2, 0]]));
    assert.equal(page.text, "㈱の文字");
    assert.equal(page.ordinary, false);
    assert.equal(page.preparedEntry.voiceEntry, "exact-start");
    assert.deepEqual(page.preparedEntry.measuredBody, {
        start: 8, capturePrefix: 0, dispatchOffsets: [5, 8], displayOffset: 0, emptyPrefixScratch: true,
    });
    for (const parts of [
        ["#4S文"], ["#4S#0T文"], [key, "#4S#T文"], [key, "#4K#4S文"],
        [[3], "#4S#T文"], [[3], key, "#4S文"], [key, "#4S#0T文#18W次"],
        [key, "#4S文", [1], "#4S次"], [key, "#4S", [0x0b], "文"], [key, "#4S[1]文"],
        [key, "#4S#0T文", [1], "文"], [key, "#4S#0T文", [1], " "],
        [voice(0, 0), "#4S文"], [[0x11, 1, 0, 1, 0], "#4S#0T文"], [key, key, "#4S文"],
        [key, "#4S文", [3]], [key, "#4S文", [0]],
    ]) {
        assert.equal(decodePages(pointer([...parts, [2, 0]]))[0].preparedEntry, undefined, JSON.stringify(parts));
    }
});

test("a failed composition snapshot cannot admit a literal command as ordinary text", () => {
    for (const prefix of ["#T", "#0T", "#0T#2C"]) {
        for (const options of [{ snapshotReadable: false }, { mutateSnapshot: bytes => { bytes[1] ^= 1; } }]) {
            const [page] = decodePages(pointer([prefix + "文", [2, 0]], options));
            assert.equal(page.text, prefix + "文");
            assert.equal(page.ordinary, false);
            assert.equal(page.preparedEntry, undefined);
            assert.match(page.geometryDetail, /prepared page entry/);
        }
    }
});

test("capture-only commands project verified dialogue without qualifying geometry or changing source bytes", () => {
    for (const [source, expected] of [
        [["#E[I]#M_0#B_0……クク、今日も", [1], "次の行"], "……クク、今日も\n次の行"],
        [["#4S㈱の文字"], "㈱の文字"],
        [[voice(0x72, 0x7d), "上等だ…#18W…#1000W", [1], "#4Sかかって来いや小娘ども！"],
            "上等だ……\nかかって来いや小娘ども！"],
        [["#4S𠮷㈱", [1], "#4S日本語#18W。"], "𠮷㈱\n日本語。"],
        [["#3K文#18W次"], "文次"],
        [[[3], "#E_2#M_0#B_0文#1000W次"], "文次"],
        [["#k前#6R注#後#18W", [1], "次"], "前後\n次"],
    ]) {
        const raw = Buffer.concat([...source, [2, 3]].map(part => Buffer.from(part)));
        const buffer = pointer([raw, "次頁", [0]]);
        const [page, next] = decodePages(buffer);
        assert.equal(page.text, expected);
        assert.equal(next.text, "次頁");
        assert.equal(next.start.offset, raw.length);
        assert.equal(page.end.offset, raw.length - 2);
        assert.deepEqual(Array.from(new Uint8Array(buffer.readByteArray(raw.length))), [...raw]);
        if (expected.startsWith("𠮷㈱")) {
            assert.deepEqual(Array.from(page.text).slice(0, 3), ["𠮷", "㈱", "\n"]);
        }
        assert.equal(page.ordinary, false);
        assert.equal(page.preparedEntry, undefined);
        assert.equal(page.rubyPlan, undefined);
        const capture = activeCapture();
        capture.prepare(buffer);
        capture.display(page.start);
        assert.equal(capture.events.at(-2).text, expected);
        assert.equal(capture.events.at(-1).visits, 0);
        assert.match(capture.events.at(-1).error, /capture-only controls/);
    }
});

test("capture-only rules preserve unknown values, literal lookalikes and unverified placements", () => {
    for (const text of ["#E[I", "#E[II]", "#E[[I]]", "#E[I]]", "#E[I]name", "#E[I]_名", "文#E[I]語",
        "#04S文", "#5S文", "#4S_name", " #4S文", "文#4S次", "文#018W次", "文#19W次", "文#1001W次",
        "文#18Wait", "文#1000W_name", "文#1000", "#18W文", "待つ[文#18W]", "literal_#18W文", "㈱ #題[本文]_名"]) {
        assert.equal(decodePages(pointer([text, [2, 0]]))[0]?.text, text);
    }
    assert.equal(decodePages(pointer(["前\\n#4S次", [2, 0]]))[0].text, "前\n#4S次");
    assert.equal(decodePages(pointer(["#E[", [0x0b], "I]文", [2, 0]]))[0].text, "#E[I]文");
    assert.equal(decodePages(pointer(["#E[I]#M_A文", [2, 0]]))[0].text, "#M_A文");
});

test("presentation sampling rejects wrong identity, incomplete or conflicting draws and late results", () => {
    for (const { prefix, family, entry } of presentationCases) {
        const capture = activeCapture();
        const lead = entry === "separator" ? [3] : [];
        const cursor = pointer([lead, prefix + "𠮷文", [1], "次", [2, 0]]);
        const firstBody = cursor.add(lead.length + prefix.length);
        const draw = (width = 33.25) => {
            capture.render("𠮷文", { advances: [width, 32.375] });
            capture.render("次");
        };
        capture.prepare(cursor);
        capture.display(firstBody);
        capture.tick();
        capture.parse(firstBody, draw);
        capture.parse(cursor, draw, { source: firstBody });
        capture.parse(cursor, draw, { caller: 0x30182a });
        capture.parse(cursor, draw, { object: capture.textbox(2, 0x123) });
        capture.parse(cursor, () => capture.render("𠮷"));
        capture.parse(cursor, draw, { object: capture.textbox(2) });
        capture.parse(cursor, () => { draw(); capture.render("余"); });
        capture.tick();
        assert.equal(capture.events.at(-1).type, "dialogue");
        capture.tick();
        capture.parse(cursor, draw);
        capture.parse(cursor, () => draw(32.375));
        assert.match(capture.events.at(-1).error, /conflicting geometry/);

        for (const mutate of [
            () => cursor.writeU8(0x20),
            () => capture.display(firstBody, 1, true, firstBody),
        ]) {
            capture.prepare(cursor);
            capture.display(firstBody);
            capture.tick();
            capture.parse(cursor, draw);
            mutate();
            capture.tick();
            assert.match(capture.events.at(-1).error, /changed during sampling/);
            cursor.writeU8(lead[0] ?? 0x23);
        }

        capture.prepare(cursor);
        capture.display(firstBody);
        capture.tick();
        capture.parse(cursor, draw);
        const late = [...capture.timers.values()][0].callback;
        capture.prepare(cursor);
        capture.display(firstBody);
        late();
        assert.equal(capture.events.at(-1).type, "dialogue");
        capture.tick();
        capture.parse(cursor, draw);
        capture.tick();
        const result = capture.events.at(-1);
        assert.equal(result.pageId, 5);
        assert.equal(result.dismissalBound, true);
        assert.equal(result.measuredAdvances, true);
        assert.deepEqual(result.presentation, { family, entry });
        assert.deepEqual(result.runs[0].advances, [33.25, 32.375]);
        capture.dismiss(0x489239);
        late();
        assert.deepEqual(capture.events.at(-1), { type: "page-invalidated", pageId: 5, reason: "native-close" });
    }
});

test("native metrics retain unequal measured advances and reject invalid glyph data", () => {
    const source = fs.readFileSync(require.resolve("../shizuru/engines/phyre/sen3/sen3_sample.js"), "utf8");
    const read = vm.runInNewContext(source + "\nreadNativeRun");
    function context({ glyphs = [0, 1, -1], width = 38, fixed = 37, alternate = false,
        keys = [0x20bb7, 0x6587], missingMetric = false } = {}) {
        const record = i => ({ readS16: () => i === 0 ? width : 37,
            add: () => ({ readU8: () => Number(alternate) }) });
        const table = { add: offset => offset === 8 ? { readU32: () => 2 }
            : offset >= 0x44 ? { readU32: () => missingMetric ? 0 : 16 + (offset - 0x44) / 8 }
                : record(offset - 16) };
        const byKey = { isNull: () => false, add: offset => ({ readU32: () => keys[offset / 8] }) };
        const header = { add: () => ({ readU16: () => 48, readU32: () => 2 }) };
        return {
            r10: { add: offset => ({ readS32: () => glyphs[offset / 4],
                readU32: () => glyphs[offset / 4] >>> 0 }) },
            r15: { add: offset => ({
                readPointer: () => offset === 0x48 ? table : offset === 0x58 ? byKey : header,
                readS32: () => offset === 0x60 ? fixed : 0,
            }) },
            rbp: { add: offset => ({ readFloat: () => offset === 0x190 ? 42 : 1 }),
                sub: () => ({ readPointer: () => ({ isNull: () => true }), readFloat: () => 75 }) },
        };
    }
    assert.deepEqual([...read(context(), "𠮷文", true).advances], [33.25, 32.375]);
    assert.throws(() => read(context(), "𠮷文"), /fixed advance/);
    assert.throws(() => read(context({ glyphs: [0, -1] }), "𠮷文", true), /glyph count/);
    assert.throws(() => read(context({ glyphs: [0, 2, -1] }), "𠮷文", true), /glyph index/);
    assert.throws(() => read(context({ width: 0, alternate: true }), "𠮷文", true), /non-positive/);
    assert.throws(() => read(context({ alternate: true }), "𠮷文", true, 1), /width class two/);
    assert.deepEqual([...read(context(), "𠮷文", true, 0, true).advances], [33.25, 32.375]);
    assert.throws(() => read(context({ keys: [0x3000, 0x6587] }), "𠮷文", true, 0, true), /glyph-key-mismatch/);
    assert.throws(() => read(context({ missingMetric: true }), "𠮷文", true, 0, true), /missing-glyph-metric/);
});

test("ruby source plans restrict prefixes, entries, native base spans and source slots", () => {
    const text = "前𠮷字";
    const parts = prefix => [prefix + text + "#6R" + text + "#" + text, [1], "次", [2, 0]];
    const page = decodePages(pointer(parts("#k")))[0];
    assert.ok(page.preparedEntry.cursor.equals(page.start));
    assert.deepEqual(page.rubyPlan.map(slot => [slot.role, slot.text, slot.charIndex]), [
        ["body-before-ruby", text, 0], ["ruby", text, undefined],
        ["body-after-ruby", text, 3], ["body-final", "次", 7],
    ]);
    assert.equal(page.rubyPlan[0].baseCount, 3);
    const continuation = "#E_6#M_0#B_0前字#4R読み#あ";
    const next = decodePages(pointer([[3], continuation, [1], "次", [2, 0]]))[0];
    assert.equal(next.preparedEntry.cursor.offset, 0);
    assert.equal(next.rubyPlan[0].baseCount, 2);
    for (const invalid of [
        parts("#K"), ["#k前字#6R読み#あ", [1], "次", [2, 0]],
        ["#k前A字#6R読み#あ", [1], "次", [2, 0]],
        ["#k前仮字#4R読み#あ", [1], "次", [2, 0]],
        ["#k前仮字#6R読み#あ#4R別#", [1], "次", [2, 0]],
        ["#k前仮字#6R読み#あ", [0x0b, 1], "次", [2, 0]],
        [[2], continuation, [1], "次", [2, 0]],
        [[3], continuation, [1], "次", [0]],
    ]) {
        assert.ok(decodePages(pointer(invalid)).every(page => !page.rubyPlan));
    }
});

test("ruby caller classification verifies call destinations, saved frames and stack bounds", () => {
    const source = fs.readFileSync(require.resolve("../shizuru/engines/phyre/sen3/sen3_active.js"), "utf8");
    const signatures = new Map(Object.entries({
        0x29e890: "4c 8b dc 56 57 41 56 48 81 ec a0 04 00 00",
        0x305aa0: "48 8b c4 48 89 58 10 48 89 70 18 55 57 41 54 41 56 41 57 48 8d a8 28 ff ff ff 48 81 ec b0 01 00 00",
        0x305970: "48 83 ec 78",
        0x304ef0: "48 89 5c 24 08 48 89 74 24 18 55 57 41 56 48 8d 6c 24 e0 48 81 ec 20 01 00 00",
        0x29ee30: "f3 0f 2c c1 89 06",
        0x3039a5: "44 03 64 24 74",
    }).map(([rva, signature]) => [Number(rva), signature]));
    const displacements = new Map([
        [0x29e9df, -0x11b3], [0x305dd9, -0x6754d], [0x305a90, 12],
        [0x303c6c, 0x1d00], [0x304fc1, 0x9ab], [0x3039a1, 0x154b],
        [0x3021db, 0x2d11], [0x301fbe, 0x2f2e],
    ]);
    const stackBase = 0x10000;
    const parser = 0x11000;
    const stackValues = new Map([
        [0x6a0, 0x305a94], [0x698, stackBase + 0x828], [0x720, 0x304fc5],
        [0x858, parser], [0x860, 0x3039a5],
    ]);
    function at(address) {
        return {
            add: offset => at(address + offset),
            compare: other => address - other.address,
            equals: other => address === other.address,
            address,
            readPointer: () => at(stackValues.get(address - stackBase)),
            readByteArray: () => Uint8Array.from(signatures.get(address).split(" "), byte => parseInt(byte, 16)).buffer,
            readU8: () => displacements.has(address + 1) ? 0xe8 : 0,
            readS32: () => displacements.get(address),
        };
    }
    let readableSize = 0x1000;
    const qualify = vm.runInNewContext(source + "\nrubyDrawRoles", {
        Process: { findRangeByAddress: () => ({ base: at(stackBase), size: readableSize, protection: "rw-" }) },
    });
    const image = { base: at(0) };
    const classify = qualify(image);
    const role = (frame = parser) => classify(at(stackBase), at(frame));
    assert.equal(role(), "body-before-ruby");
    stackValues.set(0x860, 0x3021df);
    assert.equal(role(), "body-after-ruby");
    stackValues.set(0x860, 0x301fc2);
    assert.equal(role(), "body-final");
    assert.equal(role(parser + 8), null);
    readableSize = 0x860;
    assert.equal(role(), null);
    readableSize = 0x1000;
    stackValues.set(0x720, 0x304aa4);
    assert.equal(role(), null);
    stackValues.set(0x720, 0x303c70);
    assert.equal(role(), null);
    stackValues.set(0x698, parser);
    assert.equal(role(), "ruby");
    stackValues.set(0x6a0, 0x305a95);
    assert.equal(role(), null);
    displacements.set(0x303c6c, 0x1d01);
    assert.throws(() => qualify(image), /call destination/);
    signatures.set(0x304ef0, "90");
    assert.throws(() => qualify(image), /site mismatch/);
});

test("ruby sampling rejects ambiguous slots and late results with coincident text", () => {
    const capture = activeCapture({ rubyFixture: true });
    const firstLine = "#k前仮字#6R前仮字#前仮字";
    const page = pointer([firstLine, [1], "次", [2], "後", [0]]);
    const next = page.add(Buffer.byteLength(firstLine + "\n次") + 1);
    const draw = (roles, first = 32.375) => {
        for (const [index, role] of roles.entries()) {
            const text = index === 3 ? "次" : "前仮字";
            capture.render(text, { role, advances: index === 3 ? [32.375] : [first, 32.375, 32.375] });
        }
    };
    const roles = ["body-before-ruby", "ruby", "body-after-ruby", "body-final"];
    capture.prepare(page);
    capture.display(page);
    capture.tick();
    capture.parse(page, () => draw(roles), { source: page.add(1) });
    for (const frame of [
        ["ruby", "body-before-ruby", ...roles.slice(2)],
        [undefined, ...roles.slice(1)], roles.slice(0, 3), [...roles, "ruby"],
    ]) capture.parse(page, () => draw(frame));
    capture.tick();
    assert.ok(!capture.events.some(event => event.type === "page-runs"));
    capture.tick();
    capture.parse(page, () => draw(roles));
    capture.parse(page, () => draw(roles, 33.25));
    assert.match(capture.events.at(-1).error, /conflicting geometry/);
    for (const retire of [
        () => capture.dismiss(0x489239),
        () => capture.dismiss(0x48a2a0, { value: 0 }),
        () => capture.prepare(page),
    ]) {
        capture.prepare(page);
        capture.display(page);
        capture.tick();
        capture.parse(page, () => draw(roles));
        const late = [...capture.timers.values()][0].callback;
        retire();
        late();
        assert.equal(capture.events.at(-1).type, "page-invalidated");
    }
    capture.prepare(page);
    capture.display(page);
    capture.tick();
    capture.parse(page, () => draw(roles));
    const late = [...capture.timers.values()][0].callback;
    capture.display(next);
    assert.equal(capture.events.at(-1).type, "dialogue");
    assert.equal(capture.events.at(-1).text, "後");
    const afterAdvance = capture.events.length;
    late();
    assert.equal(capture.events.length, afterAdvance);

    capture.prepare(page);
    capture.display(page);
    capture.tick();
    capture.parse(page, () => draw(roles));
    capture.tick();
    const sample = capture.events.at(-1);
    assert.equal(sample.segmentedRuby, true);
    assert.equal(sample.dismissalBound, true);
    assert.deepEqual(sample.runs.map(run => run.role), roles);
});

test("measured prefix requires the verified separator and consistent complete advance vectors", () => {
    const prefix = "#E_0#M_0#B_0";
    const { buffer, start, separator } = separatorPage(3, prefix);
    assert.equal(decodePages(buffer)[1].preparedEntry.measuredAdvances, true);
    for (const parts of [[prefix + "文"], [[2], prefix + "文"], [[3], "#E_0#M_0#B_1文"],
        [[3], prefix + "#4R読み#文"], [[3], prefix, [0x0b], "文"]]) {
        assert.equal(decodePages(pointer([...parts, [0]]))[0].preparedEntry, undefined);
    }
    const capture = activeCapture();
    const draw = (first = 33.25) => {
        capture.render("𠮷文", { advances: [first, 32.375] });
        capture.render("次", { advances: [32.375] });
    };
    capture.prepare(buffer);
    capture.display(start);
    capture.tick();
    capture.parse(separator, draw, { source: start });
    capture.parse(separator, () => {
        capture.render("𠮷");
        capture.render("文");
        capture.render("次");
    });
    capture.tick();
    assert.ok(!capture.events.some(event => event.type === "page-runs"));
    capture.tick();
    capture.parse(separator, draw);
    capture.parse(separator, () => draw(32.375));
    assert.match(capture.events.at(-1).error, /conflicting geometry/);
    assert.deepEqual(capture.events.at(-1).runs, []);

    capture.prepare(buffer);
    capture.display(start);
    capture.tick();
    capture.parse(separator, draw);
    capture.parse(separator, draw);
    capture.tick();
    const result = capture.events.at(-1);
    assert.equal(result.measuredAdvances, true);
    assert.equal(result.dismissalBound, true);
    assert.deepEqual(result.runs[0].advances, [33.25, 32.375]);
    capture.dismiss(0x489239);
    assert.equal(capture.events.at(-1).reason, "native-close");
});

test("bound ordinary and checkpoint A runs report measured vectors under their own source rules", () => {
    for (const separated of [false, true]) {
        const capture = activeCapture();
        const { buffer, start, separator } = separated
            ? separatorPage() : { buffer: pointer(["𠮷文", [1], "次", [0]]) };
        const displayed = start ?? buffer;
        const cursor = separator ?? buffer;
        const draw = (advances = [33.25, 32.375]) => {
            capture.render("𠮷文", { advances });
            capture.render("次", { advances: [32.375] });
        };
        capture.prepare(buffer);
        capture.display(displayed);
        capture.tick();
        const wrong = separated ? displayed : displayed.add(1);
        capture.parse(wrong, draw);
        if (separated) capture.parse(cursor, draw, { source: displayed });
        capture.tick();
        assert.ok(!capture.events.some(event => event.type === "page-runs"));
        capture.tick();
        capture.parse(cursor, draw);
        capture.parse(cursor, () => draw([33.25, 33.25]));
        assert.match(capture.events.at(-1).error, /conflicting geometry/);

        for (const invalid of [[33.25], [33.25, 0], [-1, 32.375], [Infinity, 32.375], [NaN, 32.375]]) {
            capture.prepare(buffer);
            capture.display(displayed);
            capture.tick();
            capture.parse(cursor, () => draw(invalid));
            assert.deepEqual(capture.events.at(-1).runs, []);
            assert.match(capture.events.at(-1).error, /advance|glyph count/);
        }

        capture.prepare(buffer);
        capture.display(displayed);
        capture.tick();
        capture.parse(cursor, draw);
        const finish = [...capture.timers.values()][0].callback;
        capture.tick();
        const result = capture.events.at(-1);
        assert.equal(result.measuredAdvances, true);
        assert.equal(result.dismissalBound, true);
        assert.deepEqual(result.runs.map(run => run.advances), [[33.25, 32.375], [32.375]]);
        capture.dismiss(0x489239);
        finish();
        assert.equal(capture.events.at(-1).reason, "native-close");
    }
});

test("ordinary measured widths still require binding and can differ across authored lines", () => {
    const capture = activeCapture();
    const page = pointer(["𠮷文", [1], "次", [0]]);
    const draw = () => {
        capture.render("𠮷文", { advances: [33.25, 33.25] });
        capture.render("次");
    };
    capture.prepare(page);
    capture.display(page, 1, false);
    capture.tick();
    capture.parse(page, draw, { body: false });
    capture.tick();
    assert.equal(capture.events.at(-1).dismissalBound, false);
    assert.equal(capture.events.at(-1).measuredAdvances, undefined);
    capture.prepare(page);
    capture.display(page, 1, false);
    capture.tick();
    capture.parse(page, () => {
        capture.render("𠮷文", { advances: [33.25, 32.375] });
        capture.render("次");
    }, { body: false });
    assert.match(capture.events.at(-1).error, /fixed advance/);
    assert.deepEqual(capture.events.at(-1).runs, []);
    capture.prepare(page);
    capture.display(page);
    capture.tick();
    capture.parse(page, draw);
    capture.tick();
    assert.equal(capture.events.at(-1).measuredAdvances, true);
});
