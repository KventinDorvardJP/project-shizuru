// Exercise the actual native observer callbacks with sparse, synthetic memory.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {pickSubtitlePosition} = require('../../../overlay/subtitle-placement.js');

function fixture() {
  const memory = new Map(), hooks = new Map(), events = [];
  let now = 0, valid = true, deadline;
  class Pointer {
    constructor(value) { this.value = value; }
    add(offset) { return new Pointer(this.value + offset); }
    sub(offset) { return this.add(-(offset instanceof Pointer ? offset.value : offset)); }
    toUInt32() { return this.value >>> 0; }
    toInt32() { return this.value | 0; }
    equals(other) { return other.value === this.value; }
    isNull() { return this.value === 0; }
    readFloat() { assert.ok(memory.has(this.value)); return memory.get(this.value); }
    readS16() { return this.readFloat(); }
    readS32() { return this.readFloat(); }
    readU8() { return this.readFloat(); }
    readPointer() { return new Pointer(this.readFloat()); }
  }
  const base = new Pointer(0), owner = new Pointer(10000), frame = new Pointer(20000);
  for (const [offset, value] of [[0xf0, 10], [0x7c, 816], [0x74, 240], [0xe4, 51],
    [0xec, 51], [0xd8, 42], [0x7ec, 1], [0x838, 7]]) memory.set(owner.value + offset, value);
  memory.set(0xa06e44, -1);
  memory.set(0xa06e3c, -1);
  memory.set(frame.value + 0x558, 3);
  memory.set(frame.value - 0x64, 867);
  const api = { Process: {mainModule: {base}, getCurrentThreadId: () => 1},
    Interceptor: { attach(site, fn) {
      hooks.set(site.value, fn);
      return {detach: () => hooks.delete(site.value)};
    } }, send: event => events.push(event), setTimeout: cb => { deadline = cb; return 1; },
    clearTimeout: () => { deadline = undefined; } };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, 'variant10.js'), 'utf8'), api);
  const sample = {id: 1, page: {ordinary: true, lifecycleEntry: {bytes: [65, 2]}}};
  const start = () => api.observeVariant10(sample, owner, frame, () => String(++now), () => valid);
  const call = site => hooks.get(site).call({threadId: 1, context: {rbx: owner}});
  function rubyDraw(receiver = owner, wrapper = 0x303c70) {
    const stack = new Pointer(30000), metrics = new Pointer(40000);
    for (const [offset, value] of [[0, 0x29e9e3], [0x4c0, 0x305ddd], [0x6a0, 0x305a94],
      [0x720, wrapper], [0x698, frame.value]]) memory.set(stack.value + offset, value);
    for (const [offset, value] of [[0x478, receiver.value], [0x588, 0x48ca09], [0x6b8, 0x48a7ac]]) {
      memory.set(frame.value + offset, value);
    }
    for (const [offset, value] of [[-0x68, 70], [0x190, 21], [-0x38, 0]]) memory.set(metrics.value + offset, value);
    hooks.get(0x29d8b6).call({threadId: 1, context: {r11: stack, rbp: metrics,
      rdi: frame.add(0x290), rbx: new Pointer(6)}});
  }
  return {events, hooks, start, begin: () => call(0x48a74f), end: () => call(0x48a7ac),
    rubyDraw, other: owner.add(8),
    set: (offset, value) => memory.set(owner.value + offset, value),
    loseSource: () => { valid = false; }, expire: () => deadline()};
}

{
  const f = fixture();
  f.start();
  f.end();  // End the partial pass that supplied the typed bind.
  f.set(0x7c, 162);
  f.set(0x74, 194);
  f.begin();
  assert.deepEqual(f.events.map(e => e.phase), ['start', 'before-draw']);
  assert.equal(f.events[0].panelY, 816);
  assert.equal(f.events[1].revision, 1);
  f.set(0xe4, 61);  // A change after the gate can only be discovered retrospectively.
  f.end();
  assert.equal(f.events.at(-1).phase, 'after-draw');
  assert.equal(f.events.at(-1).revision, 2);
  f.loseSource();
  f.begin();
  assert.equal(f.events.at(-1).reason, 'pass-or-source-conflict');
  assert.equal(f.hooks.size, 0);
}
{
  const f = fixture();
  f.set(0xf0, 13);
  f.start();
  assert.equal(f.hooks.size, 0);
  f.set(0xf0, 10);
  const retire = f.start();
  f.expire();
  retire('retired');
  assert.deepEqual(f.events.map(e => e.phase), ['start', 'stop']);
  assert.equal(f.events[1].reason, 'time-limit');
  assert.equal(f.events[1].partial, true);
  assert.equal(f.hooks.size, 0);
}
{
  const f = fixture();
  const retire = f.start();
  f.end();
  f.begin();
  f.rubyDraw(f.other);
  f.rubyDraw(undefined, 0x304aa4);
  f.rubyDraw();
  f.end();
  retire('retired');
  const summary = f.events.at(-1);
  assert.equal(summary.unknown, 2);
  assert.equal(summary.extents.ruby.runs, 1);
  assert.deepEqual([summary.extents.ruby.top, summary.extents.ruby.bottom], [70, 91]);
}
{
  // Synthetic same-page relocation. The boxes and two layouts were actually
  // measured on DIFFERENT occurrences. No such jump was recorded on page 2.
  const box = (top, bottom) => ({left: 677.6484375, right: 1242.3515625, top, bottom});
  const bounds = {top: box(59.390625, 201.03125), bottom: box(878.96875, 1020.609375)};
  const band = (top, bottom) => ({left: 0, right: 1920, top, bottom});
  assert.equal(pickSubtitlePosition(bounds, band(727, 1080)), 'top');
  assert.equal(pickSubtitlePosition(bounds, band(73, 441)), 'bottom');
  assert.equal(pickSubtitlePosition(bounds, band(73, 1080)), null);
}
console.log('Passed revision, source loss, lifetime, ruby ownership/caller and wrapped-edge relocation checks.');

{
  // #24. Conditional clamp branch and #23 reading clearance. The endpoints
  // stress the range allowed by the inequality, independently of reachability.
  const h = 194;
  const band = y => ({left: 0, right: 1920, top: Math.max(0, y - 5 - 84),
    bottom: Math.min(1080, y + h + 1 + 84)});
  const upper = band(24), lower = band(1080 - 24 - h);
  // Chapter 2 page 19, measured by wrap.cjs with the retained session CSS.
  const bounds = {top: {left: 714.65625, right: 1205.34375, top: 59.390625, bottom: 124.84375},
    bottom: {left: 714.65625, right: 1205.34375, top: 914.546875, bottom: 980}};
  assert.equal(pickSubtitlePosition(bounds, upper), 'bottom');
  assert.equal(pickSubtitlePosition(bounds, lower), 'top');
  assert.equal(pickSubtitlePosition(bounds, {...upper, bottom: lower.bottom}), null);
}
console.log('The clamp envelope with reading clearance withholds both measured edges.');
