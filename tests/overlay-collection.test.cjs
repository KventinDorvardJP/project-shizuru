const assert = require('node:assert/strict');
const childProcess = require('node:child_process');
const { EventEmitter } = require('node:events');
const { join } = require('node:path');
const { test } = require('node:test');
const { OverlayState } = require('../overlay/state.cjs');
const { collectionSize, collectionOffset, collectionSettings, collectionEnvironment,
  finalizeCollection, PlacementRecorder } = require('../overlay/collection.cjs');

const empty = { total: 0, native: 0, english: 0, placement: 0 };
const counts = (total = 0) => ({ type: 'collection-counts', session: empty, pending: { ...empty, total }, gaps: 0 });
const view = { pid: 1, epoch: 1, epoch_ns: '10', revision: 1, State: 'windowed', Width: 1280, Height: 720 };
const session = { type: 'session-start', session_id: 'fixture', pid: 1 };
const page = { type: 'active-page', session_id: session.session_id, page_id: 1, state: 'pending', captured_ns: '11' };
const available = { type: 'translation-page', session_id: page.session_id, page_id: 1,
  state: 'available', text: 'Fixture English', output: 'official-en' };
const attempt = { type: 'subtitle-area', session_id: page.session_id, page_id: 1, viewport_epoch: 1,
  attempt: 1, area: null, source: 'windows-ocr', reason: 'no-reliable-area' };
const area = { left: 0, top: 720, right: 1920, bottom: 1080 };

function start(options = {}) {
  const state = new OverlayState({ collection: true, fullClient: true, subtitlePosition: 'auto',
    gameplay: true, ...options });
  state.backend(counts());
  state.backend(session);
  state.viewport(view);
  return state;
}

test('collection uses unique private launches, optional isolated logs and explicit subtitle mode', () => {
  const root = join(__dirname, '..');
  const values = { specimens: true };
  assert.equal(collectionSettings({}, root), null);
  assert.equal(collectionSettings({ ...values, game: 'rewrite' }, root), null);
  assert.equal(collectionSettings({ ...values, 'yomitan-settings': true }, root), null);
  const first = collectionSettings(values, root, {});
  assert.equal(first.logs, join(root, '.local', 'logs'));
  assert.equal(first.logMode, 'failed');
  const isolated = join(root, '.local', 'fixture');
  const second = collectionSettings({ ...values, log: 'full' }, root, { SHIZURU_COLLECTION_ROOT: isolated });
  assert.equal(second.logs, join(isolated, 'logs'));
  assert.equal(second.logMode, 'full');
  assert.match(second.launch, /^[a-f0-9]{32}$/);
  assert.notEqual(first.launch, second.launch);
  assert.throws(() => collectionSettings(values, root, { SHIZURU_COLLECTION_ROOT: 'relative' }), /absolute/);
  const path = join(second.logs, 'fixture.log');
  const env = collectionEnvironment(second, { path }, 'bottom');
  assert.equal(env.SHIZURU_COLLECTION_LAUNCH, second.launch);
  assert.equal(env.SHIZURU_COLLECTION_PID, String(process.pid));
  assert.equal(env.SHIZURU_COLLECTION_LOG, path);
  assert.equal(env.SHIZURU_SUBTITLE_POSITION, 'bottom');
  const missing = collectionEnvironment(first, {});
  assert.equal(missing.SHIZURU_SUBTITLE_POSITION, 'off');
  assert.equal(missing.SHIZURU_COLLECTION_LOG, '');
});

test('launch counts survive session changes and advisories affect only the HUD', () => {
  const state = start();
  assert.deepEqual(state.scene().collection.session, empty);
  assert.deepEqual(state.scene().collection.pending, empty);
  state.backend(page);
  state.backend(available);
  state.backend({ ...attempt, area });
  let last = state.scene();
  for (const [n, tier] of [[49, 'neutral'], [50, 'green'], [99, 'green'], [100, 'yellow'],
    [199, 'yellow'], [200, 'orange'], [1234, 'orange']]) {
    state.backend(counts(n));
    const next = state.scene();
    assert.equal(next.collection.tier, tier);
    assert.notEqual(next.collectionKey, last.collectionKey);
    assert.equal(next.overlayKey, last.overlayKey);
    assert.equal(next.subtitleKey, last.subtitleKey);
    assert.equal(next.subtitlePage, 1);
    last = next;
  }
  state.backend({ ...session, type: 'session-end' });
  assert.equal(state.scene(), null);
  state.backend({ ...session, session_id: 'second' });
  state.viewport({ ...view, revision: state.revision });
  assert.equal(state.scene().collection.pending.total, 1234);
  assert.equal(state.scene().subtitle, null);
  state.backend({ ...counts(), unavailable: true, gaps: 2 });
  assert.equal(state.scene().collection.gaps, 2);
  assert.ok(state.scene().collection.unavailable);
  assert.ok(state.scene(null, 0, { logInterrupted: true }).collection.logInterrupted);
});

