// Optional #63 regression for the frozen #60 snapshot. Invoked from sen3-k4.test.cjs.
// Keep each draw in a separate copy of the VM. A later incomplete receipt can
// neither supply a missing dispatch nor certify the actual polling schedule.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { gunzipSync } = require('node:zlib');

const session = 'a5f71301bcb74cfda0f6db919a238e94';
const families = {
    plain: [9, 11, 15, 20, 22, 29, 118, 131, 242],
    numeric: [2, 8, 10, 16, 19, 86, 89, 106, 137, 138, 142, 151, 155, 160, 196, 261, 278, 288, 303],
    motion: [25, 32, 80, 125, 169, 173, 175, 283, 285, 332, 333, 338, 346, 350, 359, 365],
    voiced: [326, 328, 331, 336, 340, 345, 349, 353, 355, 357],
};
const excluded = new Set([122, 165, 322, 323, 324, 329, 371]);
const incomplete = new Set([11, 16, 20, 25, 40, 70, 106, 108, 112, 125, 127, 133, 138, 155,
    166, 169, 261, 296, 340, 345, 350, 355, 370]);

function float(bits) {
    const b = Buffer.alloc(4);
    b.writeUInt32LE(bits);
    return b.readFloatLE();
}

// Calculate every expected rectangle and capture index directly from the
// recorded glyphs, including row breaks and commands left in captured text.
function verifyCells(position, record, pass) {
    const draws = pass.draws.filter(d => d.native_callers);
    const body = draws.map(d => Buffer.from(d.scratch.hex, 'hex').toString('utf8')).join('\n');
    const capture = record.capture_text;
    const label = 'p' + record.page_id;
    assert.ok(position?.dismissal_bound && position.text === capture && capture.endsWith(body), label);
    assert.ok((position.lookup_text ?? capture) === body, label);
    const scalars = Array.from(capture);
    let index = scalars.length - Array.from(body).length;
    const expected = [];
    for (const draw of draws) {
        const m = draw.metrics;
        let x = float(m.x_bits);
        const y = float(m.y_bits), height = float(m.height_bits);
        for (const glyph of draw.glyphs) {
            assert.ok(glyph.key === scalars[index].codePointAt(0), label);
            const metric = Buffer.from(glyph.metric_hex, 'hex');
            const half = m.half < 0 ? m.fixed >> 1 : m.half;
            const width = Math.max(metric.readInt16LE(), metric[10] & 1 ? half : m.fixed);
            const right = x + width * height * float(m.stretch_bits) / m.units;
            expected.push([index++, x, y, right, y + height]);
            x = right;
        }
        index++; // authored newline
    }
    assert.deepEqual(position.cells.map(c => [c.char_index, c.left, c.top, c.right, c.bottom]), expected, label);
    return expected.length;
}

module.exports = function replay(directory, harness, hostPositions, t) {
    const seen = new Set(), positives = [], counts = new Map();
    const files = fs.readdirSync(directory).filter(f => f.includes('-' + session + '-') && f.endsWith('.json.gz'));
    assert.equal(files.length, 130);
    for (const file of files.sort()) {
        const packet = JSON.parse(gunzipSync(fs.readFileSync(path.join(directory, file))));
        assert.equal(packet.session.session_id, session);
        const n = packet.native, page = n.page_id;
        if (!page || n.preparation.site_rva !== 0x3e0408) continue;
        const label = 'p' + page;
        assert.ok(!seen.has(page), label);
        seen.add(page);
        const name = Object.keys(families).find(f => families[f].includes(page)) ?? 'other';
        if (!counts.has(name)) counts.set(name, { pages: 0, admitted: 0, mapped: 0, cells: 0, recordedOCR: 0 });
        const group = counts.get(name);
        group.pages++;
        group.recordedOCR += Number(packet.host_positions.some(e => e.position_source === 'ocr' &&
            e.state === 'sampled' && e.dismissal_bound && e.cell_count > 0));

        // A continuation's slice starts at 03. Preserve its original source
        // and input offset with inert terminators in place of the missing head.
        assert.equal(Number(n.prepared.address) - Number(n.preparation.source), n.prepared.start, label);
        n.sourceHead = Buffer.alloc(n.prepared.start, 2);
        // The collector did not save preparation RDI. Model it from the
        // first typed binding, independently of the pass under test.
        n.preparation.manager = n.first_binding?.object;
        const initial = n.invocations.find(p => p.entry.seq === n.display.invocation_seq);
        const passes = n.invocations.filter(p => p.result === 'terminal-body-draw' || p.result === 'partial-reveal');
        let accepted = false, admitted;
        for (const pass of passes.length ? passes : [null]) {
            const h = harness(true, n.display.captured_ns);
            if (n.first_binding) h.textbox(n.first_binding);
            h.begin(n, initial);
            assert.ok(h.events.find(e => e.type === 'dialogue')?.text === n.capture_text, label);
            admitted = !h.result();
            assert.equal(admitted, !excluded.has(page), label);
            if (pass) h.invoke(n, pass, undefined, { recordedPrefixOwner: true, recordedPrefixScratch: true });
            h.finish();
            const result = h.result();
            if (!result || result.error) continue;
            assert.ok(pass?.result === 'terminal-body-draw' && pass.dispatch.length > 1 &&
                pass.exit && !pass.dropped && !pass.errors && result.dismissalBound && result.measuredAdvances, label);
            assert.ok(h.events.some(e => e.type === 'page-lookup-bound'), label);
            h.dismiss(pass);
            assert.equal(h.events.at(-1).reason, 'native-close', label);
            if (!accepted) positives.push({ record: n, pass, events: h.events, group });
            accepted = true;
        }
        assert.equal(accepted, !excluded.has(page) && !incomplete.has(page), label);
        group.admitted += Number(admitted);
        group.mapped += Number(accepted);
    }
    assert.equal(seen.size, 112);
    const events = positives.flatMap(({ record, events }) => events.map(e => ({ ...e, pageId: record.page_id })));
    const host = hostPositions(events);
    const sampled = host.filter(e => e.state === 'sampled');
    assert.equal(sampled.length, positives.length);
    for (const { record, pass, group } of positives) {
        const position = sampled.find(e => e.page_id === record.page_id);
        group.cells += verifyCells(position, record, pass);
    }
    for (const [name, group] of counts) t.diagnostic(name + ' ' + JSON.stringify(group));
    assert.deepEqual([...counts.values()].reduce(([p, c], g) => [p + g.mapped, c + g.cells], [0, 0]), [82, 2129]);
};
