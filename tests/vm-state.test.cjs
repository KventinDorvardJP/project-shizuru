const assert = require('node:assert/strict');
const { test } = require('node:test');
const { OverlayState } = require('../overlay/state.cjs');
const { LookupState } = require('../overlay/lookup-state.cjs');
const { preview } = require('./vm-fixture.cjs');

const view = { pid: 17, revision: 1, epoch: 1, epoch_ns: '100', State: 'fullscreen-window',
  Width: 1920, Height: 1080, Dpi: 96 };
function start(options = {}, viewport = view) {
  const state = new OverlayState({ fullClient: true, indices: true, boundaries: true, status: true,
    lookup: true, subtitlePosition: 'auto', ...options });
  state.backend({ type: 'session-start', session_id: 'a', pid: view.pid });
  if (viewport) state.viewport(viewport);
  return state;
}

test('VM keeps estimated scalar indices, printed breaks and separate effect queries', () => {
  const state = start();
  state.backend(preview(25));
  const scene = state.scene();
  assert.match(scene.status[0], /Session a +VM 25 +Key 0/);
  assert.match(scene.status.join(' '), /estimated/i);
  assert.equal(state.vm.position_source, 'estimated');
  assert.deepEqual(scene.cells.map(cell => cell.index), [0, 1, 3, 0]);
  assert.deepEqual(scene.vmRows.map(row => [row.block, ...row.labels.map(label => label.index)]),
    [[0, 0, 1], [0, 3], [1, 0]]);
  assert.deepEqual(scene.subtitle, { position: 'vm', left: 1495, top: 845, png: preview(25).english_png });
  assert.doesNotMatch(scene.key, /iVBOR|𠮷/);
  const lookup = new LookupState();
  lookup.setPage(state.lookupPage());
  const input = (keys, pointer) => lookup.input({ lookupInput: lookup.gate, shift: true, keys,
    pointerActive: Boolean(pointer), pointer });
  for (const point of [[1541, 676], [1556, 696], [1557, 696], [1558, 714], [1541, 845]]) {
    input([], point);
    assert.equal(lookup.selection(), null);
  }
  input([], [1558, 696]);
  assert.equal(lookup.selection().box.index, 1);
  assert.equal(lookup.selection().text, '𠮷野\n川');
  input(['right']);
  assert.equal(lookup.selection().box.index, 3);
  input(['right']);
  assert.equal(lookup.selection().text, '空');
  assert.match(state.scene(lookup.selection()).status.join(' '), /Block 1 +Index 0/);
  input(['left']);
  assert.equal(lookup.selection().text, '𠮷野\n川');
  lookup.input({ lookupInput: lookup.gate, shift: false, keys: [] });
  assert.equal(lookup.selection(), null);
  assert.equal(state.scene().subtitleKey, scene.subtitleKey);
});

test('VM guide separates narrow two-digit labels inside the panel without shifting pointer targets', () => {
  const state = start();
  const cells = Array.from({ length: 15 }, (_, char_index) => {
    const left = 1688 + 7 * char_index;
    return { char_index, left, right: left + 7, top: 696, bottom: 714 };
  });
  state.backend(preview(1, { blocks: [{ lookup_text: '空'.repeat(cells.length), cells }] }));
  const { labels } = state.scene().vmRows[0];
  assert.equal(labels.length, cells.length);
  const lookup = new LookupState();
  lookup.setPage(state.lookupPage());
  for (const [i, label] of labels.entries()) {
    assert.ok(label.x - 6 >= 1524 && label.x + 6 <= 1795);
    if (i) assert.ok(label.x - labels[i - 1].x >= 14);
    lookup.input({ lookupInput: lookup.gate, shift: true, keys: [], pointerActive: true,
      pointer: [1688 + 7 * i, 696] });
    assert.equal(lookup.selection().box.index, i);
    assert.equal(lookup.selection().box.width, 7);
  }
});

test('VM rejects unbound, stale, shifted, blank and out-of-range slots, consuming each replacement ID', () => {
  const state = start();
  let id = 0;
  for (const invalid of [{ captured_ns: '100' }, { captured_ns: 'x' }, { viewport_epoch: 0 },
    { viewport_epoch: undefined }, { dismissal_bound: false }, { strip: null },
    { strip: { ...preview(1).strip, left: 1494 } }, { strip: { left: 410, top: 530, right: 710, bottom: 690 } },
    ...[-1, 5, 11, 17, 25, 30, 33, 44, 99, '1', null, 1.5].map(card_key => ({ card_key }))]) {
    state.backend(preview(++id));
    assert.ok(state.lookupPage());
    state.backend(preview(++id, invalid));
    state.backend(preview(id));
    assert.equal(state.vm, null);
    assert.equal(state.scene().subtitle, null);
    assert.equal(state.lookupPage(), null);
  }
  for (const unsupported of [null, { ...view, State: 'background' }, { ...view, State: 'windowed' },
    { ...view, Width: 1280, Height: 720 }, { ...view, epoch_ns: undefined }]) {
    const other = start({}, unsupported);
    other.backend(preview(1));
    assert.equal(other.vm, null);
  }
});

