const assert = require('node:assert/strict');
const { test } = require('node:test');
const { parseOptions } = require('../overlay/options.cjs');
const { RewriteState, RewriteLookup } = require('../overlay/rewrite.cjs');
const { popupRect } = require('../overlay/lookup-state.cjs');
const { viewportStatus } = require('../overlay/state.cjs');
const { MusicCards, musicOffset, musicSize } = require('../overlay/music.cjs');

const session = { type: 'session-start', game: 'rewrite', session_id: 'a'.repeat(32), pid: 17 };
const view = { pid: 17, revision: 1, epoch: 7, State: 'windowed', Width: 1280, Height: 720,
  X: 50, Y: 21, Dpi: 120, hwnd: '123', rewriteInput: true };
const rewriteClient = { width: 1280, height: 720, awareness: 0, monitorDpi: 120 };
const scaledView = { ...view, X: -1700, Y: 37, Width: 1600, Height: 900, Dpi: 96, rewriteClient };
const text = '「青空と海」';
const cells = Array.from(text, (_, index) => ({
  index, x: index < 3 ? 240 + 30 * index : 270 + 30 * (index - 3),
  y: index < 3 ? 560 : 602, width: 30, height: 30,
}));
const scaledCells = [
  [1487, 700, 37, 38], [1524, 700, 38, 38], [1562, 700, 38, 38],
  [342, 753, 36, 37], [378, 753, 38, 37], [416, 753, 37, 37],
].map(([x, y, width, height], index) => ({ index, x, y, width, height }));
const pending = { type: 'active-page', session_id: session.session_id, page_id: 1, state: 'pending', at: 1000, viewport_epoch: 7 };
const renewed = { ...pending, state: 'renewed', at: 2100, position_revision: 1 };
const sampled = { ...renewed, state: 'sampled', at: 2000, dismissal_bound: true,
  position_source: 'native', cells, lookup_text: text };
const english = { type: 'translation-page', session_id: session.session_id, page_id: 1, viewport_epoch: 7,
  output: 'official-en', provider: 'rewrite-local', state: 'available', method: 'unique-voice',
  text: '#E[5]<Literal>\n#1PSecond line.', source: { storage_generation: 12 } };

function open({ gameplay = false, lookup = true, rewritePolicy, snapshot = view, fullClient = true } = {}) {
  const state = new RewriteState({ fullClient, gameplay, lookup, indices: !gameplay,
    boundaries: !gameplay, status: !gameplay, rewritePolicy });
  state.backend(session);
  state.viewport(snapshot);
  state.backend(pending, 1010, 10);
  return state;
}

function controls(state) {
  const lookup = new RewriteLookup();
  const sync = () => lookup.setPage(state.lookupPage(), state.map?.key);
  sync();
  const control = { lookup, sync, rect: null };
  control.input = (fields = {}) => {
    let steps = 0;
    lookup.route({ lookupInput: lookup.gate, lookupHold: 0, pointer: null, shift: true, keys: [],
      request: lookup.request, ...fields }, () => control.rect, event => { steps = lookup.input(event); });
    return steps;
  };
  return control;
}

test('music protects physical half-open Japanese and diagnostic bounds independently of English', () => {
  for (const [snapshot, x, y, size] of [[view, 240, 30, 30], [scaledView, 300, 38, 37]]) {
    const { Width } = snapshot;
    const capable = { ...snapshot, musicLayer: true, rewriteMusicAboveEnglish: true };
    const box = { left: x, right: x + size, top: y, bottom: y + size };
    for (const gameplay of [true, false]) {
      const state = open({ gameplay, snapshot: capable, rewritePolicy: 'strict' });
      assert.equal(state.musicObstacles(), null, 'pending page needs a map');
      state.backend({ ...sampled, lookup_text: '一', cells: [{ index: 0, x, y, width: size, height: size }] }, 2010, 1010);
      const obstacles = state.musicObstacles();
      assert.equal(obstacles.length, gameplay ? 1 : 2);
      assert.deepEqual(obstacles.at(-1), box);
      assert.equal(musicOffset(Width, obstacles), Math.max(y + size + 8, gameplay ? 0 : 70));
      state.viewport({ ...capable, X: -1500, Y: -200 });
      assert.deepEqual(state.musicObstacles(), obstacles);
      state.backend(english, 2020, 1020);
      const reserved = state.musicObstacles();
      if (!gameplay) assert.equal(reserved[0].bottom, 62);
      assert.ok(reserved.every(bounds => Object.values(bounds).every(Number.isFinite)));
      assert.deepEqual(reserved, obstacles);
      state.backend({ ...english, state: 'unavailable' }, 2030, 1030);
      assert.deepEqual(state.musicObstacles(), obstacles);
      assert.equal(state.musicObstacles({ reopening: true }), null);
      state.viewport({ ...capable, State: 'background', epoch: 8 });
      assert.equal(state.musicObstacles(), null);
    }
  }
});

