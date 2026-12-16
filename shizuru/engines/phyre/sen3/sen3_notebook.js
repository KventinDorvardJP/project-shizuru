"use strict";

// Japanese Steam build 16668702. The pinned MIT Agent script's 455689 call
// renders both the description and a placeholder. Only the current, unlocked
// Battle Notebook child selection can own a dictionary occurrence.
function installNotebook(image, captureTime) {
    const at = rva => image.base.add(rva);
    const root = at(0xc3d290);

    function untag(field) {
        return field.readPointer().sub(field.readU8() & 1);
    }

    function inArray(pointer, first, stride, count) {
        const offset = pointer.sub(first).toInt32();
        return !first.isNull() && offset >= 0 && offset % stride === 0 && offset / stride < count &&
            first.add(offset).equals(pointer);
    }

    function binding({ r13: panel, r12: row, rsi: state, rsp, rbp }, app, cursor) {
        if (!root.readPointer().equals(app) || !rsp.add(0x478).readPointer().equals(at(0x450e5e)) ||
            !rsp.add(0x558).readPointer().equals(at(0x39af69))) return null;
        const menu = app.add(0x1ce8).readPointer().add(0x5a730).readPointer();
        if (!menu.readPointer().equals(at(0x80b0a8)) || menu.add(0x58).readS16() !== 2 ||
            !menu.add(0x230).readPointer().equals(panel) || !panel.readPointer().equals(at(0x807120)) ||
            panel.add(0x2c2).readU16() !== 5) return null;

        // The panel may retain a preselected monster in the category list or
        // during a tab fade. Reproduce the child branch of 445e80 each draw.
        const list = menu.add(0x1f0).readPointer();
        if (!list.readPointer().equals(at(0x807068)) || list.add(0x7ea).readS16() !== 1 ||
            list.add(0x7ec).readS16() !== 0) return null;
        const index = list.add(0x7fe).readS16() + list.add(0x800).readS16();
        if (index < 0 || index >= list.add(0x2b8).readU32()) return null;
        const item = panel.add(0x2b8).readPointer();
        if (!list.add(0x2c0).readPointer().add(index * 8).readPointer().equals(item) ||
            item.add(0x12).readU16() !== 4) return null;

        // 27b040 and 3325c0 resolve the same selected key. A null state
        // or clear bit 3 takes the UI text 9d path instead of row + a8.
        const table = app.add(0x20d988).readPointer();
        if (!table.readPointer().equals(at(0x7fdcf8)) ||
            !inArray(row, table.add(0x40).readPointer(), 0x108, table.add(0x38).readU32()) ||
            state.isNull() || !inArray(state, app.add(0x36503e), 0x30, 0x200) ||
            !(state.add(0x21).readU8() & 8) || cursor.isNull() || !untag(row.add(0xa8)).equals(cursor)) return null;
        const key = untag(item.add(0x18).readPointer());
        const rowKey = untag(row);
        let length = 0;
        while (length < 0x20 && state.add(length).readU8() !== 0) length++;
        if (!length || length === 0x20 || key.add(length).readU8() || rowKey.add(length).readU8()) return null;
        const name = state.readUtf8String(length);
        if (key.readUtf8String(length) !== name || rowKey.readUtf8String(length) !== name) return null;

        // Exact caller arguments for the opaque, unshifted mode-3 draw.
        if (rsp.add(0x30).readFloat() !== 1 || rsp.add(0x38).readFloat() !== 32 ||
            rsp.add(0x40).readFloat() !== 1 || rsp.add(0x48).readFloat() !== 0 ||
            rsp.add(0x50).readFloat() !== 1 || rsp.add(0x58).readFloat() !== 0 ||
            rsp.add(0xc0).readU32() !== 3) return null;
        const x = rbp.sub(0x38).readFloat() + 112;
        const y = rbp.sub(0x34).readFloat() + 346;
        if (!(x >= 0 && x < 1920 && y >= 0 && y + 32 <= 1080)) return null;
        return { menu, panel, list, item, row, state, app, cursor, name, origin: { x, y } };
    }

    const { draw, afterDraw, finishPass, install, retire, selected } = createDescriptionObserver(image, captureTime, {
        type: "notebook", binding, lookup: true, parserDistance: 0x590, height: 32, pitch: 36,
        pointers: ["app", "menu", "panel", "list", "item", "row", "state", "cursor"],
    });
    let afterPass;
    install([
        [0x455689, "e8 f2 c1 ea ff", draw],
        [0x45568e, "0f 10 45 b0 48 8d 45 90", afterDraw],
        // Both FieldMap exits pass here, after Active Voice's five-byte
        // LEA at 2e31cc. Observe two complete register restore instructions.
        [0x2e31d5, "49 8b 6b 38 49 8b 73 40", () => {
            finishPass();
            afterPass?.();
        }],
        [0x475ae3, "48 89 91 b8 02 00 00", c => {
            if (selected()?.panel.equals(c.rcx)) retire("selection-changed");
        }],
        [0x447dc6, "c7 83 ea 07 00 00 00 00 03 00", c => {
            if (selected()?.list.equals(c.rbx)) retire("list-exit");
        }],
        [0x398100, "48 89 5c 24 08", c => {
            if (selected()?.menu.equals(c.rcx)) retire("tab-changed");
        }],
        [0x398470, "48 89 5c 24 08", c => {
            if (selected()?.menu.equals(c.rcx)) retire("menu-close");
        }],
    ]);
    // Share the guarded FieldMap exit with the optional quest observer.
    return callback => { afterPass = callback; };
}
