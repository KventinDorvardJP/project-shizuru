"use strict";

function captureClock() {
    try {
        const kernel = Process.getModuleByName("kernel32.dll");
        const counter = new NativeFunction(kernel.getExportByName("QueryPerformanceCounter"), "int", ["pointer"],
            { scheduling: "exclusive" });
        const frequency = new NativeFunction(kernel.getExportByName("QueryPerformanceFrequency"), "int", ["pointer"]);
        const value = Memory.alloc(8);
        if (!frequency(value)) return () => null;
        const hz = BigInt(value.readS64().toString());
        if (hz <= 0n) return () => null;
        return () => {
            try {
                // Read the clock at the display hook, before the event crosses a pipe.
                return counter(value) ? (BigInt(value.readS64().toString()) * 1000000000n / hz).toString() : null;
            } catch (_) {
                return null;
            }
        };
    } catch (_) {
        return () => null;
    }
}

function rubyDrawRoles(image) {
    const at = rva => image.base.add(rva);
    // Verify the stack layouts and the integer-width accumulator before enabling
    // the two C1 paths. These are the prologues of the hash-qualified build.
    for (const [rva, signature] of [
        [0x29e890, "4c 8b dc 56 57 41 56 48 81 ec a0 04 00 00"],
        [0x305aa0, "48 8b c4 48 89 58 10 48 89 70 18 55 57 41 54 41 56 41 57 48 8d a8 28 ff ff ff 48 81 ec b0 01 00 00"],
        [0x305970, "48 83 ec 78"],
        [0x304ef0, "48 89 5c 24 08 48 89 74 24 18 55 57 41 56 48 8d 6c 24 e0 48 81 ec 20 01 00 00"],
        [0x29ee30, "f3 0f 2c c1 89 06"],
        [0x3039a5, "44 03 64 24 74"],
    ]) {
        const expected = signature.split(" ").map(byte => parseInt(byte, 16));
        const actual = new Uint8Array(at(rva).readByteArray(expected.length));
        if (!expected.every((byte, index) => actual[index] === byte)) {
            throw new Error("ruby stack or width-accumulation site mismatch");
        }
    }
    for (const [ret, destination] of [
        [0x29e9e3, 0x29d830], [0x305ddd, 0x29e890], [0x305a94, 0x305aa0],
        [0x303c70, 0x305970], [0x304fc5, 0x305970], [0x3039a5, 0x304ef0],
        [0x3021df, 0x304ef0], [0x301fc2, 0x304ef0],
    ]) {
        if (at(ret - 5).readU8() !== 0xe8 || ret + at(ret - 4).readS32() !== destination) {
            throw new Error("ruby call destination mismatch");
        }
    }
    const before = at(0x3039a5);
    const after = at(0x3021df);
    const final = at(0x301fc2);
    const rubyReturn = at(0x303c70);
    const flushReturn = at(0x304fc5);
    const sharedReturn = at(0x305a94);
    return (stack, parserFrame) => {
        try {
            const range = Process.findRangeByAddress(stack);
            if (!range?.protection.startsWith("r") || !parserFrame) return null;
            const end = range.base.add(range.size);
            if (stack.add(0x728).compare(end) > 0 ||
                stack.add(0x728).compare(parserFrame) > 0) return null;
            if (!stack.add(0x6a0).readPointer().equals(sharedReturn)) return null;
            // 0x305aa0 pushes RBP first. The direct branch saves the parser
            // RBP, while the flush route saves the helper's frame pointer.
            const savedFrame = stack.add(0x698).readPointer();
            const caller = stack.add(0x720).readPointer();
            if (caller.equals(rubyReturn)) return savedFrame.equals(parserFrame) ? "ruby" : null;
            if (!caller.equals(flushReturn) || !savedFrame.equals(stack.add(0x828)) ||
                stack.add(0x868).compare(end) > 0 || stack.add(0x868).compare(parserFrame) > 0 ||
                !stack.add(0x858).readPointer().equals(parserFrame)) return null;
            const helperCaller = stack.add(0x860).readPointer();
            if (helperCaller.equals(before)) return "body-before-ruby";
            if (helperCaller.equals(after)) return "body-after-ruby";
            return helperCaller.equals(final) ? "body-final" : null;
        } catch (_) {
            return null;
        }
    };
}