test('music withholds unqualified clients, failed maps and older presenters', () => {
  for (const snapshot of [view, { ...view, musicLayer: false }, { ...scaledView, musicLayer: true, Dpi: 120 },
    { ...scaledView, musicLayer: true, rewriteClient: undefined }, { ...view, musicLayer: true, State: 'geometry-unavailable' }]) {
    const state = open({ snapshot });
    state.backend(sampled, 2010, 1010);
    assert.equal(state.musicObstacles(), null);
  }
  const state = open({ snapshot: { ...view, musicLayer: true } });
  state.backend({ ...sampled, cells: [{ ...cells[0], x: NaN }] }, 2010, 1010);
  assert.equal(state.musicObstacles(), null);
});

test('Rewrite+ preserves the qualified deadline through either measured ordering', () => {
  for (const snapshot of [view, scaledView]) {
    for (const beforePage of [true, false]) {
      const music = new MusicCards({ distinctVariants: true });
      music.reset(session.session_id);
      const state = new RewriteState({ fullClient: true, rewritePolicy: 'strict' });
      state.backend(session);
      state.viewport({ ...snapshot, musicLayer: true, rewriteMusicAboveEnglish: true });
      const observe = at => music.observe({ session_id: session.session_id, sequence: at, observed_ms: at,
        expires_ms: at + 500, state: 'candidate', track: 'test', title: 'Test' }, at, at);
      if (!beforePage) state.backend({ ...pending, at: 0 }, 0, 0);
      observe(0);
      const original = music.current(61, 61);
      assert.ok(state.bindMusicPage(original));
      if (beforePage) {
        assert.ok(state.musicObstacles());
        original.submitted = true;
        for (let at = 250; at <= 750; at += 250) observe(at);
        state.backend({ ...pending, at: 823 }, 823, 823);
      }
      assert.ok(state.bindMusicPage(original));
      assert.equal(state.musicObstacles(), null);
      const sample = beforePage ? 2345 : 2347;
      for (let at = beforePage ? 1000 : 250; at < sample; at += 250) observe(at);
      state.backend({ ...sampled, at: sample, cells: snapshot === view ? cells : scaledCells }, sample, sample);
      assert.ok(state.bindMusicPage(original));
      assert.equal(music.current(sample, sample), original);
      assert.equal(original.until - sample, beforePage ? 2655 : 2653);
      const position = () => musicOffset(snapshot.Width, state.musicObstacles());
      assert.equal(position(), snapshot === view ? 12 : 18);
      original.submitted = true;
      for (let at = 2500; at < 5000; at += 250) {
        observe(at);
        state.backend({ ...renewed, at }, at, at);
        if (!beforePage && at === 3000) {
          const arrival = sample + 783;
          state.backend(english, arrival, arrival);
          assert.ok(state.scene().subtitle);
          assert.equal(position(), snapshot === view ? 12 : 18);
          assert.equal(music.current(arrival, arrival), original);
        }
      }
      assert.equal(music.current(4999, 4999), original);
      assert.equal(music.current(5000, 5000), null);
    }
  }
});

