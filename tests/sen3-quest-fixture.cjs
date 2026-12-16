const { descriptionFixture, frames, script, app, field, image, rsp, rbp, keys, metrics } =
    require("./sen3-description-fixture.cjs");

// Synthetic tables and stack operands. The production observer, flush
// guards, glyph metrics and event grouping all run without substitutions.
const quest = script("sen3_quest");
const notebookObserver = script("sen3_notebook");
const guards = new Map([...(quest + notebookObserver).matchAll(/(?:\[|guard\()0x([a-f0-9]+), "([0-9a-f ]+)"/g)]
    .map(m => [parseInt(m[1], 16), m[2].replaceAll(" ", "")]));
const menu = 0x1000, list = 0x2000, panel = 0x4000, item = 0x5000, entries = 0x5100;
const table = 0x5800, title = 0x6000, body = 0x6100, subject = 0x6400, slots = 0x6500;
const rows = 0x6800, items = 0x7100, lines = 0x7200, inner = list + 0x290;
const manager = app + 0x36f4b0, sheet = manager + 16;
const source = i => 0x8000 + 512 * i, row = i => 0xc000 + 0x100 * i;
const glyphs = 0x50000, font = 0x51000;

function questFixture({ lookup = true, shared = false, metric = () => [37, 0], ...options } = {}) {
    const observer = [script("sen3_sample"), lookup ? "const SHIZURU_QUEST_LOOKUP = true;" : "", quest,
        ...(shared ? [script("sen3"), notebookObserver,
            "(image, clock) => installQuest(image, clock, installNotebook(image, clock))"] : ["installQuest"]),
    ].join("\n");
    const f = descriptionFixture({ observer, guards, ...frames(0x6b0) }, options);
    const { write, word, int, float, memory, fire } = f;
    const text = (a, s) => memory.write(s + "\0", a);
    for (const [a, v] of [
        [app + 0x20d9d0, table], [table, image + 0x7fdd78], [table + 0x70, title], [table + 0x90, body],
        [title + 0x18, subject + 1], [field + 0x5a730, menu], [menu, image + 0x80b0a8],
        [menu + 0x228, panel], [panel, image + 0x807120], [menu + 0x1e8, list], [panel + 0x2b8, item],
        [list + 0x2c0, entries], [entries, item], [item + 0x18, title], [panel + 0x2d8, rows],
        [rsp + 0x318, image + 0x450e38], [rsp + 0x3f8, image + 0x39af69],
        [manager, manager - 16], [manager + 8, list], [inner, image + 0x812550],
        [sheet, image + 0x8051a8], [rsp + 0xd8, image + 0x2e30ad], [list + 0x450, items],
        [sheet + 0x290, title], [sheet + 0x298, body], [sheet + 0x2a8, lines],
    ]) write(a, v);
    for (const [a, v] of [
        [menu + 0x58, 1], [panel + 0x2c2, 3], [list + 0x7ea, 1], [item + 0x12, 3],
        [panel + 0x2c4, 9], [list + 0x49c, 4],
    ]) word(a, v);
    int(list + 0x2b8, 1);
    int(table + 0x68, 1);
    int(font + 0x60, 37);
    int(font + 0x64, 26);
    int(list + 0x45c, 39);
    float(panel + 0x144, 1);
    float(list + 0x144, 1);
    float(list + 0x468, 1);
    float(rbp - 0x38, 656);
    float(rbp - 0x34, 212);

    function native(c, value, x, y, height, distance, split, adjust) {
        if (!value || !f.callbacks.has(0x29d8b6)) return x;
        const { parser, scratch, stack, frame } = frames(rsp - c.rsp + distance);
        const size = Buffer.byteLength(value);
        for (const [a, v] of [
            [parser, c.r9], [parser + 0x488, image + 0x30182a], [stack, image + 0x29e9e3],
            [stack + 0x4c0, image + 0x305ddd], [stack + 0x698, stack + 0x828], [stack + 0x6a0, image + 0x305a94],
            [stack + 0x720, image + 0x304fc5], [stack + 0x858, parser], [frame - 0x38, 0],
            [stack + 0x860, image + (split ? 0x303d65 : 0x301fc2)],
            [stack + 0x878, c.r9 + (split ? size + 4 : memory.indexOf(0, c.r9) - c.r9 + 1)],
        ]) write(a, v);
        int(parser - 0x80, 3);
        memory[parser - 0x78] = 1;
        float(parser - 0x24, c.rdx);
        float(parser - 0x64, y);
        text(scratch, value);
        float(frame - 0x60, x);
        float(frame - 0x68, y);
        float(frame + 0x188, 1);
        float(frame + 0x190, height);
        float(frame + 0x198, 1);
        let units = 0;
        const chars = Array.from(value);
        chars.forEach((letter, i) => {
            const [advance, alternate] = metric(letter);
            int(glyphs + 4 * i, i);
            int(keys + 8 * i, letter.codePointAt(0));
            int(metrics + 0x44 + 8 * i, 0x400 + 16 * i);
            word(metrics + 0x400 + 16 * i, advance);
            memory[metrics + 0x400 + 16 * i + 10] = alternate;
            units += Math.max(advance, alternate ? 26 : 37);
        });
        int(glyphs + 4 * chars.length, -1);
        if (adjust?.({ parser, scratch, frame, stack, value }) !== false) {
            fire(0x29d8b6, { rbp: frame, r11: stack, rdi: scratch, rbx: size, r10: glyphs, r15: font });
        }
        return x + Math.trunc(Math.fround(units * Math.fround(height / 48)));
    }

    function send(site, c, value, options, suffix = "") {
        const { rsp: z, rdx: x, r8: y } = c;
        const height = site === 0x3b5bc0 || site === 0x3b5fbc ? 29 : 36;
        const distance = site === 0x465617 || site === 0x4414e9 ? 0x6b0 : 0x850;
        float(z + 0x30, 1);
        float(z + 0x38, height);
        float(z + 0x40, 1);
        int(z + 0xc0, 3);
        if (options.before?.(site, c) === false) return;
        fire(site, c);
        const end = native(c, value, x, y, height, distance, !!suffix, options.adjust);
        if (suffix) native(c, suffix.slice(5), end, y, height, distance, false, options.adjust);
        fire(site + 5, c);
    }

    function notebook({ key = 5, name = "仮題𠮷", flags = 0, top = 0, prepare = true, mask,
        parts = [[31, "本文\n　\n続き"], [0, "#666c◆\n・一\n　続\n・二"]], ...options } = {}) {
        write(list, image + 0x807068);
        const store = app + 0x36f4a0 + 0x418 + 64 * key;
        const all = [];
        const prep = { rdi: panel, rcx: panel, rbx: item, r14: title, rsi: slots };
        word(title, key);
        memory[title + 2] = flags;
        text(subject, name);
        int(table + 0x88, parts.length);
        if (prepare) fire(0x475e5b, prep);
        parts.forEach(([slot, s], i) => {
            const record = body + i * 24;
            word(record, key);
            memory[record + 2] = slot;
            write(record + 8, source(i) + 1);
            text(source(i), s);
            memory[store + 4 + i] = memory[slots + i] = slot;
            int(panel + 0x2d0, all.length);
            if (prepare) fire(0x476030, { ...prep, r12: i, rax: record, rdx: source(i) });
            all.push(...s.split("\n"));
        });
        memory[store + 4 + parts.length] = 255;
        int(store + 0x28, mask ?? parts.reduce((m, [slot]) => m | (1 << slot), 0));
        int(panel + 0x2d0, all.length);
        if (prepare) fire(0x476043, prep);
        int(panel + 0x2d0, Math.max(9, all.length));
        word(panel + 0x2c8, top);
        float(panel + 0x310, 48 * top);
        const c = { rsp, rbp, rdi: panel, rcx: app, rsi: title };
        const suffix = flags & 2 ? "#911c【必須】" : flags & 4 ? "#911c【準必須】" : "";
        text(rbp - 0x10, name + suffix);
        options.change?.({ store });
        send(0x465617, { ...c, r9: rbp - 0x10, rdx: Math.fround(858.88), r8: 286 }, name, options, suffix);
        for (let i = top; i < top + 9; i++) {
            const r = rows + 40 * i, value = all[i] ?? "";
            float(r + 4, 48 * (i - top));
            float(r + 12, 1);
            write(r + 16, row(i) + 1);
            text(row(i), value);
            send(0x46636a, { ...c, rbx: i, rdx: 736, r8: 498 + 48 * (i - top), r9: row(i) }, value, options);
        }
        options.end?.();
        fire(0x466415, c);
    }

    function envelope({ quests = [[5, "青"], [6, "赤"]], selected = 0, mode = 1, top = 0,
        cap = quests.length, flags = 0, prose = "依頼\n\n　\n　続き", x = 1260, ...options } = {}) {
        write(list, image + 0x8126b0);
        const [key, name] = quests[top + selected];
        word(manager + 0x2ca, mode);
        word(list + 0x412, top);
        word(list + 0x410, cap);
        word(list + 0x40c, selected);
        int(list + 0x448, quests.length);
        float(sheet + 0x144, mode === 2 ? 1 : 0);
        const request = prose.split("\n");
        if (mode === 2) {
            word(title, key);
            memory[title + 2] = flags;
            text(subject, name);
            int(table + 0x88, 1);
            word(body, key);
            memory[body + 2] = 31;
            write(body + 8, source(0) + 1);
            text(source(0), prose);
            int(sheet + 0x2a0, request.length);
            request.forEach((s, i) => {
                write(lines + i * 8, row(i + 8) + 1);
                text(row(i + 8), s);
            });
        }
        quests.forEach(([id, s], i) => {
            write(items + 32 * i, row(i) + 1);
            int(items + 32 * i + 8, id);
            text(row(i), s);
        });
        const reg = { rdi: manager, rsp };
        options.change?.();
        fire(0x3b535b, reg);
        const z = rsp - 0x4c0, b = z + 0x150;
        write(z + 0x358, image + 0x44fb1f);
        quests.forEach(([id, value], i) => {
            if (i < top || i >= top + cap) return;
            const y = 412 + 39 * (i - top);
            const c = { rdi: id, rcx: app, rsi: inner, r12: 32 * i, rbp: b, rsp: z, r9: row(i), rdx: 700, r8: y };
            int(b - 0x60, 700);
            int(b - 0x68, i);
            int(b - 0x70, 39 * (i - top));
            int(b - 0x78, y);
            send(0x4414e9, c, value, options);
            fire(0x441983, { ...c, rdx: 1092 });
        });
        const sp = rsp - 0x250;
        const c = { rdi: sheet, rcx: app, rsp: sp };
        write(sp + 0x248, image + 0x3b54a2);
        if (mode === 2) {
            const suffix = flags & 2 ? "#911c【必須】" : "";
            text(sp + 0xe0, name + suffix);
            send(0x3b5bc0, { ...c, r9: sp + 0xe0, rdx: x, r8: 250 }, name, options, suffix);
            request.forEach((s, i) => send(0x3b5fbc,
                { ...c, r9: row(i + 8), rbx: i, rdx: x - 85, r8: 346 + 32 * i }, s, options));
        } else {
            float(sp + 0x30, 0);
            fire(0x3b5bc0, { ...c, r9: 0x500000 });
        }
        options.end?.();
        fire(0x3b54b6, reg);
    }
    return { ...f, notebook, envelope, text, finish: () => fire(0x2e31d5) };
}

module.exports = { questFixture, menu, list, panel, sheet, table, subject, body, rows, source, row, items };
