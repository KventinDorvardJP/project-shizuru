const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { test } = require('node:test');
const vm = require('node:vm');
const { specimenInvocationResult } = require('../shizuru/engines/phyre/sen3/sen3_specimens.js');

function fixture({ multiple = false } = {}) {
  const first = Buffer.from(multiple ? '#6S試験\x03' : '#6S試験\x02');
  const source = Buffer.concat([first, Buffer.from(multiple ? '次\x02\x00' : '\x00')]);
  const address = 0x900000;
  const textbox = 0x920000;
  const entry = 0xa00000;
  const drawSite = 0x29d8b6;
  const wrapperSite = 0x305970;
  const callbacks = new Map();
  const pending = new Map();
  const sent = [];
  let ack;
  let timer = 0;
  let ns = 0;
  let ownerSource = address;
  const sourceAt = page => page === 1 ? address : address + first.length;
  const stackAt = page => entry + (page - 1) * 0x2000;
  const ptr = value => {
    const v = Number(value);
    return { v, add: n => ptr(v + n), sub: p => ptr(v - (typeof p === 'number' ? p : p.v)),
      compare: p => v - p.v, equals: p => v === p.v,
      isNull: () => v === 0, toInt32: () => v, toUInt32: () => v,
      readByteArray: n => Uint8Array.from({ length: n }, (_, i) => source[v + i - address] ?? 0).buffer,
      readU8: () => source[v - address] ?? 0,
      readS32: () => v === stackAt(1) + 0xd0 || v === stackAt(2) + 0xd0 ? 3 : 0,
      readU32: () => 1,
      readU64: () => ({ toNumber: () => 0 }),
      readPointer: () => ptr(new Map([[stackAt(1) + 0x28, sourceAt(1)], [stackAt(2) + 0x28, sourceAt(2)],
        [textbox + 0x7b8, ownerSource]]).get(v) ?? 0),
      toString: () => '0x' + v.toString(16) };
  };
  const rpc = { exports: {} };
  const image = { base: ptr(0), size: 0x900000 };
  const sites = { draw: ptr(drawSite) };
  const dismissal = { textboxObject: () => ptr(textbox), retainsType: () => true };
  const context = { ptr, rpc, image, sites, dismissal, clock: () => String(ns += 100),
    Interceptor: { attach: (site, handle) => {
      callbacks.set(site.v, handle);
      return { detach: () => callbacks.delete(site.v) };
    } },
    recv: (_, callback) => { ack = callback; },
    send: message => sent.push(JSON.parse(JSON.stringify(message.packet))),
    setTimeout: () => ++timer, clearTimeout() {},
    setImmediate(callback) { pending.set(++timer, callback); return timer; },
    clearImmediate(id) { pending.delete(id); },
  };
  const script = readFileSync(require.resolve('../shizuru/engines/phyre/sen3/sen3_specimens.js'), 'utf8');
  const recorder = vm.runInNewContext(script + `
    specimenDraw = (context, frame, image, sites, stamp) => ({...stamp, buffer: 'body', native_callers: true,
      glyph_state: 'terminated', glyphs: [{id: 1}], route: {flush_return_rva: context.route}});
    createSpecimenRecorder(image, sites, dismissal, clock);`, context);
  const pages = [{ start: ptr(address), end: ptr(address + first.length - 1), text: '#6S試験',
    sourceSpan: { start: 0, end: first.length, boundary: first.at(-1), separator: null } }];
  if (multiple) pages.push({ start: ptr(sourceAt(2)), end: ptr(address + source.length - 2), text: '次',
    sourceSpan: { start: first.length, end: source.length - 1, boundary: 2, separator: first.length - 1 } });
  function prepare(error = null) {
    const prep = recorder.prepare(ptr(address), ptr(0x300000), 7);
    prep.frontier = error ? 2 : source.length;
    for (const page of pages) page.sent = false;
    recorder.decoded(prep, error ? [] : pages, error);
  }
  function dispatch(page = 1) {
    recorder.cursor(7, { rbp: ptr(stackAt(page) - 0x488), rsi: ptr(sourceAt(page)), r11: ptr(42) });
  }
  function enter(page = 1) {
    ownerSource = sourceAt(page);
    const parser = callbacks.get(0x301b20);
    const state = { threadId: 7, returnAddress: ptr(0x3019c5),
      context: { rsp: ptr(stackAt(page)), rcx: ptr(0x950000) } };
    parser.onEnter.call(state);
    return () => parser.onLeave.call(state);
  }
  function draw(route) {
    const registers = { rsp: ptr(0), rbp: ptr(0), rcx: ptr(0), rdx: ptr(0), r8: ptr(0), r9: ptr(0) };
    callbacks.get(wrapperSite).call({ threadId: 7, context: registers });
    callbacks.get(drawSite).call({ threadId: 7, context: { route } });
  }
  function display(id = 1) {
    const page = pages[id - 1];
    page.sent = true;
    recorder.display(id, page, { rsi: ptr(sourceAt(id)), rbp: ptr(stackAt(id) - 0x488) }, '1200', 7);
  }
  function flush() {
    for (const [id, call] of pending) { pending.delete(id); call(); }
  }
  return { recorder, prepare, display, enter, dispatch, draw, flush, sent, ack: () => ack(),
    stop: () => JSON.parse(JSON.stringify(rpc.exports.stopSpecimens())),
    unrelatedDraw: () => callbacks.get(drawSite)?.call({ threadId: 99 }) };
}