test('a late English result neither ends a resumed card nor revives missing music evidence', () => {
  // Model a resume with 2.660 s left and a 794 ms lookup. The expired
  // branch loses its lease 139 ms before the English result.
  const resume = 2340, arrival = resume + 794, expiry = arrival - 139;
  for (const snapshot of [view, scaledView]) {
    for (const expired of [true, false]) {
      const state = new RewriteState({ fullClient: true, rewritePolicy: 'strict' });
      state.backend(session);
      state.viewport({ ...snapshot, musicLayer: true, rewriteMusicAboveEnglish: true });
      const music = new MusicCards();
      music.reset(session.session_id);
      const observe = at => music.observe({ session_id: session.session_id, sequence: at, observed_ms: at,
        expires_ms: at + 500, state: 'candidate', track: 'test', title: 'Test' }, at, at);
      observe(0);
      const original = music.current(0, 0);
      original.submitted = true;
      state.backend({ ...pending, at: 100 }, 100, 100);
      assert.ok(state.bindMusicPage(original));
      assert.equal(state.musicObstacles(), null);
      for (let at = 250; at < resume; at += 250) observe(at);
      state.backend({ ...sampled, at: resume, cells: snapshot === view ? cells : scaledCells }, resume, resume);
      assert.equal(music.current(resume, resume), original);
      assert.ok(state.bindMusicPage(original));
      const anchor = musicOffset(snapshot.Width, state.musicObstacles());
      observe(expiry - 500);
      for (let at = resume + 200; at < arrival; at += 200) {
        if (!expired) observe(at);
        state.backend({ ...renewed, at }, at, at);
      }
      const expected = expired ? null : original;
      assert.equal(music.current(expiry, expiry), expected);
      state.backend(english, arrival, arrival);
      assert.ok(state.scene().subtitle);
      assert.equal(music.current(arrival, arrival), expected);
      assert.equal(musicOffset(snapshot.Width, state.musicObstacles()), anchor);
      observe(expiry + 254);
      assert.equal(music.current(expiry + 254, expiry + 254), expected);
      assert.equal(original.until, 5000);
    }
  }
});

test('only a real Japanese obstruction can displace a gameplay card or exhaust available space', () => {
  for (const snapshot of [view, scaledView]) {
    const width = snapshot.Width;
    const inset = width === 1280 ? 12 : 18;
    const limit = snapshot.Height / 3 - musicSize(width).height;
    const place = (x, y) => {
      const state = open({ gameplay: true, rewritePolicy: 'strict',
        snapshot: { ...snapshot, musicLayer: true, rewriteMusicAboveEnglish: true } });
      state.backend({ ...sampled, lookup_text: '日', cells: [{ x, y, width: 30, height: 30, index: 0 }] }, 2010, 1010);
      const top = musicOffset(width, state.musicObstacles());
      state.backend({ ...english, text: 'Wrapped English. '.repeat(30) }, 2020, 1020);
      assert.ok(state.scene().subtitle);
      assert.equal(musicOffset(width, state.musicObstacles()), top);
      return top;
    };
    assert.equal(place(240, 30), 68);
    assert.equal(place(900, 30), inset);
    assert.equal(place(240, limit - 38), limit);
    assert.equal(place(240, limit - 37), null);
  }
});

test('a retired or replaced map cannot resume an earlier card', () => {
  for (const bad of [{ ...sampled, cells: [] }, { ...sampled, at: 1001 }, { ...pending, state: 'invalidated' },
    { ...pending, page_id: 2, at: 2000 }, sampled]) {
    const state = open();
    const card = { submitted: true };
    assert.ok(state.bindMusicPage(card));
    state.backend(bad, 2010, 1010);
    if (bad === sampled) assert.ok(state.expire(2300, 1300));
    assert.ok(!state.bindMusicPage(card));
    state.backend({ ...sampled, page_id: 2, at: 2400 }, 2410, 1410);
    assert.ok(!state.bindMusicPage(card));
  }
});

test('the Rewrite+ launcher selects normal pointer lookup and excludes CS3-only modes', () => {
  const base = ['--game', 'rewrite', '--full-client', '--yomitan'];
  for (const mode of ['--gameplay', '--indices']) {
    const options = parseOptions([...base, mode, '--log']);
    assert.equal(options.game, 'rewrite');
    assert.equal(options.log, 'full');
    assert.equal(options['mouse-lookup'], undefined);
    assert.equal(options['rewrite-policy'], undefined);
  }
  for (const extra of [['--mouse-lookup'], ['--test-target', 'p-prefix'], ['--specimens'], ['--ocr'],
    ['--hybrid-ocr'], ['--official-english', '--official-index', 'index'],
    ['--official-english', '--subtitle-position', 'bottom'], ['--shadow-native']]) {
    assert.throws(() => parseOptions([...base, '--indices', ...extra]), /CS3/);
  }
  assert.throws(() => parseOptions(base), /indices/);
  assert.throws(() => parseOptions(['--game=rewrite', '--indices', '--full-client']), /yomitan/);
  assert.throws(() => parseOptions(['--game=other']), /sen3/);
  assert.equal(parseOptions(['--full-client', '--yomitan', '--indices']).game, undefined);
});

