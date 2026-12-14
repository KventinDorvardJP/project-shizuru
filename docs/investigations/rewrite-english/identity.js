"use strict";

// #51 only. Call from the verified Rewrite+ renderer entry, before its caller
// can resume the VM. Install no hooks here. The host must check sceneSha256
// against the decoded Japanese scene, the source against the consumed body
// and the completed map against the same attachment and occurrence.
function rewriteIdentity(context, page) {
    const prefix = "68503aeeeb092be83c4964d4a2896d98cc21c06dce06af62dcf243dac0b1e706";
    const count = 160, stride = 0x54, directory = 0x3b44, data = directory + count * 8;
    const maxScene = 2175550; // Largest decoded scene in this Japanese package.
    const u32 = (view, offset) => view.getUint32(offset, true);

    function read(start, size) {
        // 72 of the decoded scene bases are odd. DataView supports unaligned
        // fields. Bound the address before converting it to a 32-bit pointer.
        if (start < 0x10000 || size <= 0 || size > maxScene || start + size > 0x100000000) {
            throw new Error("range");
        }
        const address = ptr(start);
        const range = Process.findRangeByAddress(address);
        if (!range?.protection.startsWith("r") || start + size > range.base.toUInt32() + range.size) {
            throw new Error("mapping");
        }
        const bytes = address.readByteArray(size);
        if (bytes?.byteLength !== size) throw new Error("read");
        return new DataView(bytes);
    }

    try {
        const base = Process.mainModule.base.toUInt32();
        // 0x249318 calls the scenario wrapper with the flag and a fresh-text
        // argument. Other wrappers, including a possible continuation, abstain.
        const frame = read(context.ebp.toUInt32(), 16);
        if (u32(frame, 4) !== base + 0x24931d || u32(frame, 12) !== 1) return { page, reason: "caller" };
        const roots = read(base + 0x6d3d34, 8);
        const state = read(u32(roots, 0) + 0x328, 8);
        const vm = read(u32(roots, 4), 0x6c);
        const scene = u32(vm, 0x64), line = u32(vm, 0x68);
        const first = u32(vm, 0x54), last = u32(vm, 0x58);
        if (scene >= count || scene !== u32(state, 0) || last - first !== count * stride ||
            last > u32(vm, 0x5c)) return { page, reason: "scene" };

        // Prefix is unchanged on load. The directory is rewritten with
        // offsets and lengths in the decoded allocation.
        const pack = u32(vm, 0), end = u32(vm, 4);
        if (pack + data > end || end > u32(vm, 8) || u32(vm, 0x34) !== pack + directory ||
            u32(vm, 0x38) !== pack + data) return { page, reason: "package" };
        const prefixSha256 = Checksum.compute("sha256", read(pack, directory).buffer);
        if (prefixSha256 !== prefix) return { page, reason: "prefix" };
        const entry = read(pack + directory + 8 * scene, 8);
        const start = pack + data + u32(entry, 0), sceneBytes = u32(entry, 4);
        const descriptor = read(first + scene * stride, stride);
        if (start !== u32(descriptor, 0) || start !== u32(descriptor, 4) || sceneBytes < 0x84 ||
            sceneBytes > maxScene || start + sceneBytes > end) return { page, reason: "extent" };

        const bytes = read(start, sceneBytes);
        const code = u32(bytes, 4), codeBytes = u32(bytes, 8), index = u32(bytes, 12);
        const strings = u32(bytes, 16), text = u32(bytes, 20), flags = u32(bytes, 0x7c);
        const flagCount = u32(bytes, 0x80);
        if (u32(bytes, 0) !== 0x84 || index !== 0x84 || index + strings * 8 !== text ||
            strings !== u32(bytes, 24) || text > code || code + codeBytes > flags ||
            flags + flagCount * 4 !== sceneBytes || start + code !== u32(descriptor, 8) ||
            start + index !== u32(descriptor, 0x14) || start + text !== u32(descriptor, 0x18) ||
            start + flags !== u32(descriptor, 0x40)) return { page, reason: "header" };

        // The VM consumed CD_TEXT and its four-byte read flag at 0x2492d4.
        // Admit only an immediately preceding CD_PUSH of a literal string.
        const pc = u32(vm, 0x60) - (start + code) - 5;
        const op = code + pc;
        if (pc < 9 || pc + 5 > codeBytes || bytes.getUint8(op) !== 0x31 ||
            bytes.getUint8(op - 9) !== 2 || u32(bytes, op - 8) !== 20) return { page, reason: "instruction" };
        const stringId = u32(bytes, op - 4), readFlag = u32(bytes, op + 1);
        if (readFlag !== u32(frame, 8) || readFlag !== u32(state, 4) || readFlag >= flagCount ||
            u32(bytes, flags + 4 * readFlag) !== line) return { page, reason: "flag" };
        if (stringId >= strings) return { page, reason: "string" };
        const stringOffset = u32(bytes, index + stringId * 8), units = u32(bytes, index + stringId * 8 + 4);
        if (!units || text + 2 * (stringOffset + units) > code) return { page, reason: "span" };
        return { page, scene, pc, stringId, readFlag, line, stringOffset, units, sceneBytes,
            sceneSha256: Checksum.compute("sha256", bytes.buffer), prefixSha256 };
    } catch (_) {
        return { page, reason: "unreadable" };
    }
}
