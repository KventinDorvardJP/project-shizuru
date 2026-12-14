const assert = require('node:assert/strict');
const { test } = require('node:test');
const { parseOptions } = require('../overlay/options.cjs');
const { RewriteState, RewriteLookup, popupRect } = require('../overlay/rewrite.cjs');

const session = { type: 'session-start', game: 'rewrite', session_id: 'a', pid: 17 };
const view = { pid: 17, revision: 1, epoch: 7, State: 'windowed', Width: 1280, Height: 720,
  X: 50, Y: 21, Dpi: 120, hwnd: '123', rewriteInput: true };
const text = '「青空と海」';
const cells = Array.from(text, (_, index) => ({
  index, x: index < 3 ? 240 + 30 * index : 270 + 30 * (index - 3),
  y: index < 3 ? 560 : 602, width: 30, height: 30,
}));
const pending = { type: 'active-page', session_id: 'a', page_id: 1, state: 'pending', at: 1000, viewport_epoch: 7 };
const renewed = { ...pending, state: 'renewed', at: 2100, position_revision: 1 };
const sampled = { ...renewed, state: 'sampled', at: 2000, dismissal_bound: true,
  position_source: 'native', cells, lookup_text: text };

function open({ gameplay = false, lookup = true } = {}) {
  const state = new RewriteState({ fullClient: true, gameplay, lookup, indices: !gameplay,
    boundaries: !gameplay, status: !gameplay });
  state.backend(session);
  state.viewport(view);
  state.backend(pending, 1010, 10);
  return state;
}

function controls(state) {
  const lookup = new RewriteLookup();
  const sync = () => lookup.setPage(state.lookupPage(), state.map?.key);
  sync();
  const control = { lookup, sync, rect: null };
  control.input = (fields = {}) => {
    let steps = 0;
    lookup.route({ lookupInput: lookup.gate, lookupHold: 0, pointer: null, shift: true, keys: [],
      request: lookup.request, ...fields }, () => control.rect, event => { steps = lookup.input(event); });
    return steps;
  };
  return control;
}

test('the Rewrite+ launcher selects normal pointer lookup and excludes CS3-only modes', () => {
  const base = ['--game', 'rewrite', '--full-client', '--yomitan'];
  for (const mode of ['--gameplay', '--indices']) {
    const options = parseOptions([...base, mode, '--log']);
    assert.equal(options.game, 'rewrite');
    assert.equal(options.log, 'full');
    assert.equal(options['mouse-lookup'], undefined);
  }
  for (const extra of [['--mouse-lookup'], ['--test-target', 'p-prefix'], ['--specimens'], ['--ocr'],
    ['--hybrid-ocr'], ['--official-english'], ['--shadow-native']]) {
    assert.throws(() => parseOptions([...base, '--indices', ...extra]), /CS3/);
  }
  assert.throws(() => parseOptions(base), /indices/);
  assert.throws(() => parseOptions(['--game=rewrite', '--indices', '--full-client']), /yomitan/);
  assert.throws(() => parseOptions(['--game=other']), /sen3/);
  assert.equal(parseOptions(['--full-client', '--yomitan', '--indices']).game, undefined);
});

test('the game cursor targets native body indices across an indented wrap only after reveal', t => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const state = open();
  assert.equal(state.lookupPage(), null);
  assert.deepEqual(state.scene().cells, []);
  assert.match(state.scene().status[0], /Page 1/);
  state.backend(sampled, 2010, 1010);
  assert.deepEqual(state.scene().cells, cells);
  assert.equal(state.scene().statusTop, true);
  const { lookup, input } = controls(state);
  input({ pointer: [300, 560] });
  assert.equal(lookup.selection().box.index, 2);
  assert.equal(lookup.pointerSelected, true);
  input({ pointer: [270, 602] });
  t.mock.timers.tick(50);
  const { box, text: source } = lookup.selection();
  assert.equal(lookup.pointerSelected, true);
  assert.deepEqual(box, cells[3]);
  assert.equal(source, text);
  assert.equal(Array.from(source).slice(box.index).join(''), 'と海」');
  input({ pointer: [301, 562] });
  t.mock.timers.tick(50);
  assert.equal(lookup.selection().box.index, 2);
  input({ shift: false, lookupHold: 1 });
  assert.equal(lookup.selection(), null);
  input({ lookupHold: 1, pointer: [240, 602] }); // Wrap indentation has no cell.
  assert.equal(lookup.selection(), null);
  input({ lookupHold: 1, pointer: [240, 562] });
  assert.equal(lookup.selection().box.index, 0);
});

