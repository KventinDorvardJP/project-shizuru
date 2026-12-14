"use strict";

// Japanese Rewrite+ 1.1.101.0. Optional, in the same script and occurrence as
// positioning. Only the renderer entry still has the CD_TEXT instruction IP.
function createRewriteIdentity(image) {
    const base = image.base.toUInt32();
    const count = 160, stride = 0x54, directory = 0x3b44, data = directory + count * 8;
    const maxScene = 2175550;
    const prefix = "68503aeeeb092be83c4964d4a2896d98cc21c06dce06af62dcf243dac0b1e706";
    const u32 = (view, offset) => view.getUint32(offset, true);
    let current = null, wake = null, storage = null, generation = 0;

    function read(start, size) {
        // Unaligned scene bases are normal. Deferred reads can race a reset.
        if (start < 0x10000 || size <= 0 || size > maxScene || start + size > 0x100000000) {
            throw new Error("range");
        }
        const bytes = ptr(start).readVolatile(size);
        if (bytes?.byteLength !== size) throw new Error("read");
        return new DataView(bytes);
    }

    function capture(context, page) {
        // Retain the small storage and instruction witnesses privately, never
        // pointers to transient caller frames or a copy of the decoded package.
        const guards = [];
        function watch(start, size) {
            const view = read(start, size);
            guards.push([start, new Uint8Array(view.buffer)]);
            return view;
        }
        const frame = read(context.ebp.toUInt32(), 16);
        if (u32(frame, 4) !== base + 0x24931d || u32(frame, 12) !== 1) return { reason: "caller" };
        const roots = watch(base + 0x6d3d34, 8);
        const staged = u32(roots, 0) + 0x328;
        const state = read(staged, 8);
        const machine = u32(roots, 4);
        const vm = read(machine, 0x6c);
        // Watch storage independently of the active dispatcher task. The IP
        // and line can advance to the wait. Check its scene/flag at collection.
        for (const [offset, size] of [[0, 12], [0x34, 8], [0x54, 12]]) {
            guards.push([machine + offset, new Uint8Array(vm.buffer, offset, size)]);
        }
        const scene = u32(vm, 0x64), line = u32(vm, 0x68);
        const first = u32(vm, 0x54), last = u32(vm, 0x58);
        if (scene >= count || scene !== u32(state, 0) || last - first !== count * stride ||
            last > u32(vm, 0x5c)) return { reason: "scene" };

        const pack = u32(vm, 0), end = u32(vm, 4);
        // 160 decoded scenes contiguous through the end of this build's vector.
        if (end - pack !== data + 36996750 || end > u32(vm, 8) || u32(vm, 0x34) !== pack + directory ||
            u32(vm, 0x38) !== pack + data) return { reason: "package" };
        const entry = watch(pack + directory + 8 * scene, 8);
        const start = pack + data + u32(entry, 0), sceneBytes = u32(entry, 4);
        const descriptor = watch(first + scene * stride, stride);
        if (start !== u32(descriptor, 0) || start !== u32(descriptor, 4) || sceneBytes < 0x84 ||
            sceneBytes > maxScene || start + sceneBytes > end) return { reason: "extent" };

        const header = watch(start, 0x84);
        const code = u32(header, 4), codeBytes = u32(header, 8), index = u32(header, 12);
        const strings = u32(header, 16), text = u32(header, 20), flags = u32(header, 0x7c);
        const flagCount = u32(header, 0x80);
        if (u32(header, 0) !== 0x84 || index !== 0x84 || index + strings * 8 !== text ||
            strings !== u32(header, 24) || text > code || code + codeBytes > flags ||
            flags + flagCount * 4 !== sceneBytes || start + code !== u32(descriptor, 8) ||
            start + index !== u32(descriptor, 0x14) || start + text !== u32(descriptor, 0x18) ||
            start + flags !== u32(descriptor, 0x40)) return { reason: "header" };

        const pc = u32(vm, 0x60) - (start + code) - 5;
        if (pc < 9 || pc + 5 > codeBytes) return { reason: "instruction" };
        const op = watch(start + code + pc - 9, 14);
        if (op.getUint8(0) !== 2 || u32(op, 1) !== 20 || op.getUint8(9) !== 0x31) {
            return { reason: "instruction" };
        }
        const stringId = u32(op, 5), readFlag = u32(op, 10);
        if (readFlag !== u32(frame, 8) || readFlag !== u32(state, 4) || readFlag >= flagCount ||
            u32(watch(start + flags + 4 * readFlag, 4), 0) !== line) return { reason: "flag" };
        if (stringId >= strings) return { reason: "string" };
        const span = watch(start + index + stringId * 8, 8);
        const stringOffset = u32(span, 0), units = u32(span, 4);
        if (!units || units > 128 || text + 2 * (stringOffset + units) > code) return { reason: "span" };
        watch(start + text + 2 * stringOffset, 2 * units);
        return { guards, pack, start, machine, staged,
            storage: [machine, pack, end, u32(vm, 8), first, u32(vm, 0x5c), scene, start],
            key: { page, scene, pc, stringId, readFlag, line, stringOffset, units, sceneBytes } };
    }

    function sameStorage(q) {
        return q.guards.every(([at, expected]) => {
            const bytes = new Uint8Array(read(at, expected.length).buffer);
            return expected.every((byte, index) => bytes[index] === byte);
        });
    }

    function cancel() {
        if (wake !== null) clearImmediate(wake);
        wake = null;
    }

    function reject(reason) {
        cancel();
        storage = null;
        current = { reason };
    }

    function start(context, page) {
        const before = Date.now();
        try {
            current = capture(context, page);
            current.timing = { entry_ms: Date.now() - before };
        } catch (_) {
            reject("unreadable-at-entry");
        }
    }

    function submitted(length) {
        const q = current;
        if (!q?.key) return;
        if (q.key.units !== length) return reject("span");
        const before = Date.now();
        let hash, copied = 0;
        // The allocation is writable. Re-hash even on address reuse and yield
        // the script lock between chunks. No scene hashing on the game thread.
        function qualify() {
            if (current !== q) return;
            wake = null;
            try {
                if (!hash) {
                    if (!sameStorage(q)) return reject("storage-changed-before-hash");
                    if (Checksum.compute("sha256", read(q.pack, directory).buffer) !== prefix) return reject("prefix");
                    hash = new Checksum("sha256");
                }
                const size = Math.min(64 * 1024, q.key.sceneBytes - copied);
                hash.update(read(q.start + copied, size).buffer);
                copied += size;
                if (copied < q.key.sceneBytes) {
                    wake = setImmediate(qualify);
                    return;
                }
                if (!sameStorage(q)) return reject("storage-changed-during-hash");
                const sceneSha256 = hash.getString();
                q.storage.push(sceneSha256);
                if (!storage || !q.storage.every((value, i) => value === storage[i])) {
                    storage = q.storage;
                    generation++;
                }
                q.result = { ...q.key, sceneSha256, prefixSha256: prefix, storageGeneration: generation };
                q.timing.hash_ms = Date.now() - before;
            } catch (_) {
                reject("unreadable-during-hash");
            }
        }
        wake = setImmediate(qualify);
    }

    function sample(event) {
        const before = Date.now();
        const q = current;
        try {
            // Only this collector has verified the matching state-26 wait
            // and owner. A task running between collections cannot prove it.
            if (q?.key) {
                if (!sameStorage(q)) reject("storage-changed-at-collection");
                else if (u32(read(q.machine + 0x64, 4), 0) !== q.key.scene) reject("active-scene-changed");
                else {
                    const state = read(q.staged, 8);
                    if (u32(state, 0) !== q.key.scene || u32(state, 4) !== q.key.readFlag) {
                        reject("staged-identity-changed");
                    }
                }
            }
        } catch (_) {
            reject("unreadable-at-collection");
        }
        event.identity = current?.result ?? { page: event.page, reason: current?.reason ?? "pending" };
        if (current?.result && current.timing) {
            event.identity_timing = { ...current.timing, recheck_ms: Date.now() - before };
            current.timing = null;
        }
    }

    function clear() {
        cancel();
        current = null;
    }
    return { start, submitted, sample, clear };
}
