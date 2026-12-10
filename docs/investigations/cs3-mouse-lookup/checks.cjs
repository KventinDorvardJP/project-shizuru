const assert = require('node:assert/strict');
const { test } = require('node:test');
const { PointerLookup } = require('./pointer.cjs');

const cell = (index, x) => ({ index, x, y: 20, width: 10, height: 10 });
const page = { key: 'session:1:2:1', text: '𠮷\n東京', indices: [3, 4, 7, 8],
  cells: [cell(3, 0), cell(7, 10), cell(8, 20)] };
const key = (lookup, keys = [], shift = true) => lookup.input({ lookupInput: lookup.gate, keys, shift });
const point = (lookup, x, y, options) => lookup.input({ lookupInput: lookup.gate, shift: true,
  keys: [], pointer: [x, y], ...options });

test('a partial OCR subset uses captured indices and the same projected text as keyboard lookup', () => {
  const lookup = new PointerLookup();
  key(lookup); // Pending geometry. Actual Shift/OCR forwarding is upstream of selection.
  assert.equal(lookup.selection(), null);
  lookup.setPage({ ...page, cells: page.cells.slice(1) });
  key(lookup);
  point(lookup, 20, 20);
  const selected = lookup.selection();
  assert.equal(selected.box.index, 8);
  assert.equal(selected.box.lookupIndex, 3);
  assert.equal(selected.text, page.text);
  point(lookup, 29, 29);
  assert.deepEqual(lookup.selection(), selected);
  key(lookup, ['left']);
  assert.equal(lookup.selection().box.index, 7);
  key(lookup, [], false);
  assert.equal(lookup.selection(), null);
  key(lookup);
  point(lookup, 50, 50, { initial: true });
  assert.equal(lookup.selection().box.index, 7);
});

test('miss, overlap, revision, replacement and geometry loss retire stale pointer and popup results', () => {
  const lookup = new PointerLookup();
  lookup.setPage(page);
  point(lookup, 10, 20);
  const old = lookup.selection();
  const gate = lookup.gate;
  assert.equal(old.box.index, 7);
  point(lookup, 10, 30);
  assert.equal(lookup.selection(), null);
  assert.equal(lookup.setPopup(old.id, true), false);
  lookup.setPage({ ...page, key: 'session:1:2:2', cells: [cell(7, 9), cell(8, 10)] });
  point(lookup, 10, 20);
  assert.equal(lookup.selection(), null);
  point(lookup, 9, 20, { lookupInput: gate });
  assert.equal(lookup.selection(), null);
  point(lookup, 9, 20);
  const revised = lookup.selection();
  lookup.setPage({ ...page, key: 'session:2:2:1' });
  assert.equal(lookup.setPopup(revised.id, true), false);
  point(lookup, 10, 20);
  lookup.setPage(null);
  point(lookup, 10, 20);
  assert.equal(lookup.selection(), null);
});

test('a center update needs Shift, game foreground, and a live signaled presenter permit', () => {
  const { readFileSync } = require('node:fs');
  const vm = require('node:vm');
  const script = readFileSync(require.resolve('./recenter.js'), 'utf8');
  const listeners = new Map();
  let shift = true, foreground = 1, active = 1, exists = true, signaled = true, handles = 0;
  const handle = n => ({ isNull: () => n === 0, equals: other => n === other.value, value: n });
  const calls = {
    GetAsyncKeyState: () => shift ? -32768 : 0,
    GetActiveWindow: () => handle(active),
    GetForegroundWindow: () => handle(foreground),
    OpenEventW: () => { if (exists) handles++; return handle(exists ? 1 : 0); },
    WaitForSingleObject: () => signaled ? 0 : 258,
    CloseHandle: () => { handles--; },
  };
  const environment = {
    Process: { getModuleByName: () => ({ getExportByName: name => calls[name] }) },
    NativeFunction: function(fn) { return fn; },
    Memory: { allocUtf16String: String, scanSync: () => [1] },
    Interceptor: { attach: (site, callback) => listeners.set(site, callback) },
    ptr: Number, setInterval: () => {},
  };
  const install = vm.runInNewContext(script + '\nstudyRecenter', environment);
  install({ base: { add: rva => rva } }, [], 'fixture');
  function center(expected) {
    for (const site of [0x320d36, 0x320f03]) {
      const context = { rax: 1 };
      listeners.get(site).call({ context });
      assert.equal(context.rax, expected);
      assert.equal(handles, 0);
    }
  }
  center(0);
  shift = false;
  center(1);
  shift = true;
  foreground = 2;
  center(1);
  foreground = active = 0;
  center(1);
  foreground = active = 1;
  signaled = false;
  center(1);
  signaled = true;
  exists = false; // No presenter remaining; no saved confinement to restore.
  center(1);
});