test('Rewrite+ English can run alone or with lookup and defaults to strict only when enabled', () => {
  const flags = ['--game', 'rewrite', '--full-client', '--official-english'];
  for (const mode of ['--indices', '--gameplay']) {
    for (const lookup of [[], ['--yomitan']]) {
      const args = [...flags, mode, ...lookup];
      assert.equal(parseOptions(args)['rewrite-policy'], 'strict');
      assert.equal(parseOptions([...args, '--rewrite-policy=strict'])['rewrite-policy'], 'strict');
      assert.equal(parseOptions([...args, '--rewrite-policy', 'record-candidate'])['rewrite-policy'], 'record-candidate');
    }
  }
  for (const args of [
    ['--game', 'rewrite', '--full-client', '--yomitan', '--gameplay', '--rewrite-policy', 'strict'],
    ['--full-client', '--official-english', '--rewrite-policy', 'record-candidate'],
    [...flags, '--indices', '--rewrite-policy', 'anything'],
    [...flags, '--indices', '--rewrite-policy=strict', '--rewrite-policy', 'record-candidate'],
  ]) assert.throws(() => parseOptions(args), /rewrite-policy/);
});

test('subtitle-only scenes retain exact literals and uncertainty cues, with method labels in the debug panel', () => {
  for (const [method, label, uncertain = false, rewritePolicy = 'strict'] of [
    ['exact-structure', /EXACT STRUCTURE/], ['unique-voice', /UNIQUE VOICE/],
    ['anchored-structure', /INFERRED POSITION .*PAGE UNVERIFIED/, true],
    ['record-only', /RECORD ONLY .*PAGE UNVERIFIED/, true, 'record-candidate'],
    ['narration-candidate', /NARRATION — PAGE UNVERIFIED/, true, 'record-candidate'],
    ['voiced-candidate', /VOICED CANDIDATE — PAGE UNVERIFIED/, true, 'record-candidate'],
  ]) {
    const state = open({ gameplay: true, lookup: false, rewritePolicy });
    state.backend({ ...sampled, lookup_text: undefined }, 2010, 1010);
    assert.equal(state.scene(), null);
    state.backend({ ...english, method }, 2030, 1030);
    const shown = state.scene();
    assert.equal(shown.overlayKey, null);
    assert.deepEqual(shown.subtitle, { text: english.text, position: 'top', rewrite: true, uncertain });
    const debug = open({ lookup: false, rewritePolicy });
    debug.backend({ ...sampled, lookup_text: undefined }, 2010, 1010);
    debug.backend({ ...english, method }, 2030, 1030);
    assert.deepEqual(debug.scene().subtitle, shown.subtitle);
    assert.match(debug.scene().status[2], label);
    assert.equal(state.lookupPage(), null);
    state.backend(renewed, 2110, 1110);
    assert.deepEqual(state.scene(), shown);
    assert.equal(state.expire(2400, 1400), true);
    state.backend(english, 2410, 1410);
    assert.equal(state.scene(), null);
  }
});

