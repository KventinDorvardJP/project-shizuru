const assert = require('node:assert/strict');
const { spawn } = require('node:child_process');
const { randomUUID } = require('node:crypto');
const { once } = require('node:events');
const { existsSync } = require('node:fs');
const { join } = require('node:path');
const { createInterface } = require('node:readline');
const { test } = require('node:test');
const { parseOptions } = require('../overlay/options.cjs');
const { OverlayState, projectCell, viewportStatus } = require('../overlay/state.cjs');
const { LookupState } = require('../overlay/lookup-state.cjs');
const { sameVisibleSubtitle } = require('../overlay/subtitle-placement.js');

test('OST opt-in is accepted without changing normal overlay options', () => {
  for (const args of [
    ['--full-client', '--indices'],
    ['--game', 'rewrite', '--full-client', '--yomitan', '--gameplay'],
    ['--game', 'rewrite', '--full-client', '--indices', '--yomitan', '--official-english',
      '--rewrite-policy', 'record-candidate', '--log'],
  ]) {
    const original = parseOptions(args);
    assert.equal(original.ost, undefined);
    assert.equal(original['ost-terminal'], undefined);
    assert.deepEqual(parseOptions([...args, '--ost']), { ...original, ost: true });
    assert.deepEqual(parseOptions([...args, '--ost-terminal']), { ...original, 'ost-terminal': true });
    assert.throws(() => parseOptions([...args, '--ost', '--ost-terminal']), /Choose --ost/);
  }
});

const cell = { char_index: 13, left: 569, top: 75, right: 601.375, bottom: 117 };
const layout = {
  pid: 1234, revision: 1, epoch: 3, epoch_ns: '100', State: 'windowed',
  X: 8, Y: 31, Width: 1280, Height: 720, Dpi: 96,
};

function started(options = {}) {
  const state = new OverlayState({ fullClient: true, status: true, boundaries: true, indices: false, ...options });
  state.backend({ type: 'session-start', session_id: 'a', pid: layout.pid });
  state.viewport(layout);
  return state;
}

function event(state, pageId, fields) {
  state.backend({ type: 'active-page', session_id: 'a', page_id: pageId, ...fields });
}

function sampled(state, pageId = 1, opened = '101') {
  event(state, pageId, { state: 'pending', received_ns: opened });
  event(state, pageId, { state: 'sampled', dismissal_bound: true, cells: [cell] });
}

function official(state, pageId, fields) {
  state.backend({ type: 'translation-page', output: 'official-en', state: 'available',
    session_id: 'a', page_id: pageId, text: 'Official opening', method: 'conservative', ...fields });
}

function voice(state, id, fields) {
  state.backend({ type: 'active-voice', session_id: 'a', occurrence_id: id,
    state: 'pending', captured_ns: '101', ...fields });
}

function voiceEnglish(state, id, fields) {
  state.backend({ type: 'translation-active-voice', session_id: 'a', occurrence_id: id,
    output: 'official-en', provider: 'cs3-active-voice', state: 'available', text: 'Current line', ...fields });
}

function notebook(state, id, fields) {
  state.backend({ type: 'notebook', session_id: 'a', occurrence_id: id, dismissal_bound: true,
    state: 'pending', captured_ns: '101', ...fields });
}

function battle(state, id, fields) {
  state.backend({ type: 'battle', session_id: 'a', occurrence_id: id, dismissal_bound: true,
    state: 'pending', captured_ns: '101', ...fields });
}

function battleEnglish(state, id, fields) {
  state.backend({ type: 'translation-battle', session_id: 'a', occurrence_id: id, output: 'official-en',
    provider: 'cs3-battle', state: 'available', text: 'Panel\nEnglish', ...fields });
}

const description = { state: 'sampled', position_revision: 1, position_source: 'native-qualified',
  lookup_text: '𠮷野\n町', cells: [0, 1, 3].map((char_index, i) =>
    ({ ...cell, char_index, left: 768 + i * 26, right: 794 + i * 26 })) };

test('battle English uses fixed Top without requiring lookup, native geometry or Auto evidence', () => {
  for (const subtitlePosition of ['auto', 'bottom', 'top']) {
    const state = started({ subtitlePosition, status: false });
    battle(state, 1);
    for (const invalid of [{ provider: 'cs3-local' }, { output: 'other' }, { state: 'unavailable' },
      { text: ' ' }, { session_id: 'other' }, { occurrence_id: 2 }]) {
      battleEnglish(state, 1, invalid);
      assert.equal(state.scene(), null);
    }
    battleEnglish(state, 1);
    const visible = state.scene();
    assert.deepEqual(visible.subtitle, { text: 'Panel\nEnglish', position: 'top' });
    assert.equal(visible.overlayKey, null);
    assert.equal(state.official, null);
    assert.equal(state.subtitleArea, null);
    battle(state, 1, description);
    assert.deepEqual(state.scene(), visible);
  }
  const lookupOnly = started({ lookup: true });
  battle(lookupOnly, 1);
  battleEnglish(lookupOnly, 1);
  battle(lookupOnly, 1, description);
  assert.equal(lookupOnly.scene().subtitle, null);
  assert.equal(lookupOnly.lookupPage().text, description.lookup_text);
  assert.match(lookupOnly.scene().status[0], /Battle 1/);
});

test('battle selection, native takeover and exit keep English independent of lookup gate changes', () => {
  const state = started({ lookup: true, subtitlePosition: 'auto' });
  const lookup = new LookupState();
  const sync = () => lookup.setPage(state.lookupPage());
  battle(state, 1);
  battleEnglish(state, 1);
  const key = state.scene().subtitleKey;
  const ocr = { ...description, position_source: 'ocr', viewport_epoch: 3, cells: description.cells.slice(0, 1) };
  battle(state, 1, ocr);
  sync();
  const gate = lookup.gate;
  const first = lookup.page.cells[0];
  lookup.input({ lookupInput: gate, shift: true, keys: [], pointerActive: true, pointer: [first.x, first.y] });
  assert.equal(state.scene(lookup.selection()).subtitleKey, key);
  const request = lookup.selection().id;
  battle(state, 1, { ...description, position_revision: 2 });
  sync();
  assert.equal(lookup.setPopup(request, true), false);
  lookup.input({ lookupInput: gate, shift: true, keys: [] });
  assert.equal(lookup.selection(), null);
  lookup.input({ lookupInput: lookup.gate, shift: true, keys: ['right', 'right'] });
  assert.equal(lookup.selection().box.index, 3);
  battle(state, 1, { ...ocr, position_revision: 3 });
  assert.equal(sync(), false);
  assert.equal(state.scene(lookup.selection()).subtitleKey, key);
  battle(state, 2);
  sync();
  battleEnglish(state, 1);
  battle(state, 1, description);
  assert.equal(state.scene().subtitle, null);
  assert.equal(lookup.selection(), null);
  battleEnglish(state, 2);
  assert.notEqual(state.scene().subtitleKey, key);
  battle(state, 2, { state: 'invalidated' });
  battle(state, 2);
  battleEnglish(state, 2);
  assert.equal(state.scene().subtitle, null);
});

