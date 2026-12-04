"use strict";

function installTextboxDismissal(image, invalidate) {
    const vtable = image.base.add(0x814de8);
    const retainsType = object => !object.isNull() && object.readPointer().equals(vtable);
    const sites = [
        { rva: 0x489239, bytes: [0x89, 0x83, 0xb0, 0, 0, 0], reason: "native-close",
            writesState: context => (context.rax.toInt32() & 4) !== 0 },
        { rva: 0x48a2a0, bytes: [0x89, 0xbb, 0xb0, 0, 0, 0], reason: "native-reset",
            writesState: context => context.rdi.toInt32() === 0 },
    ];
    const parserCaller = image.base.add(0x3019c5);
    const bodyCaller = image.base.add(0x48ca09);
    const drawCaller = image.base.add(0x48a7ac);
    for (const site of sites) {
        const bytes = new Uint8Array(image.base.add(site.rva).readByteArray(site.bytes.length));
        if (!site.bytes.every((byte, index) => bytes[index] === byte)) {
            throw new Error("textbox lifecycle site mismatch");
        }
    }
    const listeners = [];
    try {
        for (const site of sites) {
            listeners.push(Interceptor.attach(image.base.add(site.rva), function () {
                const context = this.context;
                if (site.writesState(context)) invalidate(context.rbx, site.reason, retainsType);
            }));
        }
    } catch (error) {
        for (const listener of listeners) listener.detach();
        throw error;
    }

    return {
        textbox(context, page, parserQualified) {
            // The display parser saves the body renderer's RBX at entry.
            // Verify all three returns before reading any object fields.
            const frame = context.rbp;
            // Frida can replace the parser's stack return when onLeave is installed.
            if ((!parserQualified && !frame.add(0x488).readPointer().equals(parserCaller)) ||
                !frame.add(0x588).readPointer().equals(bodyCaller) ||
                !frame.add(0x6b8).readPointer().equals(drawCaller)) return null;
            const object = frame.add(0x478).readPointer();
            if (!retainsType(object)) return null;
            const flags = object.add(0xb0).readU32();
            if ((flags & 5) !== 1) return null;
            let source = object.add(0x7b8).readPointer();
            if (source.isNull()) source = object.add(0x178);
            const offset = object.add(0x7c8).readU64().toNumber();
            if (!Number.isInteger(offset) || offset < 0 || offset >= 4096) return null;
            const start = source.add(offset);
            const matches = page.separatorEntry
                ? start.equals(page.separatorEntry.cursor)
                : start.compare(page.start) >= 0 && start.compare(page.end) < 0;
            return matches ? object : null;
        },
        detach() {
            for (const listener of listeners) listener.detach();
        },
    };
}

function samplePageWindow(image, sites, sample, bind, observe, finish) {
    // The observed body caller enters this parser synchronously. At its first
    // display callback RSI is the source cursor after applying the page offset.
    const frames = new Map();
    const listeners = [];
    let candidate = null;
    let stop;
    function cleanup() {
        observe(null);
        frames.clear();
        for (const listener of listeners) listener.detach();
    }
    try {
        listeners.push(Interceptor.attach(image.base.add(0x301b20), {
            onEnter() {
                this.previous = frames.get(this.threadId);
                if (this.returnAddress.equals(sites.parserCaller)) {
                    this.frame = { seenCursor: false, matches: false, runs: [] };
                    frames.set(this.threadId, this.frame);
                } else {
                    frames.delete(this.threadId);
                }
            },
            onLeave() {
                if (this.previous) frames.set(this.threadId, this.previous);
                else frames.delete(this.threadId);
                const frame = this.frame;
                if (!frame?.matches || frame.runs.length !== sample.lines.length) return;
                if (candidate && JSON.stringify(candidate.runs) !== JSON.stringify(frame.runs)) {
                    stop("matching page drawn with conflicting geometry");
                } else if (!candidate?.bound) {
                    candidate = { runs: frame.runs, bound: frame.bound };
                }
            },
        }));
        stop = watchNativeRuns(sites, threadId => frames.get(threadId)?.matches,
            (threadId, context, text) => {
                const frame = frames.get(threadId);
                if (text !== sample.lines[frame.runs.length] || frame.runs.length === sample.lines.length) {
                    frame.matches = false;
                    return;
                }
                frame.runs.push(readNativeRun(context, text, sample.page.separatorEntry?.measuredAdvances));
            }, (error, visits) => {
                cleanup();
                finish(error, candidate, visits);
            });
        observe((threadId, context) => {
            const frame = frames.get(threadId);
            if (frame && !frame.seenCursor) {
                frame.seenCursor = true;
                frame.bound = bind(sample, context, true);
                frame.matches = sample.geometry && (sample.page.separatorEntry
                    ? frame.bound
                    : context.rsi.equals(sample.page.start) && (frame.bound || !sample.textbox));
            }
        });
        return stop;
    } catch (error) {
        if (stop) stop(error.message);
        else {
            cleanup();
            finish(error.message, null, 0);
        }
        return null;
    }
}

