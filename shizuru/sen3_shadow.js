"use strict";

const SHADOW_MAX_RUN_BYTES = 96;
const SHADOW_MAX_ROWS = 16;
const SHADOW_DELAYS = [0, 350, 950, 1900];
const SHADOW_SOURCE = "native-shadow";

function shadowPlan(bytes, captured) {
    const last = bytes.length - 1;
    if (last < 1 || last >= 4096 || ![0, 2].includes(bytes[last])) {
        throw new Error("unsupported-boundary");
    }
    let offset = bytes[0] === 3 ? 1 : 0;
    const voice = bytes[offset] === 0x11;
    if (voice) {
        if (last - offset < 6 || !(bytes[offset + 1] | bytes[offset + 2]) ||
            bytes[offset + 3] || bytes[offset + 4]) throw new Error("unsupported-voice");
        offset += 5;
    }
    const rows = [];
    const invisible = [];
    let decoded = "";
    let index = 0;
    let commands = false;
    while (offset <= last) {
        const start = offset;
        while (offset < last && bytes[offset] >= 0x20) offset++;
        if (offset !== last && bytes[offset] !== 1) throw new Error("unsupported-binary-control");
        const source = bytes.subarray(start, offset);
        const literal = decodeURIComponent(Array.from(source, byte =>
            "%" + byte.toString(16).padStart(2, "0")).join(""));
        const units = [];
        let text = "";
        let byteOffset = start;
        for (let i = 0; i < literal.length;) {
            if (literal[i] === "#") {
                const prefix = i === 0 ? /^#(?:4S|5S|1P)(?![A-Za-z0-9_[\]])/.exec(literal) : null;
                const wait = /[^\x00-\x7f\s]$/u.test(text)
                    ? /^#(?:18|1000)W(?![A-Za-z0-9_[\]])/.exec(literal.slice(i)) : null;
                const token = (prefix ?? wait)?.[0];
                if (!token || (token === "#5S" && (!voice || rows.length)) ||
                    (token === "#1P" && rows.length)) throw new Error("unsupported-printable-control");
                if (token === "#5S" || token === "#1P") {
                    invisible.push([index, index + token.length]);
                    decoded += token;
                    index += token.length;
                }
                commands = true;
                i += token.length;
                byteOffset += token.length;
                continue;
            }
            const codePoint = literal.codePointAt(i);
            if (codePoint === 0xfeff || literal[i] === "\\") throw new Error("unsupported-source-scalar");
            const char = String.fromCodePoint(codePoint);
            const width = codePoint < 0x80 ? 1 : codePoint < 0x800 ? 2 : codePoint < 0x10000 ? 3 : 4;
            units.push({ start: byteOffset, end: byteOffset + width, index: index++ });
            text += char;
            decoded += char;
            i += char.length;
            byteOffset += width;
        }
        if (!text.trim()) throw new Error(offset === last ? "empty-terminal-row" : "empty-authored-row");
        const span = bytes.subarray(units[0].start, units.at(-1).end);
        const length = units.reduce((size, unit) => size + unit.end - unit.start, 0);
        const expectedBytes = span.length === length
            ? span
            : units.flatMap(unit => Array.from(bytes.subarray(unit.start, unit.end)));
        if (rows.length >= SHADOW_MAX_ROWS || expectedBytes.length > SHADOW_MAX_RUN_BYTES) {
            throw new Error("source-budget");
        }
        rows.push({ end: offset, text, units, expectedBytes });
        if (offset++ === last) break;
        decoded += "\n";
        index++;
    }
    if (decoded !== captured) throw new Error("capture-source-mismatch");
    return { rows, invisible, commands, end: last };
}

function finishShadowInvocation(plan, frame) {
    if (!frame.exited || !frame.current) throw new Error("invocation-retired");
    if (frame.error) throw new Error(frame.error);
    if (frame.wrappers !== frame.draws.length) throw new Error("unobserved-draw-route");
    if (!frame.draws.length) throw new Error("no-body-draw");
    if (frame.draws.length !== plan.rows.length) throw new Error("incomplete-body");
    const cells = [];
    let bottom = 0;
    for (const [i, row] of plan.rows.entries()) {
        const { end, bytes, run, commandFlag, terminal } = frame.draws[i];
        if (plan.commands && (frame.commandFlag !== 0 || commandFlag !== 0 || frame.exitCommandFlag !== 0)) {
            throw new Error("command-state-unverified");
        }
        if (end !== row.end || terminal !== (row.end === plan.end)) throw new Error("incomplete-or-ambiguous-route");
        // The actual flush identifies one authored row. Exact source bytes
        // anchor contiguous rows. Known consumed tokens leave the unique
        // ordered projection below, with every visible source unit required.
        if (run.text !== row.text || bytes.length !== row.expectedBytes.length ||
            !row.expectedBytes.every((byte, offset) => byte === bytes[offset])) {
            throw new Error("incomplete-or-ambiguous-source");
        }
        let left = run.x;
        const nextBottom = run.y + run.height;
        if (run.advances.length !== row.units.length || ![left, run.y, nextBottom].every(Number.isFinite) ||
            left < 0 || run.y < bottom || nextBottom <= run.y || nextBottom > 1080) {
            throw new Error("unsupported-cell-layout");
        }
        for (const [j, unit] of row.units.entries()) {
            const right = left + run.advances[j];
            if (!Number.isFinite(right) || right <= left || right > 1920) throw new Error("unsupported-cell-layout");
            cells.push({ char_index: unit.index, left, top: run.y, right, bottom: nextBottom });
            left = right;
        }
        bottom = nextBottom;
    }
    return cells;
}

