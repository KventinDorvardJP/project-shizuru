"use strict";

// Japanese Steam build 16668702. See docs/specifications/cs3-script-identity.md.
function createScriptIdentity(image, prepare, systemPrepare, display, dismissal) {
    const at = rva => image.base.add(rva);
    if (!dismissal || !prepare.equals(at(0x3e0408)) || !systemPrepare.equals(at(0x3d96e1)) ||
        !display.equals(at(0x301e76))) return null;

    const allocationSource = at(0x80d2e0);

    function snapshot(base) {
        // The script loader requests alignment 1. The allocator stores the
        // requested length plus alignment at payload - 0x10.
        if (base.isNull() || !base.sub(0x28).readPointer().equals(allocationSource) ||
            base.sub(0x20).readU32() !== 0x2c2 || !base.sub(8).readPointer().equals(base.sub(0x38))) return null;
        const size = base.sub(0x10).readU64().toNumber() - 1;
        if (!Number.isSafeInteger(size) || size < 32 || size > 1024 * 1024) return null;
        const data = base.readVolatile(size);
        if (data?.byteLength !== size) return null;
        const header = new DataView(data);
        const headerEnd = header.getUint32(24, true);
        if (header.getUint32(0, true) !== 32 || header.getUint32(28, true) !== 0xabcdef00 ||
            headerEnd < 32 || headerEnd >= size) return null;
        return { data, size, headerEnd };
    }

    function collect(context, length, system) {
        try {
            const character = context.rip.equals(prepare);
            const opcode = character ? 0x24 : 0x22;
            const prefix = character ? 7 : 3;
            const vm = character ? context.r14 : context.rbp;
            const original = character ? context.r13 : context.r15.add(prefix);
            const operand = context.r8;
            const walkerEnd = character ? context.rbp : context.rsi;
            const textbox = character ? context.rdi : context.rdi.add(0x42870);
            const base = vm.add(0x70).readPointer();
            const pc = vm.add(0x78).readU32();
            if (!original.equals(operand) || !base.add(pc + prefix).equals(operand) ||
                !operand.add(length).equals(walkerEnd) ||
                !textbox.add(0x7b8).readPointer().equals(operand)) return { status: "execution-conflict" };
            if (system) {
                // The 0x22 handler retains the VM in RBP and the opcode address
                // in R15. Its embedded MsgWindow has a separate lifetime.
                if (!context.rip.equals(systemPrepare) || vm.add(0x84).readU8() !== opcode ||
                    !system.owner.equals(textbox) || !textbox.readPointer().equals(system.vtable)) {
                    return { status: "execution-conflict" };
                }
            } else if (!dismissal.retainsType(textbox)) return { status: "execution-conflict" };
            const owner = vm.add(0x68).readPointer();
            if (!ownsScript(owner, base)) return { status: "unproven-resource" };
            const loaded = snapshot(base);
            if (!loaded) return { status: "unproven-resource" };
            const end = pc + prefix + length;
            const bytes = new Uint8Array(loaded.data);
            if (pc < loaded.headerEnd || end > loaded.size || bytes[pc] !== opcode || bytes[end - 1] !== 0) {
                return { status: "execution-conflict" };
            }
            return { owner, textbox, operand, base, pc, opcode, system: Boolean(system), size: loaded.size,
                sha256: Checksum.compute("sha256", loaded.data) };
        } catch (_) {
            return { status: "unproven-resource" };
        }
    }

    function ownsScript(owner, base) {
        return !owner.isNull() && owner.add(0x6b8).readPointer().equals(base) &&
            owner.add(0x6c0).readPointer().equals(base);
    }

    function verifiedPage(preparation, page) {
        const { owner, base, pc, opcode, size, sha256 } = preparation;
        const { start, end, boundary, separator } = page.sourceSpan;
        try {
            if (!ownsScript(owner, base)) return { status: "resource-changed" };
            const loaded = snapshot(base);
            if (loaded?.size !== size || Checksum.compute("sha256", loaded.data) !== sha256) {
                return { status: "resource-changed" };
            }
            const bytes = new Uint8Array(loaded.data);
            const textOffset = pc + (opcode === 0x24 ? 7 : 3);
            if (bytes[textOffset + end - 1] !== boundary ||
                (separator !== null && bytes[textOffset + separator] !== 3)) return { status: "execution-conflict" };
            if (preparation.system) {
                const expected = page.preparedEntry.bytes;
                const offset = separator ?? start;
                if (boundary !== 2 || page.system.start !== offset || end - offset !== expected.length ||
                    (separator !== null && (start !== separator + 1 || bytes[textOffset + separator - 1] !== 2)) ||
                    (!page.system.reading && (separator !== null || expected[0] !== 0x0b)) ||
                    !expected.every((byte, i) => bytes[textOffset + offset + i] === byte)) {
                    return { status: "execution-conflict" };
                }
            }
            return { size, sha256, pc, opcode, start, end, boundary };
        } catch (_) {
            return { status: "display-unverified" };
        }
    }

    function displayed(preparation, page, context) {
        if (!preparation || preparation.status) return { status: preparation?.status ?? "unsupported-site" };
        const { textbox, operand } = preparation;
        if (preparation.system) {
            // A preparation may also contain pages outside the narrow source plan.
            if (!page.system) return { status: "unsupported-site" };
            if (page.system.displayError || !context.rsi.equals(page.start) ||
                !operand.add(page.sourceSpan.start).equals(page.start)) return { status: "textbox-conflict" };
            return { status: "awaiting-textbox" };
        }
        let object;
        try {
            // Positioning can replace the parser's immediate return address.
            // The body/draw returns and the same typed textbox still have to agree.
            object = dismissal.textboxObject(context.rbp, true);
        } catch (_) {
            return { status: "awaiting-textbox" };
        }
        if (!object) return { status: "awaiting-textbox" };
        try {
            if (!object.equals(textbox) || !dismissal.retainsType(object) ||
                !object.add(0x7b8).readPointer().equals(operand)) return { status: "textbox-conflict" };
            const entry = operand.add(page.sourceSpan.separator ?? page.sourceSpan.start);
            if (!dismissal.matchesTextbox(object, page, entry) &&
                !dismissal.matchesTextbox(object, page, page.start)) return { status: "textbox-conflict" };
        } catch (_) {
            return { status: "display-unverified" };
        }
        return verifiedPage(preparation, page);
    }

    function systemBound(preparation, page, object) {
        if (!preparation.textbox.equals(object) || !page.system.source.equals(preparation.operand)) {
            return { status: "textbox-conflict" };
        }
        return verifiedPage(preparation, page);
    }

    return { collect, displayed, systemBound };
}
