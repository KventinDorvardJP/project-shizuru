// Called only after the ordinary typed owner, current source entry and bytes match.
// An immutable receipt describes one instant. It never supplies an area or cells.
function anchorProbe(sample, owner, frame, clock) {
    try {
        const begin = clock();
        if (!begin || frame.add(0x558).readS32() !== 3) return null;
        const read = () => ({
            variant: owner.add(0xf0).readU8(),
            panelY: owner.add(0x7c).readFloat(), sizeY: owner.add(0x74).readFloat(),
            bodyOffsetY: owner.add(0xe4).readFloat(),
            label: owner.add(0x7ec).readU8() !== 0 && !owner.add(0x838).readPointer().isNull(),
        });
        const initial = read();
        const parserY = frame.sub(0x64).readFloat();
        const end = clock();
        if (!end || !Number.isFinite(parserY) || !Object.values(initial).every(
            value => typeof value === "boolean" || Number.isFinite(value))) return null;
        const emit = (stamp, fields) => send({ type: "research-origin", pageId: sample.id, observedNs: stamp, ...fields });
        emit(end, { phase: "bind", parserY, ...initial, readNs: Number(BigInt(end) - BigInt(begin)) });
        let polls = 0, readNs = 0;
        let previous = initial;
        return () => {
            if (polls >= 20) return;
            try {
                const start = clock();
                const layout = read();
                const changed = Object.keys(previous).some(key => previous[key] !== layout[key]);
                previous = layout;
                const stamp = clock();
                readNs += Number(BigInt(stamp) - BigInt(start));
                if (++polls === 20 || changed) emit(stamp, { phase: "poll", polls, readNs, changed, ...layout });
            } catch (_) { polls = 20; }
        };
    } catch (_) { return null; }
}
