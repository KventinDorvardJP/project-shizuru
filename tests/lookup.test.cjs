const assert = require('node:assert/strict');
const { test } = require('node:test');
const { LookupState, popupRect } = require('../overlay/lookup-state.cjs');
const { parseOptions } = require('../overlay/options.cjs');
const { OverlayState } = require('../overlay/state.cjs');

const text = '𠮷文\n次\n';
const page = { key: 'session:1:viewport', text, cells: [3, 1, 0, 2, 4, 5].map(index => ({ index })) };
const input = (lookup, keys = [], shift = true, lookupInput = lookup.gate) => lookup.input({ lookupInput, shift, keys });

test('lookup is opt-in and its settings are a separate mode', () => {
  assert.equal(parseOptions(['--full-client']).yomitan, undefined);
  assert.equal(parseOptions(['--full-client', '--yomitan', '--log=failed']).log, 'failed');
  assert.throws(() => parseOptions(['--yomitan']), /full-client/);
  assert.throws(() => parseOptions(['--full-client', '--yomitan', '--yomitan-settings']), /separately/);
  assert.throws(() => parseOptions(['--import-dictionary', 'local.zip']), /yomitan-settings/);
});

test('mouse lookup is explicit and requires the in-game lookup profile', () => {
  const base = ['--full-client', '--yomitan'];
  assert.equal(parseOptions(base)['mouse-lookup'], undefined);
  assert.equal(parseOptions([...base, '--mouse-lookup'])['mouse-lookup'], true);
  assert.throws(() => parseOptions(['--full-client', '--mouse-lookup']), /requires.*yomitan/);
  assert.throws(() => parseOptions(['--mouse-lookup', '--yomitan-settings']), /requires.*yomitan/);
});

test('mouse targets unique half-open projected cells and yields stationary control to the keyboard', () => {
  const lookup = new LookupState();
  lookup.setPage({ key: 'ocr', text: '𠮷\n東京', indices: [0, 1, 7, 8], cells: [
    { index: 0, x: 10, y: 20, width: 10, height: 10 },
    { index: 7, x: 10, y: 30, width: 10, height: 10 },
    { index: 8, x: 19, y: 30, width: 10, height: 10 },
    { index: 9, x: 30, y: 30, width: 10, height: 10 }, // Absent from authoritative projection.
  ] });
  const point = (pointer, keys = []) => lookup.input({ lookupInput: lookup.gate,
    shift: true, keys, pointerActive: true, pointer });
  point([10, 30]);
  const first = lookup.selection();
  assert.equal(first.box.index, 7);
  assert.equal(first.box.lookupIndex, 2);
  assert.equal(first.text, '𠮷\n東京');
  assert.equal(lookup.setPopup(first.id, true), true);
  assert.equal(point(null, ['down']), 1);
  point(null, ['right']);
  assert.equal(lookup.selection().box.index, 8);
  assert.equal(lookup.setPopup(first.id, true), false);
  point([19, 31]); // Overlap has no unique target.
  assert.equal(lookup.selection(), null);
  point([20, 31]); // The left edge is inclusive, the right edge is exclusive.
  assert.equal(lookup.selection().box.index, 8);
  point([30, 30]);
  assert.equal(lookup.selection(), null);
  point(null, ['right']);
  assert.equal(lookup.selection().box.index, 0);
  lookup.clearPointer();
  assert.equal(lookup.selection().box.index, 0);
});

test('Shift selects the first native cell and arrows traverse code points across a line break', () => {
  const lookup = new LookupState();
  input(lookup, ['right']);
  assert.equal(lookup.selection(), null);
  lookup.setPage(page);
  assert.equal(lookup.selection(), null);
  input(lookup, ['left']);
  const first = lookup.selection();
  assert.deepEqual(first, { id: 1, box: { index: 0 }, text });
  input(lookup, ['left']);
  assert.deepEqual(lookup.selection(), first);
  input(lookup, ['right']);
  assert.equal(lookup.selection().box.index, 1);
  input(lookup, ['right']);
  assert.equal(lookup.selection().box.index, 3);
  input(lookup, ['right']);
  assert.equal(lookup.selection().box.index, 3);
  input(lookup, ['left']);
  assert.equal(lookup.selection().box.index, 1);
  input(lookup, [], false);
  assert.equal(lookup.selection(), null);
  assert.equal(lookup.setPopup(first.id, true), false);
  input(lookup);
  assert.equal(lookup.selection().box.index, 0);
  assert.notEqual(lookup.selection().id, first.id);
});

