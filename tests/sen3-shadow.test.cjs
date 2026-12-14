const assert = require('node:assert/strict');
const { test } = require('node:test');
const { readFileSync } = require('node:fs');
const vm = require('node:vm');
const { shadowPlan, finishShadowInvocation } = require('../shizuru/engines/phyre/sen3/sen3_shadow.js');

const voice = [0x11, 2, 3, 0, 0];
const bytes = (...parts) => Buffer.concat(parts.map(part => Buffer.from(part)));

function row(end, text, y, terminal = false) {
  return { end, bytes: bytes(text), terminal, commandFlag: 0,
    run: { text, x: 660, y, height: 42, advances: Array.from(text, (_, i) => 30 + i) } };
}

function completed(draws, extra) {
  return { draws, wrappers: draws.length, current: true, exited: true, commandFlag: 0,
    exitCommandFlag: 0, ...extra };
}

test('complete anchored rows preserve retained-command holes, scalar indices and advances', () => {
  const source = bytes(voice, '#5S𠮷字', [1], '次#18W行#1000W', [2]);
  const captured = '#5S𠮷字\n次行';
  const plan = shadowPlan(source, captured);
  assert.deepEqual(plan.invisible, [[0, 3]]);
  const frame = completed([row(15, '𠮷字', 906), row(source.length - 1, '次行', 952, true)]);
  const cells = finishShadowInvocation(plan, frame);
  assert.deepEqual(cells.map(cell => cell.char_index), [3, 4, 6, 7]);
  assert.deepEqual(cells.map(cell => cell.right), [690, 721, 690, 721]);
});

test('a final flush cannot authenticate an omitted or partial row', () => {
  const source = bytes('字字', [1], '次', [2]);
  const plan = shadowPlan(source, '字字\n次');
  const final = row(source.length - 1, '次', 952, true);
  assert.throws(() => finishShadowInvocation(plan, completed([final])), /incomplete-body/);
  assert.throws(() => finishShadowInvocation(plan, completed([row(6, '字', 906), final])), /ambiguous-source/);
  assert.throws(() => finishShadowInvocation(plan, completed([row(6, '字字', 906), final], { wrappers: 3 })),
    /unobserved-draw-route/);
  assert.throws(() => finishShadowInvocation(plan, completed([row(6, '字字', 906), { ...final, terminal: false }])),
    /ambiguous-route/);
});

test('identical rows require distinct anchors and a current, completed invocation', () => {
  const plan = shadowPlan(bytes([3], '次', [1], '次', [2]), '次\n次');
  const draws = [row(4, '次', 906), row(8, '次', 952, true)];
  assert.deepEqual(finishShadowInvocation(plan, completed(draws)).map(cell => cell.char_index), [0, 2]);
  for (const extra of [{ current: false }, { exited: false }]) {
    assert.throws(() => finishShadowInvocation(plan, completed(draws, extra)), /invocation-retired/);
  }
  assert.throws(() => finishShadowInvocation(plan, completed([{ ...draws[0], end: 8 }, draws[1]])), /ambiguous-route/);
  assert.throws(() => finishShadowInvocation(plan, completed([draws[0], row(8, '次', 930, true)])),
    /unsupported-cell-layout/);
});

test('unsupported controls and missing contemporaneous command state fail closed', () => {
  for (const input of [
    bytes('文#6S字', [2]), bytes('文#5S字', [2]), bytes('#5S字', [2]), bytes('文#6Rふり#', [2]),
    bytes([0x0b], '文', [2]), bytes('文', [3]), bytes('文', [1, 2]), bytes('文\\n字', [2]),
  ]) {
    assert.throws(() => shadowPlan(input, '文'), /unsupported|empty|mismatch/);
  }
  const plan = shadowPlan(bytes('#1P字', [2]), '#1P字');
  const draw = row(6, '字', 906, true);
  for (const evidence of [completed([draw], { commandFlag: 1 }), completed([draw], { exitCommandFlag: null }),
    completed([{ ...draw, commandFlag: undefined }])]) {
    assert.throws(() => finishShadowInvocation(plan, evidence), /command-state-unverified/);
  }
});