test('arrow events never select, step, interrupt a hover or scroll independently of the cursor', t => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const state = open();
  state.backend(sampled, 2000, 1000);
  const control = controls(state);
  const { lookup, input } = control;
  input({ keys: ['right'] });
  assert.equal(lookup.selection(), null);
  input({ pointer: [275, 570], keys: ['left'] });
  const selection = lookup.selection();
  assert.equal(selection.box.index, 1);
  control.rect = [275, 300, 400, 250];
  lookup.setPopup(selection.id, true);
  for (const key of ['left', 'right', 'up', 'down']) {
    assert.equal(input({ keys: [key] }), 0);
    assert.deepEqual(lookup.selection(), selection);
  }
  input({ pointer: [305, 570], keys: ['right'] });
  input({ keys: ['right'] });
  t.mock.timers.tick(50);
  assert.equal(lookup.selection().box.index, 2);
  assert.equal(lookup.request, selection.id + 1);
});

test('an unchanged renewal preserves the visible popup, request, scene, selection and input gate', () => {
  const state = open({ gameplay: true });
  state.backend(sampled, 2010, 1010);
  assert.equal(state.scene(), null);
  const { lookup, sync, input } = controls(state);
  input({ pointer: [272, 603] });
  const selection = lookup.selection();
  const before = state.scene(selection);
  assert.equal(before.status, null);
  assert.deepEqual(before.cells, []);
  assert.equal(lookup.setPopup(selection.id, true), true);
  const gate = lookup.gate;
  state.backend(renewed, 2150, 1150);
  state.viewport({ ...view, X: -1300 });
  assert.equal(sync(), false);
  assert.equal(lookup.popup, true);
  assert.equal(lookup.gate, gate);
  assert.deepEqual(state.scene(lookup.selection()), before);
  assert.equal(state.expire(2399, 1399), false);
  assert.equal(state.expire(2400, 1400), true);
  assert.equal(sync(), true);
  state.backend({ ...renewed, at: 2401 }, 2401, 1401);
  assert.equal(lookup.setPopup(selection.id, true), false);
  assert.equal(state.scene(), null);
});

test('transit and monotonic deadlines reject late work even when a renewal beats the expiry timer', () => {
  for (const [wall, tick] of [[2300, 1200], [2200, 1300]]) {
    const state = open();
    state.backend(sampled, 2250, 1250);
    assert.equal(state.map.expires, 2300);
    assert.equal(state.map.deadline, 1300);
    state.backend({ ...renewed, at: wall }, wall, tick);
    assert.equal(state.lookupPage(), null);
    assert.equal(state.page.reason, 'map expired');
  }
  const state = open();
  state.backend(sampled, 2300, 1300);
  state.backend({ ...sampled, at: 2301 }, 2302, 1302);
  assert.equal(state.lookupPage(), null);
});

test('only the matching native map can qualify and renew within the original admission limits', () => {
  for (const bad of [{ viewport_epoch: 8 }, { dismissal_bound: false }, { position_revision: 2 },
    { position_source: 'ocr' }, { lookup_indices: [0] }, { lookup_text: '短' }, { at: 3000 },
    { lookup_text: '𠮷空と海」' }, { cells: cells.slice(1) }, { cells: [null, ...cells.slice(1)] },
    { cells: [{ ...cells[0], x: -1 }, ...cells.slice(1)] },
    { cells: [{ ...cells[0], width: 31 }, ...cells.slice(1)] }]) {
    const state = open();
    state.backend({ ...sampled, ...bad }, 2020, 1020);
    assert.equal(state.lookupPage(), null);
    assert.deepEqual(state.scene().cells, []);
  }
  for (const bad of [{ viewport_epoch: 8 }, { position_revision: 2 }, { cells }, { lookup_text: '変更' }]) {
    const state = open();
    state.backend(sampled, 2010, 1010);
    state.backend({ ...renewed, ...bad }, 2110, 1110);
    assert.equal(state.lookupPage(), null);
  }
});