test('only the current visible result can scroll and repeat leaves selection unchanged', () => {
  const lookup = new LookupState();
  lookup.setPage(page);
  assert.equal(input(lookup, ['down']), 0);
  const selection = lookup.selection();
  assert.equal(lookup.setPopup(selection.id, true), true);
  assert.equal(input(lookup, ['down']), 1);
  assert.equal(input(lookup, ['down']), 1);
  assert.equal(input(lookup, ['up']), -1);
  assert.deepEqual(lookup.selection(), selection);
  lookup.setPopup(selection.id, false);
  assert.equal(input(lookup, ['up']), 0);
  input(lookup, ['right']);
  assert.equal(lookup.setPopup(selection.id, true), false);
  assert.equal(input(lookup, ['down']), 0);
});

test('CS3 mouse travel keeps the article across gaps and over other blocks, without delaying keys', t => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const lookup = new LookupState();
  const block = (text, y) => ({ text, cells: [0, 1].map(index =>
    ({ index, x: 10 + index * 20, y, width: 20, height: 20 })) });
  const blocks = [block('本日', 20), block('東京', 100)];
  lookup.setPage({ key: 'group', blocks });
  const view = { Width: 1920, Height: 1080 };
  let rect;
  const send = fields => {
    let steps = 0;
    lookup.route({ lookupInput: lookup.gate, lookupHold: 0, request: lookup.request,
      shift: true, pointerActive: true, pointer: null, keys: [], ...fields },
    () => rect, event => { steps = lookup.input(event); });
    return steps;
  };
  send({ pointer: [16, 104] });
  const selected = lookup.selection();
  assert.equal(selected.box.blockIndex, 1);
  send({ pointer: [16, 28] }); // A result arrives over another block during hover.
  rect = popupRect({ x: -10, y: 12.5, width: 410, height: 50.5 }, view);
  assert.deepEqual(rect, [0, 13, 400, 50]);
  lookup.setPopup(selected.id, true);
  t.mock.timers.tick(100);
  send({ pointer: [36, 104] }); // Wheel arrives before another cell settles.
  assert.equal(send({ wheel: -120 }), 1);
  t.mock.timers.tick(100);
  assert.deepEqual(lookup.selection(), selected);
  for (const pointer of [[36, 104], [38, 92], [40, 66], [38, 35]]) {
    send({ pointer });
    t.mock.timers.tick(16);
  }
  t.mock.timers.tick(100);
  assert.equal(send({ wheel: 120 }), -1);
  assert.equal(send({ wheel: -120 }), 1);
  assert.equal(send({ wheel: -60 }), 0.5);
  assert.equal(send({ wheel: 120, request: selected.id - 1 }), 0);
  assert.equal(send({ wheel: 120, shift: false }), 0);
  assert.equal(send({ wheel: 120, pointerActive: false }), 0);
  assert.equal(send({ wheel: 120, lookupInput: lookup.gate - 1 }), 0);
  assert.equal(send({ wheel: NaN }), 0);
  assert.equal(send({ keys: ['down'], pointer: [38, 35] }), 1);
  assert.deepEqual(lookup.selection(), selected);
  send({ pointer: [36, 104] });
  send({ keys: ['left'] });
  t.mock.timers.tick(100);
  assert.equal(lookup.selection().text, '本日');
  assert.equal(lookup.selection().box.index, 1);
  assert.equal(send({ wheel: -120, request: selected.id }), 0);
  assert.equal(lookup.setPopup(selected.id, true), false);
  rect = null;
  send({ pointer: [70, 80] });
  t.mock.timers.tick(100);
  assert.equal(lookup.selection(), null);
  send({ pointer: [10, 104] });
  send({ pointer: [36, 104] });
  input(lookup, [], false); // The presenter revokes the mouse before sending release.
  t.mock.timers.tick(100);
  assert.equal(lookup.selection(), null);
  send({ pointer: [10, 104] });
  send({ pointer: [36, 104] });
  lookup.clearPointer();
  t.mock.timers.tick(100);
  assert.equal(lookup.selection(), null);
  send({ pointer: [10, 104] });
  send({ pointer: [36, 104] });
  lookup.setPage({ key: 'next', blocks });
  t.mock.timers.tick(100);
  assert.equal(lookup.selection(), null);
});