test('official output requires matching scope, attachment, map, epoch, policy and generation', () => {
  const disabled = open();
  disabled.backend(sampled, 2000, 1000);
  disabled.backend(english, 2010, 1010);
  assert.equal(disabled.scene().subtitle, null);
  const state = open({ rewritePolicy: 'strict' });
  state.backend(english, 1900, 900);
  assert.equal(state.official, null);
  state.backend(sampled, 2000, 1000);
  for (const change of [{ session_id: 'b'.repeat(32) }, { page_id: 2 }, { viewport_epoch: 8 },
    { output: 'other' }, { provider: 'cs3-local' }, { method: 'record-only' },
    { method: 'narration-candidate' }, { method: 'voiced-candidate' }, { method: 'other' },
    { source: null }, { source: { storage_generation: 0 } }, { text: ' ' }]) {
    state.backend({ ...english, ...change }, 2010, 1010);
    assert.equal(state.scene().subtitle, null);
    assert.ok(state.lookupPage());
  }
  const { input, lookup, sync } = controls(state);
  input({ pointer: [273, 604] });
  const selected = lookup.selection();
  lookup.setPopup(selected.id, true);
  const before = state.scene(selected).overlayKey;
  state.backend(english, 2020, 1020);
  const shown = state.scene(selected);
  assert.equal(shown.overlayKey, before);
  assert.equal(shown.subtitle.text, english.text);
  state.backend(renewed, 2100, 1100);
  assert.deepEqual(state.scene(selected), shown);
  state.backend({ ...english, state: 'unavailable', reason: 'storage-changed' }, 2110, 1110);
  state.backend(english, 2120, 1120); // Delayed duplicate cannot restore withdrawn text.
  assert.equal(state.scene(selected).subtitle, null);
  assert.equal(state.scene(selected).overlayKey, before);
  assert.equal(sync(), false);
  assert.ok(lookup.popup);
  assert.deepEqual(lookup.selection(), selected);
  input({ shift: false, lookupHold: 1 });
  assert.match(state.scene().status.at(-1), /English unavailable/);
});

test('the game cursor targets native body indices across an indented wrap only after reveal', t => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const state = open();
  assert.equal(state.lookupPage(), null);
  assert.deepEqual(state.scene().cells, []);
  assert.match(state.scene().status[0], /Page 1/);
  state.backend(sampled, 2010, 1010);
  assert.deepEqual(state.scene().cells, cells);
  assert.equal(state.scene().statusTop, true);
  const { lookup, input } = controls(state);
  input({ pointer: [300, 560] });
  assert.equal(lookup.selection().box.index, 2);
  assert.equal(lookup.pointerSelected, true);
  input({ pointer: [270, 602] });
  t.mock.timers.tick(50);
  const { box, text: source } = lookup.selection();
  assert.equal(lookup.pointerSelected, true);
  assert.deepEqual(box, cells[3]);
  assert.equal(source, text);
  assert.equal(Array.from(source).slice(box.index).join(''), 'と海」');
  input({ pointer: [301, 562] });
  t.mock.timers.tick(50);
  assert.equal(lookup.selection().box.index, 2);
  input({ shift: false, lookupHold: 1 });
  assert.equal(lookup.selection(), null);
  input({ lookupHold: 1, pointer: [240, 602] }); // Wrap indentation has no cell.
  assert.equal(lookup.selection(), null);
  input({ lookupHold: 1, pointer: [240, 562] });
  assert.equal(lookup.selection().box.index, 0);
});

test('only Rewrite+ admits a confirmed 1600×900 window with coherent DPI and logical client measurements', () => {
  assert.equal(viewportStatus(scaledView, true), 'unsupported client size');
  for (const [change, reason] of [
    [{ rewriteClient: undefined }, /rebuild the native presenter/],
    [{ rewriteClient: null }, /measured 1280×720/],
    [{ rewriteClient: { ...rewriteClient, width: 1600, height: 900 } }, /measured 1280×720/],
    [{ rewriteClient: { ...rewriteClient, height: 719 } }, /measured 1280×720/],
    [{ rewriteClient: { ...rewriteClient, awareness: 2 } }, /requires DPI virtualization/],
    [{ rewriteClient: { ...rewriteClient, monitorDpi: 144 } }, /requires DPI virtualization/],
    [{ Dpi: 120 }, /requires DPI virtualization/],
    [{ State: 'fullscreen-window' }, /unsupported client size/],
    [{ State: 'rewrite-dpi-unavailable' }, /rewrite-dpi-unavailable/],
    [{ Width: 1280, Height: 720, rewriteClient: { ...rewriteClient, width: 1920 } }, /must match for 1:1/],
  ]) {
    const state = open({ snapshot: { ...scaledView, ...change } });
    assert.match(state.presentation(), reason);
    state.backend({ ...sampled, cells: scaledCells }, 2010, 1010);
    assert.equal(state.lookupPage(), null);
  }
  assert.equal(open({ snapshot: scaledView, fullClient: false }).presentation(), 'full-client viewport unconfirmed');
  const systemAware = { ...scaledView, rewriteClient: { ...rewriteClient, awareness: 1 } };
  assert.equal(open({ snapshot: systemAware }).presentation(), null);
  assert.equal(open({ snapshot: { ...view, Dpi: 96, rewriteClient } }).presentation(), null);
});

