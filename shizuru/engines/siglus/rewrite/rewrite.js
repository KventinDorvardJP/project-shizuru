"use strict";

// Bound allocations on the game thread even if a length field is corrupt.
const MAX_STRING_BYTES = 64 * 1024;
const ENTRY_RVA = 0x1b5740;
const CALL_RVA = 0x2234e6;

function snapshot(address, size) {
    const start = address.toUInt32();
    const end = start + size;
    if (!start || start % 2 || end > 0xffffffff) throw new Error("invalid string address");
    try {
        const range = Process.findRangeByAddress(address);
        if (range?.protection.startsWith("r") && end <= range.base.toUInt32() + range.size) {
            const bytes = address.readByteArray(size);
            if (bytes?.byteLength === size) return new DataView(bytes);
        }
    } catch (_) {
        // The mapping may change between the range check and the read.
    }
    throw new Error("unreadable string");
}

function readScenarioString(object) {
    // Rewrite+ 1.1.101.0. Keep the inline storage and its metadata in one snapshot.
    const header = snapshot(object, 0x18);
    const length = header.getUint32(0x10, true);
    if (length === 0) return "";
    const capacity = header.getUint32(0x14, true);
    if (length > capacity || length * 2 > MAX_STRING_BYTES) throw new Error("invalid string length");
    let data = header;
    if (capacity >= 8) {
        const address = header.getUint32(0, true);
        if (address + capacity * 2 > 0xffffffff) throw new Error("invalid string capacity");
        data = snapshot(ptr(address), length * 2);
    }

    // Decode exactly the authored code units. No NUL scan or display wrapping.
    const characters = [];
    let needLow = false;
    for (let i = 0; i < length; i++) {
        const unit = data.getUint16(i * 2, true);
        const low = unit >= 0xdc00 && unit <= 0xdfff;
        if (low !== needLow) throw new Error("invalid UTF-16");
        needLow = unit >= 0xd800 && unit <= 0xdbff;
        characters.push(String.fromCharCode(unit));
    }
    if (needLow) throw new Error("invalid UTF-16");
    return characters.join("");
}

function matchesCode(address, bytes) {
    const actual = new Uint8Array(address.readByteArray(bytes.length));
    return bytes.every((value, i) => actual[i] === value);
}

function displayCodeReady(entry, call) {
    try {
        // The host fingerprints the file. Also verify the unpacked code in this
        // process, including the argument load, length check and direct caller.
        return [entry, call].every(at => Process.findRangeByAddress(at)?.protection.includes("x")) &&
            entry.readU8() === 0x55 &&
            matchesCode(entry.add(0x30), [0x8b, 0x7d, 0x08, 0x83, 0x7f, 0x10, 0x00]) &&
            matchesCode(call.sub(4), [0x8d, 0x45, 0x10, 0x50, 0xe8]) &&
            CALL_RVA + 5 + call.add(1).readS32() === ENTRY_RVA;
    } catch (_) {
        return false;
    }
}

function installCapture() {
    const image = Process.mainModule;
    if (Process.arch !== "ia32" || Process.pointerSize !== 4 || image.name.toLowerCase() !== "siglusengine.exe" ||
        image.size < CALL_RVA + 5 || image.base.toUInt32() + CALL_RVA + 5 > 0xffffffff) {
        throw new Error("Rewrite+ requires the verified 32-bit SiglusEngine.exe");
    }
    const entry = image.base.add(ENTRY_RVA);
    const call = image.base.add(CALL_RVA);
    const caller = call.add(5);
    // Early attachment may precede unpacking. Leave time for the host's 10s handshake.
    const deadline = Date.now() + 8000;
    function installWhenReady() {
        if (!displayCodeReady(entry, call)) {
            if (Date.now() >= deadline) {
                throw new Error("Rewrite+ display code unavailable or mismatched. Retry after the title screen loads.");
            }
            setTimeout(installWhenReady, 100);
            return;
        }
        // The diagnostic host prepends positioning.js. Console sessions install
        // only the capture hook and keep their original message format.
        let positioning;
        const listener = Interceptor.attach(entry, {
            onEnter(args) {
                if (!this.returnAddress.equals(caller)) return;
                const page = positioning?.start(this.context);
                try {
                    const source = readScenarioString(args[0]);
                    if (source) this.page = { source, remainder: args[1], page };
                    else positioning?.clear(page);
                } catch (error) {
                    positioning?.clear(page);
                    send({ type: "decode-error", detail: error.message });
                }
            },
            onLeave() {
                if (!this.page) return;
                const { source, remainder, page } = this.page;
                let text;
                try {
                    // On overflow the callee returns the unconsumed suffix in the
                    // caller's second string. Only a later call can display it.
                    const suffix = readScenarioString(remainder);
                    if (!source.endsWith(suffix)) throw new Error("inconsistent dialogue remainder");
                    text = source.slice(0, source.length - suffix.length);
                } catch (error) {
                    positioning?.clear(page);
                    send({ type: "decode-error", detail: error.message });
                    return;
                }
                if (text) {
                    const event = { type: "dialogue", game: "rewrite", text };
                    if (positioning) event.page = page;
                    send(event);
                }
                if (text && text.length === source.length) positioning?.submitted(page, text);
                else positioning?.clear(page);
            },
        });
        try {
            Interceptor.flush();
        } catch (error) {
            listener.detach();
            throw error;
        }
        if (typeof createRewritePositioning === "function") positioning = createRewritePositioning(image);
        send({ type: "ready" });
        if (positioning && !positioning.available) send({ type: "rewrite-unavailable", game: "rewrite" });
    }
    installWhenReady();
}

if (typeof module !== "undefined" && module.exports) {
    module.exports = { readScenarioString };
} else {
    installCapture();
}