test('only collisions move the panel, without covering the status or forcing a full-screen redraw', () => {
  for (const clientWidth of [1280, 1920]) {
    const panel = { ...collectionSize(clientWidth), clientWidth, clientHeight: clientWidth * 9 / 16, pixelHeight: 205 };
    const box = { x: clientWidth - 80, y: 50, width: 30, height: 30 };
    assert.equal(collectionOffset(panel), 0);
    assert.equal(collectionOffset(panel, { notice: true }), 34);
    assert.equal(collectionOffset(panel, { selection: { box: { ...box, x: 10 } } }), 0);
    assert.equal(collectionOffset(panel, { collectionPopup: { ...box, y: 300 } }), 0);
    assert.equal(collectionOffset(panel, { selection: { box } }), 74);
    assert.equal(collectionOffset(panel, { selection: { box }, collectionPopup: { ...box, y: 200 } }), 224);
    assert.equal(collectionOffset(panel, { status: true, collectionPopup: { ...box, height: panel.clientHeight - 350 } }), 0);
  }
});

test('archive handoff forwards diagnostics and propagates process and startup errors', async t => {
  const env = { SHIZURU_COLLECTION_LAUNCH: 'ab'.repeat(16) };
  const errors = [['exit', 1], ['error', new Error('python unavailable')]];
  t.mock.method(childProcess, 'spawn', (program, args, options) => {
    assert.equal(program, 'python.exe');
    assert.deepEqual(args, ['-m', 'shizuru.sen3_archive', 'finalize', env.SHIZURU_COLLECTION_LAUNCH]);
    assert.equal(options.env, env);
    assert.deepEqual(options.stdio, ['ignore', 'inherit', 'inherit']);
    const child = new EventEmitter();
    queueMicrotask(() => child.emit(...errors.shift()));
    return child;
  });
  await assert.rejects(finalizeCollection('python.exe', __dirname, env), /exited with code 1/);
  await assert.rejects(finalizeCollection('python.exe', __dirname, env), /python unavailable/);
});

test('collection keeps the notice transient in both modes and leaves collector-off unchanged', () => {
  for (const gameplay of [true, false]) {
    const options = { gameplay, status: !gameplay, indices: !gameplay, boundaries: !gameplay };
    const collected = start(options);
    const normal = start({ ...options, collection: false });
    for (const state of [collected, normal]) {
      state.backend(page);
      state.backend({ ...page, state: 'unavailable' }, 20);
    }
    assert.ok(collected.scene(null, 100).notice);
    assert.equal(collected.scene(null, 100).collectionKey, collected.scene({ id: 3 }, 2521).collectionKey);
    assert.equal(Boolean(collected.scene(null, 100).status), !gameplay);
    assert.equal(collected.scene(null, 2521).notice, null);
    assert.ok(collected.scene(null, 2521).collection);
    assert.equal(normal.scene(null, 100).collection, undefined);
    assert.equal(Boolean(normal.scene(null, 100).notice), gameplay);
    if (gameplay) assert.equal(normal.scene(null, 2521), null);
    collected.viewport({ ...view, epoch: 2, State: 'background' });
    assert.equal(collected.scene(), null);
  }
});