test('records a pre-gate rejection, a partial draw, recovery, and an unfinished pass on close', () => {
  const f = fixture();
  f.prepare();
  let leave = f.enter();
  f.display();
  f.recorder.decision({ type: 'page-runs', pageId: 1, error: 'pre-gate', visits: 0 });
  f.dispatch();
  f.draw(0x304aa4);
  leave();
  f.flush();
  assert.equal(f.sent[0].first_failure.reason, 'pre-gate');
  assert.equal(f.sent[0].prepared.hex, Buffer.from('#6S試験\x02').toString('hex'));
  assert.equal(f.sent[0].invocations[0].result, 'partial-reveal');
  assert.equal(f.sent[0].invocations[0].active_source.state, 'matches-prepared');
  f.ack();

  leave = f.enter();
  f.dispatch();
  f.draw(0x301fc2);
  leave();
  f.recorder.decision({ type: 'page-runs', pageId: 1, error: null, dismissalBound: true });
  f.enter();
  f.dispatch();
  f.recorder.dismiss({ toString: () => '0x920000' }, 'native-close', 5);
  const [final] = f.stop().packets;
  assert.equal(final.final, true);
  assert.equal(final.retirement.reason, 'native-close');
  assert.equal(final.kind, 'failure');
  assert.equal(final.first_binding.object, '0x920000');
  assert.equal(final.recovery_invocation, final.invocations[1].entry.seq);
  assert.equal(final.invocations[2].result, 'incomplete-invocation');
  assert.equal(final.invocations[2].exit, null);
  assert.equal(final.first_failure.reason, 'pre-gate');
});

test('distinguishes no draw from a budget-limited window and a page with no invocations', () => {
  const f = fixture();
  f.prepare();
  const leave = f.enter();
  f.display();
  f.dispatch();
  leave();
  for (let i = 0; i < 130; i++) f.unrelatedDraw();
  const empty = f.stop().packets[0];
  assert.equal(empty.invocations[0].result, 'observed-no-draw');
  assert.equal(empty.windows[0].stop.reason, 'draw-budget');
  assert.equal(empty.windows[0].counts.draw, 129);
  const unseen = fixture();
  unseen.prepare();
  unseen.display();
  const final = unseen.stop().packets[0];
  assert.equal(final.display.invocation_seq, null);
  assert.equal(final.invocation_count, 0);
  assert.equal(final.first_failure.reason, 'position-result-missing');
});

