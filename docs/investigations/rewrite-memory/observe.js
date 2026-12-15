"use strict";

// Issue #55. The host verifies the executable and PID before loading this probe.
// No dialogue or arbitrary file paths leave the game.
if (Process.arch !== "ia32" || Process.mainModule.name.toLowerCase() !== "siglusengine.exe")
    throw new Error("unexpected process");

// Context only. The #51 VM location can change independently of the rendered layer.
function context() {
    try {
        const vm = Process.mainModule.base.add(0x6d3d38).readPointer();
        const scene = vm.add(0x64).readU32(), line = vm.add(0x68).readU32();
        return scene < 160 ? { scene, line } : null;
    } catch (_) {
        return null;
    }
}

let remaining = 256;
Interceptor.attach(Process.getModuleByName("kernel32.dll").getExportByName("CreateFileW"), {
    onEnter(args) {
        if (!remaining || args[0].isNull()) return;
        try {
            const path = args[0].readUtf16String(260).split("\0", 1)[0];
            const match = /(?:^|[\\/])(mn_mmb_(?:body00|item_f\d{4}|info_id_num00|info_text_f\d{4})\.g00)$/i.exec(path);
            if (match) this.name = match[1].toLowerCase();
        } catch (_) {
            // A path near a mapping boundary can be unreadable.
        }
    },
    onLeave(result) {
        if (!this.name || !remaining) return;
        --remaining;
        send({ name: this.name, success: result.toInt32() !== -1, context: context(), at: Date.now() });
    }
});
Interceptor.flush();
rpc.exports = { context };
send({ ready: true });