test('battle, notebook, dialogue and Active Voice can share numbers without sharing lifetimes', () => {
  const state = started({ lookup: true, subtitlePosition: 'bottom' });
  event(state, 1, { state: 'pending', captured_ns: '101' });
  event(state, 1, { ...description, dismissal_bound: true });
  const ordinary = state.lookupPage();
  official(state, 1);
  voice(state, 1);
  voiceEnglish(state, 1);
  battle(state, 1);
  battle(state, 1, description);
  battleEnglish(state, 1);
  const panel = state.lookupPage();
  assert.notEqual(panel.key, ordinary.key);
  assert.equal(state.scene().subtitle.text, 'Official opening');
  notebook(state, 1);
  notebook(state, 1, description);
  assert.notEqual(state.lookupPage().key, panel.key);
  notebook(state, 1, { state: 'invalidated' });
  assert.deepEqual(state.lookupPage(), panel);
  event(state, 1, { state: 'invalidated' });
  assert.equal(state.scene().subtitle.text, 'Current line');
  voice(state, 1, { state: 'invalidated' });
  assert.equal(state.scene().subtitle.text, 'Panel\nEnglish');
  state.viewport({ ...layout, epoch: 4, epoch_ns: '103', State: 'background' });
  assert.equal(state.battle, null);
  state.viewport({ ...layout, epoch: 5, epoch_ns: '104' });
  battle(state, 2, { captured_ns: '104' });
  battleEnglish(state, 2);
  battle(state, 2, description);
  assert.equal(state.lookupPage(), null);
  assert.equal(state.scene().subtitle, null);
  battle(state, 3, { captured_ns: '105' });
  battleEnglish(state, 3);
  assert.ok(state.scene().subtitle);
  state.backend({ type: 'session-end', session_id: 'a' });
  state.backend({ type: 'session-start', session_id: 'b', pid: layout.pid });
  state.viewport({ ...layout, revision: state.revision });
  battle(state, 1, { session_id: 'b' });
  battleEnglish(state, 1);
  assert.equal(state.scene().subtitle, null);
  battleEnglish(state, 1, { session_id: 'b' });
  assert.ok(state.scene().subtitle);
});

test('a bound notebook owns only lookup and leaves current dialogue, placement and Active Voice independent', () => {
  const state = started({ lookup: true, subtitlePosition: 'auto', testTarget: 'p-prefix' });
  event(state, 1, { state: 'pending', captured_ns: '101' });
  event(state, 1, { ...description, dismissal_bound: true, lookup_text: '本文',
    cells: [{ ...cell, char_index: 0 }], presentation: { family: 'P', entry: 'exact-start', value: '1' } });
  official(state, 1);
  voice(state, 1);
  voiceEnglish(state, 1);
  const ordinary = state.lookupPage();
  const subtitleKey = state.scene().subtitleKey;
  notebook(state, 1);
  assert.equal(state.lookupPage(), null);
  assert.deepEqual(state.scene().cells, []);
  assert.match(state.scene().status[0], /Notebook 1/);
  assert.equal(state.scene().subtitleKey, subtitleKey);
  notebook(state, 1, description);
  assert.notEqual(state.lookupPage().key, ordinary.key);
  assert.equal(state.lookupPage().text, description.lookup_text);
  assert.equal(state.scene().target, null);
  assert.equal(state.scene().subtitleKey, subtitleKey);
  notebook(state, 1, { state: 'invalidated' });
  assert.deepEqual(state.lookupPage(), ordinary);
  notebook(state, 2);
  notebook(state, 2, description);
  event(state, 1, { state: 'invalidated' });
  assert.equal(state.scene().subtitle.text, 'Current line');
  assert.equal(state.lookupPage().text, description.lookup_text);
  voice(state, 1, { state: 'invalidated' });
  assert.equal(state.scene().subtitle, null);
  notebook(state, 2, { state: 'invalidated' });
  assert.equal(state.lookupPage(), null);
});

test('notebook OCR, native takeover and same-text replacements reject obsolete input and popup results', () => {
  const state = started({ lookup: true });
  const lookup = new LookupState();
  const sync = () => lookup.setPage(state.lookupPage());
  const input = (keys = [], lookupInput = lookup.gate) => lookup.input({ lookupInput, shift: true, keys });
  const ocr = { ...description, position_source: 'ocr', viewport_epoch: 3, cells: description.cells.slice(0, 1) };
  notebook(state, 1);
  for (const rejected of [{ viewport_epoch: 2 }, { dismissal_bound: false }, { position_revision: 0 },
    { cells: [{ ...cell, left: -1 }] }, { session_id: 'other' }, { position_source: 'shadow' }]) {
    notebook(state, 1, { ...ocr, ...rejected });
    assert.equal(state.lookupPage(), null);
  }
  notebook(state, 1, ocr);
  sync();
  assert.equal(lookup.page.cells.length, 1);
  input();
  const old = lookup.selection().id;
  const oldGate = lookup.gate;
  notebook(state, 1, { ...description, position_revision: 2 });
  sync();
  input(['right'], oldGate);
  assert.equal(lookup.selection(), null);
  assert.equal(lookup.setPopup(old, true), false);
  input(['right', 'right']);
  assert.equal(lookup.selection().box.index, 3);
  const later = lookup.selection().id;
  notebook(state, 1, { ...ocr, position_revision: 3 });
  notebook(state, 1);
  assert.equal(sync(), false);
  const first = lookup.page.cells[0];
  lookup.input({ shift: true, keys: [], lookupInput: lookup.gate, pointerActive: true, pointer: [first.x, first.y] });
  assert.equal(lookup.selection().box.index, 0);
  notebook(state, 2);
  sync();
  assert.equal(lookup.page, null);
  notebook(state, 2, description);
  notebook(state, 1, { state: 'invalidated' });
  sync();
  input();
  assert.equal(lookup.setPopup(later, true), false);
  notebook(state, 2, { state: 'invalidated' });
  notebook(state, 2);
  notebook(state, 2, description);
  sync();
  assert.equal(lookup.selection(), null);
  assert.equal(lookup.page, null);
});

test('notebook needs active lookup and a fresh draw after foreground, viewport or attachment changes', () => {
  const disabled = started({ subtitlePosition: 'top' });
  notebook(disabled, 1);
  notebook(disabled, 1, description);
  assert.equal(disabled.notebook, null);
  const state = started({ lookup: true, indices: true });
  let id = 0;
  for (const stamp of ['100', undefined, null, 'bad']) {
    notebook(state, ++id, { captured_ns: stamp });
    notebook(state, id, description);
    assert.equal(state.lookupPage(), null);
    assert.deepEqual(state.scene().cells, []);
  }
  notebook(state, ++id);
  notebook(state, id, description);
  assert.equal(state.lookupPage().cells[0].x, 512);
  state.viewport({ ...layout, epoch: 4, epoch_ns: '102', State: 'background' });
  assert.equal(state.scene(), null);
  assert.equal(state.notebook, null);
  state.viewport({ ...layout, epoch: 5, epoch_ns: '103', Width: 1920, Height: 1080 });
  notebook(state, id, { ...description, position_revision: 2 });
  assert.equal(state.lookupPage(), null);
  event(state, 1, { state: 'pending', captured_ns: '104' });
  event(state, 1, { ...description, dismissal_bound: true });
  const freshDialogue = state.lookupPage();
  assert.ok(freshDialogue);
  notebook(state, ++id, { captured_ns: '103' });
  notebook(state, id, { captured_ns: '105' });
  notebook(state, id, description);
  assert.deepEqual(state.lookupPage(), freshDialogue);
  notebook(state, ++id, { captured_ns: '104' });
  notebook(state, id, description);
  assert.equal(state.lookupPage().cells[0].x, 768);
  state.backend({ type: 'session-end', session_id: 'a' });
  assert.equal(state.lookupPage(), null);
  state.backend({ type: 'session-start', session_id: 'b', pid: layout.pid });
  state.viewport({ ...layout, revision: state.revision });
  notebook(state, 1, { session_id: 'b' });
  notebook(state, 1, description);
  assert.equal(state.lookupPage(), null);
  notebook(state, 1, { ...description, session_id: 'b' });
  assert.ok(state.lookupPage());
});