test('carries an in-flight parser entry across a same-preparation display transition', () => {
  const f = fixture({ multiple: true });
  f.prepare();
  const leaveFirst = f.enter();
  f.display();
  f.dispatch();
  const leaveNext = f.enter(2);
  f.display(2);
  f.dispatch(2);
  f.draw(0x301fc2);
  leaveNext();
  leaveFirst();

  const [first, next] = f.stop().packets;
  assert.equal(first.preparation.generation, next.preparation.generation);
  assert.equal(first.retirement.reason, 'page-replaced');
  assert.equal(first.retirement.replacement_page_id, 2);
  assert.equal(first.windows[0].stop.reason, 'page-replaced');
  assert.equal(first.windows[0].start.seq, next.windows[0].start.seq);
  assert.equal(first.invocation_count, 1);
  assert.equal(first.invocations[0].result, 'incomplete-invocation');
  assert.equal(first.invocations[0].exit, null);
  assert.equal(next.invocation_count, 1);
  assert.equal(next.display.invocation_seq, next.invocations[0].entry.seq);
  assert.ok(next.invocations[0].entry.seq < next.display.seq);
  assert.equal(next.invocations[0].nested_under, first.display.invocation_seq);
  assert.equal(next.invocations[0].result, 'terminal-body-draw');
  assert.equal(next.invocations[0].active_source.state, 'matches-prepared');
  assert.equal(next.prepared.hex, Buffer.from('\x03次\x02').toString('hex'));
});

test('records a transition without a matching parser entry as an observation gap', () => {
  const f = fixture({ multiple: true });
  f.prepare();
  const leave = f.enter();
  f.display();
  f.dispatch();
  leave();
  const leaveOld = f.enter();
  f.display(2);
  leaveOld();
  const [first, next] = f.stop().packets;
  assert.equal(first.invocations[0].result, 'observed-no-draw');
  assert.equal(next.display.invocation_seq, null);
  assert.equal(next.invocation_count, 0);
});

test('a terminal draw leaves a route gap when another wrapper has no observed draw', () => {
  const terminal = { buffer: 'body', native_callers: true, glyph_state: 'terminated', glyphs: [{ id: 1 }],
    route: { flush_return_rva: 0x301fc2 } };
  assert.equal(specimenInvocationResult({ exit: {}, wrapper_visits: 2, wrappers: [{}, {}], draw_visits: 1,
    draws: [terminal] }), 'unobserved-draw-route');
});

test('pins the first material post-recovery draw anomaly through ledger rollover', () => {
  const f = fixture();
  f.prepare();
  f.display();
  for (const route of [null, 0x301fc2, 0x304aa4, 0x301fc2, 0x301fc2, 0x301fc2, 0x301fc2]) {
    const leave = f.enter();
    f.dispatch();
    if (route !== null) f.draw(route);
    leave();
  }
  const [record] = f.stop().packets;
  assert.equal(record.first_failure.reason, 'observed-no-draw');
  assert.ok(record.first_renderer_anomaly > record.recovery_invocation);
  assert.ok(record.invocations_evicted > 0);
  assert.equal(record.invocations.find(frame => frame.entry.seq === record.first_renderer_anomaly).result,
    'partial-reveal');
});

test('retains decoder failures without a page ID and caps pending transport while a credit is held', () => {
  const f = fixture();
  f.prepare('unknown control');
  f.flush();
  assert.equal(f.sent[0].page_id, null);
  assert.equal(f.sent[0].prepared.hex, '2336');
  assert.equal(f.sent[0].preparation.decoder_error, 'unknown control');
  for (let i = 0; i < 8; i++) f.prepare('unknown control');
  f.flush();
  assert.equal(f.sent.length, 1);
  const drain = f.stop();
  assert.equal(drain.packets.length, 4);
  assert.ok(drain.dropped > 0);
  assert.ok(drain.packets.every(packet => packet.final));
});
