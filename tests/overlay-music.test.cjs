const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const { mkdir, mkdtemp, rm, symlink, writeFile } = require('node:fs/promises');
const { tmpdir } = require('node:os');
const { join } = require('node:path');
const { test } = require('node:test');
const { MusicCards, musicOffset, musicSize, readCover } = require('../overlay/music.cjs');
const { OverlayState } = require('../overlay/state.cjs');

function stream() {
  const cards = new MusicCards();
  cards.reset('first');
  let sequence = 0;
  function send(ms, track, overrides = {}, delay = 0) {
    cards.observe({ session_id: 'first', sequence: ++sequence,
      state: track ? 'candidate' : 'unknown', observed_ms: ms, expires_ms: ms + 2500,
      track, title: '候補', album: '試験', ...overrides }, ms + delay, ms + delay + 100);
    return cards.card;
  }
  return { cards, send };
}

test('loops and streaming renewals never restart the 5 s display, even after an hour', () => {
  const { cards, send } = stream();
  const first = send(0, 'A');
  assert.equal(first.expires, 2500);
  for (let ms = 1000; ms <= 4000; ms += 1000) {
    assert.equal(send(ms, 'A', { variant: 'other' }), first);
    assert.equal(first.expires, ms + 2500);
  }
  assert.equal(cards.current(4999, 5099), first);
  assert.equal(cards.current(5000, 5100), null);
  for (let ms = 5000; ms <= 3600000; ms += 1000) assert.equal(send(ms, 'A'), null);
  assert.equal(send(3600100), null);
  assert.equal(send(3603100, 'A'), null);
  assert.ok(send(3603200, 'B'));
  assert.ok(send(3603300, 'A'));
});

test('invalidate immediately and debounce only short reacquisitions of the same identity', () => {
  for (const gap of [1511, 2273, 3000, 3500, 4000]) {
    const { send } = stream();
    assert.ok(send(0, 'A'));
    assert.equal(send(1000), null);
    assert.equal(send(2000), null);
    assert.equal(Boolean(send(1000 + gap, 'A')), gap > 3500);
  }
  const { send } = stream();
  assert.ok(send(1, 'A'));
  assert.equal(send(2, null, { state: 'stopped' }), null);
  assert.ok(send(3, 'A'));
  assert.equal(send(4, 'other', { title: null }), null);
  assert.ok(send(5, 'A'));
  assert.equal(send(6, 'C', { title: '  ' }), null);
  assert.equal(send(7, 'D', { title: 'x\ry' }), null);
});

test('stale sessions, older sequences, delayed evidence and both clocks', () => {
  const { send, cards } = stream();
  const first = send(10, 'A', {}, 1500);
  assert.equal(first.until, 5010);
  assert.equal(send(1600, null, { session_id: 'old', sequence: 1000 }), first);
  assert.equal(send(1700, null, { sequence: 1 }), first);
  assert.equal(cards.current(2509, 2609), first);
  assert.equal(cards.current(2510, 2609), null);
  assert.equal(send(2800, 'A'), null);
  assert.equal(send(3000, 'B', {}, 2500), null);
  assert.equal(send(5510, 'C', { expires_ms: null }), null);
  assert.equal(send(5520, 'D', { observed_ms: 6000 }), null);
  assert.ok(send(6000, 'E'));
  assert.equal(cards.current(3000, 8600), null);
  cards.reset('new');
  assert.equal(send(8000, 'A'), null);
  assert.ok(send(8100, 'E', { sequence: 1, session_id: 'new' }));
  cards.reset();
  assert.equal(cards.card, null);
  assert.equal(send(8200, 'G'), null);
});

