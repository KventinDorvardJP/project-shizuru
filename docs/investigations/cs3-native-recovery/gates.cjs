// Compare the two production source gates on each retained preparation slice.
// A non-null manager models the prerequisite for #40 source admission only.
const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const { readFileSync, readdirSync } = require('node:fs');
const { join } = require('node:path');
const vm = require('node:vm');
const { gunzipSync } = require('node:zlib');
const { pointer } = require('../cs3-renderer-research/offline-decoder.cjs');

// The Python audit sends candidate slices and expected projections over a
// private pipe. Return only a count, including when the same bytes recur.
if (process.argv[2] === '--installed') {
    const { decodePages } = require('../../../shizuru/engines/phyre/sen3/sen3.js');
    const slots = JSON.parse(readFileSync(0, 'utf8'));
    for (const [hex, voice, prefix, retained] of slots) {
        const raw = Buffer.from(hex, 'hex');
        const pages = decodePages(pointer(Buffer.concat([raw, Buffer.of(0)])));
        assert.equal(pages.length, 1);
        const { preparedEntry: entry, text } = pages[0];
        assert.deepEqual(entry.presentation, { family: 'prefix-composition', entry: 'exact-start', prefix });
        assert.equal(entry.voiceEntry, voice ? 'exact-start' : undefined);
        const start = (voice ? 5 : 0) + prefix.length;
        assert.equal(entry.measuredBody.start, start);
        assert.equal(entry.measuredBody.capturePrefix, retained.length);
        assert.ok(text === retained + raw.subarray(start, -1).toString('utf8').replaceAll('\x01', '\n'));
    }
    console.log(slots.length);
    return;
}

function gate(revision) {
    const read = file => revision
        ? execFileSync('git', ['show', revision + ':shizuru/' + file], { encoding: 'utf8' })
        : readFileSync(join('shizuru', 'engines', 'phyre', 'sen3', file), 'utf8');
    const context = vm.createContext({
        module: { exports: {} },
        SHIZURU_PREFIX_COMPOSITIONS: JSON.parse(read('sen3_prefix_compositions.json')),
    });
    vm.runInContext(['sen3_sample.js', 'sen3_active.js', 'sen3.js'].map(read).join('\n'), context);
    return record => {
        const { prepared, preparation, display } = record;
        const raw = Buffer.from(prepared.hex, 'hex');
        const source = pointer(Buffer.concat([raw, Buffer.of(0)]));
        source.isNull = () => false;
        const pages = context.decodePages(source, false, {});
        const page = pages.find(p => p.sourceSpan.start + prepared.start === prepared.span.start);
        assert.equal(page.sourceSpan.end + prepared.start, prepared.span.end);
        assert.equal(display.source_offset, prepared.span.start);
        assert.ok(page.text === record.capture_text, 'capture changed');
        if (preparation.site_rva === 0x3d96e1) {
            const manager = { isNull: () => false, add: n => n };
            context.prepareSystemColor(page, source, manager, { base: manager });
        }
        const entry = page.preparedEntry;
        return entry?.presentation ?? (entry ? 'prepared' : page.ordinary ? 'literal' : null);
    };
}

const baseline = gate('9a6641eec8723f0f1e388a56feca85d3836ac982');
const current = gate();
const store = process.argv[2];
for (const name of readdirSync(store).filter(n => n.endsWith('.json.gz')).sort()) {
    const { session, native } = JSON.parse(gunzipSync(readFileSync(join(store, name))));
    const before = baseline(native), after = current(native);
    if (JSON.stringify(before) !== JSON.stringify(after)) {
        assert.ok(before === null || before === 'literal');
        assert.equal(after.family, 'prefix-composition');
        assert.equal(after.entry, 'exact-start');
    }
    console.log(JSON.stringify([session.session_id, native.page_id, before, after]));
}