function reading(state, type, occurrence_id, fields) {
  state.backend({ type, session_id: 'a', occurrence_id, dismissal_bound: true, state: 'pending',
    captured_ns: '101', block_count: 2, ...fields });
}

const title = { ...description, block_index: 0, lookup_text: '見出し', lookup_indices: [6, 7, 8],
  cells: description.cells.map((c, i) => ({ ...c, char_index: i + 6, top: 12, bottom: 44 })) };
const body = { ...description, block_index: 1 };

test('book lookup preserves block order and limits each keyboard or pointer query to the selected block', () => {
  const state = started({ lookup: true, indices: true });
  const lookup = new LookupState();
  reading(state, 'book', 1);
  reading(state, 'book', 1, body);
  lookup.setPage(state.lookupPage());
  const input = (keys = [], pointer, gate = lookup.gate) =>
    lookup.input({ shift: true, keys, lookupInput: gate, pointerActive: !!pointer, pointer });
  input();
  assert.equal(lookup.selection().text, body.lookup_text);
  const previousGate = lookup.gate;
  const oldId = lookup.selection().id;
  reading(state, 'book', 1, title);
  lookup.setPage(state.lookupPage());
  input([], null, previousGate);
  assert.equal(lookup.selection(), null);
  assert.equal(lookup.setPopup(oldId, true), false);
  assert.deepEqual(state.scene().cells.map(c => c.index), [6, 7, 8, 0, 1, 3]);
  assert.match(state.scene().status[0], /Book 1/);
  input(['right', 'right']);
  assert.equal(lookup.selection().text, title.lookup_text);
  assert.equal(lookup.selection().box.lookupIndex, 2);
  const titleId = lookup.selection().id;
  input(['right']);
  assert.equal(lookup.selection().box.index, 0);
  assert.equal(lookup.selection().text, body.lookup_text);
  assert.equal(lookup.setPopup(titleId, true), false);
  const last = lookup.page.cells.at(-1);
  input([], [last.x, last.y]);
  assert.equal(lookup.selection().box.index, 3);
  assert.equal(lookup.selection().box.blockIndex, 1);
  input([], [last.x + last.width + 1, last.y]);
  assert.equal(lookup.selection(), null);
  const first = lookup.page.cells[0];
  input([], [first.x, first.y]);
  assert.equal(lookup.selection().box.lookupIndex, 0);
  assert.equal(lookup.selection().text, title.lookup_text);
  input([], null);
  const request = lookup.selection().id;
  reading(state, 'book', 2);
  reading(state, 'book', 2, title);
  lookup.setPage(state.lookupPage());
  input();
  assert.equal(lookup.setPopup(request, true), false);
  reading(state, 'book', 1, body);
  reading(state, 'book', 1, { state: 'invalidated' });
  assert.equal(lookup.setPage(state.lookupPage()), false);
  assert.equal(lookup.page.cells.length, 3);
});

test('profile blocks reject stale OCR, input and popup results after replacement, focus loss and detach', () => {
  const state = started({ lookup: true });
  const lookup = new LookupState();
  const sync = () => lookup.setPage(state.lookupPage());
  const scan = { ...body, position_source: 'ocr', viewport_epoch: 3, cells: body.cells.slice(0, 1) };
  reading(state, 'profile', 1);
  for (const bad of [{ block_index: 2 }, { block_index: -1 }, { viewport_epoch: 2 },
    { session_id: 'stale' }, { dismissal_bound: false }, { position_revision: 0 }]) {
    reading(state, 'profile', 1, { ...scan, ...bad });
    assert.equal(state.lookupPage(), null);
  }
  reading(state, 'profile', 1, title);
  reading(state, 'profile', 1, scan);
  sync();
  assert.equal(state.reading.position_source, 'mixed');
  const old = lookup.gate;
  lookup.input({ lookupInput: old, shift: true, keys: ['right'] });
  const request = lookup.selection().id;
  reading(state, 'profile', 1, { ...body, position_revision: 2 });
  sync();
  assert.equal(lookup.page.cells.length, 6);
  assert.equal(lookup.setPopup(request, true), false);
  reading(state, 'profile', 1, { ...scan, position_revision: 3 });
  assert.equal(sync(), false);
  lookup.input({ lookupInput: old, shift: true, keys: [] });
  assert.equal(lookup.selection(), null);
  state.viewport({ ...layout, epoch: 4, epoch_ns: '102', State: 'background' });
  sync();
  state.viewport({ ...layout, epoch: 5, epoch_ns: '103' });
  reading(state, 'profile', 1, { ...title, position_revision: 2 });
  assert.equal(state.lookupPage(), null);
  reading(state, 'profile', 2, { captured_ns: '104' });
  reading(state, 'profile', 2, title);
  assert.ok(state.lookupPage());
  state.backend({ type: 'session-end', session_id: 'a' });
  assert.equal(state.lookupPage(), null);
});

test('book and profile keep separate lifetimes beneath monster lookup without affecting dialogue subtitles', () => {
  const state = started({ lookup: true, subtitlePosition: 'auto' });
  event(state, 1, { state: 'pending', captured_ns: '101' });
  event(state, 1, { ...description, dismissal_bound: true });
  official(state, 1);
  const ordinary = state.lookupPage();
  const subtitle = state.scene().subtitleKey;
  reading(state, 'profile', 1);
  reading(state, 'profile', 1, body);
  const profile = state.lookupPage();
  reading(state, 'book', 1);
  assert.equal(state.lookupPage(), null);
  reading(state, 'book', 1, body);
  const book = state.lookupPage();
  assert.notEqual(book.key, profile.key);
  battle(state, 1);
  battle(state, 1, description);
  notebook(state, 1);
  assert.equal(state.reading.type, 'notebook');
  notebook(state, 1, { state: 'invalidated' });
  assert.equal(state.reading.type, 'battle');
  battle(state, 1, { state: 'invalidated' });
  assert.deepEqual(state.lookupPage(), book);
  reading(state, 'book', 1, { state: 'invalidated' });
  assert.deepEqual(state.lookupPage(), profile);
  assert.equal(state.scene().subtitleKey, subtitle);
  reading(state, 'profile', 1, { state: 'invalidated' });
  assert.deepEqual(state.lookupPage(), ordinary);
  assert.equal(state.scene().subtitleKey, subtitle);
});

test('Active Voice takes only the fixed top position without a page, area, lookup or mapping', () => {
  const options = { gameplay: true, status: false, lookup: true };
  for (const subtitlePosition of ['auto', 'bottom', 'top']) {
    const state = started({ ...options, subtitlePosition });
    voice(state, 1);
    assert.equal(state.scene(), null);
    voiceEnglish(state, 1, { provider: 'cs3-local' });
    voiceEnglish(state, 1, { output: 'other' });
    voiceEnglish(state, 1, { state: 'unavailable' });
    assert.equal(state.scene(), null);
    voiceEnglish(state, 1);
    const scene = state.scene();
    assert.deepEqual(scene.subtitle, { text: 'Current line', position: 'top' });
    assert.equal(scene.overlayKey, null);
    assert.deepEqual(scene.cells, []);
    assert.equal(state.lookupPage(), null);
    assert.equal(state.page, null);
    assert.equal(state.official, null);
    assert.equal(state.subtitleArea, null);
    voice(state, 1, { state: 'invalidated' });
    assert.equal(state.scene(), null);
  }
  for (const limits of [{}, { subtitlePosition: 'auto', fullClient: false }]) {
    const disabled = started({ ...options, ...limits });
    voice(disabled, 1);
    voiceEnglish(disabled, 1);
    assert.equal(disabled.scene(), null);
  }
});