test('scaled debug cells and normal highlights use physical pixels with half-open row ends and unchanged suffixes', () => {
  for (const gameplay of [false, true]) {
    const state = open({ gameplay, snapshot: scaledView });
    state.backend({ ...sampled, cells: scaledCells }, 2010, 1010);
    const { lookup, input } = controls(state);
    let lookupHold = 0;
    for (const [pointer, expected] of [
      [[1487, 700], 0], [[1523, 737], 0], [[1524, 737], 1], [[1562, 737], 2],
      [[1599, 737], 2], [[1600, 737], null], [[1599, 738], null], [[341, 753], null],
      [[342, 753], 3], [[377, 789], 3], [[378, 789], 4], [[452, 789], 5], [[453, 789], null],
      [[342 + scaledView.X, 753 + scaledView.Y], null],
    ]) {
      input({ shift: false, lookupHold: ++lookupHold });
      input({ pointer, lookupHold });
      const selected = lookup.selection();
      assert.equal(selected?.box.index ?? null, expected);
      if (selected) {
        const shown = state.scene(selected);
        assert.equal(shown.width, 1600);
        assert.equal(shown.height, 900);
        assert.deepEqual(shown.cells, gameplay ? [] : scaledCells);
        assert.deepEqual(shown.selection.box, scaledCells[expected]);
        assert.equal(Array.from(selected.text).slice(expected).join(''), ['「青空と海」', '青空と海」', '空と海」',
          'と海」', '海」', '」'][expected]);
      }
    }
    state.backend({ ...english, method: 'record-only' }, 2020, 1020);
    assert.equal(state.official, null);
  }
});

test('a scaled display transition revokes popup, pending hover and English before a fresh eligible page', t => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const state = open({ snapshot: scaledView, rewritePolicy: 'record-candidate' });
  state.backend({ ...sampled, cells: scaledCells }, 2010, 1010);
  state.backend({ ...english, method: 'record-only' }, 2020, 1020);
  assert.deepEqual(state.scene().subtitle, { text: english.text, position: 'top', rewrite: true, uncertain: true });
  const control = controls(state);
  const { lookup, input, sync } = control;
  input({ pointer: [1599, 737] });
  const { gate, request } = lookup;
  control.rect = popupRect({ x: 1300.5, y: 200.5, width: 400, height: 250 }, scaledView);
  assert.deepEqual(control.rect, [1301, 201, 299, 249]);
  assert.equal(lookup.setPopup(request, true), true);
  assert.equal(input({ wheel: -120 }), 1);
  input({ pointer: [342, 753] });
  state.viewport({ ...view, epoch: 8 });
  assert.equal(sync(), true);
  t.mock.timers.tick(60);
  state.backend(renewed, 2110, 1110);
  state.backend(english, 2110, 1110);
  assert.equal(lookup.selection(), null);
  assert.equal(lookup.setPopup(request, true), false);
  assert.equal(state.scene().subtitle, null);
  assert.deepEqual(state.scene().cells, []);

  state.backend({ ...pending, page_id: 2, viewport_epoch: 8, at: 2120 }, 2120, 1120);
  state.viewport({ ...scaledView, epoch: 9 });
  state.backend({ ...sampled, page_id: 2, viewport_epoch: 8, at: 2130 }, 2130, 1130);
  assert.equal(state.lookupPage(), null);
  const fresh = { page_id: 3, viewport_epoch: 9, at: 2140 };
  state.backend({ ...pending, ...fresh }, 2140, 1140);
  state.backend({ ...sampled, ...fresh, cells: scaledCells }, 2140, 1140);
  state.backend({ ...english, ...fresh }, 2140, 1140);
  assert.deepEqual(state.scene().subtitle, { text: english.text, position: 'top', rewrite: true, uncertain: false });
  assert.equal(sync(), true);
  input({ lookupInput: gate, pointer: [342, 753] });
  assert.equal(lookup.selection(), null);
  input({ pointer: [342, 753] });
  assert.equal(lookup.selection().box.index, 3);
});

