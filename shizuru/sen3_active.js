"use strict";

function samplePageWindow(image, sites, sample, observe, finish) {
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
                if (candidate && JSON.stringify(candidate) !== JSON.stringify(frame.runs)) {
                    stop("matching page drawn with conflicting geometry");
                } else {
                    candidate = frame.runs;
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
                frame.runs.push(readFixedRun(context, text));
            }, (error, visits) => {
                cleanup();
                finish(error, candidate, visits);
            });
        observe((threadId, cursor) => {
            const frame = frames.get(threadId);
            if (frame && !frame.seenCursor) {
                frame.seenCursor = true;
                frame.matches = cursor.equals(sample.start);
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
    let sites;
    let setupError;
    try {
        sites = nativeRunSites(image);
        if (Instruction.parse(image.base.add(0x301b20)).mnemonic !== "mov") {
            throw new Error("dialogue parser site mismatch");
        }
        sites.parserCaller = image.base.add(0x3019c5);
    } catch (error) {
        setupError = error.message;
    }

    // Allow ordinary reveal to finish, using a finite number of short windows
    // with no native watcher between them.
    const retryDelays = [0, 300, 700, 1400, 2300];
    let active = null;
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

    function report(pageId, error, runs = [], visits = 0) {
        send({ type: "page-runs", pageId, error, runs, visits });
    }

    function schedule(sample, attempt) {
        sample.timer = setTimeout(() => {
            if (active !== sample) return;
            sample.stop = samplePageWindow(image, sites, sample, handler => { observeCursor = handler; },
                (error, runs, visits) => {
                    if (active !== sample) return;
                    sample.stop = null;
                    sample.visits += visits;
                    if (error || runs) {
                        report(sample.id, error, error ? [] : runs, sample.visits);
                    } else if (attempt + 1 < retryDelays.length) {
                        schedule(sample, attempt + 1);
                    } else {
                        report(sample.id, "no complete corresponding body draw", [], sample.visits);
                    }
                });
        }, retryDelays[attempt]);
    }

    return {
        observeCursor(threadId, cursor) {
            observeCursor?.(threadId, cursor);
        },
        clear() {
            const previous = retire();
            if (previous) send({ type: "page-invalidated", pageId: previous.id });
        },
        showPage(id, page) {
            retire();
            const lines = page.text.split("\n");
            active = { id, start: page.start, lines, visits: 0 };
            if (setupError || !page.ordinary || lines.length > 128 ||
                lines.includes("") || new Set(lines).size !== lines.length) {
                report(id, setupError || "unsupported or ambiguous decoded lines");
                return;
            }
            schedule(active, 0);
        },
    };
}