function snapshotShadowEntry(page, separator, boundary) {
    // Both legal starts must come from this preparation, and one must match
    // the typed textbox's effective entry. Do not search backward in memory.
    const cursor = separator ?? page.start;
    const count = page.end.sub(cursor).toInt32() + 1;
    if (count < 2 || count > 4096) return null;
    const bytes = new Uint8Array(cursor.readByteArray(count));
    if (bytes.length !== count || bytes.at(-1) !== boundary || (separator && bytes[0] !== 3)) return null;
    return separator
        ? [{ cursor, bytes }, { cursor: page.start, bytes: bytes.subarray(1) }]
        : [{ cursor, bytes }];
}

function shadowSites(image, sites) {
    const at = rva => image.base.add(rva);
    for (const [ret, callee] of [
        [0x3019c5, 0x301b20], [0x29e9e3, 0x29d830], [0x305ddd, 0x29e890],
        [0x305a94, 0x305aa0], [0x304fc5, 0x305970], [0x3021df, 0x304ef0], [0x301fc2, 0x304ef0],
    ]) {
        if (at(ret - 5).readU8() !== 0xe8 || ret + at(ret - 4).readS32() !== callee) {
            throw new Error("shadow-callsite-mismatch");
        }
    }
    return { ...sites, parser: at(0x301b20), wrapper: at(0x305970), wrapperCaller: at(0x304fc5),
        sharedReturn: at(0x305a94), newline: at(0x3021df), terminal: at(0x301fc2) };
}

function readShadowDraw(c, frame, sites) {
    const stack = c.r11;
    const range = Process.findRangeByAddress(stack);
    if (!range?.protection.startsWith("r") || stack.add(0x880).compare(range.base.add(range.size)) > 0 ||
        stack.add(0x880).compare(frame.base) > 0 ||
        !stack.add(0x6a0).readPointer().equals(sites.sharedReturn) ||
        !stack.add(0x720).readPointer().equals(sites.wrapperCaller) ||
        !stack.add(0x698).readPointer().equals(stack.add(0x828)) ||
        !stack.add(0x858).readPointer().equals(frame.base)) throw new Error("unqualified-draw-stack");
    const caller = stack.add(0x860).readPointer();
    const terminal = caller.equals(sites.terminal);
    if (!terminal && !caller.equals(sites.newline)) throw new Error("unqualified-flush-route");
    const saved = stack.add(0x878).readPointer();
    const end = saved.sub(frame.entry.cursor).toInt32() - 1;
    if (saved.compare(frame.entry.cursor) <= 0 || saved.compare(frame.entry.cursor.add(frame.entry.bytes.length)) > 0 ||
        (terminal ? end !== frame.plan.end : frame.entry.bytes[end] !== 1)) throw new Error("unqualified-source-cursor");
    const length = c.rbx.toInt32();
    if (!c.rdi.equals(frame.base.add(0x190)) || length < 1 || length > SHADOW_MAX_RUN_BYTES ||
        c.rdi.add(length).readU8() !== 0) throw new Error("unqualified-body-buffer");
    const bytes = new Uint8Array(c.rdi.readByteArray(length));
    const text = c.rdi.readUtf8String(length);
    if (frame.plan.commands && !frame.base.sub(0x30).readPointer().add(0x2452).equals(frame.commandAddress)) {
        throw new Error("command-state-unverified");
    }
    const commandFlag = frame.plan.commands ? frame.commandAddress.readU8() : null;
    return { end, terminal, bytes, commandFlag, run: readNativeRun(c, text, true, 0, true) };
}