function createActiveSampler(image) {
    let active = null;
    let sites;
    let dismissal;
    let setupError;
    try {
        sites = nativeRunSites(image);
        if (Instruction.parse(image.base.add(0x301b20)).mnemonic !== "mov") {
            throw new Error("dialogue parser site mismatch");
        }
        sites.parserCaller = image.base.add(0x3019c5);
        dismissal = installTextboxDismissal(image, (object, reason, retainsType) => {
            if (!active?.textbox?.equals(object)) return;
            if (retainsType(object)) clear(reason);
        });
    } catch (error) {
        setupError = error.message;
    }

    // Allow ordinary reveal to finish, using a finite number of short windows
    // with no native watcher between them.
    const retryDelays = [0, 300, 700, 1400, 2300];
    let observeCursor = null;

    function retire() {
        const previous = active;
        active = null;
        if (previous) {
            clearTimeout(previous.timer);
            previous.stop?.(null);
        }
        return previous;
    }

    function report(pageId, error, runs = [], visits = 0, dismissalBound, measuredAdvances = false) {
        send({ type: "page-runs", pageId, error, runs, visits, dismissalBound,
            ...(measuredAdvances ? { measuredAdvances: true } : {}) });
    }

    function clear(reason) {
        const previous = retire();
        if (previous) send({ type: "page-invalidated", pageId: previous.id, reason });
    }

    function stillPrepared({ cursor, bytes }) {
        try {
            const current = new Uint8Array(cursor.readByteArray(bytes.length));
            return current.length === bytes.length && bytes.every((byte, index) => current[index] === byte);
        } catch (_) {
            return false;
        }
    }

    function bind(sample, context, parserQualified = false) {
        const { rsi } = context;
        const { start, end, separatorEntry } = sample.page;
        if (separatorEntry) {
            if (!parserQualified || !rsi.equals(separatorEntry.cursor) || !stillPrepared(separatorEntry)) return false;
        } else if (rsi.compare(start) < 0 || rsi.compare(end) >= 0) return false;
        try {
            const object = dismissal.textbox(context, sample.page, parserQualified);
            if (!object) return false;
            sample.textbox ??= object;
            return sample.textbox.equals(object);
        } catch (_) {
            // Unqualified frames cannot establish a lifecycle binding.
            return false;
        }
    }

    function schedule(sample, attempt) {
        sample.timer = setTimeout(() => {
            if (active !== sample) return;
            sample.stop = samplePageWindow(image, sites, sample, bind, handler => { observeCursor = handler; },
                (error, candidate, visits) => {
                    if (active !== sample) return;
                    sample.stop = null;
                    sample.visits += visits;
                    if (!sample.geometry && (sample.textbox || error)) return;
                    if (candidate && sample.page.separatorEntry && !stillPrepared(sample.page.separatorEntry)) {
                        report(sample.id, "prepared separator page changed during sampling", [], sample.visits,
                            Boolean(sample.textbox));
                        return;
                    }
                    if (error || candidate) {
                        report(sample.id, error, error ? [] : candidate.runs, sample.visits,
                            error ? Boolean(sample.textbox) : candidate.bound,
                            !error && sample.page.separatorEntry?.measuredAdvances);
                    } else if (attempt + 1 < retryDelays.length) {
                        schedule(sample, attempt + 1);
                    } else if (sample.geometry) {
                        report(sample.id, "no complete corresponding body draw within sampling limits",
                            [], sample.visits, Boolean(sample.textbox));
                    }
                });
        }, retryDelays[attempt]);
    }

    return {
        observeCursor(threadId, context) {
            observeCursor?.(threadId, context);
        },
        clear,
        detach() {
            retire();
            dismissal?.detach();
        },
        showPage(id, page, context) {
            retire();
            const lines = page.text.split("\n");
            if (setupError) {
                active = { id };
                report(id, setupError);
                return;
            }
            const detail = page.geometryDetail
                ?? (!page.ordinary && !page.separatorEntry ? "page uses controls outside the ordinary geometry path"
                    : lines.length > 128 ? "decoded page exceeds 128 lines"
                    : lines.includes("") ? "decoded page contains an empty line"
                    : new Set(lines).size !== lines.length ? "decoded page contains repeated lines" : null);
            const geometry = detail === null;
            active = { id, page, lines, visits: 0, geometry };
            bind(active, context);
            if (!geometry) {
                report(id, detail, [], 0, Boolean(active.textbox));
                if (active.textbox) return;
            }
            schedule(active, 0);
        },
    };
}
