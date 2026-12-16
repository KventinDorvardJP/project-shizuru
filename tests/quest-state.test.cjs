const assert = require('node:assert/strict');
const { test } = require('node:test');
const { OverlayState } = require('../overlay/state.cjs');
const { LookupState } = require('../overlay/lookup-state.cjs');

const view = { pid: 12, revision: 1, epoch: 3, epoch_ns: '100', State: 'fullscreen-window',
  Width: 1920, Height: 1080, Dpi: 120 };

function start(options = {}) {
  const state = new OverlayState({ fullClient: true, status: true, boundaries: true,
    lookup: true, subtitlePosition: 'auto', ...options });
  state.backend({ type: 'session-start', session_id: 'a', pid: view.pid });
  state.viewport(view);
  return state;
}

function quest(state, id, fields = {}) {
  state.backend({ type: 'quest', session_id: 'a', occurrence_id: id, state: 'pending', surface: 'sheet',
    captured_ns: '101', block_count: 4, dismissal_bound: true, ...fields });
}

function english(state, id, fields = {}) {
  state.backend({ type: 'translation-quest', provider: 'cs3-quest', output: 'official-en',
    session_id: 'a', occurrence_id: id, state: 'available', text: 'Selected name', ...fields });
}

function block(index, text, x, y, offsets = [0, 1]) {
  return { state: 'sampled', dismissal_bound: true, block_index: index, position_revision: 1,
    position_source: 'native-qualified', lookup_text: text, lookup_indices: Array.from(text, (_, i) => i),
    cells: offsets.map((char_index, i) => ({ char_index, left: x + i * 20, top: y,
      right: x + i * 20 + 20, bottom: y + 29 })) };
}

const row = block(0, '𠮷野', 700, 412);
const unselected = block(1, '港町', 700, 451);
const subject = block(2, '𠮷野', 1260, 250);
const request = block(3, '風\n　\n空', 1175, 346, [0, 4]);
request.cells[1] = { char_index: 4, left: 1175, top: 442, right: 1195, bottom: 471 };

test('quest name uses fixed Top without lookup or geometry and never enables either option implicitly', () => {
  for (const subtitlePosition of ['top', 'bottom', 'auto']) {
    const state = start({ lookup: false, subtitlePosition, status: false });
    quest(state, 1, { block_count: 0 });
    for (const fields of [{ provider: 'cs3-battle' }, { output: 'other' }, { session_id: 'other' },
      { occurrence_id: 2 }, { text: '' }, { state: 'unavailable' }]) {
      english(state, 1, fields);
      assert.equal(state.scene(), null);
    }
    english(state, 1);
    assert.deepEqual(state.scene().subtitle, { position: 'top', text: 'Selected name' });
    assert.equal(state.scene().overlayKey, null);
    quest(state, 1, row);
    assert.equal(state.lookupPage(), null);
    assert.equal(state.subtitleArea, null);
    quest(state, 1, { state: 'invalidated' });
    assert.equal(state.scene(), null);
  }
  for (const lookup of [true, false]) {
    const state = start({ lookup, subtitlePosition: undefined });
    quest(state, 1);
    english(state, 1);
    quest(state, 1, row);
    assert.equal(Boolean(state.lookupPage()), lookup);
    assert.equal(state.scene().subtitle, null);
  }
});

test('envelope and request copies are separate lookup targets with one selection-bound English name', () => {
  const state = start();
  const lookup = new LookupState();
  const sync = () => lookup.setPage(state.lookupPage());
  const input = (keys = [], pointer) => lookup.input({ lookupInput: lookup.gate, shift: true, keys,
    pointerActive: Boolean(pointer), pointer });
  quest(state, 1);
  english(state, 1);
  const key = state.scene().subtitleKey;
  assert.match(state.scene().status[0], /Quest 1/);
  for (const sample of [subject, row, request, unselected]) {
    quest(state, 1, sample);
    sync();
    assert.equal(state.scene().subtitleKey, key);
  }
  for (const [pointer, index, text] of [[[700, 412], 0, '𠮷野'], [[701, 451], 1, '港町'], [[1260, 250], 2, '𠮷野']]) {
    input([], pointer);
    assert.equal(lookup.selection().box.blockIndex, index);
    assert.equal(lookup.selection().text, text);
    assert.equal(state.scene(lookup.selection()).subtitleKey, key);
  }
  input(['right', 'right', 'right']);
  const afterGap = lookup.selection();
  assert.equal(afterGap.box.blockIndex, 3);
  assert.equal(afterGap.box.index, 4);
  assert.equal(afterGap.box.lookupIndex, 4);
  assert.equal(afterGap.text, request.lookup_text);
  input(['left', 'left']);
  assert.equal(lookup.selection().box.blockIndex, 2);
  lookup.input({ lookupInput: lookup.gate, shift: false, keys: [] });
  assert.equal(lookup.selection(), null);
  assert.equal(state.scene().subtitleKey, key);
});

