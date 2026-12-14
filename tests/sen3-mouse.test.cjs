const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { test } = require('node:test');
const { runInNewContext } = require('node:vm');

const source = readFileSync(join(__dirname, '..', 'shizuru', 'engines', 'phyre', 'sen3', 'sen3_mouse.js'), 'utf8');

function game({ mismatch, failAttach } = {}) {
  const calls = [];
  const hooks = new Map();
  const messages = [];
  const deferred = [];
  const pointer = value => ({ toInt32: () => value, isNull: () => value === 0,
    equals: other => value === other.toInt32() });
  const state = { shift: true, active: 10, foreground: 10, event: 'missing' };
  const windows = {
    GetAsyncKeyState: () => { calls.push('shift'); return state.shift ? -32768 : 0; },
    GetActiveWindow: () => pointer(state.active),
    GetForegroundWindow: () => pointer(state.foreground),
    OpenEventW: (access, inherited, name) => {
      calls.push('open');
      assert.deepEqual([access, inherited, name], [0x100000, 0, 'permit']);
      return pointer(state.event === 'missing' ? 0 : 50);
    },
    WaitForSingleObject: (handle, timeout) => {
      calls.push('wait');
      assert.deepEqual([handle.toInt32(), timeout], [50, 0]);
      if (state.event === 'broken') throw new Error('fixture wait failed');
      return state.event === 'signaled' ? 0 : 0x102;
    },
    CloseHandle: handle => { assert.equal(handle.toInt32(), 50); calls.push('close'); },
  };
  const sandbox = {
    module: { exports: {} },
    Process: { getModuleByName: () => ({ getExportByName: name => windows[name] }) },
    NativeFunction: function (fn) { return fn; },
    Memory: { scanSync: address => { calls.push(`verify:${address}`); return address === mismatch ? [] : [address]; },
      allocUtf16String: name => name },
    Interceptor: {
      attach: (address, fn) => {
        if (address === failAttach) throw new Error('fixture attach failed');
        calls.push(`attach:${address}`);
        hooks.set(address, fn);
        return { detach: () => hooks.delete(address) };
      },
      flush: () => calls.push('flush'),
    },
    Script: { nextTick: callback => deferred.push(callback) },
    ptr: pointer,
    send: message => messages.push(message),
  };
  runInNewContext(source, sandbox);
  return { calls, hooks, messages, deferred, state,
    install: () => sandbox.module.exports.installMouseRecenter({ base: { add: rva => rva } }, 'permit'),
    visit: (address, rax = 1) => {
      const context = { rax: pointer(rax) };
      hooks.get(address).call({ context });
      return context.rax.toInt32();
    } };
}

const first = 0x320d36;
const second = 0x320f03;

test('both cursor sites qualify before mutation and a partial attachment rolls back', () => {
  const mismatch = game({ mismatch: second });
  assert.throws(mismatch.install, /unqualified.*320f03/);
  assert.equal(mismatch.hooks.size, 0);
  assert.deepEqual(mismatch.calls, [`verify:${first}`, `verify:${second}`]);
  const partial = game({ failAttach: second });
  assert.throws(partial.install, /fixture attach failed/);
  assert.equal(partial.hooks.size, 0);
  assert.deepEqual(partial.calls, [`verify:${first}`, `verify:${second}`, `attach:${first}`, 'flush']);
});

test('game recenter needs a foreground held Shift and a signaled live permit on every visit', () => {
  const { install, visit, state, calls } = game();
  install();
  calls.length = 0;
  assert.equal(visit(first, 256), 256); // AL is zero, so CS3 already skips this move.
  assert.deepEqual(calls, []);
  state.shift = false;
  assert.equal(visit(first), 1);
  assert.deepEqual(calls, ['shift']);
  state.shift = true;
  state.foreground = 11;
  assert.equal(visit(first), 1);
  assert.deepEqual(calls, ['shift', 'shift']);
  state.foreground = 10;
  assert.equal(visit(first), 1); // Presenter IPC/owner gone.
  state.event = 'reset';
  assert.equal(visit(first), 1); // Page or geometry retired while held.
  state.event = 'signaled';
  assert.equal(visit(first), 0);
  assert.equal(visit(second), 0);
  assert.deepEqual(calls.slice(-6), ['wait', 'close', 'shift', 'open', 'wait', 'close']);
  state.event = 'missing';
  assert.equal(visit(second), 1);
});

test('runtime failure closes the borrowed handle, disarms both sites and reports optional failure', () => {
  const { install, visit, state, calls, hooks, deferred, messages } = game();
  install();
  state.event = 'broken';
  assert.equal(visit(first), 1);
  assert.equal(calls.at(-1), 'close');
  state.event = 'signaled';
  assert.equal(visit(second), 1);
  deferred.shift()();
  assert.equal(hooks.size, 0);
  assert.equal(messages[0].state, 'unavailable');
  assert.match(messages[0].reason, /fixture wait failed/);
});
