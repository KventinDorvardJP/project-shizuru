// Optional recenter-only intervention for the fingerprinted Japanese CS3 adapter.
const CS3_RECENTER_SITES = [
    [0x320d36, "84 c0 74 4a ff 15 30 ca 4b 00"],
    [0x320f03, "84 c0 74 4a ff 15 63 c8 4b 00"],
];

function installMouseRecenter(image, permitName) {
    // Verify both sites before installing either listener.
    const addresses = CS3_RECENTER_SITES.map(([rva, signature]) => {
        const address = image.base.add(rva);
        if (Memory.scanSync(address, signature.split(" ").length, signature).length !== 1) {
            throw new Error(`unqualified CS3 recenter site at 0x${rva.toString(16)}`);
        }
        return address;
    });
    const user = Process.getModuleByName("user32.dll");
    const kernel = Process.getModuleByName("kernel32.dll");
    const foreground = new NativeFunction(user.getExportByName("GetForegroundWindow"), "pointer", []);
    const active = new NativeFunction(user.getExportByName("GetActiveWindow"), "pointer", []);
    const shift = new NativeFunction(user.getExportByName("GetAsyncKeyState"), "int16", ["int"]);
    const open = new NativeFunction(kernel.getExportByName("OpenEventW"), "pointer", ["uint", "int", "pointer"]);
    const wait = new NativeFunction(kernel.getExportByName("WaitForSingleObject"), "uint", ["pointer", "uint"]);
    const close = new NativeFunction(kernel.getExportByName("CloseHandle"), "int", ["pointer"]);
    const name = Memory.allocUtf16String(permitName);
    const listeners = [];
    let installed = false;

    function detach() {
        installed = false;
        for (const listener of listeners) listener.detach();
        Interceptor.flush();
    }

    function skipRecenter() {
        // CS3 tests AL next. A false predicate already takes the no-warp branch.
        if (!installed || (this.context.rax.toInt32() & 0xff) === 0) return;
        try {
            if (shift(0x10) >= 0) return;
            const window = active();
            if (window.isNull() || !window.equals(foreground())) return;
            const permit = open(0x100000, 0, name); // SYNCHRONIZE only, never retained between visits.
            if (permit.isNull()) return;
            try {
                if (wait(permit, 0) === 0) this.context.rax = ptr(0);
            } finally {
                close(permit);
            }
        } catch (error) {
            installed = false;
            Script.nextTick(() => {
                detach();
                send({ type: "mouse-lookup", state: "unavailable", reason: error.message });
            });
        }
    }

    try {
        for (const address of addresses) listeners.push(Interceptor.attach(address, skipRecenter));
        Interceptor.flush();
        installed = true;
    } catch (error) {
        detach();
        throw error;
    }
}

if (typeof module !== "undefined" && module.exports) module.exports = { installMouseRecenter };