function measuredParserEntry({ rsp, rcx, rbx }, sample, frame) {
    frame.parserFrame = rsp.sub(0x488);
    try {
        const source = rsp.add(0x28).readPointer();
        const offset = rsp.add(0x88).readPointer();
        const index = offset.isNull() ? 0 : offset.readU64().toNumber();
        if (source.isNull() || !Number.isSafeInteger(index) || index < 0 || index >= 4096) {
            throw new Error("unreadable parser source");
        }
        const exact = source.add(index).equals(sample.page.preparedEntry.cursor);
        frame.relevant = exact || Boolean(sample.textbox?.equals(rbx));
        if (!frame.relevant) return;
        frame.entryOwner = rbx;
        frame.command = rcx.add(0x2452);
        frame.valid = exact && rsp.add(0xd0).readS32() === 3 && frame.command.readU8() === 0;
    } catch (_) {
        // Unknown entry evidence cannot allow a previously complete pass through.
        frame.relevant = true;
    }
}

function readMeasuredBodyRun(context, text, frame, sample, sites) {
    const entry = sample.page.preparedEntry;
    const flush = nativeFlush(context, frame.parserFrame, entry, sites);
    const end = frame.rowStart + flush.bytes.length;
    const terminal = frame.runs.length === sample.lines.length - 1;
    if (!frame.wrapperStack?.equals(flush.wrapperStack) || text !== sample.lines[frame.runs.length] ||
        flush.end !== end || flush.terminal !== terminal || entry.bytes[end] !== (terminal ? 2 : 1) ||
        !flush.bytes.every((byte, i) => byte === entry.bytes[frame.rowStart + i])) {
        throw new Error("unaccounted or incomplete authored body draw");
    }
    const run = readNativeRun(context, text, true, 0, true);
    frame.wrapperStack = null;
    frame.rowStart = end + 1;
    return run;
}

