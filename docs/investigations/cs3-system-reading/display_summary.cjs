// Read JSON strings from the installed-pair checker. Only print aggregate counts.
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { createInterface } = require('node:readline');
const vm = require('node:vm');

const context = vm.createContext({
  document: { querySelector: () => ({ getContext: () => ({}) }), getElementById: () => ({}) },
  window: { addEventListener() {}, shizuru: { dismissLookup() {}, onScene() {} } },
});
vm.runInContext(readFileSync(join(__dirname, '../../../overlay/surface.js'), 'utf8'), context);
const display = context.subtitleText;
const input = createInterface({ input: process.stdin });
const totals = { pages: 0, changed: 0, lineBreakErrors: 0, lostBodies: 0, initialPreserved: 0,
  numericP1: 0, numericP2: 0, remainingP1: 0, remainingP2: 0 };

input.on('line', line => {
  const raw = JSON.parse(line);
  const shown = display(raw);
  totals.pages++;
  if (raw !== shown) totals.changed++;
  if (raw.replace(/[^\r\n]/g, '') !== shown.replace(/[^\r\n]/g, '')) totals.lineBreakErrors++;
  if (raw.trim() && !shown.trim()) totals.lostBodies++;
  if (raw.startsWith('#TR-') && shown.startsWith('R-')) totals.initialPreserved++;
  for (const n of [1, 2]) {
    const tag = '#' + n + 'P';
    if (raw.includes(tag)) totals['numericP' + n]++;
    if (shown.includes(tag)) totals['remainingP' + n]++;
  }
});
input.on('close', () => {
  console.log(JSON.stringify(totals));
  if (totals.lineBreakErrors || totals.lostBodies || totals.remainingP1 || totals.remainingP2 ||
      totals.initialPreserved !== 1 ||
      totals.numericP1 !== 1689 || totals.numericP2 !== 2022 || totals.pages !== 72552) process.exitCode = 1;
});