test('retirement, focus and replacement reject delayed maps, old inputs, and popup replies after restart', () => {
  for (const retire of [
    state => state.backend({ ...pending, state: 'invalidated', reason: 'native invalidation' }, 2100, 1100),
    state => state.backend({ ...pending, page_id: 2, at: 2100 }, 2100, 1100),
    state => {
      state.viewport({ ...view, epoch: 8, State: 'background' });
      state.viewport({ ...view, epoch: 9 });
    },
    state => {
      state.backend({ ...session, type: 'session-end' });
      state.backend({ ...session, session_id: 'b' });
      state.viewport({ ...view, revision: state.revision });
    },
    state => state.end(),
  ]) {
    const state = open();
    state.backend(sampled, 2010, 1010);
    const { lookup, sync, input } = controls(state);
    input({ pointer: [250, 570] });
    const { gate, request } = lookup;
    retire(state);
    state.backend(renewed, 2130, 1130);
    state.backend(sampled, 2130, 1130);
    sync();
    assert.equal(lookup.page, null);
    assert.equal(lookup.setPopup(request, true), false);
    if (!state.session) continue;
    const id = { page_id: 3, session_id: state.session.session_id, viewport_epoch: state.view.epoch };
    state.backend({ ...pending, ...id, at: 2140 }, 2140, 1140);
    state.backend({ ...sampled, ...id, at: 2150 }, 2150, 1150);
    sync();
    input({ lookupInput: gate, pointer: [250, 570] });
    assert.equal(lookup.selection(), null);
    input({ pointer: [250, 570] });
    assert.equal(lookup.selection().box.index, 0);
    assert.equal(lookup.setPopup(request, true), false);
  }
});

test('popup wins over cells and hover timers, with scrolling bound to the visible request', t => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const state = open();
  state.backend(sampled, 2000, 1000);
  const control = controls(state);
  const { input, lookup, sync } = control;
  input({ pointer: [272, 603] });
  const selection = lookup.selection();
  assert.equal(input({ wheel: -120 }), 0);
  input({ pointer: [272, 570] }); // The result appears over this point during hover.
  control.rect = popupRect({ x: 263.5, y: 336.5, width: 400.5, height: 250.5 }, view);
  assert.deepEqual(control.rect, [264, 337, 400, 250]);
  lookup.setPopup(selection.id, true);
  t.mock.timers.tick(100);
  for (const pointer of [[272, 594], [272, 588], [272, 570], [300, 550]]) {
    input({ pointer });
    t.mock.timers.tick(16);
  }
  t.mock.timers.tick(100);
  assert.equal(input({ wheel: 120 }), -1);
  assert.equal(input({ wheel: -120 }), 1);
  assert.equal(input({ wheel: 60 }), -0.5);
  assert.equal(input({ wheel: -120, request: 0 }), 0);
  assert.deepEqual(lookup.selection(), selection);
  input({ pointer: [252, 570] });
  t.mock.timers.tick(50);
  assert.equal(lookup.selection().box.index, 0);
  assert.equal(input({ wheel: -120, request: selection.id }), 0);
  assert.equal(lookup.setPopup(selection.id, true), false);
  input({ pointer: [305, 603] });
  input({ shift: false, lookupHold: 1 });
  t.mock.timers.tick(100);
  assert.equal(lookup.selection(), null);
  input({ pointer: [272, 603], lookupHold: 1 });
  input({ pointer: [305, 603], lookupHold: 1 });
  state.end();
  sync();
  t.mock.timers.tick(100);
  assert.equal(lookup.selection(), null);
});

test('missing dictionary keeps the map and revocable diagnostics without arming input', () => {
  const state = open({ lookup: false });
  state.backend({ ...sampled, lookup_text: undefined }, 2010, 1010);
  const { lookup, input, sync } = controls(state);
  assert.equal(state.lookupPage(), null);
  assert.equal(state.scene().mapped, true);
  assert.deepEqual(state.scene().cells, cells);
  assert.match(state.scene().status[1], /unavailable/);
  input({ pointer: [251, 570] });
  assert.equal(lookup.selection(), null);
  assert.equal(lookup.gate, 1);
  state.backend(renewed, 2110, 1110);
  assert.equal(sync(), false);
  state.backend({ ...pending, state: 'invalidated' }, 2120, 1120);
  assert.equal(sync(), true);
  assert.deepEqual(state.scene().cells, []);
});
