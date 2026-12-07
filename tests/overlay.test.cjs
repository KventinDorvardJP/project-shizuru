const assert = require('node:assert/strict');
const { spawn } = require('node:child_process');
const { once } = require('node:events');
const { existsSync } = require('node:fs');
const { join } = require('node:path');
const { createInterface } = require('node:readline');
const { test } = require('node:test');
const { OverlayState, projectCell, viewportStatus } = require('../overlay/state.cjs');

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
