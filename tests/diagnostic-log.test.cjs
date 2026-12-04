const assert = require('node:assert/strict');
const fs = require('node:fs');
const { tmpdir } = require('node:os');
const { join } = require('node:path');
const { PassThrough } = require('node:stream');
const { once } = require('node:events');
const test = require('node:test');
const { DiagnosticLog, forwardStream } = require('../overlay/diagnostic-log.cjs');
const { parseOptions } = require('../overlay/options.cjs');

const now = () => new Date(2026, 11, 5, 9, 3, 2);
const page = (session_id, page_id, state, fields) => ({ type: 'active-page', session_id, page_id, state, ...fields });
const session = (type, session_id) => ({ type: `session-${type}`, session_id, pid: 18 });
const read = path => fs.readFileSync(path, 'utf8').trimEnd().split('\n').map(JSON.parse);

function directory(t) {
  const path = fs.mkdtempSync(join(tmpdir(), 'shizuru-log-test-'));
  t.after(() => fs.rmSync(path, { recursive: true, force: true }));
  return path;
}

test('parses opt-in logging with ordinary overlay switches and diagnoses invalid forms', () => {
  assert.equal(parseOptions([]).log, undefined);
  assert.deepEqual(parseOptions(['--full-client', '--indices', '--log']), {
    'full-client': true, indices: true, log: 'full',
  });
  assert.equal(parseOptions(['--log=failed']).log, 'failed');
  for (const args of [['--log=all'], ['--log='], ['--log', '--log=failed'], ['--log', 'failed']]) {
    assert.throws(() => parseOptions(args), /logging option|Unexpected argument/);
  }
});

test('both modes count the same occurrences and only retain final failures with correlated text', t => {
  const dir = directory(t);
  const text = '𠮷文\n次\n';
  const logs = ['full', 'failed'].map(mode => {
    const messages = [];
    const log = new DiagnosticLog(dir, mode, { git_head: 'unknown' }, message => messages.push(message), { now });
    assert.deepEqual(messages, [`Diagnostic log: ${log.path}`]);
    const send = event => log.backend(event);
    send(session('start', 'a'));
    send(page('a', 1, 'pending'));
    log.console('capture', 'stdout', text, true);
    send(page('a', 1, 'pending'));
    log.suppression('a', 1, 'unsupported client size');
    log.suppression('a', 1, 'unsupported client size');
    log.suppression('a', 1, 'background');
    send(page('a', 1, 'unavailable', { text, visits: 0 }));
    send(page('a', 1, 'sampled', { dismissal_bound: true }));
    send(page('a', 1, 'sampled', { dismissal_bound: false }));
    send(page('a', 1, 'invalidated', { reason: 'native-close' }));
    send(page('a', 1, 'invalidated'));
    send(page('a', 1, 'pending')); // A stale duplicate after retirement.
    send(page('a', 2, 'pending'));
    log.console('capture', 'stdout', text, true); // Same dialogue, different occurrence.
    const unavailable = { text, detail: 'page uses controls outside the ordinary geometry path',
      visits: 0, dismissal_bound: false };
    send(page('a', 2, 'unavailable', unavailable));
    log.console('backend', 'stderr', 'interleaved lifecycle message\n');
    send(page('a', 2, 'unavailable', unavailable));
    send(page('a', 3, 'pending'));
    send(page('a', 2, 'sampled')); // Late result cannot erase page 2's failure.
    send(page('a', 3, 'invalidated'));
    send(page('a', 4, 'pending'));
    send(session('end', 'a'));
    send(session('start', 'b')); // Same PID and page ID, new capture session.
    send(page('b', 1, 'pending'));
    send(page('a', 1, 'unavailable', unavailable));
    send(page('b', 1, 'sampled', { dismissal_bound: false }));
    send(page('b', 2, 'pending'));
    send(page('b', 2, 'sampled'));
    send(page('b', 3, 'pending'));
    send(page('b', 3, 'unavailable'));
    send(page('b', 4, 'pending'));
    log.finish(0);
    log.finish(0); // Close and summary are idempotent on the file.
    return read(log.path);
  });
  const [full, failed] = logs;
  assert.deepEqual(full.filter(row => row.source === 'capture').map(row => row.message), [text, text]);
  assert.ok(failed.some(row => row.source === 'backend'));
  assert.ok(!failed.some(row => row.source === 'capture'));
  const failures = failed.filter(row => row.type === 'geometry-failure')
    .map(({ timestamp, type, ...row }) => row);
  assert.deepEqual(failures, [
    { session_id: 'a', page_id: 2, outcome: 'unavailable', reason: 'unsupported-controls',
      detail: 'page uses controls outside the ordinary geometry path', text, visits: 0, dismissal_bound: false },
    { session_id: 'b', page_id: 3, outcome: 'unavailable', reason: 'unspecified',
      detail: null, text: null, visits: null, dismissal_bound: null },
  ]);
  const summary = failed.at(-1);
  assert.deepEqual(full.at(-1), summary);
  assert.deepEqual(
    [summary.observed, summary.sampled, summary.sampled_bound, summary.sampled_unbound,
      summary.sampled_binding_unknown, summary.failed, summary.retired_or_interrupted,
      summary.unresolved_at_shutdown, summary.conclusive],
    [8, 3, 1, 1, 1, 2, 2, 1, 5],
  );
  assert.equal(summary.suppressed_occurrences, 1);
  assert.deepEqual(summary.suppressed_by_reason, { 'unsupported client size': 1, background: 1 });
  assert.deepEqual(summary.failed_by_reason, { 'unsupported-controls': 1, unspecified: 1 });
  assert.match(summary.message, /Sampled 3\/8 observed and 3\/5 conclusive/);
});

