const { decodePages } = require("../../../shizuru/engines/phyre/sen3/sen3.js");
const { captureOrigins, sourceUnits, runCandidates, bracketRanges } = require("./projection.js");

function embedding(body, captured) {
    const positions = captureOrigins(captured.map((char, start) => ({ char, start })), body);
    if (!positions || positions.includes(null)) return null;
    return positions.map(p => p.start);
}

function gaps(chars, indices) {
    const result = [];
    let last = -1;
    for (const i of [...indices, chars.length]) {
        if (i - last > 1) result.push([last + 1, i]);
        last = i;
    }
    return result;
}

// Perturb only a private copy of the compiled page. Accept a result only if
// exactly one captured scalar changes and it changes to the unique marker.
function substitute(bytes, start, end, captured, pointer) {
    const marker = "\ue000";
    if (captured.includes(marker)) return null;
    const copy = Buffer.concat([bytes.subarray(0, start), Buffer.from(marker), bytes.subarray(end)]);
    try {
        const pages = decodePages(pointer(copy));
        if (pages.length !== 1) return null;
        const changed = [...pages[0].text];
        const index = changed.indexOf(marker);
        if (index < 0 || changed.length !== captured.length) return null;
        return changed.every((c, j) => j === index || c === captured[j]) ? index : null;
    } catch {
        return null;
    }
}

// Lose an entire non-final draw while the last draw still ends at the page
// delimiter. Independently remap the surviving bytes using the same brackets.
function omittedRuns(m, body, units, stats) {
    if (m.runs.length < 2 || m.runs.at(-1).end !== m.bytes.length - 2) return;
    const source = m.bytes.toString("latin1");
    for (let omitted = 0; omitted < m.runs.length - 1; omitted++) {
        stats.trials++;
        let lower = 0;
        const observed = new Set();
        let exact = true;
        let mapped = true;
        for (const [i, run] of m.runs.entries()) {
            if (i === omitted) continue;
            const text = body.slice(run.first,run.last).join("");
            const literal = Buffer.from(text).toString("latin1");
            exact &&= source.slice(run.end - literal.length,run.end) === literal;
            const ranges = bracketRanges(units, text, lower, run.end);
            if (!ranges) { mapped = false; break; }
            for (const [start, end] of ranges) {
                for (const unit of units) if (unit.start >= start && unit.end <= end) observed.add(unit.start);
            }
            lower = ranges.at(-1)[1];
        }
        if (exact && mapped) stats.suffixAndBracketAccept++;
        if (mapped && m.spans.every(([start], i) => body[i] === "\n" || observed.has(start))) {
            stats.coverageAccept++;
        }
    }
}