test('shadow admission rejects leading, interior and command-only empty rows', () => {
  for (const [source, captured] of [
    [bytes([1], '文', [2]), '\n文'],
    [bytes('前', [1, 1], '文', [2]), '前\n\n文'],
    [bytes('前', [1], '　 ', [1], '文', [2]), '前\n　 \n文'],
    [bytes(voice, '#4S', [1], '文', [2]), '\n文'],
    [bytes('前', [1], '#4S', [1], '文', [2]), '前\n\n文'],
    [bytes(voice, '#5S', [1], '文', [2]), '#5S\n文'],
  ]) {
    assert.throws(() => shadowPlan(source, captured), /empty-authored-row/);
  }
  assert.throws(() => shadowPlan(bytes('文', [1, 2]), '文\n'), /empty-terminal-row/);
});

test('the production plan derives from a preparation snapshot and keeps the decoder output', () => {
  const source = bytes('前', [3], voice, '#5S𠮷文', [2, 0]);
  const cursor = offset => ({
    add: n => cursor(offset + n),
    sub: other => ({ toInt32: () => offset - other.offset }),
    offset,
    readU8: () => source[offset],
    readUtf8String: length => source.toString('utf8', offset, offset + length),
    readByteArray: length => Uint8Array.from(source.subarray(offset, offset + length)).buffer,
  });
  const bundle = ['sen3_shadow.js', 'sen3.js'].map(name =>
    readFileSync(require.resolve('../shizuru/engines/phyre/sen3/' + name), 'utf8')).join('\n');
  const context = { module: { exports: {} }, address: cursor(0) };
  const pages = vm.runInNewContext(bundle + '\ndecodePages(address, true);', context);
  const page = pages[1];
  assert.equal(page.text, '#5S𠮷文');
  assert.equal(page.preparedEntry, undefined);
  assert.deepEqual(Array.from(page.shadowEntries, entry => entry.cursor.offset), [3, 4]);
  for (const entry of page.shadowEntries) {
    const plan = shadowPlan(entry.bytes, page.text);
    assert.equal(plan.rows[0].units[0].index, 3);
    assert.equal(entry.bytes[plan.end], 2);
  }
});

function observeWindow({ command = false } = {}) {
  const callbacks = new Map();
  const pointer = value => ({
    value,
    add: n => pointer(value + n),
    sub: n => pointer(value - n),
    equals: other => value === other?.value,
    isNull: () => value === 0,
    readPointer: () => pointer(value === 0x10028 ? 0x8000 : 0),
    readS32: () => value === 0x100d0 ? 3 : 0,
    readU8: () => 0,
  });
  const sites = Object.fromEntries(['parser', 'parserCaller', 'wrapper', 'wrapperCaller', 'draw']
    .map((name, i) => [name, pointer(i + 1)]));
  const results = [];
  let detached = 0;
  let expire;
  const first = command ? '#1P一' : '一';
  const body = bytes(first, [1], '二', [2]);
  const plan = shadowPlan(body, first + '\n二');
  const entry = { cursor: pointer(0x8000), bytes: body, plan };
  const object = pointer(123);
  const context = {
    sites, entry,
    dismissal: { textbox: () => object, matchesTextbox: () => bound },
    hasNativeRunCallers: c => !c.unrelated,
    finish: (...result) => results.push(result),
    Interceptor: { attach(site, callback) {
      callbacks.set(site.value, callback);
      return { detach() { detached++; } };
    } },
    setTimeout(callback) { expire = callback; },
    clearTimeout() {},
  };
  let bound = true;
  let prepared = true;
  context.stillPrepared = () => prepared;
  const source = readFileSync(require.resolve('../shizuru/engines/phyre/sen3/sen3_shadow.js'), 'utf8');
  vm.runInNewContext(source + '\nreadShadowDraw = c => { if (c.error) throw new Error(c.error); return c.draw; };\n' +
    'watchShadowWindow(sites, { entries: [entry] }, dismissal, stillPrepared, finish);', context);
  const parser = callbacks.get(sites.parser.value);
  const wrapper = callbacks.get(sites.wrapper.value);
  const draw = callbacks.get(sites.draw.value);
  function enter() {
    const state = { threadId: 1, returnAddress: sites.parserCaller, context: { rsp: pointer(0x10000), rcx: pointer(0) } };
    parser.onEnter.call(state);
    return () => parser.onLeave.call(state);
  }
  function invocation(draws, extraWrapper = false, unrelated = false) {
    const leave = enter();
    if (unrelated) draw.call({ threadId: 1, context: { unrelated: true } });
    const wrap = () => wrapper.call({ threadId: 1, returnAddress: sites.wrapper,
      context: { rsp: { readPointer: () => sites.wrapperCaller } } });
    for (const run of draws) {
      wrap();
      draw.call({ threadId: 1, context: { draw: run, error: run.error } });
    }
    if (extraWrapper) wrap();
    leave();
  }
  return {
    enter, invocation, expire, results,
    loseBinding: () => { bound = false; },
    mutatePreparation: () => { prepared = false; },
    visitUnrelatedDraws(count) {
      for (let i = 0; i < count; i++) draw.call({ threadId: 99 });
    },
    result() {
      assert.equal(detached, 3);
      assert.equal(results.length, 1);
      return { candidate: results[0][0], rejections: results[0][2] };
    },
  };
}

