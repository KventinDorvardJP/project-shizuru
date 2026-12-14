"use strict";

// Japanese Steam build 16668702. The pinned Agent script's 20261c call
// draws the full battle panel's real description. The locked placeholder
// takes 20253f instead. Both paths return to 202621.
function installBattle(image, captureTime) {
    const at = rva => image.base.add(rva);
    const root = at(0xc3d290);
    let pass = null;

    function untag(field) {
        return field.readPointer().sub(field.readU8() & 1);
    }

    function binding({ rdi: panel, r13: actor, r12: row, rbx: box, rsp, rbp }, app, cursor, threadId) {
        if (!pass || pass.threadId !== threadId || !root.readPointer().equals(app) ||
            !rsp.add(0x1d8).readPointer().equals(at(0x48a7ac)) ||
            !rsp.add(0x208).readPointer().equals(at(0x2e1f4a)) ||
            !rsp.add(0x248).readPointer().equals(at(0x2e3068))) return null;
        const field = app.add(0x1ce8).readPointer();
        if (!pass.field.equals(field) || !field.readPointer().equals(at(0x801a20)) ||
            field.add(0x5a774).readU8() !== 1) return null;
        const battle = field.add(0x5a778).readPointer();
        if (!battle.readPointer().equals(at(0x7f07f0)) || !battle.add(0x2d80).readPointer().equals(panel) ||
            !panel.readPointer().equals(at(0x7f8218)) || (panel.add(0xb0).readU8() & 5) !== 1) return null;
        // 204849 stores 2 for a manual open and 3 for an action. Both
        // dispatch to the full panel at 201eb0 and close through 2008c0.
        const mode = panel.add(0x870).readU32();
        if ((mode !== 2 && mode !== 3) || panel.add(0x13e2).readU8() !== 1 ||
            !(panel.add(0x13e4).readFloat() <= 0) || panel.add(0x1688).readU8() & 1 ||
            panel.add(0x5c).readFloat() !== 1) return null;

        // Only the panel's direct selection. The two alias paths at 201f08
        // and 156420 can substitute a different actor or embedded record.
        if (!panel.add(0x868).readPointer().equals(actor) || !actor.readPointer().equals(at(0x7ebb58)) ||
            !actor.add(8).readPointer().equals(battle) || (actor.add(0x360).readU32() & 0x204001) !== 1 ||
            !actor.add(0x18).equals(row) || !rbp.add(0x98).readPointer().equals(row) ||
            !rbp.add(0xa8).readPointer().equals(actor) || cursor.isNull() ||
            !untag(row.add(0xa8)).equals(cursor)) return null;

        // 2063c0 copies the selected key and discovery bits into the panel.
        // A visibility bonus can expose a description without a saved key.
        // Keep its bound Japanese, withholding uncorroborated identity.
        const learned = (panel.add(0x13d1).readU8() & 8) !== 0;
        if (!learned && panel.add(0x13e0).readU8() !== 1) return null;
        const key = untag(row);
        let length = 0;
        while (length < 0x20 && key.add(length).readU8()) length++;
        if (!length || length === 0x20) return null;
        const name = key.readUtf8String(length);
        const copy = panel.add(0x13b0);
        const copied = copy.readU8() !== 0;
        if (copied ? copy.add(length).readU8() || copy.readUtf8String(length) !== name : learned) return null;

        if (!panel.add(0x14d8).readPointer().equals(box) || !box.readPointer().equals(at(0x80f668)) ||
            rsp.add(0x20).readU32() !== (learned ? 0xffffffff : 0xffff6f33) ||
            rsp.add(0x30).readFloat() !== 1 || rsp.add(0x38).readFloat() !== 36 ||
            rsp.add(0x40).readFloat() !== 1 || rsp.add(0x48).readU32() !== 0xa0201000 ||
            rsp.add(0x50).readFloat() !== 0 || rsp.add(0x58).readU32() !== 0 ||
            rsp.add(0xb8).readFloat() !== 1 || rsp.add(0xc0).readU32() !== 3) return null;
        const x = Math.fround(rbp.add(0x90).readFloat() + 0.75 * box.add(0x2b0).readS16());
        const y = Math.fround(rbp.add(0x94).readFloat() + 0.75 * box.add(0x2b4).readS16());
        if (!(x >= 0 && x < 1920 && y >= 0 && y + 36 <= 1080)) return null;
        return { app, field, battle, panel, actor, row, box, cursor, name, origin: { x, y },
            variant: mode + (learned ? "-learned" : copied ? "-bonus" : "-bonus-only"),
            identity: copied ? { key: name } : null };
    }

    // Each flush draws the shadow once at +1,+1 (305c5f), then the body
    // at 305dd8. Only the latter contributes glyph advances and positions.
    function shadow({ r11, rbp }, sites, x, y) {
        return r11.readPointer().equals(sites.innerCaller) && r11.add(0x4c0).readPointer().equals(at(0x305c64)) &&
            rbp.sub(0x38).readPointer().isNull() && rbp.sub(0x60).readFloat() === x + 1 &&
            rbp.sub(0x68).readFloat() === y + 1 && rbp.add(0x188).readFloat() === Math.fround(160 / 255) &&
            rbp.add(0x190).readFloat() === 36 && rbp.add(0x198).readFloat() === 1;
    }

    const { draw, afterDraw, finishPass, install, retire, selected } = createDescriptionObserver(image, captureTime, {
        type: "battle", binding, shadow, parserDistance: 0x6b0, height: 36, pitch: 40,
        lookup: typeof SHIZURU_BATTLE_LOOKUP !== "undefined" && SHIZURU_BATTLE_LOOKUP,
        pointers: ["app", "field", "battle", "panel", "actor", "row", "box", "cursor"],
    });
    install([
        [0x20261c, "e8 ef ed 0f 00", draw],
        [0x202621, "f3 44 0f 10 1d 72 70 5e 00", afterDraw],
        [0x20253f, "e8 9c 33 10 00", c => {
            if (selected()?.panel.equals(c.rdi)) retire("placeholder");
        }],
        [0x2063d1, "48 89 91 68 08 00 00", c => {
            const current = selected();
            if (current?.panel.equals(c.rcx) && !current.actor.equals(c.rdx)) retire("selection-changed");
        }],
        [0x2008c0, "40 53 48 83 ec 60", c => {
            if (selected()?.panel.equals(c.rcx)) retire("panel-close");
        }],
        [0x204849, "89 87 70 08 00 00", c => {
            if (selected()?.panel.equals(c.rdi)) retire("panel-open");
        }],
        // FieldMap entry covers both exits without disturbing the neighboring
        // Active Voice and Notebook epilogue listeners.
        [0x2e2a50, "48 8b c4 57 41 54", {
            onEnter(c, threadId) { pass = { field: c.rcx, threadId }; },
            onLeave() {
                pass = null;
                finishPass();
            },
        }],
    ]);
}