function auditOrigins(failures, byText, pointer) {
    const t = { occurrences: 0, withSameLineInteriorGap: 0, gapOnlyAtEdgesOrBreaks: 0,
        candidateRecords: 0, glyphChecks: 0, substitutionUnavailable: 0,
        substitutionDisagrees: 0, linearIndeterminate: 0, linearDisagrees: 0,
        deletionTrials: 0, stringOnlyFalseAccepts: 0, spelledHoleFalseAccepts: 0,
        modeledRuns: 0, discontiguousRuns: 0, suffixCorrect: 0, uniqueCorrect: 0, uniqueWrong: 0,
        bracketCorrect: 0, bracketWrong: 0, bracketIndeterminate: 0,
        omittedRun: { trials: 0, suffixAndBracketAccept: 0, coverageAccept: 0 } };
    for (const row of failures) {
        const matches = byText.get(row.text).filter(m => m.gate === row.detail);
        const bodies = new Set(matches.map(m => m.predicted));
        if (bodies.size !== 1 || bodies.has(null)) continue;
        const body = [...matches[0].predicted];
        const captured = [...row.text];
        const expected = embedding(body, captured);
        if (!expected) continue;
        t.occurrences++;
        const holes = gaps(captured, expected);
        if (holes.some(([a, b]) => a > 0 && b < captured.length &&
            captured[a - 1] !== "\n" && captured[b] !== "\n")) t.withSameLineInteriorGap++;
        else if (holes.length) t.gapOnlyAtEdgesOrBreaks++;
        for (const m of matches) {
            t.candidateRecords++;
            const bytes = m.bytes.toString("latin1");
            const units = sourceUnits(bytes);
            omittedRuns(m, body, units, t.omittedRun);
            const origins = captureOrigins(units, captured);
            const starts = new Map(units.map(u => [u.start, u.end]));
            let lower = 0;
            for (const { first, last, end } of m.runs) {
                t.modeledRuns++;
                const expectedRanges = [];
                for (const [a, b] of m.spans.slice(first, last)) {
                    if (expectedRanges.at(-1)?.[1] === a) expectedRanges.at(-1)[1] = b;
                    else expectedRanges.push([a, b]);
                }
                if (expectedRanges.length > 1) t.discontiguousRuns++;
                const run = body.slice(first, last).join("");
                const literal = Buffer.from(run).toString("latin1");
                const same = ranges => JSON.stringify(ranges) === JSON.stringify(expectedRanges);
                if (same([[end - literal.length, end]])) t.suffixCorrect++;
                const candidates = runCandidates(bytes, starts, literal);
                if (candidates.length === 1) t[same(candidates) ? "uniqueCorrect" : "uniqueWrong"]++;
                const bracket = bracketRanges(units, run, lower, end);
                if (!bracket) t.bracketIndeterminate++;
                else {
                    t[same(bracket) ? "bracketCorrect" : "bracketWrong"]++;
                    lower = bracket.at(-1)[1];
                }
            }
            for (let k = 0; k < body.length; k++) {
                if (body[k] === "\n") continue;
                t.glyphChecks++;
                const [a, b] = m.spans[k];
                const traced = substitute(m.bytes, a, b, captured, pointer);
                if (traced === null) t.substitutionUnavailable++;
                else if (traced !== expected[k]) t.substitutionDisagrees++;
                const pos = origins?.[expected[k]];
                if (!pos) t.linearIndeterminate++;
                else if (pos.start !== a || pos.end !== b) t.linearDisagrees++;
            }
        }
        for (let i = 0; i < body.length; i++) {
            if (body[i] === "\n") continue;
            // Model a missed visible glyph or an incomplete reveal. Zero native
            // draw evidence is reused to decide whether the shortened body fits.
            const shortened = [...body.slice(0, i), ...body.slice(i + 1)];
            const fit = embedding(shortened, captured);
            t.deletionTrials++;
            if (!fit) continue;
            t.stringOnlyFalseAccepts++;
            if (gaps(captured, fit).every(([a, b]) =>
                /^(?:\n|#[0-9]{0,6}[KkPWTCS])+$/.test(captured.slice(a, b).join("")))) {
                t.spelledHoleFalseAccepts++;
            }
        }
    }
    return t;
}

// Count a ruby spelling once per file and token offset even if more than one
// candidate record encloses it. Only exact adjacent repeats receive the copy test.
function inspectRuby(bytes, captured, fileKey, entry, seen, pointer) {
    const raw = bytes.toString("latin1");
    if (!raw.includes("R")) return;
    for (const match of raw.matchAll(/#([0-9]{1,4})R([^#\x00-\x1f]{1,90})#/g)) {
        const key = fileKey + ":" + (entry + match.index);
        if (seen.has(key)) continue;
        const start = match.index + 2 + match[1].length;
        let payload;
        try { payload = new TextDecoder("utf-8", { fatal: true }).decode(bytes.subarray(start, start + match[2].length)); }
        catch { continue; }
        const adjacent = match.index >= match[2].length &&
            raw.slice(match.index - match[2].length, match.index) === match[2];
        const result = { inCapture: captured.includes(payload), adjacent, scalarChecks: 0, bodyOnly: 0,
            potentiallyAmbiguous: 0, masking: null };
        // Keep the old text projection, removing only this candidate annotation
        // token from its possible source units. Verify newly unique origins by
        // mutating the proposed byte interval through the independent decoder.
        let units;
        try { units = sourceUnits(raw); } catch { /* outside the source-unit model */ }
        const origins = units && captureOrigins(units, captured);
        if (origins) {
            const end = match.index + match[0].length;
            const outside = units.filter(u => u.end <= match.index || u.start >= end);
            const masked = captureOrigins(outside, captured);
            const stats = { embedding: Boolean(masked), ambiguousBefore: 0, resolved: 0, confirmed: 0,
                contradicted: 0, indeterminate: 0 };
            const chars = [...captured];
            for (let j = 0; j < origins.length; j++) {
                if (origins[j]) continue;
                stats.ambiguousBefore++;
                if (!masked?.[j]) continue;
                stats.resolved++;
                const { start: a, end: b } = masked[j];
                const index = substitute(bytes, a, b, chars, pointer);
                if (index === j) stats.confirmed++;
                else if (index === null) stats.indeterminate++;
                else stats.contradicted++;
            }
            result.masking = stats;
        }
        if (adjacent && result.inCapture) {
            result.baseCheck = { units: Number(match[1]), payload };
            let shift = 0;
            for (const c of payload) {
                const length = Buffer.byteLength(c);
                const first = match.index - match[2].length + shift;
                const second = start + shift;
                const index = substitute(bytes, first, first + length, [...captured], pointer);
                const copy = Buffer.concat([bytes.subarray(0, second), Buffer.from("\ue000"),
                    bytes.subarray(second + length)]);
                const after = decodePages(pointer(copy));
                if (index !== null && after.length === 1 && after[0].text === captured) {
                    result.bodyOnly++;
                    if (origins && !origins[index]) result.potentiallyAmbiguous++;
                }
                result.scalarChecks++;
                shift += length;
            }
        }
        seen.set(key, result);
    }
}

module.exports = { auditOrigins, inspectRuby };