function watchShadowWindow(sites, sample, dismissal, stillPrepared, finish) {
    const listeners = [];
    const frames = new Map();
    const pending = new Set();
    const started = Date.now();
    const counts = { entries: 0, invocations: 0, bound_invocations: 0, wrappers: 0,
        drawer_visits: 0, draws: 0, complete: 0, command_complete: 0 };
    const rejections = Object.create(null);
    let timer;
    let stopped = false;
    let candidate = null;
    const reject = reason => { rejections[reason] = (rejections[reason] ?? 0) + 1; };
    function rejectInvocation(reason) {
        // A later failed observation supersedes the buffered candidate. Only a
        // newly complete invocation can restore it within this window.
        candidate = null;
        reject(reason);
    }
    function stop(reason) {
        if (stopped) return;
        if (!reason && pending.size) reason = "incomplete-invocation";
        stopped = true;
        clearTimeout(timer);
        for (const listener of listeners) listener.detach();
        frames.clear();
        pending.clear();
        if (reason) reject(reason);
        finish(reason ? null : candidate, counts, rejections, Date.now() - started);
    }
    try {
        listeners.push(Interceptor.attach(sites.parser, {
            onEnter() {
                if (stopped) return;
                this.outer = frames.get(this.threadId);
                frames.delete(this.threadId);
                if (++counts.entries > 128) return stop("parser-budget");
                if (!this.returnAddress.equals(sites.parserCaller)) return;
                try {
                    const { rsp, rcx } = this.context;
                    if (rsp.add(0xd0).readS32() !== 3) return;
                    const source = rsp.add(0x28).readPointer();
                    const offset = rsp.add(0x88).readPointer();
                    const index = offset.isNull() ? 0 : offset.readU64().toNumber();
                    if (source.isNull() || !Number.isSafeInteger(index) || index < 0 || index >= 4096) return;
                    const effective = source.add(index);
                    const entry = sample.entries.find(item => item.cursor.equals(effective));
                    if (!entry) return;
                    if (!stillPrepared(entry)) return stop("prepared-source-changed");
                    if (sample.reference && entry !== sample.reference.entry) return stop("prepared-entry-changed");
                    const commandAddress = rcx.add(0x2452);
                    this.frame = { entry, base: rsp.sub(0x488), plan: entry.plan, draws: [], wrappers: 0,
                        commandAddress, commandFlag: entry.plan.commands ? commandAddress.readU8() : null };
                    counts.invocations++;
                    pending.add(this.frame);
                    frames.set(this.threadId, this.frame);
                } catch (_) {
                    rejectInvocation("parser-entry-read");
                }
            },
            onLeave() {
                if (stopped) return;
                if (this.outer) frames.set(this.threadId, this.outer);
                else frames.delete(this.threadId);
                const frame = this.frame;
                if (!frame) return;
                pending.delete(frame);
                try {
                    frame.exited = true;
                    if (!stillPrepared(frame.entry)) return stop("prepared-source-changed");
                    const object = frame.object ?? sample.object;
                    if (object && !dismissal.matchesTextbox(object, { preparedEntry: frame.entry })) {
                        return stop("invocation-retired");
                    }
                    if (!frame.draws.length && !frame.error && !frame.wrappers) return rejectInvocation("no-body-draw");
                    if (frame.wrappers !== frame.draws.length) return rejectInvocation(frame.error ?? "unobserved-draw-route");
                    frame.current = Boolean(frame.object);
                    if (frame.current) counts.bound_invocations++;
                    frame.exitCommandFlag = frame.plan.commands ? frame.commandAddress.readU8() : null;
                    const cells = finishShadowInvocation(frame.plan, frame);
                    counts.complete++;
                    if (frame.plan.commands) counts.command_complete++;
                    const signature = JSON.stringify(cells);
                    if (sample.reference && sample.reference.signature !== signature) {
                        return stop("conflicting-invocations");
                    }
                    sample.reference ??= { entry: frame.entry, signature };
                    candidate = { cells, entry: frame.entry, object: frame.object };
                } catch (error) {
                    rejectInvocation(error.message);
                }
            },
        }));
        listeners.push(Interceptor.attach(sites.wrapper, function () {
            if (stopped) return;
            if (++counts.wrappers > 128) return stop("wrapper-budget");
            const frame = frames.get(this.threadId);
            if (!frame) return;
            frame.wrappers++;
            try {
                // This instruction listener reports its own address as the
                // Frida returnAddress. The wrapper prologue has not moved RSP.
                if (frame.wrappers > SHADOW_MAX_ROWS ||
                    !this.context.rsp.readPointer().equals(sites.wrapperCaller)) {
                    frame.error ??= "unobserved-draw-route";
                }
            } catch (_) {
                frame.error ??= "unobserved-draw-route";
            }
        }));
        listeners.push(Interceptor.attach(sites.draw, function () {
            if (stopped) return;
            if (++counts.drawer_visits > 128) return stop("drawer-budget");
            const frame = frames.get(this.threadId);
            if (!frame || frame.error) return;
            try {
                // Other text reaches this instruction even during a matching
                // parser pass. Any missing body draw still fails wrapper accounting.
                if (!hasNativeRunCallers(this.context, sites)) return;
                if (frame.wrappers !== frame.draws.length + 1) throw new Error("unobserved-draw-route");
                const object = dismissal.textbox({ rbp: frame.base }, { preparedEntry: frame.entry }, true);
                if (!object) throw new Error("textbox-unbound");
                sample.object ??= object;
                if (!sample.object.equals(object)) return stop("textbox-reused");
                frame.object = object;
                frame.draws.push(readShadowDraw(this.context, frame, sites));
                counts.draws++;
            } catch (error) {
                frame.error = error.message;
            }
        }));
        timer = setTimeout(() => stop(), 400);
    } catch (_) {
        stop("instrumentation-setup");
    }
    return stop;
}

