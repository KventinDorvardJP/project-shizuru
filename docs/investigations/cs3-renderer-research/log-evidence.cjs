// Join the backend console stream with the later failure summaries. Print no dialogue.
function eventsByOccurrence(records) {
    const grouped = new Map();
    for (const row of records) {
        if (row.type !== "console") continue;
        for (const line of row.message.split("\n")) {
            if (!line.startsWith("{")) continue;
            let event;
            try { event = JSON.parse(line); } catch { continue; }
            if (event.type !== "active-page") continue;
            const key = event.session_id + "/" + event.page_id;
            if (!grouped.has(key)) grouped.set(key, []);
            grouped.get(key).push({ state: event.state, reason: event.reason, timestamp: Date.parse(row.timestamp) });
        }
    }
    return grouped;
}

function timing(records, failures) {
    const events = eventsByOccurrence(records);
    const delays = [];
    let nativeClose = 0;
    for (const row of failures) {
        const sequence = events.get(row.session_id + "/" + row.page_id) ?? [];
        const first = sequence.find(e => e.state === "unavailable");
        if (first) delays.push(Date.parse(row.timestamp) - first.timestamp);
        if (sequence.some(e => e.state === "invalidated" && e.reason === "native-close")) nativeClose++;
    }
    delays.sort((a, b) => a - b);
    const quantile = q => delays[Math.ceil(q * delays.length) - 1] ?? null;
    return { joined: delays.length, nativeClose, minMs: delays[0] ?? null,
        medianMs: quantile(0.5), p95Ms: quantile(0.95), maxMs: delays.at(-1) ?? null };
}

function describePage(records, row, byText) {
    const events = eventsByOccurrence(records).get(row.session_id + "/" + row.page_id) ?? [];
    const start = events.find(e => e.state === "pending")?.timestamp;
    const candidates = byText.get(row.text).filter(c => c.gate === row.detail);
    return { pageId: row.page_id, lineLengths: row.text.split("\n").map(line => [...line].length),
        events: events.map(e => ({ state: e.state, reason: e.reason, afterPendingMs: e.timestamp - start })),
        failureAfterPendingMs: Date.parse(row.timestamp) - start, visits: row.visits,
        candidateCount: candidates.length, candidates: candidates.map(c => {
            const chars = c.predicted === null ? [] : [...c.predicted];
            return { family: c.family, entryBytesThroughDelimiter: c.bytes.length - 1,
                startsAtSeparator: c.bytes[0] === 3, modeled: c.predicted !== null,
                modeledRuns: c.runs.map(r => ({ glyphs: r.last - r.first, flushEnd: r.end })),
                predictedVisible: chars.filter(ch => ch !== "\n").length || null,
                decoderRetainedCommands: row.text.match(/#[0-9]{0,6}[KkPWTCS]/g) ?? [],
                predictedIndices: c.predicted === null ? null :
                    require("./projection.js").captureOrigins([...row.text].map((char, start) => ({char, start})),
                        chars)?.flatMap((u, i) => chars[i] !== "\n" ? [u?.start ?? null] : []) };
        }) };
}

module.exports = { timing, describePage };
