// Private, bounded observation on the fingerprinted JP build. No output to the scene.
let studiedPages = 0;

function observeVariant10(sample, owner, frame, clock, current) {
    const hooks = [];
    const base = Process.mainModule.base;
    const emit = (phase, fields) => send({ type: "research-variant10", pageId: sample.id,
        phase, observedNs: clock(), ...fields });
    // The first pass started before binding. Its label has already been submitted.
    let thread = Process.getCurrentThreadId();
    let pass = 0, complete = 0, visits = 0, unknown = 0, changed = 0, opens = 0;
    let workNs = 0, measured = 0, timer, done = false, previous, initial;
    const extents = {};
    const rolePasses = {};
    let roles = new Set();
    function stop(reason) {
        if (done) return;
        done = true;
        clearTimeout(timer);
        for (const hook of hooks) hook.detach();
        emit("stop", { reason, pass, complete, partial: thread !== null, visits, unknown, changed,
            opens, workNs, measured, extents, rolePasses });
    }
    function layout() {
        return { variant: owner.add(0xf0).readU8(), panelY: owner.add(0x7c).readFloat(),
            sizeY: owner.add(0x74).readFloat(), inset: owner.add(0xe4).readFloat(),
            bottomInset: owner.add(0xec).readFloat(), font: owner.add(0xd8).readFloat(),
            label: owner.add(0x7ec).readU8() !== 0 && !owner.add(0x838).readPointer().isNull(),
            heightOverride: base.add(0xa06e44).readS16(), yOverride: base.add(0xa06e3c).readS16() };
    }
    function compare(phase) {
        const next = layout();
        if (Object.keys(next).some(key => next[key] !== previous[key])) {
            previous = next;
            emit(phase, { pass, revision: ++changed, ...next });
        }
    }
    function watch(rva, action) {
        hooks.push(Interceptor.attach(base.add(rva), function () {
            if (done) return;
            try { action(this); } catch (_) { stop("unreadable"); }
        }));
    }
    try {
        if (studiedPages >= 5 || frame.add(0x558).readS32() !== 3 || owner.add(0xf0).readU8() !== 10) return;
        studiedPages++;
        initial = previous = layout();
        emit("start", { ...initial, parserY: frame.sub(0x64).readFloat(), ordinary: sample.page.ordinary,
            continuation: sample.page.lifecycleEntry.bytes[0] === 3 });
        watch(0x48a74f, call => {
            if (!call.context.rbx.equals(owner)) {
                if (thread === call.threadId) stop("nested-owner");
                return;
            }
            if (thread !== null || !current()) return stop("pass-or-source-conflict");
            thread = call.threadId;
            roles = new Set();
            pass++;
            compare("before-draw");
        });
        const offsets = new Set([0x305c64, 0x305ce8, 0x305d23, 0x305d62, 0x305d9d, 0x305ddd]);
        watch(0x29d8b6, call => {
            if (++visits > 20000) return stop("visit-limit");
            if (thread !== call.threadId) return;
            const c = call.context, s = c.r11;
            if (!s.readPointer().equals(base.add(0x29e9e3))) return;
            const outer = s.add(0x4c0).readPointer().sub(base).toUInt32();
            if (!offsets.has(outer)) return;
            const start = clock();
            try {
                const shared = s.add(0x6a0).readPointer();
                const wrapper = s.add(0x720).readPointer();
                let role;
                if (shared.equals(base.add(0x305961)) && wrapper.equals(base.add(0x48b845)) &&
                    c.rdi.equals(owner.add(0x7ec))) role = "speaker";
                if (shared.equals(base.add(0x305a94))) {
                    const saved = s.add(0x698).readPointer();
                    const helper = wrapper.equals(base.add(0x304fc5));
                    const f = helper && saved.equals(s.add(0x828)) ? s.add(0x858).readPointer() : saved;
                    if (f.add(0x478).readPointer().equals(owner) && f.add(0x558).readS32() === 3 &&
                        f.add(0x588).readPointer().equals(base.add(0x48ca09)) &&
                        f.add(0x6b8).readPointer().equals(base.add(0x48a7ac))) {
                        if (c.rdi.equals(f.add(0x190))) role = "body";
                        if (!helper && wrapper.equals(base.add(0x303c70)) && c.rdi.equals(f.add(0x290))) role = "ruby";
                    }
                }
                const top = c.rbp.sub(0x68).readFloat(), height = c.rbp.add(0x190).readFloat();
                const bytes = c.rbx.toInt32();
                if (!role || !c.rbp.sub(0x38).readPointer().isNull() ||
                    !Number.isFinite(top) || !(height > 0 && height <= 1080) || bytes < 0) {
                    unknown++;
                    return;
                }
                if (!bytes) return;
                const bottom = top + height;
                const group = extents[role] ??= { top, bottom, runs: 0, main: 0, firstNs: start,
                    maxBytes: 0, expansions: 0 };
                if (bytes > group.maxBytes || top < group.top || bottom > group.bottom) {
                    group.lastGrowthNs = start;
                    group.expansions++;
                    if (opens++ < 24) emit("growth", { role, pass, top, bottom, bytes, revision: changed });
                }
                group.maxBytes = Math.max(group.maxBytes, bytes);
                group.top = Math.min(group.top, top);
                group.bottom = Math.max(group.bottom, bottom);
                group.runs++;
                group.main += Number(outer === 0x305ddd);
                roles.add(role);
            } finally {
                workNs += Number(BigInt(clock()) - BigInt(start));
                measured++;
            }
        });
        watch(0x48a7ac, call => {
            if (thread !== call.threadId || !call.context.rbx.equals(owner)) return;
            if (!current()) return stop("source-lost-at-end");
            compare("after-draw");
            if (pass > 0) {
                complete++;
                for (const role of roles) rolePasses[role] = (rolePasses[role] ?? 0) + 1;
            }
            thread = null;
            if (pass >= 300) stop("pass-limit");
        });
        timer = setTimeout(() => stop("time-limit"), 6000);
        return stop;
    } catch (_) {
        stop("setup-failed");
    }
}