function createShadowSampler(image, nativeSites, dismissal, stillPrepared, record) {
    let sites;
    let active;
    try {
        if (dismissal) sites = shadowSites(image, nativeSites);
    } catch (_) {
        // An optional observer must not interrupt the qualified sampler.
    }
    function report(sample, outcome, reason, cells = []) {
        const result = { type: "page-shadow", pageId: sample.id, source: SHADOW_SOURCE, outcome, reason, cells,
            invisible: outcome === "sampled" ? sample.plan.invisible : [],
            attempts: sample.attempts, elapsed_ms: sample.elapsed, counts: sample.counts,
            rejections: sample.rejections };
        send(result);
        record?.(result);
    }
    function clear(reason) {
        const sample = active;
        active = null;
        if (!sample) return;
        clearTimeout(sample.timer);
        sample.stop?.();
        report(sample, "interrupted", reason ?? "occurrence-retired");
    }
    function schedule(sample) {
        sample.timer = setTimeout(() => {
            if (active !== sample) return;
            sample.attempts++;
            sample.stop = watchShadowWindow(sites, sample, dismissal, stillPrepared, (candidate, counts, reasons, ms) => {
                for (const key of Object.keys(counts)) sample.counts[key] = (sample.counts[key] ?? 0) + counts[key];
                for (const key of Object.keys(reasons)) sample.rejections[key] = (sample.rejections[key] ?? 0) + reasons[key];
                sample.elapsed += ms;
                if (active !== sample) return;
                sample.stop = null;
                let definitive = ["conflicting-invocations", "textbox-reused", "prepared-source-changed",
                    "prepared-entry-changed", "invocation-retired", "instrumentation-setup"].find(reason => reasons[reason]);
                if (candidate) {
                    try {
                        if (!stillPrepared(candidate.entry) ||
                            !dismissal.matchesTextbox(candidate.object, { preparedEntry: candidate.entry })) {
                            throw new Error("invocation-retired");
                        }
                        active = null;
                        report(sample, "sampled", null, candidate.cells);
                        return;
                    } catch (_) {
                        definitive = "invocation-retired";
                        sample.rejections[definitive] = (sample.rejections[definitive] ?? 0) + 1;
                    }
                }
                if (!definitive && sample.attempts < SHADOW_DELAYS.length) schedule(sample);
                else {
                    active = null;
                    const reasonsByCount = Object.entries(sample.rejections).sort((a, b) => b[1] - a[1]);
                    report(sample, "unavailable", definitive ?? reasonsByCount[0]?.[0] ?? "no-matching-invocation");
                }
            });
        }, SHADOW_DELAYS[sample.attempts]);
    }
    return {
        clear,
        owns(object) { return active?.object?.equals(object) === true; },
        show(id, page, context) {
            clear("page-replaced");
            const sample = { id, attempts: 0, elapsed: 0, counts: {}, rejections: Object.create(null) };
            try {
                if (!sites) throw new Error("instrumentation-setup");
                sample.entries = page.shadowEntries;
                if (!sample.entries?.length) throw new Error("prepared-source-unavailable");
                // Separator and exact starts use different byte coordinates.
                for (const entry of sample.entries) entry.plan = shadowPlan(entry.bytes, page.text);
                sample.plan = sample.entries[0].plan;
            } catch (error) {
                report(sample, "unavailable", error.message);
                return;
            }
            for (const entry of sample.entries) {
                try {
                    const object = dismissal.textbox(context, { preparedEntry: entry }, false);
                    if (object && stillPrepared(entry)) {
                        sample.object = object;
                        break;
                    }
                } catch (_) {
                    // The first qualified draw can establish the binding.
                }
            }
            active = sample;
            schedule(sample);
        },
    };
}

if (typeof module !== "undefined" && module.exports) {
    module.exports = { shadowPlan, finishShadowInvocation };
}