test('VM Japanese and official English switch and fail independently', () => {
  for (const subtitlePosition of ['top', 'bottom', 'auto']) {
    const state = start({ lookup: false, status: false, subtitlePosition });
    state.backend(preview(1, { blocks: [] }));
    assert.equal(state.scene().subtitle.position, 'vm');
    assert.equal(state.scene().overlayKey, null);
    assert.equal(state.lookupPage(), null);
    assert.equal(state.subtitleArea, null);
  }
  const off = start({ subtitlePosition: undefined, indices: false });
  off.backend(preview(1));
  assert.ok(off.lookupPage());
  assert.equal(off.scene().subtitle, null);
  assert.equal(off.scene().vmRows, undefined);
  const state = start();
  let id = 0;
  const valid = preview(1).english_png;
  const damaged = Buffer.from(valid, 'base64');
  damaged[46] ^= 1;
  for (const english_png of [null, undefined, '', 'not an image', valid.slice(8), valid.slice(0, -12),
    damaged.toString('base64')]) {
    state.backend(preview(++id, { english_png }));
    assert.ok(state.lookupPage());
    assert.equal(state.scene().subtitle, null);
  }
  for (const bad of [{ char_index: 0 }, { char_index: 2 }, { top: 644 }, { left: 1550 },
    { right: 1796 }, { left: NaN }, { bottom: 713 }]) {
    const event = preview(++id);
    Object.assign(event.blocks[0].cells[1], bad);
    state.backend(event);
    assert.equal(state.lookupPage(), null);
    assert.deepEqual(state.scene().cells, []);
    assert.ok(state.scene().subtitle);
  }
});

test('VM changes, dismissal, focus, resize and detach retire popups, gates and English until a fresh draw', () => {
  const state = start();
  const lookup = new LookupState();
  const sync = () => lookup.setPage(state.lookupPage());
  const retire = () => {
    sync();
    assert.equal(state.lookupPage(), null);
    assert.ok(!state.scene()?.subtitle);
    assert.equal(lookup.selection(), null);
    assert.equal(lookup.popupBounds, null);
  };
  state.backend(preview(1));
  sync();
  const old = { lookupInput: lookup.gate, keys: [], shift: true };
  lookup.input(old);
  const { id } = lookup.selection();
  const key = state.scene().subtitleKey;
  const scene = () => state.scene(lookup.selection(), undefined, { popupBounds: lookup.popupBounds });
  assert.ok(lookup.setPopup(id, true, { x: 1280, y: 360.5, width: 640, height: 390 }));
  assert.equal(scene().subtitleKey, key);
  for (const bounds of [undefined, { x: 1430, y: 804, width: 450, height: 130 }]) {
    assert.ok(lookup.setPopup(id, true, bounds));
    assert.equal(scene().subtitle, null);
  }
  lookup.setPopup(id, false);
  assert.equal(scene().subtitleKey, key);
  state.backend(preview(2, { card_key: 43 }));
  sync();
  state.backend(preview(1, { state: 'invalidated' }));
  state.backend(preview(3, { session_id: 'wrong' }));
  lookup.input(old);
  assert.equal(lookup.setPopup(id, true), false);
  assert.equal(lookup.selection(), null);
  assert.notEqual(state.scene().subtitleKey, key);
  assert.equal(state.vm.card_key, 43);
  state.backend(preview(2, { state: 'invalidated' }));
  state.backend(preview(2));
  retire();
  state.backend(preview(3));
  sync();
  state.viewport({ ...view, epoch: 2, epoch_ns: '110', State: 'background' });
  retire();
  state.viewport({ ...view, epoch: 3, epoch_ns: '120' });
  state.backend(preview(4, { captured_ns: '119', viewport_epoch: 3 }));
  retire();
  state.backend(preview(5, { captured_ns: '121', viewport_epoch: 3 }));
  sync();
  assert.ok(lookup.page && state.scene().subtitle);
  state.viewport({ ...view, epoch: 4, epoch_ns: '122', State: 'windowed', Width: 1280, Height: 720 });
  retire();
  state.viewport({ ...view, epoch: 5, epoch_ns: '130' });
  state.backend(preview(6, { captured_ns: '131', viewport_epoch: 5 }));
  sync();
  state.backend({ type: 'session-end', session_id: 'a' });
  retire();
  state.backend({ type: 'session-start', session_id: 'b', pid: view.pid });
  state.viewport({ ...view, revision: state.revision });
  state.backend(preview(7));
  retire();
  state.backend(preview(1, { session_id: 'b' }));
  assert.ok(state.lookupPage() && state.scene().subtitle);
});