test('placement correlates negative Auto evidence, superseding areas, renderer outcomes and retirement', () => {
  const state = start();
  const records = [];
  const recorder = new PlacementRecorder(event => records.push(event));
  const observe = scene => {
    recorder.observe(state, scene);
    return records.at(-1);
  };
  state.backend(page);
  assert.equal(observe(), undefined);
  state.backend(available);
  assert.equal(observe().reason, 'awaiting-area');
  state.backend({ ...attempt, session_id: 'stale' });
  state.backend({ ...attempt, page_id: 2 });
  state.backend({ ...attempt, viewport_epoch: 2 });
  observe();
  assert.equal(records.length, 1);
  state.backend({ ...attempt, reason: 'capture-failed' });
  assert.equal(observe().state, 'unknown');
  state.backend({ ...attempt, attempt: 2 });
  assert.equal(observe().state, 'unavailable');
  assert.equal(records.at(-1).reason, 'no-reliable-area');
  assert.equal(records.at(-1).eligible, true);
  state.backend({ ...attempt, attempt: 3, area, reason: 'localized' });
  assert.equal(observe().state, 'unknown');
  assert.ok(records.at(-1).area_available);
  const scene = { ...state.scene(), token: 10 };
  assert.equal(observe(scene).reason, 'awaiting-renderer');
  assert.equal(observe({ ...scene, frameError: 'timeout' }).state, 'unknown');
  assert.equal(observe({ ...scene, submitted: true }).state, 'unknown');
  assert.equal(observe({ ...scene, subtitleDecision: { empty: true, edge: null } }).state, 'suppressed');
  const unsafe = { ...scene, subtitleDecision: { edge: null }, subtitleBounds: { top: null, bottom: null } };
  assert.equal(observe(unsafe).reason, 'no-safe-edge');
  const safe = { ...scene, token: 11, subtitleDecision: { edge: 'top' } };
  assert.equal(observe(safe).reason, 'awaiting-bitmap');
  const submitted = { ...safe, submitted: true };
  assert.equal(observe(submitted).state, 'submitted');
  const evidenceArea = { ...scene.subtitle.area, top: scene.subtitle.area.top - 1 };
  assert.equal(observe({ ...submitted, evidenceArea }).reason, 'bitmap-reused');
  state.backend({ ...page, page_id: 2 });
  assert.equal(observe().reason, 'page-replaced');
  state.backend({ ...available, page_id: 2 });
  observe();
  state.backend({ ...page, page_id: 2, state: 'invalidated' });
  assert.equal(observe().reason, 'page-invalidated');
  assert.ok(records.every(event => event.session_id === session.session_id && event.elapsed_ms >= 0 &&
    !('text' in event) && Buffer.byteLength(JSON.stringify(event)) < 2048));
  assert.deepEqual(records.filter(event => event.state === 'cleared').map(event => event.page_id), [1, 2]);
});

test('no reliable area with control-only English is intentional suppression', () => {
  const state = start();
  state.backend(page);
  state.backend({ ...available, text: '#E_0#M_0#B[7]#100W' });
  state.backend(attempt);
  const records = [];
  new PlacementRecorder(event => records.push(event)).observe(state, null);
  assert.equal(records[0].reason, 'empty-projection');
  assert.equal(records[0].eligible, false);
});

test('manual placement, foreground suppression and shutdown are independent of collection totals', () => {
  const state = start({ subtitlePosition: 'bottom' });
  const records = [];
  const recorder = new PlacementRecorder(event => records.push(event));
  state.backend(page);
  state.backend(available);
  const scene = { ...state.scene(), token: 1, subtitleDecision: { edge: 'bottom' }, submitted: true };
  recorder.observe(state, scene);
  state.backend(counts(99));
  recorder.observe(state, scene);
  assert.equal(records.length, 1);
  assert.equal(records.at(-1).state, 'submitted');
  assert.equal(records.at(-1).edge, 'bottom');
  state.backend({ type: 'quest', state: 'pending', session_id: session.session_id, occurrence_id: 1,
    dismissal_bound: true, surface: 'notebook', block_count: 0, captured_ns: '12' });
  recorder.observe(state, null);
  assert.equal(records.at(-1).reason, 'quest-priority');
  state.viewport({ ...view, epoch: 2, epoch_ns: '15', State: 'background' });
  recorder.observe(state, null);
  assert.equal(records.at(-1).state, 'suppressed');
  assert.equal(records.at(-1).eligible, false);
  recorder.clear('shutdown');
  assert.equal(records.at(-1).state, 'cleared');
});