test('replacement with identical text rejects old input and popup results', () => {
  const lookup = new LookupState();
  lookup.setPage(page);
  input(lookup);
  const { id } = lookup.selection();
  const oldGate = lookup.gate;
  assert.equal(lookup.setPage({ ...page }), false);
  assert.equal(lookup.setPage({ ...page, key: 'session:2:viewport' }), true);
  input(lookup, ['right'], true, oldGate);
  assert.equal(lookup.selection(), null);
  input(lookup);
  assert.equal(lookup.selection().box.index, 0);
  assert.equal(lookup.setPopup(id, true), false);
  lookup.setPage(null);
  assert.equal(lookup.selection(), null);
});

test('lookup uses the existing viewport, page, binding and geometry admission checks', () => {
  const state = new OverlayState({ fullClient: true, lookup: true, boundaries: false, status: false });
  const view = { pid: 123, revision: 1, epoch: 1, epoch_ns: '100', State: 'windowed', Width: 1280, Height: 720 };
  const session = { type: 'session-start', session_id: 'session', pid: view.pid };
  const active = (page_id, fields) => state.backend({ type: 'active-page', session_id: session.session_id, page_id, ...fields });
  const sample = (pageId, received, overrides) => {
    active(pageId, { state: 'pending', received_ns: received });
    assert.equal(state.lookupPage(), null);
    active(pageId, { state: 'sampled', dismissal_bound: true, lookup_text: text,
      cells: [{ char_index: 0, left: 100, right: 140, top: 1, bottom: 9 }], ...overrides });
  };
  state.backend(session);
  state.viewport(view);
  sample(1, '101', { dismissal_bound: false });
  assert.equal(state.lookupPage(), null);
  sample(2, '102', { cells: [{ char_index: 0, left: -1, right: 2, top: 0, bottom: 9 }] });
  assert.equal(state.lookupPage(), null);
  sample(3, '103');
  assert.equal(state.lookupPage().cells[0].width, 40 * (2 / 3));
  assert.equal(state.scene(), null);
  const selection = { id: 1, text, box: state.lookupPage().cells[0] };
  assert.equal(state.scene(selection).selection, selection);
  state.viewport({ ...view, epoch: 2, epoch_ns: '104', State: 'background' });
  assert.equal(state.lookupPage(), null);
  state.viewport({ ...view, epoch: 3, epoch_ns: '105' });
  assert.equal(state.lookupPage(), null);
  sample(4, '106');
  active(4, { state: 'invalidated', reason: 'native-close' });
  assert.equal(state.lookupPage(), null);
  sample(5, '108');
  active(5, { state: 'invalidated', reason: 'native-reset' });
  assert.equal(state.lookupPage(), null);
  state.viewport({ ...view, epoch: 4, epoch_ns: '109', Width: 1920, Height: 1080, State: 'fullscreen-window' });
  sample(6, '110');
  assert.equal(state.lookupPage().cells[0].width, 40);
  state.viewport({ ...view, epoch: 5, epoch_ns: '111' });
  assert.equal(state.lookupPage(), null);
  sample(7, '112');
  assert.ok(state.lookupPage());
  state.backend({ ...session, type: 'session-end' });
  assert.equal(state.lookupPage(), null);
});

