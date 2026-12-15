"use strict";

// Prepended to rewrite.js only for native mapping. All offsets refer to
// the fingerprinted Japanese Rewrite+ 1.1.101.0 image after unpacking.
function createRewritePositioning(image) {
    const at = rva => image.base.add(rva);
    const RENDERER = 0x1c0, RECORD = 0x3b4;
    const SCENE_WIDTH = 1280, SCENE_HEIGHT = 720;
    // At most 118.5 KiB per record snapshot, once at submission and then
    // at most once per refresh while the ordinary dialogue wait is active.
    const MAX_CELLS = 128, REFRESH_MS = 80;
    const existingText = new Error("existing-layout-text");
    const unsupportedViewport = new Error("unsupported-game-viewport");
    const identity = typeof createRewriteIdentity === "function" ? createRewriteIdentity(image) : null;
    let serial = 0, current = null, available = false;

    function check(condition, failure) {
        if (!condition) throw failure ?? new Error("unqualified Rewrite+ layout");
    }

    function object(rva, size) {
        const p = at(rva).readPointer();
        const start = p.toUInt32();
        check(start && start % 4 === 0 && start + size <= 0xffffffff);
        return p;
    }

    function vector(view, offset, stride) {
        const first = view.getUint32(offset, true);
        const end = view.getUint32(offset + 4, true);
        const limit = view.getUint32(offset + 8, true);
        check(first % 4 === 0 && (first || !limit) && first <= end && end <= limit &&
            (end - first) % stride === 0 && (limit - first) % stride === 0);
        return { first, count: (end - first) / stride };
    }

    function destination(q) {
        // 0x22347e..0x2234df selects this renderer from the scenario owner.
        const owner = snapshot(q.owner, 0x33c);
        const renderers = vector(owner, 0x228, RENDERER);
        const index = owner.getInt32(0x1e0, true);
        check(index >= 0 && index < renderers.count &&
            renderers.first + index * RENDERER === q.renderer.toUInt32());
        const renderer = snapshot(q.renderer, RENDERER);
        return { owner, renderer, records: vector(renderer, 0x1ac, RECORD) };
    }

    function viewport() {
        // Invert the game's client-to-scene transform at 0x1f6bab. Accept only
        // unletterboxed extents. The host independently verifies the real client.
        const scene = snapshot(object(0x6d3df8, 0x28), 0x28);
        const hwnd = object(0x6d3d30, 8).add(4).readU32();
        const width = scene.getInt32(0x20, true), height = scene.getInt32(0x24, true);
        check(hwnd);
        check(scene.getInt32(8, true) === SCENE_WIDTH && scene.getInt32(12, true) === SCENE_HEIGHT &&
            !scene.getInt32(0x10, true) && !scene.getInt32(0x14, true) &&
            ((width === 1280 && height === 720) || (width === 1920 && height === 1080)), unsupportedViewport);
        check(object(0x6d3e30, 0xcf88).add(0xcf84).readS32() === 0);
        return { hwnd, width, height };
    }

    function layout(text, renderer, first) {
        // One ordinary BMP unit per character and per native record. Exclude
        // controls, marks, line breaks and supplementary pairs from mapping.
        check(!/[\ud800-\udfff]/.test(text) && !/[\p{C}\p{M}\p{Zl}\p{Zp}]/u.test(text));
        check(at(0x6c3cb8).readU8() & 1);
        const data = snapshot(ptr(first), RECORD * text.length);
        const size = renderer.getInt32(0xf0, true);
        const gap = renderer.getInt32(0xf4, true), leading = renderer.getInt32(0xf8, true);
        check(size > 0 && size <= SCENE_HEIGHT && gap >= 0 && leading >= 0);
        const result = [];
        for (let i = 0; i < text.length; i++) {
            const n = i * RECORD, unit = text.charCodeAt(i);
            check(data.getInt32(n, true) === 0 && data.getInt32(n + 4, true) === unit &&
                data.getInt32(n + 8, true) === size);
            // 0x1b5902..0x1b591e uses the engine's width table, including for
            // the last character of a row where there is no following advance.
            const kind = at(0x6c3cc0 + unit).readU8();
            check(kind === 1 || kind === 2);
            const width = kind === 1 ? Math.floor(size / 2) : size;
            const x = data.getInt32(n + 0x18, true), y = data.getInt32(n + 0x1c, true);
            check(width > 0 && x >= 0 && y >= 0 && x + width <= SCENE_WIDTH && y + size <= SCENE_HEIGHT);
            const prev = result[i - 1];
            if (prev) {
                // Wrapped indentation comes straight from the next record.
                check(y === prev.y ? x === prev.x + prev.width + gap : y === prev.y + size + leading);
            }
            result.push({ unit, x, y, width, size });
        }
        return result;
    }

    function validateDraw(q, owner) {
        const data = snapshot(ptr(q.first), q.layout.length * RECORD);
        const originX = owner.getInt32(0x138, true) + owner.getInt32(0x148, true);
        const originY = owner.getInt32(0x13c, true) + owner.getInt32(0x14c, true);
        const scale = q.view.width / SCENE_WIDTH;
        const edge = value => Math.ceil(value * scale);
        const cells = q.cells || [];
        for (let index = 0; index < q.layout.length; index++) {
            const n = index * RECORD, item = q.layout[index];
            check(data.getInt32(n, true) === 0 && data.getInt32(n + 4, true) === item.unit &&
                data.getInt32(n + 8, true) === item.size &&
                data.getInt32(n + 0x18, true) === item.x && data.getInt32(n + 0x1c, true) === item.y);
            // Revealed, collected, drawable and fully opaque. Only the final
            // translated glyph transform from 0x1fdc10 is supported.
            check(data.getUint8(n + 0x20) === 1 && data.getUint8(n + 0x28) === 1 &&
                data.getUint8(n + 0x29) === 1 && data.getUint8(n + 0xa0) === 255);
            for (let offset = 0x48; offset <= 0x6c; offset += 4) {
                const expected = offset >= 0x58 && offset <= 0x60 ? 1 : 0;
                check(data.getFloat32(n + offset, true) === expected);
            }
            const x = data.getFloat32(n + 0x40, true), y = data.getFloat32(n + 0x44, true);
            check(x === originX + item.x && y === originY + item.y && x >= 0 && y >= 0 &&
                x + item.width <= SCENE_WIDTH && y + item.size <= SCENE_HEIGHT);
            if (q.cells) {
                check(cells[index].x === edge(x) && cells[index].y === edge(y));
            } else {
                cells.push({ index, x: edge(x), y: edge(y),
                    width: edge(x + item.width) - edge(x), height: edge(y + item.size) - edge(y) });
            }
        }
        return cells;
    }

    function clear(page, failure) {
        if (current?.page !== page) return;
        current = null;
        identity?.clear();
        const event = { type: "rewrite-clear", game: "rewrite", page, at: Date.now() };
        if (failure === existingText || failure === unsupportedViewport) event.reason = failure.message;
        send(event);
    }

    function start(context) {
        if (current) clear(current.page);
        const page = ++serial;
        send({ type: "rewrite-start", game: "rewrite", page, at: Date.now() });
        current = { page };
        try {
            check(available);
            current.owner = context.edi;
            current.renderer = context.ecx;
            const { owner, records } = destination(current);
            check(records.count === 0, existingText); // No append or guessed prefix offset.
            current.key = new Uint32Array(owner.buffer, 0, 32);
            current.view = viewport();
            identity?.start(context, page);
        } catch (error) {
            clear(page, error);
        }
        return page;
    }

    function submitted(page, text) {
        if (current?.page !== page) return; // Superseded or reset inside the call.
        try {
            check(text.length > 0 && text.length <= MAX_CELLS);
            const { renderer, records } = destination(current);
            check(records.count === text.length);
            current.first = records.first;
            current.layout = layout(text, renderer, records.first);
            current.lastSeen = Date.now();
            current.nextSample = 0;
            identity?.submitted(text.length);
        } catch (_) {
            clear(page);
        }
    }

    function visible(q, now) {
        // Collection can stop altogether when the textbox is hidden. Save can
        // keep collecting the old vector under the menu. Never resume after
        // losing visibility or missing three refresh periods, even on a match.
        check(now >= q.lastSeen && now - q.lastSeen < 3 * REFRESH_MS);
        const wait = object(0x6d3d34, 0x368);
        check(object(0x6d3d24, 3).add(2).readU8() === 0 &&
            object(0x6d3d60, 0x139).add(0x138).readU8() === 0 &&
            wait.add(0x367).readU8() === 0 && object(0x6d3df8, 0xb5).add(0xb4).readU8() === 0);
        // The dispatcher can temporarily switch tasks between collections.
        // Only verify the active wait and key inside the collector itself.
        return wait;
    }

    function collect(q) {
        const now = Date.now();
        if (now < q.nextSample) return;
        const wait = visible(q, now);
        q.lastSeen = now;
        q.nextSample = now + REFRESH_MS;
        const view = viewport();
        check(view.hwnd === q.view.hwnd && view.width === q.view.width && view.height === q.view.height);
        const { owner, renderer, records } = destination(q);
        check(records.first === q.first && records.count === q.layout.length);
        const revealed = renderer.getUint32(0x188, true);
        check(revealed <= records.count);
        // The caller schedules the wait only after the submission returns.
        // At 0x1ae71d..0x1ae851 the engine animates fade-in, fade-out and
        // translation. An opening transition may finish before the first map.
        check(owner.getUint8(0x1d6) === 1 && owner.getInt32(0x20c, true) === -1);
        const settled = owner.getInt32(0x200, true) === -1 && owner.getInt32(0x218, true) === -1;
        if (!q.cells && (!settled || revealed < records.count || owner.getUint8(0x1d5) || wait.readS32() === 25)) return;
        check(settled && revealed === records.count && owner.getUint8(0x1d5) === 0 &&
            owner.getUint8(0x338) === 1 && wait.readS32() === 26);
        const key = snapshot(wait.add(4), 0x80);
        for (let i = 0; i < q.key.length; i++) {
            check(q.key[i] === owner.getUint32(i * 4, true) && q.key[i] === key.getUint32(i * 4, true));
        }
        q.cells = validateDraw(q, owner);
        const event = { type: "rewrite-map", game: "rewrite", page: q.page, at: now, ...view, cells: q.cells };
        identity?.sample(event);
        send(event);
    }

    const hooks = [];
    try {
        const reset = at(0x1b3cf0), collector = at(0x1b4f20), call = at(0x1afe79);
        const caller = call.add(5);
        check(image.size >= 0x6d3e34 && image.base.toUInt32() + 0x6d3e34 <= 0xffffffff);
        check([reset, collector, call].every(p => Process.findRangeByAddress(p)?.protection.includes("x")));
        check(matchesCode(reset, [0x55, 0x8b, 0xec, 0x83, 0xec, 0x08]) &&
            matchesCode(reset.add(0x25), [0x89, 0x87, 0x88, 0x01, 0, 0]) &&
            matchesCode(collector, [0x55, 0x8b, 0xec, 0x83, 0xec, 0x10]) &&
            matchesCode(collector.add(0x48), [0x80, 0x7e, 0x28, 0]) &&
            matchesCode(collector.add(0x96), [0x81, 0xc3, 0xb4, 0x03, 0, 0]) &&
            call.readU8() === 0xe8 && caller.add(call.add(1).readS32()).equals(collector));
        hooks.push(Interceptor.attach(reset, {
            onEnter() {
                if (current && this.context.ecx.equals(current.renderer)) clear(current.page);
            },
        }));
        hooks.push(Interceptor.attach(collector, {
            onEnter() {
                const q = current;
                if (!q?.layout || !this.returnAddress.equals(caller) || !this.context.ecx.equals(q.renderer)) return;
                try {
                    check(this.context.esi.equals(q.owner));
                    collect(q);
                } catch (error) {
                    clear(q.page, error);
                }
            },
        }));
        Interceptor.flush();
        setInterval(() => {
            const q = current;
            if (!q?.layout) return;
            try {
                visible(q, Date.now());
            } catch (_) {
                clear(q.page);
            }
        }, REFRESH_MS / 2);
        available = true;
    } catch (_) {
        for (const hook of hooks) hook.detach();
    }
    return { available, start, submitted, clear };
}
