// Included only in the build-verified research attachment. Test two CS3 update
// branches; let the game own the OS cursor state and its first normal update.
function studyRecenter(image, listeners, permitName) {
    const user = Process.getModuleByName('user32.dll');
    const kernel = Process.getModuleByName('kernel32.dll');
    const foreground = new NativeFunction(user.getExportByName('GetForegroundWindow'), 'pointer', []);
    const active = new NativeFunction(user.getExportByName('GetActiveWindow'), 'pointer', []);
    const shift = new NativeFunction(user.getExportByName('GetAsyncKeyState'), 'int16', ['int']);
    const open = new NativeFunction(kernel.getExportByName('OpenEventW'), 'pointer', ['uint', 'int', 'pointer']);
    const wait = new NativeFunction(kernel.getExportByName('WaitForSingleObject'), 'uint', ['pointer', 'uint']);
    const close = new NativeFunction(kernel.getExportByName('CloseHandle'), 'int', ['pointer']);
    const name = Memory.allocUtf16String(permitName);
    function permitted() {
        if (shift(0x10) >= 0) return false;
        const window = active();
        if (window.isNull() || !window.equals(foreground())) return false;
        const event = open(0x100000, 0, name);
        if (event.isNull()) return false;
        try { return wait(event, 0) === 0; } finally { close(event); }
    }
    const counts = { first: 0, second: 0, relativePolls: 0, absolutePolls: 0, moving: 0 };
    const sites = [
        [0x320d36, 'first', '84 c0 74 4a ff 15 30 ca 4b 00'],
        [0x320f03, 'second', '84 c0 74 4a ff 15 63 c8 4b 00'],
        [0x6bd82a, 'poll', '80 bb e0 01 00 00 01'],
    ];
    for (const [rva, kind, signature] of sites) {
        const address = image.base.add(rva);
        if (Memory.scanSync(address, signature.split(' ').length, signature).length !== 1)
            throw new Error('Mouse study site does not match the qualified build');
        listeners.push(Interceptor.attach(address, function () {
            if (!permitted()) return;
            if (kind === 'poll') {
                const absolute = this.context.rbx.add(0x1e0).readU8() === 1;
                counts[absolute ? 'absolutePolls' : 'relativePolls']++;
                const state = this.context.rbp.sub(0x31);
                if (state.readS32() || state.add(4).readS32()) counts.moving++;
            } else {
                counts[kind]++;
                // The next instruction tests the return from CS3's own predicate.
                // A false predicate skips only its window-center calculation/warp.
                this.context.rax = ptr(0);
            }
        }));
    }
    setInterval(() => {
        if (Object.values(counts).some(Boolean)) {
            send({ type: 'mouse-study', ...counts });
            for (const key of Object.keys(counts)) counts[key] = 0;
        }
    }, 1000);
}
