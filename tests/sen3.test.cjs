const assert = require("node:assert/strict");
const fs = require("node:fs");
const test = require("node:test");
const vm = require("node:vm");
const { decodePages, takeDisplayedPage, findHook } = require("../shizuru/sen3.js");

function pointer(parts) {
    const bytes = Buffer.concat(parts.map(part => Buffer.from(part)));
    const utf8 = new TextDecoder("utf-8", { fatal: true });
    function at(offset) {
        return {
            offset,
            add: count => at(offset + count),
            compare: other => offset - other.offset,
            readU8: () => bytes.readUInt8(offset),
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
    assert.equal(takeDisplayedPage(pages, pages[0].start), "「台詞」\n次の行。");
    assert.equal(takeDisplayedPage(pages, pages[0].end), null);
});

test("removes standalone lowercase #k and preserves longer literal hashtags", () => {
    const address = pointer(["#k日本語", [1], "𠮷 #keep #k_1 #8k #u ＃k", [0]]);
    assert.equal(decodePages(address)[0].text, "日本語\n𠮷 #keep #k_1 #8k #u ＃k");
});

test("only emits the displayed byte interval and allows a newly prepared identical line", () => {
    const address = pointer(["同じ。", [2], "同じ。", [0]]);
    const pages = decodePages(address);
    assert.equal(takeDisplayedPage(pages, pages[0].start), "同じ。");
    assert.equal(takeDisplayedPage(pages, pages[0].start), null);
    assert.equal(takeDisplayedPage(pages, pages[0].end), null);
    assert.equal(takeDisplayedPage(pages, pages[1].start), "同じ。");
    assert.equal(takeDisplayedPage(pages, pages[1].start), null);
    assert.equal(takeDisplayedPage(decodePages(address), address), "同じ。");
});

test("system textbox preparation shares display timing and repeated-dialogue behavior", () => {
    const callbacks = new Map();
    const events = [];
    vm.runInNewContext(fs.readFileSync(require.resolve("../shizuru/sen3.js"), "utf8"), {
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
        const source = fs.readFileSync(require.resolve("../shizuru/sen3_sample.js"), "utf8");
        vm.runInNewContext(source + `
            readFixedRun = (context, text) => ({text, x: context.x});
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