test('Active Voice rejects retired, repeated, stale and wrong-session messages across display changes', () => {
  const state = started({ gameplay: true, status: false, subtitlePosition: 'auto' });
  voice(state, 1);
  voiceEnglish(state, 1);
  const first = state.scene().subtitleKey;
  voice(state, 1);
  state.viewport({ ...layout, X: -1300 });
  assert.equal(state.scene().subtitleKey, first);
  voice(state, 2);
  voiceEnglish(state, 1);
  voiceEnglish(state, 3);
  assert.equal(state.scene(), null);
  voiceEnglish(state, 2);
  voice(state, 1, { state: 'invalidated' });
  assert.notEqual(state.scene().subtitleKey, first);
  voice(state, 2, { state: 'invalidated' });
  voice(state, 2);
  voiceEnglish(state, 2);
  assert.equal(state.scene(), null);
  voice(state, 3);
  state.viewport({ ...layout, State: 'background', epoch: 4, epoch_ns: '110' });
  voiceEnglish(state, 3);
  assert.equal(state.scene(), null);
  state.viewport({ ...layout, epoch: 5, epoch_ns: '120' });
  assert.equal(state.scene(), null);
  let id = 3;
  for (const stamp of ['110', '120', undefined, null, 'bad-clock']) {
    voice(state, ++id, { captured_ns: stamp, received_ns: '200' });
    voiceEnglish(state, id);
    assert.equal(state.scene(), null);
  }
  voice(state, ++id, { captured_ns: '121' });
  voiceEnglish(state, id);
  assert.ok(state.scene().subtitle);
  state.viewport({ ...layout, epoch: 6, epoch_ns: '125', Width: 1920, Height: 1080 });
  assert.equal(state.scene(), null);
  voice(state, ++id, { captured_ns: '126' });
  voiceEnglish(state, id);
  assert.ok(state.scene().subtitle);
  state.backend({ type: 'session-end', session_id: 'a' });
  state.backend({ type: 'session-start', session_id: 'b', pid: layout.pid });
  state.viewport({ ...layout, revision: state.revision });
  voice(state, 1, { session_id: 'b' });
  voiceEnglish(state, 1);
  assert.equal(state.scene(), null);
  voiceEnglish(state, 1, { session_id: 'b' });
  assert.ok(state.scene().subtitle);
  state.end();
  assert.equal(state.scene(), null);
});

test('eligible ordinary English keeps its place and Active Voice cannot change lookup or Auto state', () => {
  for (const subtitlePosition of ['auto', 'bottom', 'top']) {
    const state = started({ subtitlePosition, lookup: true });
    event(state, 1, { state: 'pending', received_ns: '101' });
    official(state, 1, { text: 'Current line' });
    fallbackArea(state, 1);
    event(state, 1, { state: 'sampled', position_source: 'ocr', viewport_epoch: 3, position_revision: 1,
      dismissal_bound: true, lookup_text: '文', cells: [{ ...cell, char_index: 0 }] });
    const before = state.scene();
    const lookup = state.lookupPage();
    const { page, official: pageEnglish, subtitleArea } = state;
    assert.ok(lookup);
    assert.equal(before.subtitle.position, subtitlePosition);
    voice(state, 1);
    voiceEnglish(state, 1);
    assert.equal(state.scene().key, before.key);
    assert.deepEqual(state.lookupPage(), lookup);
    assert.equal(state.page, page);
    assert.equal(state.official, pageEnglish);
    assert.equal(state.subtitleArea, subtitleArea);
    event(state, 1, { state: 'invalidated' });
    assert.deepEqual(state.scene().subtitle, { position: 'top', text: 'Current line' });
    assert.notEqual(state.scene().subtitleKey, before.subtitleKey);
    event(state, 2, { state: 'pending', received_ns: '102' });
    official(state, 2);
    fallbackArea(state, 2);
    assert.equal(state.scene().subtitle.text, 'Official opening');
    voice(state, 1, { state: 'invalidated' });
    event(state, 2, { state: 'invalidated' });
    voiceEnglish(state, 1);
    assert.equal(state.scene().subtitle, null);
  }
});

test('test target options require the lookup diagnostics', () => {
  const base = ['--full-client', '--indices', '--yomitan'];
  assert.equal(parseOptions(base)['test-target'], undefined);
  assert.throws(() => parseOptions([...base, '--test-target', 'P']), /p-prefix/);
  for (const selector of ['p-prefix', 'prefix-composition']) {
    assert.equal(parseOptions([...base, '--test-target', selector])['test-target'], selector);
    assert.throws(() => parseOptions(['--test-target', selector]), /requires/);
    for (const flag of ['--no-status', '--no-boundaries']) {
      assert.throws(() => parseOptions([...base, '--test-target', selector, flag]), /requires/);
    }
  }
});