const validDraws = [row(3, '一', 906), row(7, '二', 952, true)];

test('the observer separates invocations and ignores callbacks after its budget closes', () => {
  const observation = observeWindow();
  observation.invocation([validDraws[0]]);
  observation.invocation([validDraws[1]]);
  observation.visitUnrelatedDraws(127);
  observation.expire();
  const { candidate, rejections } = observation.result();
  assert.equal(candidate, null);
  assert.equal(rejections['incomplete-body'], 2);
  assert.equal(rejections['drawer-budget'], 1);
});

test('two matching layouts cannot hide a later conflicting complete redraw', () => {
  const observation = observeWindow();
  observation.invocation(validDraws);
  observation.invocation(validDraws);
  assert.equal(observation.results.length, 0);
  observation.invocation([validDraws[0], row(7, '二', 960, true)]);
  const { candidate, rejections } = observation.result();
  assert.equal(candidate, null);
  assert.equal(rejections['conflicting-invocations'], 1);
});

test('unrelated drawer calls inside the parser leave complete body accounting intact', () => {
  const observation = observeWindow();
  observation.invocation(validDraws, false, true);
  observation.expire();
  const { candidate, rejections } = observation.result();
  assert.equal(candidate?.cells.length, 2);
  assert.deepEqual(Object.keys(rejections), []);
});

test('later incomplete, unaccounted or unverified draws retire the buffered candidate', () => {
  for (const [draws, extraWrapper, reason] of [
    [[], false, 'no-body-draw'],
    [[], true, 'unobserved-draw-route'],
    [[validDraws[0]], false, 'incomplete-body'],
    [[...validDraws], true, 'unobserved-draw-route'],
    [[{ ...validDraws[0], error: 'glyph-key-mismatch' }], false, 'glyph-key-mismatch'],
  ]) {
    const observation = observeWindow();
    observation.invocation(validDraws);
    observation.invocation(draws, extraWrapper);
    observation.expire();
    const { candidate, rejections } = observation.result();
    assert.equal(candidate, null, reason);
    assert.equal(rejections[reason], 1);
  }
});

test('a later disabled command gate invalidates a complete layout', () => {
  const observation = observeWindow({ command: true });
  const draws = [row(6, '一', 906), row(10, '二', 952, true)];
  observation.invocation(draws);
  observation.invocation([{ ...draws[0], commandFlag: 1 }, draws[1]]);
  observation.expire();
  const { candidate, rejections } = observation.result();
  assert.equal(candidate, null);
  assert.equal(rejections['command-state-unverified'], 1);
});

test('recovery requires a fresh complete layout and preserves evidence of conflicting geometry', () => {
  for (const [last, accepted] of [[validDraws, true], [[validDraws[0], row(7, '二', 968, true)], false]]) {
    const observation = observeWindow();
    observation.invocation(validDraws);
    observation.invocation([validDraws[0]]);
    observation.invocation(last);
    observation.expire();
    const { candidate, rejections } = observation.result();
    assert.equal(Boolean(candidate), accepted);
    assert.equal(rejections['incomplete-body'], 1);
    assert.equal(rejections['conflicting-invocations'], accepted ? undefined : 1);
  }
});

test('in-flight redraws, lost binding and changed prepared bytes prevent publication', () => {
  for (const [duringInvocation, onExpiry, reason] of [
    [() => {}, true, 'incomplete-invocation'],
    [observation => observation.loseBinding(), false, 'invocation-retired'],
    [observation => observation.mutatePreparation(), false, 'prepared-source-changed'],
  ]) {
    const observation = observeWindow();
    observation.invocation(validDraws);
    const leave = observation.enter();
    duringInvocation(observation);
    if (onExpiry) observation.expire();
    leave();
    const { candidate, rejections } = observation.result();
    assert.equal(candidate, null, reason);
    assert.equal(rejections[reason], 1);
  }
});