test('hybrid OCR is an explicit opt-in that uses the existing OCR prerequisites', () => {
  const base = ['--full-client', '--yomitan'];
  assert.equal(parseOptions([...base, '--ocr'])['hybrid-ocr'], undefined);
  const hybrid = parseOptions([...base, '--hybrid-ocr']);
  assert.equal(hybrid.ocr, true);
  assert.equal(hybrid['hybrid-ocr'], true);
  assert.throws(() => parseOptions(['--hybrid-ocr']), /full-client/);
});

test('geometry revision recovery, replacement and retirement invalidate input and popup results', () => {
  const state = new OverlayState({ fullClient: true, lookup: true, boundaries: true, status: false });
  const lookup = new LookupState();
  const view = { pid: 123, revision: 1, epoch: 10, epoch_ns: '100', State: 'windowed', Width: 1280, Height: 720 };
  const capture = { session_id: 'session', page_id: 1 };
  const send = fields => state.backend({ type: 'active-page', ...capture, ...fields });
  const sampled = (position_revision, left, overrides) => send({
    state: 'sampled', position_revision, position_source: 'native-qualified',
    dismissal_bound: true, lookup_text: '𠮷字\n次', lookup_indices: [3, 4, 5, 6],
    cells: [3, 4, 6].map((index, i) => ({
      char_index: index, left: left + i * 20, right: left + (i + 1) * 20, top: 10, bottom: 30,
    })), ...overrides,
  });
  state.backend({ type: 'session-start', session_id: capture.session_id, pid: view.pid });
  state.viewport(view);
  send({ state: 'pending', received_ns: '101' });
  send({ state: 'unavailable', position_revision: 1, position_source: 'native-qualified' });
  assert.equal(state.lookupPage(), null);
  const ocr = { position_source: 'ocr', viewport_epoch: 10, lookup_text: '#1P𠮷字\n次', lookup_indices: undefined };
  sampled(2, 60, ocr);
  const sceneKey = state.scene().key;
  assert.equal(lookup.setPage(state.lookupPage()), true);
  input(lookup, ['right']);
  const old = lookup.selection();
  const gate = lookup.gate;
  assert.equal(old.box.index, 4);
  assert.equal(old.box.lookupIndex, undefined);
  assert.equal(lookup.setPopup(old.id, true), true);
  lookup.input({ lookupInput: gate, shift: true, keys: [], pointerActive: true, pointer: [41, 8] });
  const oldPointer = lookup.selection();
  assert.equal(oldPointer.box.index, 3);
  sampled(3, 90);
  assert.notEqual(state.scene().key, sceneKey);
  assert.equal(lookup.setPage(state.lookupPage()), true);
  assert.equal(lookup.selection(), null);
  assert.equal(lookup.setPopup(old.id, true), false);
  assert.equal(lookup.setPopup(oldPointer.id, true), false);
  lookup.input({ lookupInput: gate, shift: true, keys: [], pointerActive: true, pointer: [61, 8] });
  assert.equal(lookup.selection(), null);
  assert.equal(input(lookup, ['down'], true, gate), 0);
  input(lookup);
  assert.equal(lookup.selection().box.x, 60);
  assert.equal(lookup.selection().box.lookupIndex, 0);
  assert.equal(lookup.selection().text, '𠮷字\n次');
  sampled(2, 260);
  sampled(4, 270, { position_source: 'ocr', viewport_epoch: 9 });
  sampled(5, 290, { position_source: 'native-shadow' });
  sampled(6, 300, ocr);
  send({ state: 'unavailable', position_revision: 7, position_source: 'ocr', viewport_epoch: 10 });
  assert.equal(lookup.setPage(state.lookupPage()), false);
  send({ state: 'unavailable', position_revision: 4, position_source: 'native-qualified' });
  assert.equal(lookup.setPage(state.lookupPage()), true);
  assert.equal(lookup.selection(), null);
  sampled(5, 60);
  assert.ok(state.lookupPage());
  lookup.setPage(state.lookupPage());
  lookup.input({ lookupInput: lookup.gate, shift: true, keys: [], pointerActive: true, pointer: [41, 8] });
  const held = lookup.selection();
  assert.equal(held.box.index, 3);
  input(lookup, [], false);
  assert.equal(lookup.selection(), null);
  assert.equal(lookup.setPopup(held.id, true), false);
  state.viewport({ ...view, epoch: 11, epoch_ns: '110', State: 'background' });
  state.viewport({ ...view, epoch: 12, epoch_ns: '120' });
  sampled(6, 80, { position_source: 'ocr', viewport_epoch: 10 });
  sampled(7, 80, { position_source: 'ocr', viewport_epoch: 12 });
  assert.equal(state.lookupPage(), null); // Still require a fresh page after focus/viewport changes.
  send({ state: 'invalidated', reason: 'native-close' });
  sampled(8, 60);
  assert.equal(state.page.state, 'invalidated');
  assert.equal(state.lookupPage(), null);
});