test('read only bounded, named and approved private PNG or JPEG cache files', async t => {
  const root = await mkdtemp(join(tmpdir(), 'shizuru-card-'));
  t.after(() => rm(root, { recursive: true, force: true }));
  const dir = join(root, '.local', 'ost-art');
  const file = join(dir, 'release-1.img');
  const digest = data => createHash('sha256').update(data).digest('hex');
  const png = Buffer.from('89504e470d0a1a0a', 'hex');
  const jpg = Buffer.from('ffd8ff0011223344', 'hex');
  const read = (hash, options) => readCover(root, { cover: 'release-1', album: '試験', hashes: [hash], ...options });
  assert.equal(await read(digest(png)), null);
  await mkdir(dir, { recursive: true });
  for (const bytes of [png, jpg]) {
    await writeFile(file, bytes);
    assert.deepEqual(await read(digest(bytes)), bytes);
    for (const cover of ['../release-1', 'https://example.invalid/', 'C:release-1', 'A', null, 'con', 'release-1.img']) {
      assert.equal(await read(digest(bytes), { cover }), null);
    }
    for (const hashes of [[], null, [null], ['0'.repeat(64)], [digest(bytes), 'x']]) {
      assert.equal(await read(digest(bytes), { hashes }), null);
    }
    assert.equal(await read(digest(bytes), { album: null }), null);
  }
  for (const bytes of [Buffer.from('<svg></svg>'), Buffer.concat([png, Buffer.alloc(2 * 1024 * 1024)])]) {
    await writeFile(file, bytes);
    assert.equal(await read(digest(bytes)), null);
  }
  const redirected = join(root, 'redirected');
  await mkdir(join(redirected, '.local'), { recursive: true });
  await symlink(dir, join(redirected, '.local', 'ost-art'), 'junction');
  await writeFile(file, png);
  assert.equal(await readCover(redirected, { cover: 'release-1', album: '試験', hashes: [digest(png)] }), null);
});

test('the left corner yields to dialogue, OCR, subtitles, descriptions and unsafe clients', () => {
  const state = new OverlayState({ fullClient: true, gameplay: true, subtitlePosition: 'auto', lookup: true });
  const session_id = 'cards';
  const page = { type: 'active-page', session_id, page_id: 1 };
  state.backend({ type: 'session-start', session_id, pid: 3 });
  assert.equal(state.musicObstacles(), null);
  const view = { revision: 1, epoch: 3, pid: 3, epoch_ns: '100', State: 'windowed',
    Width: 1280, Height: 720, musicLayer: true };
  state.viewport(view);
  assert.deepEqual(state.musicObstacles(), []);
  state.backend({ ...page, state: 'pending', received_ns: '102' });
  assert.equal(state.musicObstacles(), null);
  const area = { left: 10, top: 10, right: 800, bottom: 400 };
  state.backend({ ...page, type: 'subtitle-area', attempt: 1, area, viewport_epoch: 3 });
  assert.equal(musicOffset(1280, state.musicObstacles()), null);
  state.backend({ ...page, state: 'sampled', dismissal_bound: true,
    cells: [{ char_index: 0, left: 10, right: 40, top: 50, bottom: 84 }] });
  const obstacles = state.musicObstacles();
  assert.equal(musicOffset(1280, obstacles), obstacles[0].bottom + 8);
  for (const width of [1280, 1920]) {
    const { width: w, height } = musicSize(width);
    const y = musicOffset(width, [{ left: 350, top: 60, bottom: 115 }]);
    assert.equal(y, 123);
    assert.ok(y + height < width * 9 / 16 * .38);
    assert.ok(w + 18 < width - 334);
    assert.equal(musicOffset(width, [{ left: 350, top: 60, bottom: 300 }]), null);
    assert.equal(musicOffset(width, [{ left: 600, top: 60, bottom: 300 }]), width === 1280 ? 12 : 18);
  }
  const book = { type: 'book', session_id, occurrence_id: 1, block_count: 1, dismissal_bound: true, captured_ns: '103' };
  state.backend({ ...book, state: 'pending' });
  assert.equal(state.musicObstacles(), null);
  state.backend({ ...book, state: 'invalidated' });
  assert.deepEqual(state.musicObstacles(), obstacles);
  state.viewport({ ...view, epoch: 4, State: 'background' });
  assert.equal(state.musicObstacles(), null);
  state.viewport({ ...view, epoch: 5, Width: 1600, Height: 900 });
  assert.equal(state.musicObstacles(), null);
});
