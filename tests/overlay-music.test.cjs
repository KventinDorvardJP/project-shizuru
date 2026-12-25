const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const { mkdir, mkdtemp, rm, symlink, writeFile } = require('node:fs/promises');
const { tmpdir } = require('node:os');
const { join } = require('node:path');
const { test } = require('node:test');
const { MusicCards, musicOffset, musicSize, readCover } = require('../overlay/music.cjs');
const { OverlayState } = require('../overlay/state.cjs');

function stream(options) {
  const cards = new MusicCards(options);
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

test('short leases preserve the first deadline and distinguish versions and returns', () => {
  const { cards, send } = stream({ distinctVariants: true });
  const candidate = (ms, variant, track = 'rewrite:BGM001') =>
    send(ms, track, { expires_ms: ms + 500, variant });
  const first = candidate(0, 'vocal');
  for (let ms = 250; ms < 5000; ms += 250) {
    assert.equal(candidate(ms, 'vocal'), first);
    assert.equal(first.until, 5000);
    assert.equal(first.expires, ms + 500);
  }
  assert.equal(cards.current(5000, 5100), null);
  assert.equal(candidate(5000, 'vocal'), null);
  const instrumental = candidate(5250, 'instrumental');
  assert.equal(instrumental.until, 10250);
  assert.equal(send(5500), null);
  assert.equal(candidate(5750, 'instrumental'), null);
  assert.ok(candidate(6000, 'vocal'));
  assert.ok(candidate(6250, 'vocal', 'rewrite:BGM002'));
  assert.ok(candidate(6500, 'vocal'));
  assert.equal(send(6750, 'rewrite:BGM999', { title: null }), null);
  assert.ok(candidate(7000, 'vocal'));
  assert.equal(cards.current(7500, 7600), null);
  assert.equal(candidate(7750, 'vocal'), null);
  assert.ok(candidate(11751, 'vocal'));
});

test('unmeasured or degenerate obstructions never grant clearance', () => {
  for (const width of [1280, 1600, 1920]) {
    for (const invalid of [{ left: NaN }, { right: Infinity }, { top: undefined }, { bottom: 30 }, { right: 22 }]) {
      assert.equal(musicOffset(width, [{ left: 22, right: 90, top: 30, bottom: 70, ...invalid }]), null);
    }
  }
  assert.equal(musicOffset(1440, []), null);
});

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

test('one Windows clock tick of forward skew cannot add display time or evidence', () => {
  const wall = 1_798_116_960_000;
  const clock = 45.375;
  for (const lead of [0, 1, 2, 15, 16]) {
    const { cards } = stream();
    cards.observe({ session_id: 'first', sequence: 1, state: 'candidate', track: 'A', title: '試験',
      observed_ms: wall + lead, expires_ms: wall + lead + 2500 }, wall, clock);
    const card = cards.card;
    assert.equal(card.until, wall + 5000);
    assert.equal(card.limit, clock + 5000);
    assert.equal(card.expires, wall + 2500);
    assert.equal(card.deadline, clock + 2500);
    assert.equal(cards.current(wall + 2499, clock + 2499), card);
    assert.equal(cards.current(wall + 2499, clock + 2500), null);
  }
  const { send, cards } = stream();
  assert.ok(send(1000, 'A', { observed_ms: 1016, expires_ms: 1017 }));
  assert.equal(cards.current(1001, 1100), null);
});

test('title and movie renewal bursts preserve the five-second limit across mixed clock offsets', () => {
  for (const [track, step] of [['title', 1000], ['movie', 250]]) {
    const { send, cards } = stream();
    const leads = [2, 0, 1, 16, -4, 2, 7];
    let first;
    for (let ms = 0; ms < 5000; ms += step) {
      const lead = leads[(ms / step) % leads.length];
      const card = send(ms, track, { observed_ms: ms + lead, expires_ms: ms + lead + 2500 });
      if (ms === 0) first = card;
      assert.equal(card, first);
      assert.equal(card.expires, ms + 2500 + Math.min(0, lead));
      assert.equal(card.until, 5000);
      assert.equal(card.limit, 5100);
    }
    assert.equal(cards.current(4999, 5099), first);
    assert.equal(send(5000, track, { observed_ms: 5002, expires_ms: 7502 }), null);
    assert.equal(send(5000 + step, track), null);
  }
});

test('clock tolerance never grants an expired, malformed, materially future or cleared renewal', () => {
  for (const invalid of [
    { observed_ms: 1017 }, { observed_ms: 1016, expires_ms: 1016 }, { observed_ms: 1016, expires_ms: 1015 },
    { observed_ms: -1 }, { observed_ms: 999, expires_ms: 1000 }, { observed_ms: 1000.5 },
    { expires_ms: '3500' }, { expires_ms: NaN }, { state: 'unknown', observed_ms: 1001 },
    { state: 'stopped', observed_ms: 1002 },
  ]) {
    const { send } = stream();
    assert.ok(send(0, 'A'));
    assert.equal(send(1000, 'A', invalid), null);
  }
  const { send } = stream();
  assert.ok(send(0, 'A'));
  assert.equal(send(2500, 'A', { observed_ms: 2501, expires_ms: 5001 }), null,
    'a slightly early renewal cannot revive expired evidence');
  assert.ok(send(6000, 'B'));
  assert.equal(send(6100, 'B', { observed_ms: 1000, expires_ms: 3500 }), null);
  assert.equal(send(6200, 'B'), null, 'stale evidence cannot manufacture a long gap');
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

function menuFixture() {
  const state = new OverlayState({ fullClient: true, status: true, indices: true, boundaries: true,
    collection: true, lookup: true, subtitlePosition: 'auto' });
  const page = { type: 'active-page', session_id: 'first', page_id: 1, visibility: 'unverified', cells: [] };
  const pending = { ...page, state: 'pending', captured_ns: '101', script_identity_status: 'execution-conflict' };
  const unavailable = { ...page, state: 'unavailable', position_revision: 1, position_source: 'native-qualified',
    dismissal_bound: false, visits: 0, detail: 'page uses controls outside the ordinary geometry path' };
  const view = { revision: 1, epoch: 2, pid: 3, epoch_ns: '100', State: 'fullscreen-window',
    Width: 1920, Height: 1080, Dpi: 96, musicLayer: true };
  state.backend({ type: 'session-start', session_id: page.session_id, pid: view.pid });
  state.viewport(view);
  return { state, view, pending, unavailable };
}

test('Backstory heading without a close event allows a new track and the title return, never the concealed card', () => {
  const { state, view, pending, unavailable } = menuFixture();
  const { send } = stream();
  const a = send(0, 'A');
  assert.equal(musicOffset(view.Width, state.musicObstacles()), 18);
  state.backend(pending);
  assert.equal(state.musicObstacles(), null);
  state.backend({ ...unavailable, music_menu_heading: true }, 100);
  assert.equal(state.musicObstacles({ reopening: true }), null);
  assert.equal(state.lookupPage(), null);
  const scene = state.scene(null, 110);
  assert.ok(scene.notice && scene.status && scene.indices && scene.boundaries);
  assert.deepEqual(scene.cells, []);
  assert.equal(send(500), null);
  const b = send(2000, 'B');
  assert.ok(b && b !== a);
  assert.equal(musicOffset(view.Width, state.musicObstacles()), 18);
  assert.equal(send(3000), null);
  const returning = send(4500, 'A');
  assert.ok(returning && returning !== a);
  assert.equal(musicOffset(view.Width, state.musicObstacles()), 18);
  state.backend({ ...pending, page_id: 2, captured_ns: '102' });
  const waiting = send(6000, 'B');
  assert.equal(state.musicObstacles(), null);
  state.backend({ ...unavailable, page_id: 2, music_menu_heading: true });
  assert.deepEqual(state.musicObstacles({ reopening: waiting.submitted }), []);
  state.viewport({ ...view, epoch: 3, epoch_ns: '200', State: 'background' });
  assert.equal(state.musicObstacles(), null);
  state.viewport({ ...view, epoch: 4, epoch_ns: '300' });
  assert.equal(state.pagePresentation(), 'waiting for a fresh page');
  assert.equal(state.musicObstacles({ reopening: true }), null);
  assert.deepEqual(state.musicObstacles(), []);
  state.backend({ ...pending, page_id: 3, captured_ns: '301' });
  assert.equal(state.musicObstacles(), null);
  state.backend({ ...unavailable, page_id: 3 });
  assert.equal(state.musicObstacles(), null, 'ordinary unsupported dialogue carries no hint');
});

test('an unbound or unsupported result alone never proves a heading', () => {
  for (const change of [
    { music_menu_heading: undefined }, { music_menu_heading: 'true' }, { dismissal_bound: true },
    { visits: 1 }, { cells: [{}] }, { position_revision: 2 }, { position_source: 'ocr', viewport_epoch: 2 },
  ]) {
    const { state, pending, unavailable } = menuFixture();
    state.backend({ ...pending, music_menu_heading: true });
    assert.equal(state.musicObstacles(), null);
    state.backend({ ...unavailable, music_menu_heading: true, ...change });
    assert.equal(state.musicObstacles(), null);
  }
});

test('the heading exception yields to active reading, subtitle measurement and fresh native positions', () => {
  const { state, pending, unavailable } = menuFixture();
  state.backend(pending);
  state.backend({ ...unavailable, music_menu_heading: true });
  const voice = { type: 'active-voice', session_id: 'first', occurrence_id: 1, captured_ns: '102' };
  state.backend({ ...voice, state: 'pending' });
  assert.equal(state.musicObstacles(), null);
  state.backend({ ...voice, state: 'invalidated' });
  assert.deepEqual(state.musicObstacles(), []);
  state.backend({ type: 'translation-page', session_id: 'first', page_id: 1,
    output: 'official-en', state: 'available', text: 'Test' });
  assert.equal(state.musicObstacles(), null);
  const area = { left: 20, top: 20, right: 900, bottom: 480 };
  state.backend({ type: 'subtitle-area', session_id: 'first', page_id: 1, viewport_epoch: 2, attempt: 1, area });
  assert.deepEqual(state.musicObstacles(), [area]);
  assert.equal(musicOffset(1920, state.musicObstacles()), null);
  state.backend({ ...unavailable, state: 'sampled', position_revision: 2, dismissal_bound: true,
    cells: [{ char_index: 0, left: 150, right: 190, top: 350, bottom: 390 }] });
  assert.equal(state.musicObstacles()[0].top, 270);
});