test('P target tracks only current native P lookup geometry and leaves English independent', () => {
  const options = { testTarget: 'p-prefix', indices: true, lookup: true, subtitlePosition: 'top' };
  const target = { state: 'sampled', dismissal_bound: true, position_source: 'native-qualified',
    presentation: { family: 'P', entry: 'exact-start', value: '7' }, voice_entry: 'exact-start',
    lookup_text: '𠮷\n次', lookup_indices: [3, 4, 5], cells: [3, 5].map(char_index => ({ ...cell, char_index })) };
  for (const override of [
    { presentation: { family: 'K' } }, { position_source: undefined },
    { position_source: 'ocr', viewport_epoch: 3 }, { position_source: 'native-shadow' },
    { state: 'unavailable', cells: [] }, { dismissal_bound: false }, { voice_entry: undefined },
    { lookup_indices: [3, 3, 5] }, { lookup_indices: undefined }, { lookup_text: '𠮷次' },
    { cells: [{ ...cell, char_index: 3, right: 3000 }] },
  ]) {
    const state = started(options);
    event(state, 1, { state: 'pending', received_ns: '101' });
    event(state, 1, { ...target, ...override, position_revision: 1 });
    assert.equal(state.scene().targetBanner, null, JSON.stringify(override));
  }
  const state = started(options);
  event(state, 1, { state: 'pending', received_ns: '101' });
  official(state, 1);
  event(state, 1, { ...target, position_source: 'ocr', viewport_epoch: 3, position_revision: 1 });
  const before = state.scene();
  assert.equal(before.targetBanner, null);
  state.backend({ ...target, type: 'position-native', session_id: 'a', page_id: 1, state: 'unavailable' });
  assert.equal(state.scene().targetBanner, null);
  event(state, 1, { ...target, position_revision: 2 });
  const ready = state.scene();
  assert.equal(ready.targetBanner, 'Voiced #7P · Page 1');
  assert.match(ready.status[0], /Session a.*Page 1/);
  assert.match(ready.status.at(-1), /p-prefix.*Voiced #7P.*native-qualified/);
  const held = state.scene(null, undefined, { lookupHeld: true });
  assert.equal(held.targetBanner, null);
  assert.equal(held.target, ready.target);
  assert.notEqual(held.overlayKey, ready.overlayKey);
  assert.equal(held.subtitleKey, before.subtitleKey);
  assert.equal(state.scene(null, undefined, { lookupBlocked: true }).target, null);
  event(state, 1, { ...target, state: 'unavailable', position_revision: 1 });
  assert.equal(state.scene().target, ready.target);
  state.viewport({ ...layout, epoch: 4, State: 'background', epoch_ns: '110' });
  assert.equal(state.scene(), null);
  state.viewport({ ...layout, epoch: 5, epoch_ns: '120' });
  assert.equal(state.scene().target, null);
  event(state, 2, { state: 'pending', received_ns: '121' });
  event(state, 1, { ...target, position_revision: 3 });
  assert.equal(state.scene().target, null);
  event(state, 2, { ...target, position_revision: 1 });
  assert.equal(state.scene().targetBanner, 'Voiced #7P · Page 2');
  event(state, 2, { state: 'invalidated', reason: 'native-reset' });
  event(state, 2, { ...target, position_revision: 2 });
  assert.equal(state.scene().target, null);
  state.end();
  assert.equal(state.scene(), null);
});

test('composition cue requires current qualified native lookup, including identity projection', () => {
  const { LookupState } = require('../overlay/lookup-state.cjs');
  const options = { testTarget: 'prefix-composition', indices: true, lookup: true, subtitlePosition: 'top' };
  const presentation = { family: 'prefix-composition', entry: 'separator', prefix: '#E_8#M_2#B[7]#H[2]', capture_prefix: 10 };
  const target = { state: 'sampled', dismissal_bound: true, position_source: 'native-qualified', presentation,
    voice_entry: 'separator', lookup_text: '𠮷\n次', lookup_indices: [10, 11, 12],
    cells: [10, 12].map(char_index => ({ ...cell, char_index })) };
  for (const override of [
    { presentation: { family: 'P', entry: 'exact-start', value: '1' } }, { presentation: { family: 'E/M/B' } },
    { position_source: 'ocr', viewport_epoch: 3 }, { position_source: 'native-shadow' },
    { presentation: { ...presentation, prefix: '#E_8#M_2#B[8]#H[2]' } },
    { voice_entry: undefined }, { state: 'unavailable', cells: [] },
    { lookup_indices: [10, 10, 12] }, { lookup_text: '𠮷次' },
  ]) {
    const state = started(options);
    event(state, 1, { state: 'pending', received_ns: '101' });
    event(state, 1, { ...target, ...override, position_revision: 1 });
    assert.equal(state.scene().target, null, JSON.stringify(override));
  }
  const state = started(options);
  event(state, 1, { state: 'pending', received_ns: '101', native_admission: 'prefix-composition', presentation });
  official(state, 1);
  assert.equal(state.scene().targetBanner, null);
  state.backend({ ...target, type: 'position-shadow', session_id: 'a', page_id: 1 });
  assert.equal(state.scene().targetBanner, null);
  event(state, 1, { ...target, position_source: 'ocr', viewport_epoch: 3, position_revision: 1 });
  const ocr = state.scene();
  assert.equal(ocr.target, null);
  event(state, 1, { ...target, position_revision: 2 });
  const ready = state.scene();
  assert.equal(ready.targetBanner, 'Separator · Voiced #E_8#M_2#B[7]#H[2] · Page 1');
  assert.match(ready.status[0], /Session a.*Page 1/);
  assert.match(ready.status.at(-1), /prefix-composition.*Separator.*native-qualified/);
  const held = state.scene(null, undefined, { lookupHeld: true });
  assert.equal(held.targetBanner, null);
  assert.equal(held.target, ready.target);
  assert.equal(held.subtitleKey, ocr.subtitleKey);
  event(state, 1, { ...target, position_source: 'ocr', viewport_epoch: 3, position_revision: 3 });
  assert.equal(state.scene().target, ready.target);

  event(state, 2, { state: 'pending', received_ns: '102' });
  event(state, 1, { ...target, position_revision: 4 });
  assert.equal(state.scene().target, null);
  event(state, 2, { ...target, position_revision: 1, voice_entry: 'exact-start', lookup_indices: undefined,
    presentation: { ...presentation, entry: 'exact-start', prefix: '#E_2#M_2#B_0', capture_prefix: 0 },
    cells: [0, 2].map(char_index => ({ ...cell, char_index })) });
  assert.equal(state.scene().targetBanner, 'Exact start · Voiced #E_2#M_2#B_0 · Page 2');
  const lookup = new LookupState();
  lookup.setPage(state.lookupPage());
  lookup.input({ lookupInput: lookup.gate, shift: true, keys: [] });
  assert.deepEqual([lookup.selection().box.index, lookup.selection().box.lookupIndex], [0, undefined]);
  state.viewport({ ...layout, epoch: 4, State: 'background', epoch_ns: '103' });
  assert.equal(state.scene(), null);
  lookup.setPage(state.lookupPage());
  assert.equal(lookup.selection(), null);
});

test('new popup projection selects first and later cells, preserves English and retires stale results', () => {
  const { LookupState } = require('../overlay/lookup-state.cjs');
  for (const [prefix, capturePrefix, voice] of [['#4K#4S', 3, undefined], ['#4S', 0, 'exact-start']]) {
    const state = started({ testTarget: 'prefix-composition', indices: true, lookup: true, subtitlePosition: 'top' });
    const presentation = { family: 'prefix-composition', entry: 'exact-start', prefix, capture_prefix: capturePrefix };
    const target = { state: 'sampled', dismissal_bound: true, position_source: 'native-qualified', presentation,
      voice_entry: voice, lookup_text: '𠮷\n次', lookup_indices: capturePrefix ? [3, 4, 5] : undefined,
      cells: [capturePrefix, capturePrefix + 2].map(char_index => ({ ...cell, char_index })) };
    event(state, 1, { state: 'pending', received_ns: '101' });
    official(state, 1);
    event(state, 1, { ...target, position_source: 'ocr', viewport_epoch: 3, position_revision: 1 });
    const subtitle = state.scene().subtitleKey;
    assert.ok(subtitle);
    event(state, 1, { ...target, position_revision: 2 });
    assert.ok(state.scene().target);
    assert.equal(state.scene().subtitleKey, subtitle);
    const lookup = new LookupState();
    lookup.setPage(state.lookupPage());
    lookup.input({ lookupInput: lookup.gate, shift: true, keys: [] });
    assert.equal(lookup.selection().box.index, capturePrefix);
    lookup.input({ lookupInput: lookup.gate, shift: true, keys: ['right'] });
    assert.equal(lookup.selection().box.index, capturePrefix + 2);
    assert.equal(lookup.selection().box.lookupIndex, capturePrefix ? 2 : undefined);
    event(state, 1, { ...target, position_source: 'ocr', viewport_epoch: 3, position_revision: 3 });
    assert.ok(state.scene().target);
    event(state, 2, { state: 'pending', received_ns: '102' });
    event(state, 1, { ...target, position_revision: 4 });
    assert.equal(state.scene().target, null);
    event(state, 2, { ...target, position_revision: 1 });
    assert.ok(state.scene().target);
    state.viewport({ ...layout, epoch: 4, State: 'background', epoch_ns: '103' });
    assert.equal(state.scene(), null);
    lookup.setPage(state.lookupPage());
    assert.equal(lookup.selection(), null);
  }
});

test('official subtitles are opt-in with an optional index and top or bottom placement', () => {
  assert.equal(parseOptions(['--full-client'])['official-english'], undefined);
  const options = parseOptions(['--full-client', '--official-english', '--official-index', 'my index',
    '--subtitle-position', 'bottom']);
  assert.equal(options['official-english'], true);
  assert.equal(options['official-index'], 'my index');
  assert.equal(options['subtitle-position'], 'bottom');
  assert.equal(parseOptions(['--full-client', '--official-english', '--subtitle-position', 'auto'])['subtitle-position'], 'auto');
  assert.throws(() => parseOptions(['--official-english']), /full-client/);
  assert.throws(() => parseOptions(['--full-client', '--subtitle-position', 'bottom']), /requires|require/);
  assert.throws(() => parseOptions(['--full-client', '--official-english', '--subtitle-position', 'side']), /top or bottom/);
  const disabled = started({ gameplay: true, status: false, boundaries: false });
  event(disabled, 1, { state: 'pending', received_ns: '101' });
  official(disabled, 1);
  assert.equal(disabled.scene(), null);
});

function fallbackArea(state, pageId, fields = {}) {
  state.backend({ type: 'subtitle-area', session_id: 'a', page_id: pageId, viewport_epoch: 3, attempt: 1,
    area: { left: 0, top: 0, right: 1920, bottom: 240 }, ...fields });
}

test('auto waits for independent area evidence, prefers padded native bounds and rejects old attempts', () => {
  const state = started({ gameplay: true, status: false, boundaries: false, subtitlePosition: 'auto' });
  event(state, 1, { state: 'pending', received_ns: '101' });
  official(state, 1);
  assert.equal(state.scene(), null);
  fallbackArea(state, 1, { viewport_epoch: 2 });
  fallbackArea(state, 2);
  fallbackArea(state, 1, { session_id: 'old' });
  assert.equal(state.scene(), null);
  fallbackArea(state, 1, { area: null });
  assert.equal(state.scene(), null);
  fallbackArea(state, 1, { attempt: 2 });
  const area = { left: 0, top: 0, right: 1280, bottom: 160 };
  assert.deepEqual(state.scene().subtitle, { text: 'Official opening', position: 'auto', area });
  assert.equal(state.lookupPage(), null);
  fallbackArea(state, 1, { area: null });
  assert.deepEqual(state.scene().subtitle.area, area);
  event(state, 1, { state: 'sampled', position_source: 'ocr', position_revision: 1, viewport_epoch: 3,
    dismissal_bound: true, cells: [cell] });
  assert.deepEqual(state.scene().subtitle.area, area);
  event(state, 1, { state: 'sampled', position_revision: 2, dismissal_bound: true,
    cells: [{ char_index: 0, left: 915, right: 950, top: 880, bottom: 922 }] });
  assert.deepEqual(state.scene().subtitle.area, { left: 546, top: 530, right: 698, bottom: 671 });
  const key = state.scene().key;
  state.viewport({ ...layout, X: -1300 });
  assert.equal(state.scene().key, key);
});

test('auto clears across continuation, native close and viewport changes', () => {
  const state = started({ gameplay: true, status: false, boundaries: false, subtitlePosition: 'auto' });
  event(state, 1, { state: 'pending', received_ns: '101' });
  official(state, 1);
  fallbackArea(state, 1);
  assert.ok(state.scene().subtitle);
  event(state, 2, { state: 'pending', received_ns: '102' });
  official(state, 2, { text: 'Continuation' });
  fallbackArea(state, 1, { attempt: 2 });
  assert.equal(state.scene(), null);
  fallbackArea(state, 2);
  assert.equal(state.scene().subtitle.text, 'Continuation');
  state.viewport({ ...layout, epoch: 4, epoch_ns: '103', State: 'fullscreen-window', Width: 1920, Height: 1080 });
  fallbackArea(state, 2, { attempt: 2, viewport_epoch: 4 });
  assert.equal(state.scene(), null);
  event(state, 3, { state: 'pending', received_ns: '104' });
  official(state, 3);
  fallbackArea(state, 3);
  assert.equal(state.scene(), null);
  fallbackArea(state, 3, { viewport_epoch: 4 });
  assert.equal(state.scene().subtitle.area.bottom, 240);
  event(state, 3, { state: 'invalidated', reason: 'native-close' });
  fallbackArea(state, 3, { attempt: 2, viewport_epoch: 4 });
  assert.equal(state.scene(), null);
});

test('equivalent auto evidence keeps the painted scene and notice redraws preserve the subtitle', () => {
  const state = started({ gameplay: true, status: false, boundaries: false, subtitlePosition: 'auto' });
  event(state, 1, { state: 'pending', received_ns: '101' });
  official(state, 1);
  fallbackArea(state, 1, { area: { left: 0, top: 0, right: 1920, bottom: 260 } });
  const painted = state.scene(null, 10);
  painted.subtitleBounds = {
    top: { left: 440, top: 40, right: 840, bottom: 130 },
    bottom: { left: 440, top: 590, right: 840, bottom: 680 },
  };
  const native = { char_index: 0, left: 850, top: 125, right: 900, bottom: 167 };
  event(state, 1, { state: 'sampled', dismissal_bound: true, cells: [native] });
  const recovered = state.scene(null, 20);
  assert.notEqual(recovered.key, painted.key);
  assert.equal(recovered.contentKey, painted.contentKey);
  assert.equal(sameVisibleSubtitle(painted, recovered), true);
  assert.equal(sameVisibleSubtitle({ ...painted, subtitleBounds: undefined }, recovered), false);
  state.notice = { epoch: layout.epoch, expires: 30 };
  const withNotice = state.scene(null, 25);
  assert.notEqual(withNotice.contentKey, recovered.contentKey);
  assert.equal(sameVisibleSubtitle(painted, withNotice), true);
  const withLookup = state.scene({ id: 1, box: native }, 25);
  assert.notEqual(withLookup.overlayKey, withNotice.overlayKey);
  assert.equal(sameVisibleSubtitle(painted, withLookup), true);

  event(state, 1, { state: 'sampled', position_revision: 2, dismissal_bound: true,
    cells: [{ ...native, top: 800, bottom: 842 }] });
  assert.equal(sameVisibleSubtitle(painted, state.scene(null, 40)), false);
  event(state, 2, { state: 'pending', received_ns: '104' });
  official(state, 2);
  fallbackArea(state, 2);
  assert.equal(sameVisibleSubtitle(painted, state.scene(null, 45)), false);
});

test('late official results coexist with Yomitan and are independent of position revisions', () => {
  const state = started({ gameplay: true, status: false, boundaries: false, lookup: true, subtitlePosition: 'top' });
  event(state, 1, { state: 'pending', received_ns: '101' });
  official(state, 1, { state: 'unavailable', text: undefined });
  assert.equal(state.scene(), null);
  official(state, 1);
  const subtitleOnly = state.scene(null, 100);
  assert.deepEqual(subtitleOnly.subtitle, { text: 'Official opening', position: 'top' });
  assert.equal(state.official.method, 'conservative');
  event(state, 1, { state: 'sampled', position_source: 'ocr', viewport_epoch: 3, position_revision: 1,
    dismissal_bound: true, lookup_text: '文'.repeat(14), cells: [cell] });
  assert.equal(state.scene(null, 100).key, subtitleOnly.key);
  const lookup = state.lookupPage();
  assert.equal(lookup.text, '文'.repeat(14));
  const selection = { id: 77, text: lookup.text, box: lookup.cells[0] };
  assert.equal(state.scene(selection, 100).selection, selection);
  assert.deepEqual(state.scene(selection, 100).subtitle, subtitleOnly.subtitle);
  event(state, 1, { state: 'sampled', position_revision: 2, dismissal_bound: true, cells: [] });
  assert.equal(state.lookupPage(), null);
  assert.deepEqual(state.scene(null, 100).subtitle, subtitleOnly.subtitle);
  state.viewport({ ...layout, X: 140 });
  assert.equal(state.scene().key, subtitleOnly.key);
  state.viewport({ ...layout, epoch: 4, epoch_ns: '102', State: 'background' });
  assert.equal(state.scene(), null);
  state.viewport({ ...layout, epoch: 5, epoch_ns: '103' });
  assert.equal(state.scene(), null);
});

test('advance, close, reset and attachment retirement reject late subtitles', () => {
  const state = started({ gameplay: true, status: false, boundaries: false, subtitlePosition: 'bottom' });
  event(state, 1, { state: 'pending', received_ns: '101' });
  official(state, 1);
  const first = state.scene();
  event(state, 2, { state: 'pending', received_ns: '102' });
  official(state, 1);
  official(state, 3);
  assert.equal(state.scene(), null);
  official(state, 2, { text: 'Official continuation', method: 'inferred' });
  official(state, 1, { state: 'unavailable' });
  assert.equal(state.scene().subtitle.text, 'Official continuation');
  event(state, 2, { state: 'invalidated', reason: 'native-close' });
  official(state, 2);
  assert.equal(state.scene(), null);
  event(state, 3, { state: 'pending', received_ns: '103' });
  official(state, 3);
  assert.notEqual(state.scene().key, first.key);
  event(state, 3, { state: 'invalidated', reason: 'native-reset' });
  assert.equal(state.scene(), null);
  state.backend({ type: 'session-end', session_id: 'a' });
  state.backend({ type: 'session-start', session_id: 'b', pid: layout.pid });
  state.viewport({ ...layout, revision: state.revision });
  event(state, 1, { session_id: 'b', state: 'pending', received_ns: '104' });
  official(state, 1);
  assert.equal(state.scene(), null);
  official(state, 1, { session_id: 'b' });
  assert.equal(state.scene().subtitle.position, 'bottom');
  state.end();
  assert.equal(state.scene(), null);
});

test('physical 720p and 1080p mapping retains fractional widths, with desktop origin applied once', () => {
  const projected = projectCell(cell, layout);
  assert.equal(projected.index, 13);
  assert.equal(projected.x + layout.X, 8 + 569 * (2 / 3));
  assert.equal(projected.y + layout.Y, 81);
  assert.equal(projected.width, 32.375 * (2 / 3));
  assert.equal(projected.height, 28);
  assert.deepEqual(projectCell(cell, { ...layout, X: -1600, Y: 42, Dpi: 144 }), projected);
  assert.deepEqual(projectCell({ ...cell, left: 540, right: 572.375 }, { ...layout, Width: 1920, Height: 1080 }),
    { index: 13, x: 540, y: 75, width: 32.375, height: 42 });
});

test('admission requires a supported framed or monitor-filling physical client and operator confirmation', () => {
  assert.equal(viewportStatus(layout, false), 'full-client viewport unconfirmed');
  assert.equal(viewportStatus({ ...layout, Width: 1600, Height: 900 }, true), 'unsupported client size');
  assert.equal(viewportStatus({ ...layout, Width: 1280, Height: 800 }, true), 'unsupported client size');
  const state = started();
  sampled(state);
  state.viewport({ ...layout, epoch: 4, State: 'unsupported-unframed-window' });
  assert.equal(state.scene(), null);
  state.viewport({ ...layout, epoch: 5, State: 'geometry-unavailable' });
  assert.equal(state.scene(), null);
  state.viewport({ ...layout, epoch: 6, epoch_ns: '200', Width: 1280, Height: 800 });
  sampled(state, 2, '205');
  assert.equal(state.scene(), null);
  assert.equal(state.presentation(), 'unsupported client size');
  state.viewport({ ...layout, epoch: 7, State: 'fullscreen-window' });
  assert.equal(state.scene(), null);
  state.viewport({ ...layout, epoch: 8, epoch_ns: '210', State: 'fullscreen-window', Width: 1920, Height: 1080 });
  assert.deepEqual(state.scene().cells, []);
  sampled(state, 3, '215');
  assert.equal(state.scene().cells[0].width, 32.375);
});

test('gameplay reports a current native failure once alongside OCR lookup and retires it on viewport change', () => {
  const state = started({ gameplay: true, status: false, boundaries: false, lookup: true });
  const send = (fields, now) => state.backend({ type: 'position-native', session_id: 'a', page_id: 1,
    position_source: 'native-qualified', ...fields }, now);
  event(state, 1, { state: 'pending', received_ns: '101' });
  assert.equal(state.scene(null, 10), null);
  send({ state: 'unavailable', detail: 'bound textbox changed during sampling' }, 20);
  send({ state: 'unavailable', viewport_epoch: 2 }, 20);
  assert.equal(state.scene(null, 20), null);
  event(state, 1, { state: 'sampled', position_source: 'ocr', viewport_epoch: 3, position_revision: 1,
    dismissal_bound: true, lookup_text: '文'.repeat(14), cells: [cell] });
  const selection = { id: 1, box: state.lookupPage().cells[0] };
  send({ state: 'unavailable', detail: 'unsupported controls' }, 100);
  const shown = state.scene(selection, 150);
  assert.equal(shown.selection, selection);
  assert.ok(shown.notice);
  assert.equal(shown.status, null);
  assert.deepEqual(shown.cells, []);
  const noticeOnly = state.scene(null, 150);
  event(state, 1, { state: 'sampled', position_source: 'ocr', viewport_epoch: 3, position_revision: 2,
    dismissal_bound: true, lookup_text: '文'.repeat(14), cells: [{ ...cell, left: 570 }] });
  assert.equal(state.scene(null, 200).key, noticeOnly.key);
  send({ state: 'unavailable' }, 2500);
  assert.equal(state.scene(selection, 2601).notice, null);
  assert.equal(state.scene(null, 2601), null);
  state.viewport({ ...layout, State: 'background', epoch: 4, epoch_ns: '200' });
  state.viewport({ ...layout, epoch: 5, epoch_ns: '210' });
  send({ state: 'unavailable' }, 2700);
  assert.equal(state.scene(selection, 2701), null);
  event(state, 2, { state: 'pending', received_ns: '211' });
  event(state, 2, { state: 'unavailable', detail: 'unsupported controls' });
  assert.ok(state.scene().notice);
  event(state, 2, { state: 'invalidated', reason: 'native-close' });
  assert.equal(state.scene(), null);
});

test('native close and reset permanently retire the matching page and reject delayed results', () => {
  const state = started({ indices: true });
  sampled(state);
  assert.equal(state.scene().cells.length, 1);
  assert.equal(state.scene().indices, true);
  assert.match(state.scene().status[3], /Native visibility unverified/);
  event(state, 1, { state: 'invalidated', reason: 'native-close' });
  assert.deepEqual(state.scene().cells, []);
  assert.match(state.scene().status[4], /native-close/);
  sampled(state, 1);
  assert.deepEqual(state.scene().cells, []);
  sampled(state, 2);
  event(state, 1, { state: 'invalidated', reason: 'native-reset' });
  assert.equal(state.scene().cells.length, 1);
  event(state, 2, { state: 'invalidated', reason: 'native-reset' });
  assert.deepEqual(state.scene().cells, []);
});

test('a replacement immediately clears old cells, including unavailable and unbound results', () => {
  const state = started();
  sampled(state);
  event(state, 2, { state: 'pending', received_ns: '102' });
  assert.deepEqual(state.scene().cells, []);
  event(state, 2, { state: 'unavailable' });
  assert.match(state.scene().status[1], /unavailable/);
  event(state, 3, { state: 'pending', received_ns: '103' });
  event(state, 3, { state: 'sampled', dismissal_bound: false, cells: [cell] });
  assert.deepEqual(state.scene().cells, []);
  event(state, 4, { state: 'pending', received_ns: '104' });
  event(state, 4, { state: 'sampled', dismissal_bound: true, cells: [{ ...cell, top: NaN }] });
  assert.deepEqual(state.scene().cells, []);
});

test('position-only changes preserve the scene, focus and physical-layout changes require fresh pages', () => {
  const state = started();
  sampled(state);
  const before = state.scene();
  state.viewport({ ...layout, X: -1300, Y: 40 });
  assert.deepEqual(state.scene(), before);
  state.viewport({ ...layout, State: 'background', epoch: 4, epoch_ns: '120' });
  assert.equal(state.scene(), null);
  state.viewport({ ...layout, epoch: 5, epoch_ns: '140' });
  assert.deepEqual(state.scene().cells, []);
  // This page arrived late over the backend pipe, after the new viewport snapshot.
  sampled(state, 2, '139');
  assert.deepEqual(state.scene().cells, []);
  sampled(state, 3, '141');
  assert.equal(state.scene().cells.length, 1);
  state.viewport({ ...layout, State: 'minimized', epoch: 6, epoch_ns: '160' });
  assert.equal(state.scene(), null);
  state.viewport({ ...layout, Dpi: 120, Width: 1920, Height: 1080, epoch: 7, epoch_ns: '180' });
  assert.deepEqual(state.scene().cells, []);
  sampled(state, 4, '181');
  assert.equal(state.scene().cells[0].width, 32.375);
});

test('disconnect or session end clears the scene, including after a restart with the same PID', () => {
  const state = started({ status: false });
  sampled(state);
  assert.ok(state.scene());
  state.backend({ type: 'session-end', session_id: 'a' });
  assert.equal(state.scene(), null);
  state.backend({ type: 'session-start', session_id: 'b', pid: layout.pid });
  state.viewport(layout);
  assert.equal(state.view, null);
  state.viewport({ ...layout, revision: 3, epoch: 6, epoch_ns: '200' });
  sampled(state, 2, '201');
  assert.equal(state.scene(), null);
  state.end();
  assert.equal(state.scene(), null);
});

test('the display timestamp rejects a delayed capture from an earlier viewport', () => {
  const state = started();
  for (const [id, captured_ns] of [[1, '99'], [2, null], [3, '101']]) {
    event(state, id, { state: 'pending', received_ns: '110', captured_ns });
    event(state, id, { state: 'sampled', dismissal_bound: true, position_revision: 1, cells: [cell] });
    assert.equal(state.scene().cells.length, id === 3 ? 1 : 0);
  }
});

test('backend details and zero visits remain distinct from layout suppression and reset with the page', () => {
  const state = started();
  event(state, 1, { state: 'pending', received_ns: '101' });
  assert.match(state.scene().status[1], /pending.*Visits —.*unknown/);
  event(state, 1, { state: 'unavailable', detail: 'repeated lines', visits: 0, dismissal_bound: true });
  assert.match(state.scene().status[1], /unavailable.*Visits 0.*bound/);
  assert.match(state.scene().status[4], /repeated lines/);
  state.viewport({ ...layout, epoch: 4, State: 'background' });
  assert.equal(state.scene(), null);
  assert.equal(state.presentation(), 'background');
  state.viewport({ ...layout, epoch: 5, epoch_ns: '200' });
  assert.match(state.scene().status[2], /waiting for a fresh page/);
  assert.match(state.scene().status[1], /unavailable/);
  event(state, 2, { state: 'pending', received_ns: '201' });
  assert.equal(state.scene().status.length, 4);
  event(state, 2, { state: 'sampled', cells: [cell], visits: 12, dismissal_bound: false });
  assert.match(state.scene().status[1], /sampled.*Visits 12.*unbound/);
  assert.deepEqual(state.scene().cells, []);
  state.end();
  assert.equal(state.page, null);
});

const presenter = join(__dirname, '..', 'overlay', 'native', 'bin', 'Release', 'net10.0-windows', 'Presenter.exe');
test('Win32 mouse permit startup is optional and presenter EOF retires it', {
  skip: process.platform !== 'win32' || !existsSync(presenter),
  timeout: 10000,
}, async t => {
  for (const mouse of [[], [randomUUID()]]) {
    const child = spawn(presenter, mouse, { windowsHide: true, stdio: ['pipe', 'pipe', 'pipe'] });
    t.after(() => { if (child.exitCode === null) child.kill(); });
    const closed = once(child, 'close');
    const output = createInterface({ input: child.stdout });
    const headers = Buffer.alloc(48);
    // Set a target revision without a real HWND, then send stale and current enable commands.
    [1, 0, 2, 0, 6, 1, 1, 0, 6, 1, 2, 0].forEach((value, index) => headers.writeInt32LE(value, 4 * index));
    child.stdin.end(headers);
    const events = [];
    for await (const line of output) events.push(JSON.parse(line));
    const [code] = await closed;
    assert.equal(code, 0);
    assert.equal(events.some(event => event.mouseCapability), Boolean(mouse.length));
    assert.equal(events.filter(event => event.mouseFailure).length, mouse.length ? 0 : 1);
    assert.equal(events.find(event => event.mouseFailure)?.revision, mouse.length ? undefined : 2);
    assert.deepEqual(events.filter(event => event.mouseTiming).map(({ revision, samples, moves }) =>
      [revision, samples, moves]), mouse.length ? [[2, 0, 0]] : []);
  }
});

test('Win32 presenter reports target changes and exits cleanly on control-pipe EOF', {
  skip: process.platform !== 'win32' || !existsSync(presenter),
  timeout: 10000,
}, async t => {
  const child = spawn(presenter, [], { windowsHide: true, stdio: ['pipe', 'pipe', 'pipe'] });
  t.after(() => { if (child.exitCode === null) child.kill(); });
  const closed = once(child, 'close');
  let stderr = '';
  child.stderr.on('data', chunk => { stderr += chunk; });
  const output = createInterface({ input: child.stdout });
  const command = Buffer.alloc(16);
  command.writeInt32LE(1, 0);
  command.writeInt32LE(2147483647, 4); // No such thread-affine game window.
  command.writeInt32LE(2, 8);
  child.stdin.write(command);
  let snapshot;
  for await (const line of output) {
    const update = JSON.parse(line);
    if (update.revision === 2) {
      snapshot = update;
      child.stdin.end();
    }
  }
  const [code] = await closed;
  assert.equal(code, 0, stderr);
  assert.equal(snapshot?.State, 'no-target');
  assert.equal(snapshot.pid, 2147483647);
});