test('system-color identity lookup crosses a newline and retires stale input', () => {
  const state = new OverlayState({ fullClient: true, lookup: true, boundaries: true, status: false,
    subtitlePosition: 'top' });
  const lookup = new LookupState();
  const view = { pid: 123, revision: 1, epoch: 1, epoch_ns: '100', State: 'fullscreen-window', Width: 1920, Height: 1080 };
  const send = fields => state.backend({ type: 'active-page', session_id: 'session', page_id: 1, ...fields });
  const result = { state: 'sampled', position_revision: 2, position_source: 'native-qualified',
    presentation: { family: 'system-color', entry: 'exact-start' }, dismissal_bound: true,
    lookup_text: '𠮷文\n次', cells: [0, 1, 3].map((char_index, i) => ({
      char_index, left: 90 + (i % 2) * 30, right: 120 + (i % 2) * 30,
      top: i === 2 ? 70 : 30, bottom: i === 2 ? 100 : 60,
    })) };
  state.backend({ type: 'session-start', session_id: 'session', pid: view.pid });
  state.viewport(view);
  send({ state: 'pending', received_ns: '101' });
  state.backend({ type: 'translation-page', output: 'official-en', state: 'available',
    session_id: 'session', page_id: 1, text: 'Official', method: 'conservative' });
  send({ ...result, position_revision: 1, position_source: 'ocr', viewport_epoch: 1 });
  const subtitleKey = state.scene().subtitleKey;
  send(result);
  assert.equal(state.scene().subtitleKey, subtitleKey);
  lookup.setPage(state.lookupPage());
  input(lookup);
  assert.equal(lookup.selection().box.index, 0);
  input(lookup, ['right']);
  input(lookup, ['right']);
  assert.equal(lookup.selection().box.index, 3);
  assert.equal(lookup.selection().box.lookupIndex, undefined);
  assert.equal(lookup.selection().text, '𠮷文\n次');
  lookup.input({ lookupInput: lookup.gate, shift: true, keys: [], pointerActive: true, pointer: [95, 35] });
  assert.equal(lookup.selection().box.index, 0);
  lookup.input({ lookupInput: lookup.gate, shift: true, keys: [], pointerActive: true, pointer: [95, 75] });
  const selected = lookup.selection();
  assert.equal(selected.box.index, 3);
  const gate = lookup.gate;
  send({ state: 'invalidated', reason: 'native-close' });
  lookup.setPage(state.lookupPage());
  send({ ...result, position_revision: 3 });
  assert.equal(state.lookupPage(), null);
  assert.equal(lookup.setPopup(selected.id, true), false);
  input(lookup, [], true, gate);
  assert.equal(lookup.selection(), null);
});

test('malformed projection cannot select cells or revive a popup', () => {
  const lookup = new LookupState();
  const native = { key: 'p:1', text: '𠮷字\n次', indices: [3, 4, 5, 6],
    cells: [3, 4, 6].map(index => ({ index })) };
  lookup.setPage(native);
  input(lookup);
  const previous = lookup.selection();
  lookup.setPage({ ...native, key: 'p:2', indices: [3, 4, 4, 6] });
  input(lookup);
  assert.equal(lookup.selection(), null);
  assert.equal(lookup.setPopup(previous.id, true), false);
});
