// Build 16668702. Loaded by observe.py with the established capture decoder.
"use strict";
const image = Process.mainModule;
let generation = 0, displayHook = null;

function disarm() {
    if (displayHook !== null) displayHook.detach();
    displayHook = null;
}

function hex(address, length) {
    return Array.from(new Uint8Array(address.readByteArray(length)),
        byte => byte.toString(16).padStart(2, "0")).join("");
}

function prepare(context, opcode) {
    disarm();
    ++generation;
    const vm = opcode === 0x24 ? context.r14 : context.rbp;
    const base = vm.add(0x70).readPointer();
    const pc = vm.add(0x78).readU32();
    const instruction = base.add(pc);
    const prefix = opcode === 0x24 ? 7 : 3;
    const operand = instruction.add(prefix);
    const original = opcode === 0x24 ? context.r13 : context.r15.add(3);
    if (pc > 0x1000000 || instruction.readU8() !== opcode ||
        !original.equals(operand) || !context.r8.equals(operand)) throw Error("operand disagreement");
    if (base.readU32() !== 32 || base.add(28).readU32() !== 0xabcdef00) throw Error("header disagreement");
    const headerSize = base.add(24).readU32();
    if (headerSize < 32 || headerSize > 65536 || headerSize > pc) throw Error("header extent");
    const trace = {};
    const pages = decoder.decodePages(operand, false, trace);
    const length = trace.frontier;
    if (!pages.length || length < 1 || operand.add(length - 1).readU8() !== 0) throw Error("unbounded record");
    // Record only bounded evidence. The host hashes it and checks against the files.
    const token = {generation, opcode, pc, header: hex(base, headerSize),
        record: hex(instruction, prefix + length), vm: String(vm), base: String(base)};
    const site = image.base.add(0x301e76);
    displayHook = Interceptor.attach(site, function () {
        const page = decoder.takeDisplayedPage(pages, this.context.rsi);
        if (!page) return;
        try {
            const current = hex(instruction, prefix + length) === token.record;
            send({...token, type: "display", current, start: page.sourceSpan.start,
                end: page.sourceSpan.end, cursor: this.context.rsi.sub(operand).toUInt32()});
        } finally {
            if (pages.every(p => p.sent)) disarm();
        }
    });
}

for (const [rva, opcode] of [[0x3e0408, 0x24], [0x3d96e1, 0x22]]) {
    Interceptor.attach(image.base.add(rva), function () {
        try { prepare(this.context, opcode); }
        catch (error) { send({type: "abstain", generation, reason: String(error)}); }
    });
}
send({type: "ready"});