test('arrow events never select, step, interrupt a hover or scroll independently of the cursor', t => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const state = open();
  state.backend(sampled, 2000, 1000);
  const control = controls(state);
  const { lookup, input } = control;
  input({ keys: ['right'] });
  assert.equal(lookup.selection(), null);
  input({ pointer: [275, 570], keys: ['left'] });
  const selection = lookup.selection();
  assert.equal(selection.box.index, 1);
  control.rect = [275, 300, 400, 250];
  lookup.setPopup(selection.id, true);
  for (const key of ['left', 'right', 'up', 'down']) {
    assert.equal(input({ keys: [key] }), 0);
    assert.deepEqual(lookup.selection(), selection);
  }
  input({ pointer: [305, 570], keys: ['right'] });
  input({ keys: ['right'] });
  t.mock.timers.tick(50);
  assert.equal(lookup.selection().box.index, 2);
  assert.equal(lookup.request, selection.id + 1);
});

test('an unchanged renewal preserves the visible popup, request, scene, selection and input gate', () => {
  const state = open({ gameplay: true });
  state.backend(sampled, 2010, 1010);
  assert.equal(state.scene(), null);
  const { lookup, sync, input } = controls(state);
  input({ pointer: [272, 603] });
  const selection = lookup.selection();
  const before = state.scene(selection);
  assert.equal(before.status, null);
  assert.deepEqual(before.cells, []);
  assert.equal(lookup.setPopup(selection.id, true), true);
  const gate = lookup.gate;
  state.backend(renewed, 2150, 1150);
  state.viewport({ ...view, X: -1300 });
  assert.equal(sync(), false);
  assert.equal(lookup.popup, true);
  assert.equal(lookup.gate, gate);
  assert.deepEqual(state.scene(lookup.selection()), before);
  assert.equal(state.expire(2399, 1399), false);
  assert.equal(state.expire(2400, 1400), true);
  assert.equal(sync(), true);
  state.backend({ ...renewed, at: 2401 }, 2401, 1401);
  assert.equal(lookup.setPopup(selection.id, true), false);
  assert.equal(state.scene(), null);
});

test('transit and monotonic deadlines reject late work even when a renewal beats the expiry timer', () => {
  for (const [wall, tick] of [[2300, 1200], [2200, 1300]]) {
    const state = open();
    state.backend(sampled, 2250, 1250);
    assert.equal(state.map.expires, 2300);
    assert.equal(state.map.deadline, 1300);
    state.backend({ ...renewed, at: wall }, wall, tick);
    assert.equal(state.lookupPage(), null);
    assert.equal(state.page.reason, 'map expired');
  }
  const state = open();
  state.backend(sampled, 2300, 1300);
  state.backend({ ...sampled, at: 2301 }, 2302, 1302);
  assert.equal(state.lookupPage(), null);
});

test('only the matching native map can qualify and renew within the original admission limits', () => {
  for (const bad of [{ viewport_epoch: 8 }, { dismissal_bound: false }, { position_revision: 2 },
    { position_source: 'ocr' }, { lookup_indices: [0] }, { lookup_text: '短' }, { at: 3000 },
    { lookup_text: '𠮷空と海」' }, { cells: cells.slice(1) }, { cells: [null, ...cells.slice(1)] },
    { cells: [{ ...cells[0], x: -1 }, ...cells.slice(1)] },
    { cells: [{ ...cells[0], width: 31 }, ...cells.slice(1)] }]) {
    const state = open();
    state.backend({ ...sampled, ...bad }, 2020, 1020);
    assert.equal(state.lookupPage(), null);
    assert.deepEqual(state.scene().cells, []);
  }
  for (const bad of [{ viewport_epoch: 8 }, { position_revision: 2 }, { cells }, { lookup_text: '変更' }]) {
    const state = open();
    state.backend(sampled, 2010, 1010);
    state.backend({ ...renewed, ...bad }, 2110, 1110);
    assert.equal(state.lookupPage(), null);
  }
});

