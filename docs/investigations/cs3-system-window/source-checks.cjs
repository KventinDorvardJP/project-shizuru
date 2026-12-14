// Exercise the research gate with the normal capture decoder and invented text.
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const vm = require('node:vm');

const context = vm.createContext({ module: { exports: {} } });
const source = name => readFileSync(join(__dirname, name), 'utf8');
vm.runInContext('const SHIZURU_OCR = true, SHIZURU_PREFIX_COMPOSITIONS = {}, SPECIMEN_LIMITS = {runEvents: 12};' +
  source('../../../shizuru/engines/phyre/sen3/sen3.js') + source('observe.js'), context);

function pageGate(parts) {
  const bytes = Buffer.concat(parts.map(part => Buffer.from(part)));
  function ptr(index) {
    return { index, add: n => ptr(index + n), equals: p => index === p.index,
      readU8: () => bytes.readUInt8(index),
      readByteArray: n => Uint8Array.from(bytes.subarray(index, index + n)).buffer,
      readUtf8String: n => bytes.toString('utf8', index, index + n) };
  }
  return Array.from(context.decodePages(ptr(0), false, {}), context.systemBody);
}

assert.deepEqual(pageGate([[11], '甲', [1], '乙', [2, 0]]), [true]);
assert.deepEqual(pageGate(['別', [2, 11], '甲', [2, 0]]), [false, true]);
assert.deepEqual(pageGate(['別', [3, 11], '甲', [2, 0]]), [false, false]);
for (const parts of [
  ['甲', [2, 0]], [[11], '#0T甲', [2, 0]], [[11], '甲', [11], '乙', [2, 0]],
  [[11], '甲', [6, 2, 0]], [[11], '甲', [1], '甲', [2, 0]], [[11], '甲', [0]],
]) assert.deepEqual(pageGate(parts), [false]);
console.log('Exact-start and excluded source controls passed.');