test('exclusive paths preserve previous logs and zero-page shutdown writes a summary and closes the file', t => {
  const dir = directory(t);
  const make = () => new DiagnosticLog(dir, 'full', {}, () => {}, { now });
  const first = make();
  first.finish(0);
  const original = fs.readFileSync(first.path);
  const second = make();
  second.finish(0);
  assert.ok(first.path.endsWith('2026-12-05_09-03-02_full.log'));
  assert.ok(second.path.endsWith('2026-12-05_09-03-02_full_1.log'));
  assert.deepEqual(fs.readFileSync(first.path), original);
  assert.equal(read(second.path).at(-1).observed, 0);
  assert.equal(second.fd, undefined);
});

test('splitting UTF-8 across pipe chunks preserves exact terminal bytes and log text', async () => {
  const input = new PassThrough();
  const output = new PassThrough();
  const logged = [];
  const terminal = [];
  output.on('data', chunk => terminal.push(chunk));
  forwardStream(input, output, message => logged.push(message));
  const bytes = Buffer.from('𠮷文\r\n次\n');
  for (const byte of bytes) input.write(Buffer.from([byte]));
  input.end();
  await once(input, 'close');
  assert.deepEqual(Buffer.concat(terminal), bytes);
  assert.equal(logged.join(''), '𠮷文\r\n次\n');
});

test('creation and write errors are visible, short writes complete, and the file closes once', t => {
  const dir = directory(t);
  const messages = [];
  const report = message => messages.push(message);
  const missing = new DiagnosticLog(join(dir, '\u0000'), 'full', {}, report, { now });
  missing.finish(0);
  assert.match(messages.pop(), /Cannot create diagnostic log/);
  let broken = false;
  let closes = 0;
  const fileOps = {
    ...fs,
    writeSync(fd, buffer, offset, length) {
      if (broken) throw new Error('disk full');
      return fs.writeSync(fd, buffer, offset, Math.min(length, 3));
    },
    closeSync(fd) {
      closes++;
      fs.closeSync(fd);
    },
  };
  const log = new DiagnosticLog(dir, 'failed', {}, report, { now, fs: fileOps });
  assert.match(messages.shift(), /Diagnostic log: /);
  assert.equal(read(log.path)[0].type, 'log-start');
  broken = true;
  log.console('overlay', 'stderr', 'lifecycle\n');
  log.finish(0);
  assert.equal(messages.length, 1);
  assert.match(messages[0], /Diagnostic log write failed .*disk full/);
  assert.equal(closes, 1);
});