test('selection, Back, scroll and direct exits retire old inputs, popups, geometry and title replies', () => {
  const state = start();
  const lookup = new LookupState();
  const sync = () => lookup.setPage(state.lookupPage());
  let prior;
  for (const [id, surface] of [[1, 'envelope'], [2, 'sheet'], [3, 'envelope'], [4, 'notebook'], [5, 'notebook']]) {
    quest(state, id, { surface });
    sync();
    if (prior) {
      quest(state, id - 1, row);
      quest(state, id - 1, { state: 'invalidated' });
      english(state, id - 1);
      assert.equal(lookup.setPopup(prior.request, true), false);
    }
    assert.equal(state.scene().subtitle, null);
    assert.equal(state.lookupPage(), null);
    assert.equal(lookup.selection(), null);
    english(state, id);
    quest(state, id, row);
    sync();
    if (prior) {
      assert.notEqual(state.scene().subtitleKey, prior.subtitleKey);
      lookup.input({ lookupInput: prior.gate, shift: true, keys: ['right'] });
      assert.equal(lookup.selection(), null);
    }
    lookup.input({ lookupInput: lookup.gate, shift: true, keys: [] });
    prior = { gate: lookup.gate, request: lookup.selection().id, subtitleKey: state.scene().subtitleKey };
    assert.equal(lookup.setPopup(prior.request, true), true);
  }
  quest(state, 5, { state: 'invalidated', reason: 'tab-exit' });
  sync();
  quest(state, 5);
  quest(state, 5, row);
  english(state, 5);
  assert.equal(lookup.setPopup(prior.request, true), false);
  assert.equal(state.quest, null);
  assert.equal(state.scene().subtitle, null);
});

test('foreground quest suppresses covered dialogue and menus while keeping their lifetimes separate', () => {
  const state = start({ subtitlePosition: 'bottom' });
  const send = (type, fields) => state.backend({ type, session_id: 'a', occurrence_id: 1, page_id: 1,
    state: 'pending', captured_ns: '101', dismissal_bound: true, ...fields });
  const translation = { state: 'available', output: 'official-en', text: 'Underlying' };
  send('active-page');
  send('active-page', row);
  send('translation-page', translation);
  const ordinary = state.lookupPage();
  send('battle');
  send('battle', row);
  send('translation-battle', { ...translation, provider: 'cs3-battle', text: 'Panel' });
  send('active-voice');
  send('translation-active-voice', { ...translation, provider: 'cs3-active-voice', text: 'Voice' });
  const battle = state.lookupPage();
  quest(state, 1);
  english(state, 1, { state: 'unavailable' });
  assert.equal(state.scene().subtitle, null);
  assert.equal(state.lookupPage(), null);
  quest(state, 1, row);
  assert.notEqual(state.lookupPage().key, battle.key);
  english(state, 1);
  send('translation-page', translation);
  assert.deepEqual(state.scene().subtitle, { position: 'top', text: 'Selected name' });
  quest(state, 1, { state: 'invalidated' });
  assert.deepEqual(state.lookupPage(), battle);
  assert.deepEqual(state.scene().subtitle, { position: 'bottom', text: 'Underlying' });
  send('battle', { state: 'invalidated' });
  assert.deepEqual(state.lookupPage(), ordinary);
});

test('only fresh native draws in the current viewport and session can restore a quest', () => {
  const state = start();
  let id = 0;
  for (const invalid of [{ captured_ns: '100' }, { captured_ns: 'bad' }, { surface: 'other' },
    { block_count: 4097 }, { dismissal_bound: false }]) {
    quest(state, ++id, invalid);
    english(state, id);
    assert.equal(state.quest, null);
  }
  quest(state, ++id);
  for (const invalid of [{ position_source: 'ocr', viewport_epoch: 3 }, { viewport_epoch: 2 },
    { session_id: 'other' }, { block_index: 4 }, { cells: [{ ...row.cells[0], right: 1921 }] }]) {
    quest(state, id, { ...row, ...invalid });
    assert.equal(state.lookupPage(), null);
  }
  quest(state, id, row);
  english(state, id);
  assert.ok(state.scene().subtitle && state.lookupPage());
  state.viewport({ ...view, epoch: 4, epoch_ns: '102', State: 'background' });
  assert.equal(state.scene(), null);
  state.viewport({ ...view, epoch: 5, epoch_ns: '103', State: 'windowed', Width: 1280, Height: 720 });
  quest(state, id, row);
  english(state, id);
  assert.equal(state.scene().subtitle, null);
  assert.equal(state.lookupPage(), null);
  quest(state, ++id, { captured_ns: '104' });
  quest(state, id, row);
  assert.equal(state.lookupPage().blocks[0].cells[0].x, 700 * (1280 / 1920));
  state.backend({ type: 'session-end', session_id: 'a' });
  state.backend({ type: 'session-start', session_id: 'b', pid: view.pid });
  state.viewport({ ...view, revision: state.revision });
  quest(state, id, { session_id: 'b' });
  english(state, id);
  quest(state, id, row);
  assert.equal(state.scene().subtitle, null);
  assert.equal(state.lookupPage(), null);
  english(state, id, { session_id: 'b' });
  assert.ok(state.scene().subtitle);
});