test('retirement, focus and replacement reject delayed maps, subtitles, inputs and popup replies after restart', () => {
  for (const retire of [
    state => state.backend({ ...pending, state: 'invalidated', reason: 'native invalidation' }, 2100, 1100),
    state => state.backend({ ...pending, page_id: 2, at: 2100 }, 2100, 1100),
    state => {
      state.viewport({ ...view, epoch: 8, State: 'background' });
      state.viewport({ ...view, epoch: 9 });
    },
    state => {
      state.backend({ ...session, type: 'session-end' });
      state.backend({ ...session, session_id: 'b' });
      state.viewport({ ...view, revision: state.revision });
    },
    state => state.end(),
  ]) {
    const state = open({ rewritePolicy: 'strict' });
    state.backend(sampled, 2010, 1010);
    state.backend(english, 2020, 1020);
    assert.ok(state.scene().subtitle);
    const { lookup, sync, input } = controls(state);
    input({ pointer: [250, 570] });
    const { gate, request } = lookup;
    retire(state);
    state.backend(renewed, 2130, 1130);
    state.backend(sampled, 2130, 1130);
    state.backend(english, 2130, 1130);
    assert.equal(state.official, null);
    sync();
    assert.equal(lookup.page, null);
    assert.equal(lookup.setPopup(request, true), false);
    if (!state.session) continue;
    const id = { page_id: 3, session_id: state.session.session_id, viewport_epoch: state.view.epoch };
    state.backend({ ...pending, ...id, at: 2140 }, 2140, 1140);
    state.backend({ ...sampled, ...id, at: 2150 }, 2150, 1150);
    sync();
    input({ lookupInput: gate, pointer: [250, 570] });
    assert.equal(lookup.selection(), null);
    input({ pointer: [250, 570] });
    assert.equal(lookup.selection().box.index, 0);
    assert.equal(lookup.setPopup(request, true), false);
  }
});

test('popup wins over cells and hover timers, with scrolling bound to the visible request', t => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const state = open();
  state.backend(sampled, 2000, 1000);
  const control = controls(state);
  const { input, lookup, sync } = control;
  input({ pointer: [272, 603] });
  const selection = lookup.selection();
  assert.equal(input({ wheel: -120 }), 0);
  input({ pointer: [272, 570] }); // The result appears over this point during hover.
  control.rect = popupRect({ x: 263.5, y: 336.5, width: 400.5, height: 250.5 }, view);
  assert.deepEqual(control.rect, [264, 337, 400, 250]);
  lookup.setPopup(selection.id, true);
  t.mock.timers.tick(100);
  for (const pointer of [[272, 594], [272, 588], [272, 570], [300, 550]]) {
    input({ pointer });
    t.mock.timers.tick(16);
  }
  t.mock.timers.tick(100);
  assert.equal(input({ wheel: 120 }), -1);
  assert.equal(input({ wheel: -120 }), 1);
  assert.equal(input({ wheel: 60 }), -0.5);
  assert.equal(input({ wheel: -120, request: 0 }), 0);
  assert.deepEqual(lookup.selection(), selection);
  input({ pointer: [252, 570] });
  t.mock.timers.tick(50);
  assert.equal(lookup.selection().box.index, 0);
  assert.equal(input({ wheel: -120, request: selection.id }), 0);
  assert.equal(lookup.setPopup(selection.id, true), false);
  input({ pointer: [305, 603] });
  input({ shift: false, lookupHold: 1 });
  t.mock.timers.tick(100);
  assert.equal(lookup.selection(), null);
  input({ pointer: [272, 603], lookupHold: 1 });
  input({ pointer: [305, 603], lookupHold: 1 });
  state.end();
  sync();
  t.mock.timers.tick(100);
  assert.equal(lookup.selection(), null);
});

test('missing dictionary keeps the map and revocable diagnostics without arming input', () => {
  const state = open({ lookup: false });
  state.backend({ ...sampled, lookup_text: undefined }, 2010, 1010);
  const { lookup, input, sync } = controls(state);
  assert.equal(state.lookupPage(), null);
  assert.equal(state.scene().mapped, true);
  assert.deepEqual(state.scene().cells, cells);
  assert.match(state.scene().status[1], /unavailable/);
  input({ pointer: [251, 570] });
  assert.equal(lookup.selection(), null);
  assert.equal(lookup.gate, 1);
  state.backend(renewed, 2110, 1110);
  assert.equal(sync(), false);
  state.backend({ ...pending, state: 'invalidated' }, 2120, 1120);
  assert.equal(sync(), true);
  assert.deepEqual(state.scene().cells, []);
});
