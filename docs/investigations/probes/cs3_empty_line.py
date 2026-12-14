"""Isolated issue #8 probe for three source-verified camp pages. No overlay output."""

import hashlib
import json
from pathlib import Path
from queue import Empty, Queue
import sys
from time import monotonic

import frida

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from shizuru import capture
from shizuru.engines.phyre.sen3 import sen3


def replace_once(source, old, new):
    if source.count(old) != 1:
        raise ValueError(f"Unexpected diagnostic source revision at {old!r}")
    return source.replace(old, new)


def probe_source(game):
    asset = game.parents[2] / "data/scripts/talk/dat/tk_lecter.dat"
    with asset.open("rb") as compiled:
        if hashlib.file_digest(compiled, "sha256").hexdigest() != (
            "42fd06ca63027be4919b9c63e663cccbf886311cbba0dacee18072b5e242b3c7"
        ):
            raise ValueError("The installed Lecter script differs from the D1 source revision")
        roster = []
        for number, start, end in ((44, 0xF68, 0xFA0), (48, 0x10BD, 0x10E1), (49, 0x10FC, 0x1128)):
            compiled.seek(start)
            raw = compiled.read(end - start + 1)
            if not raw.startswith(b"#k") or not raw.endswith(b"\x02"):
                raise ValueError(f"Compiled page {number} differs from recorded layout")
            roster.append({"number": number, "bytes": list(raw)})

    directory = sen3.SCRIPT.parent
    capture_source = sen3.SCRIPT.read_text(encoding="utf-8")
    capture_source = replace_once(capture_source, "pages = decodePages(this.context.r8);", """
            pages = decodePages(this.context.r8);
            for (const page of pages) {
                if (!page.ordinary) continue;
                const size = page.end.sub(page.start).toInt32() + 1;
                const match = roster.find(entry => entry.bytes.length === size &&
                    stillExact(page.start, entry.bytes));
                if (!match) continue;
                page.probeTarget = match.number;
                page.preparedEntry = { cursor: page.start, bytes: match.bytes, measuredAdvances: true };
            }
    """)
    capture_source = replace_once(capture_source, 'send({ type: "dialogue", game: "sen3", text: page.text, pageId: id });',
                                  'if (page.probeTarget) send({ type: "target", number: page.probeTarget, pageId: id });')

    active = (directory / "sen3_active.js").read_text(encoding="utf-8")
    active = replace_once(active, 'const lines = page.text.split("\\n");', '''
            if (!page.probeTarget) return;
            const lines = page.text.split("\\n");
            if (page.probeTarget === 48 && lines.length === 2 && lines[0] && lines[1] === "") lines.pop();
    ''')
    active = replace_once(active, "let candidate = null;", "let candidate = null;\n    const frameCounts = new Map();")
    active = replace_once(active, "if (!frame?.matches || frame.runs.length", '''
                if (frame?.observed) {
                    const key = JSON.stringify(frame.observed);
                    if (frameCounts.has(key) || frameCounts.size < 24) {
                        frameCounts.set(key, (frameCounts.get(key) ?? 0) + 1);
                    } else {
                        stop("too many distinct frame signatures");
                    }
                }
                if (!frame?.matches || frame.runs.length''')
    active = replace_once(active, 'threadId => frames.get(threadId)?.matches,',
                          'threadId => Boolean(frames.get(threadId)?.observed),')
    active = replace_once(active, 'const slot = sample.page.rubyPlan?.[frame.runs.length];', '''
                if (frame.observed.length >= 8) throw new Error("too many draws in one target frame");
                frame.observed.push(context.rbx.toInt32());
                if (frame.matches && text === sample.lines[frame.runs.length] && text !== null) {
                    frame.observed[frame.observed.length - 1] = readNativeRun(context, text, true);
                }
                if (!frame.matches) return;
                const slot = sample.page.rubyPlan?.[frame.runs.length];''')
    active = replace_once(active, "finish(error, candidate, visits);", '''
                send({ type: "window", pageId: sample.id, visits,
                    frames: [...frameCounts].map(([key, count]) => ({ draws: JSON.parse(key), count })) });
                finish(error, candidate, visits);''')
    active = replace_once(active, "(frame.bound || !sample.textbox));", '''(frame.bound || !sample.textbox));
                if (frame.matches && frame.bound) frame.observed = [];''')

    prefix = f"const roster = {json.dumps(roster)};\n" + """
function stillExact(cursor, bytes) {
    try {
        const current = new Uint8Array(cursor.readByteArray(bytes.length));
        return current.length === bytes.length && bytes.every((byte, index) => current[index] === byte);
    } catch (_) {
        return false;
    }
}
"""
    return '\"use strict\";\n' + prefix + (directory / "sen3_sample.js").read_text(encoding="utf-8") + active + capture_source


def main():
    device = frida.get_local_device()
    game = capture.select_target(device.enumerate_processes(scope="full"), sen3)
    if game is None:
        raise SystemExit("Start the Japanese CS3 executable first.")
    path = capture.image_path(game, sen3)
    capture.verify_image(path, sen3)
    source = probe_source(path)
    events = Queue()
    session = device.attach(game.pid)
    session.on("detached", lambda reason, crash: print(f"Detached: {reason}, crash={bool(crash)}", flush=True))
    try:
        script = session.create_script(source, name="cs3-empty-line-D1", runtime="qjs")
        script.on("message", lambda message, _: events.put(message))
        script.load()
        try:
            deadline = monotonic() + 180
            while (remaining := deadline - monotonic()) > 0 and not session.is_detached:
                try:
                    print(json.dumps(events.get(timeout=min(remaining, 0.25))), flush=True)
                except Empty:
                    continue
        except KeyboardInterrupt:
            pass
        finally:
            if not session.is_detached:
                script.unload()
    finally:
        session.detach()


if __name__ == "__main__":
    main()