function samplePageWindow(image, sites, sample, bind, bindLookup, currentMeasured, observe, finish) {
    // The observed body caller enters this parser synchronously. At its first
    // display callback RSI is the source cursor after applying the page offset.
    const frames = new Map();
    const listeners = [];
    const flushSites = sample.measuredSites;
    const measuredBody = sample.page.preparedEntry?.measuredBody;
    const emptyPrefixScratch = measuredBody?.emptyPrefixScratch === true;
    const verifyEntryOwner = emptyPrefixScratch || Boolean(measuredBody?.capturePrefix);
    const verifyPrefixFrame = verifyEntryOwner || measuredBody?.displayOffset === 1;
    const family = sample.measuredFamily;
    const pending = new Set();
    let entries = 0;
    let wrappers = 0;
    let latestRelevant;
    let closed = false;
    let candidate = null;
    let completeFrames = 0;
    let stop;
    function cleanup() {
        closed = true;
        observe(null);
        frames.clear();
        pending.clear();
        for (const listener of listeners) listener.detach();
    }
    try {
        listeners.push(Interceptor.attach(image.base.add(0x301b20), {
            onEnter() {
                if (closed) return;
                if (flushSites && ++entries > 128) {
                    candidate = null;
                    return stop(null);
                }
                this.previous = frames.get(this.threadId);
                if (this.returnAddress.equals(sites.parserCaller)) {
                    this.frame = { seenCursor: false, matches: false, runs: [] };
                    frames.set(this.threadId, this.frame);
                    if (flushSites) {
                        const frame = this.frame;
                        frame.rowStart = measuredBody.start;
                        frame.prefixStep = 0;
                        measuredParserEntry(this.context, sample, frame);
                        if (frame.relevant) {
                            pending.add(frame);
                            latestRelevant = frame;
                            frame.valid = frame.valid && currentMeasured(sample);
                        }
                    }
                } else {
                    frames.delete(this.threadId);
                }
            },
            onLeave() {
                if (closed) return;
                if (this.previous) frames.set(this.threadId, this.previous);
                else frames.delete(this.threadId);
                const frame = this.frame;
                if (flushSites) {
                    if (!pending.delete(frame)) return;
                    if (!currentMeasured(sample)) return;
                    if (frame !== latestRelevant || !frame.matches || frame.wrapperStack ||
                        frame.prefixStep !== measuredBody.dispatchOffsets.length ||
                        frame.runs.length !== sample.lines.length ||
                        frame.rowStart !== sample.page.preparedEntry.bytes.length || !commandEnabled(frame)) {
                        candidate = null;
                        sample.measuredFailure = frame.error ?? `incomplete or unqualified ${family} parser invocation`;
                        return;
                    }
                    const signature = JSON.stringify(frame.runs);
                    if (sample.measuredSignature && signature !== sample.measuredSignature) {
                        return stop("matching page drawn with conflicting geometry");
                    }
                    sample.measuredSignature = signature;
                    candidate = { runs: frame.runs, bound: true, measuredAdvances: true,
                        command: verifyPrefixFrame ? frame.command : null };
                    // Close at a completed parser boundary before the hard
                    // draw limit can cut a busy frame in half.
                    if (!pending.size && frame.lastVisit >= 64) stop(null);
                    return;
                }
                if (!frame?.matches || frame.runs.length !== (sample.page.rubyPlan ?? sample.lines).length) return;
                completeFrames++;
                if (candidate && JSON.stringify(candidate.runs) !== JSON.stringify(frame.runs)) {
                    stop("matching page drawn with conflicting geometry");
                } else if (!candidate?.bound) {
                    // Keep fixed-width diagnostics for legacy unbound frames. Only
                    // the verified textbox path can publish newly measured widths.
                    const measuredAdvances = frame.bound && !sample.page.rubyPlan &&
                        (sample.page.preparedEntry?.measuredAdvances || frame.runs.some(run =>
                            run.advances.some(width => width !== frame.runs[0].advances[0])));
                    candidate = { runs: frame.runs, bound: frame.bound, measuredAdvances };
                }
            },
        }));
        if (flushSites) listeners.push(Interceptor.attach(flushSites.wrapper, function () {
            if (closed) return;
            if (++wrappers > 128) {
                candidate = null;
                return stop(null);
            }
            const frame = frames.get(this.threadId);
            if (!frame?.relevant) return;
            try {
                const { rsp: stack, r9, rbp } = this.context;
                if (frame.prefixStep !== measuredBody.dispatchOffsets.length) {
                    throw new Error(`${family} prefix dispatch incomplete`);
                }
                if (!frame.matches || frame.wrapperStack || frame.runs.length >= sample.lines.length ||
                    !stack.readPointer().equals(flushSites.wrapperCaller) || !commandEnabled(frame, true) ||
                    !currentMeasured(sample, frame)) {
                    throw new Error(`unqualified ${family} wrapper or command state`);
                }
                if (emptyPrefixScratch && (!r9.equals(frame.parserFrame.add(0x190)) || !rbp.equals(stack.add(0x108)))) {
                    throw new Error(`unqualified ${family} wrapper operands`);
                }
                frame.wrapperStack = stack;
            } catch (error) {
                frame.error ??= error.message;
                frame.valid = frame.matches = false;
            }
        }));
        stop = watchNativeRuns(sites, threadId => frames.get(threadId)?.matches,
            (threadId, context, text, visits) => {
                const frame = frames.get(threadId);
                if (flushSites) {
                    try {
                        if (!commandEnabled(frame, true) || !currentMeasured(sample, frame)) {
                            throw new Error(`unqualified ${family} draw owner, source or command state`);
                        }
                        frame.runs.push(readMeasuredBodyRun(context, text, frame, sample, flushSites));
                        frame.lastVisit = visits;
                    } catch (error) {
                        frame.error = error.message;
                        frame.matches = false;
                    }
                    return;
                }
                const slot = sample.page.rubyPlan?.[frame.runs.length];
                if (sample.page.rubyPlan) {
                    const role = sample.classifyRuby(context.r11, frame.parserFrame);
                    if (!slot || role !== slot.role || text !== slot.text) {
                        frame.matches = false;
                        return;
                    }
                    try {
                        const run = readNativeRun(context, text, true, slot.baseCount);
                        frame.runs.push({ ...run, role, charIndex: slot.charIndex });
                    } catch (_) {
                        frame.matches = false;
                    }
                    return;
                }
                if (text !== sample.lines[frame.runs.length] || frame.runs.length === sample.lines.length) {
                    frame.matches = false;
                    return;
                }
                frame.runs.push(readNativeRun(context, text, frame.bound));
            }, (error, visits) => {
                if (pending.size) {
                    candidate = null;
                    sample.measuredFailure = `in-flight ${family} parser invocation at sampling cutoff`;
                }
                cleanup();
                if (sample.page.preparedEntry?.trailingEmptyLine && completeFrames < 2) candidate = null;
                finish(error, candidate, visits);
            });
        observe((threadId, context) => {
            const frame = frames.get(threadId);
            if (!frame) return;
            if (flushSites && frame.prefixStep < measuredBody.dispatchOffsets.length &&
                !context.rbp.equals(frame.parserFrame)) {
                if (verifyPrefixFrame && frame.relevant) {
                    frame.error = `unqualified ${family} prefix frame`;
                    frame.valid = frame.matches = false;
                }
                return;
            }
            if (!frame.seenCursor) {
                frame.seenCursor = true;
                if (flushSites) {
                    if (!frame.relevant && !context.rsi.equals(sample.page.preparedEntry.cursor)) return;
                    if (!pending.has(frame)) {
                        pending.add(frame);
                        latestRelevant = frame;
                    }
                    if (emptyPrefixScratch && context.rbp.equals(frame.parserFrame)) {
                        bindLookup(sample, context, true);
                    }
                    frame.matches = Boolean(frame.valid && context.rbp.equals(frame.parserFrame) &&
                        commandEnabled(frame, true) && bind(sample, context, true, verifyEntryOwner ? frame.entryOwner : null) &&
                        currentMeasured(sample, frame) && (!emptyPrefixScratch || emptyBodyScratch(frame)));
                    if (verifyEntryOwner && !frame.matches) {
                        const checks = emptyPrefixScratch ? "initial dispatch, owner or scratch" : "initial dispatch or owner";
                        frame.error = `unqualified ${family} ${checks}`;
                    }
                    return;
                }
                frame.parserFrame = context.rbp;
                frame.bound = bind(sample, context, true);
                frame.matches = sample.geometry && (sample.page.preparedEntry
                    ? frame.bound
                    : context.rsi.equals(sample.page.start) && (frame.bound || !sample.textbox));
            } else if (flushSites && frame.matches && frame.prefixStep < measuredBody.dispatchOffsets.length) {
                // Observe only the first dispatch after each admitted command.
                // Later glyph dispatches use the existing wrapper/draw checks.
                const next = sample.page.preparedEntry.cursor.add(measuredBody.dispatchOffsets[frame.prefixStep]);
                if (!context.rsi.equals(next) || !commandEnabled(frame, true) || !currentMeasured(sample, frame) ||
                    (emptyPrefixScratch && !emptyBodyScratch(frame))) {
                    frame.error = `unqualified ${family} prefix dispatch`;
                    frame.matches = false;
                    return;
                }
                frame.prefixStep++;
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

function commandEnabled(frame, verifyOwner = false) {
    try {
        return (!verifyOwner || frame.parserFrame.sub(0x30).readPointer().add(0x2452).equals(frame.command)) &&
            frame.command.readU8() === 0;
    } catch (_) {
        return false;
    }
}

function emptyBodyScratch(frame) {
    try {
        return frame.parserFrame.add(0x190).readU8() === 0;
    } catch (_) {
        return false;
    }
}

function createActiveSampler(image, dismissal, dismissalError, invalidatePage) {
    const captureTime = captureClock();
    let active = null;
    let sites;
    let setupError;
    let shadow;
    let specimens;
    const ocr = typeof SHIZURU_OCR !== "undefined" && SHIZURU_OCR;
    try {
        if (Instruction.parse(image.base.add(0x301b20)).mnemonic !== "mov") {
            throw new Error("dialogue parser site mismatch");
        }
        if (!dismissal) throw new Error(dismissalError);
        sites = nativeRunSites(image);
        sites.parserCaller = image.base.add(0x3019c5);
    } catch (error) {
        setupError = error.message;
    }
    if (typeof createSpecimenRecorder === "function") {
        specimens = createSpecimenRecorder(image, sites, dismissal, captureTime);
    }
    if (typeof SHIZURU_NATIVE_SHADOW !== "undefined" && SHIZURU_NATIVE_SHADOW) {
        shadow = createShadowSampler(image, sites, dismissal, stillPrepared, specimens?.decision);
    }

    // Allow ordinary reveal to finish, using a finite number of short windows
    // with no native watcher between them.
    const retryDelays = [0, 300, 700, 1400, 2300];
    let observeCursor = null;
    let classifyRuby;
    let measuredSites;

    function retire() {
        const previous = active;
        active = null;
        if (previous) {
            clearTimeout(previous.timer);
            if (previous.lookupTimer !== undefined) clearInterval(previous.lookupTimer);
            if (previous.bindingTimer !== undefined) clearInterval(previous.bindingTimer);
            previous.stop?.(null);
        }
        return previous;
    }

    function report(sample, error, runs = [], visits = 0, dismissalBound, measuredAdvances = false, segmentedRuby = false) {
        const { voiceEntry, presentation, trailingEmptyLine, measuredBody } = sample.page?.preparedEntry ?? {};
        const result = { type: "page-runs", pageId: sample.id, error, runs, visits, dismissalBound,
            ...(measuredAdvances ? { measuredAdvances: true } : {}),
            ...(segmentedRuby ? { segmentedRuby: true } : {}),
            ...(voiceEntry ? { voiceEntry } : {}),
            ...(presentation ? { presentation } : {}),
            ...(!error && measuredAdvances && measuredBody?.capturePrefix !== undefined
                ? { invisibleSpans: measuredBody.capturePrefix ? [[0, measuredBody.capturePrefix]] : [] } : {}),
            ...(trailingEmptyLine ? { trailingEmptyLine: true } : {}) };
        send(result);
        specimens?.decision(result);
    }

    function clear(reason) {
        shadow?.clear(reason);
        const previous = retire();
        if (previous) invalidatePage(previous.id, reason, ocr ? captureTime() : undefined);
    }

    function stillPrepared({ cursor, bytes }) {
        try {
            const current = new Uint8Array(cursor.readByteArray(bytes.length));
            return current.length === bytes.length && bytes.every((byte, index) => current[index] === byte);
        } catch (_) {
            return false;
        }
    }

    function stillBound(sample) {
        try {
            return dismissal.matchesTextbox(sample.textbox, sample.page);
        } catch (_) {
            return false;
        }
    }

    function currentMeasured(sample, frame) {
        if (active !== sample) return false;
        if (!stillPrepared(sample.page.preparedEntry) || (sample.textbox && !stillBound(sample))) {
            clear("textbox-binding-lost");
            return false;
        }
        if (!frame) return true;
        try {
            const object = dismissal.textbox({ rbp: frame.parserFrame }, sample.page, true);
            if (!object || !frame.entryOwner.equals(object)) return false;
            if (!sample.textbox.equals(object) || (sample.lookupOwner && !sample.lookupOwner.equals(object))) {
                clear("textbox-binding-changed");
                return false;
            }
            if (sample.lookupTimer === undefined && sample.bindingTimer === undefined) {
                sample.bindingTimer = setInterval(() => currentMeasured(sample), 75);
            }
            return true;
        } catch (_) {
            return false;
        }
    }

    function bind(sample, context, parserQualified = false, entryOwner = null) {
        if (ocr && !entryOwner) bindLookup(sample, context, parserQualified);
        if (active !== sample) return false;
        const { rsi } = context;
        const { start, end, preparedEntry } = sample.page;
        if (preparedEntry) {
            if (!parserQualified || !rsi.equals(preparedEntry.cursor) || !stillPrepared(preparedEntry)) return false;
        } else if (rsi.compare(start) < 0 || rsi.compare(end) >= 0) return false;
        try {
            const object = dismissal.textbox(context, sample.page, parserQualified);
            if (!object) return false;
            if (entryOwner) {
                if (!entryOwner.equals(object)) return false;
                if (sample.displayOwner && !sample.displayOwner.equals(object)) {
                    if (sample.textbox) clear("textbox-binding-changed");
                    return false;
                }
                if (ocr && !preparedEntry.measuredBody.emptyPrefixScratch) bindLookup(sample, context, parserQualified);
                if (active !== sample) return false;
            }
            sample.textbox ??= object;
            if (sample.measuredSites && !sample.textbox.equals(object)) clear("textbox-binding-changed");
            return sample.textbox.equals(object);
        } catch (_) {
            // Unqualified frames cannot establish a lifecycle binding.
            return false;
        }
    }

    function bindLookup(sample, context, parserQualified = false) {
        const { rsi, rbp } = context;
        const entry = sample.page.lifecycleEntry;
        if (!ocr || !entry || (!rsi.equals(entry.cursor) && !rsi.equals(sample.page.start))) return;
        try {
            const owner = dismissal?.textboxObject(rbp, parserQualified);
            if (!owner || !dismissal.matchesTextbox(owner, sample.page, rsi) || !stillPrepared(entry)) return;
            if (sample.lookupOwner) {
                if (sample.lookupOwner.equals(owner) && sample.lookupCursor.equals(rsi)) return;
                // The same typed owner can move from display to parser entry.
                if (sample.measuredSites && sample.page.preparedEntry.measuredBody.displayOffset === 1 &&
                    parserQualified && sample.lookupOwner.equals(owner) &&
                    sample.lookupCursor.equals(sample.page.start) && rsi.equals(entry.cursor)) {
                    sample.lookupCursor = rsi;
                } else clear("textbox-binding-changed");
                return;
            }
            sample.lookupOwner = owner;
            sample.lookupCursor = rsi;
            send({ type: "page-lookup-bound", pageId: sample.id, boundNs: captureTime() });
            sample.lookupTimer = setInterval(() => {
                if (active !== sample) return;
                try {
                    if (dismissal.matchesTextbox(owner, sample.page, sample.lookupCursor) && stillPrepared(entry)) return;
                } catch (_) {
                    // The textbox no longer supplies readable ownership evidence.
                }
                clear("textbox-binding-lost");
            }, 75);
        } catch (_) {
            // The display may belong to a different parser or an untyped surface.
        }
    }

    function schedule(sample, attempt) {
        sample.timer = setTimeout(() => {
            if (active !== sample) return;
            sample.stop = samplePageWindow(image, sites, sample, bind, bindLookup, currentMeasured,
                handler => { observeCursor = handler; },
                (error, candidate, visits) => {
                    if (active !== sample) return;
                    sample.stop = null;
                    sample.visits += visits;
                    if (!sample.geometry && ((ocr ? sample.lookupOwner : sample.textbox) || error)) return;
                    if (candidate && sample.measuredSites && !currentMeasured(sample)) return;
                    if (candidate?.command && !commandEnabled(candidate)) {
                        candidate = null;
                        sample.measuredFailure = `${sample.measuredFamily} command state changed before publication`;
                    }
                    if (candidate && sample.page.preparedEntry && !stillPrepared(sample.page.preparedEntry)) {
                        report(sample, "prepared page changed during sampling", [], sample.visits,
                            Boolean(sample.textbox));
                        return;
                    }
                    if (candidate && sample.page.preparedEntry && !stillBound(sample)) {
                        report(sample, "bound textbox changed during sampling", [], sample.visits, false);
                        return;
                    }
                    if (error || candidate) {
                        report(sample, error, error ? [] : candidate.runs, sample.visits,
                            error ? Boolean(sample.textbox) : candidate.bound,
                            !error && candidate.measuredAdvances,
                            !error && Boolean(sample.page.rubyPlan));
                    } else if (attempt + 1 < retryDelays.length) {
                        schedule(sample, attempt + 1);
                    } else if (sample.geometry) {
                        report(sample, sample.measuredFailure ?? "no complete corresponding body draw within sampling limits",
                            [], sample.visits, Boolean(sample.textbox));
                    }
                });
        }, retryDelays[attempt]);
    }

    return {
        specimens,
        captureTime,
        observeCursor(threadId, context) {
            observeCursor?.(threadId, context);
        },
        replaceShadow() {
            if (ocr) clear("page-replaced");
            else shadow?.clear("page-replaced");
        },
        clear,
        dismiss(object, reason, retainsType, nextFlags) {
            if ((active?.textbox?.equals(object) || active?.lookupOwner?.equals(object)) && retainsType(object)) clear(reason);
            else if (shadow?.owns(object) && retainsType(object)) shadow.clear(reason);
            specimens?.dismiss(object, reason, nextFlags);
        },
        detach() {
            specimens?.stop();
            shadow?.clear("detached");
            retire();
        },
        showPage(id, page, context) {
            retire();
            shadow?.show(id, page, context);
            const measuredBody = page.preparedEntry?.measuredBody;
            const capturePrefix = measuredBody?.capturePrefix ?? 0;
            const lines = page.text.slice(capturePrefix).split("\n");
            if (page.preparedEntry?.trailingEmptyLine) lines.pop();
            if (setupError) {
                active = { id, page };
                if (ocr) bindLookup(active, context);
                report(active, setupError);
                return;
            }
            if (page.rubyPlan && !classifyRuby) {
                try {
                    classifyRuby = rubyDrawRoles(image);
                } catch (error) {
                    active = { id, page };
                    if (ocr) bindLookup(active, context);
                    report(active, error.message);
                    return;
                }
            }
            const composition = measuredBody?.emptyPrefixScratch === true;
            const measuredFamily = composition ? "prefix composition" : capturePrefix ? "exact-start P" :
                measuredBody?.displayOffset === 1 ? "separator-entry presentation" : "exact-start K";
            let entryError;
            if (measuredBody) {
                try {
                    const { cursor } = page.preparedEntry;
                    if (measuredBody.displayOffset === 1) {
                        const displayCursor = cursor.add(1);
                        if (!displayCursor.equals(page.start) || !context.rsi.equals(displayCursor) ||
                            !stillPrepared(page.preparedEntry)) {
                            throw new Error(`${measuredFamily} display missed verified page start`);
                        }
                    } else if (!context.rsi.equals(cursor) || ((composition || capturePrefix) && !stillPrepared(page.preparedEntry))) {
                        throw new Error(`${measuredFamily} display missed exact start`);
                    }
                    measuredSites ??= nativeFlushSites(image, sites);
                } catch (error) {
                    entryError = error.message;
                }
            }
            const detail = entryError ?? page.geometryDetail
                ?? (!page.ordinary && !page.preparedEntry ? "page uses controls outside the ordinary geometry path"
                    : lines.length > 128 ? "decoded page exceeds 128 lines"
                    : lines.includes("") ? "decoded page contains an empty line"
                    : new Set(lines).size !== lines.length ? "decoded page contains repeated lines" : null);
            const geometry = detail === null;
            active = { id, page, lines, visits: 0, geometry, classifyRuby, measuredFamily,
                measuredSites: measuredBody && geometry ? measuredSites : null };
            if ((composition || capturePrefix) && geometry) {
                try {
                    active.displayOwner = dismissal.textbox(context, page, false);
                    if (composition && !active.displayOwner && measuredBody.displayOffset === 1) {
                        const owner = dismissal.textboxObject(context.rbp, false);
                        if (owner && dismissal.matchesTextbox(owner, page, context.rsi)) active.displayOwner = owner;
                    }
                } catch (_) {
                    // An unreadable initial frame cannot bind. A later qualified parser can.
                }
            }
            bind(active, context);
            if (!geometry) {
                report(active, detail, [], 0, Boolean(active.textbox));
                if ((measuredBody && !ocr) || (ocr ? active.lookupOwner : active.textbox)) return;
            }
            schedule(active, 0);
        },
    };
}
