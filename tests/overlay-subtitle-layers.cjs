const assert = require('node:assert/strict');
const { spawn } = require('node:child_process');
const { createHash, randomUUID } = require('node:crypto');
const { EventEmitter } = require('node:events');
const { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } = require('node:fs');
const { createServer } = require('node:net');
const { tmpdir } = require('node:os');
const { join } = require('node:path');
const { PassThrough } = require('node:stream');

if (!process.versions.electron) {
  const executable = require('../overlay/node_modules/electron');
  const profile = mkdtempSync(join(tmpdir(), 'shizuru-subtitle-test-'));
  const env = { ...process.env, ELECTRON_NO_ATTACH_CONSOLE: '1' };
  delete env.ELECTRON_RUN_AS_NODE;
  const child = spawn(executable, [__filename, profile, ...process.argv.slice(2)], { env, stdio: ['ignore', 'pipe', 'pipe'] });
  child.stdout.pipe(process.stdout);
  child.stderr.pipe(process.stderr);
  child.on('close', code => {
    const finalized = existsSync(join(profile, 'finalized'));
    rmSync(profile, { recursive: true, force: true, maxRetries: 4 });
    if (!code && (process.argv[2]?.startsWith('collection') || process.argv[2] === 'music')) assert.ok(finalized);
    process.exitCode = code ?? 1;
  });
} else {
  const { app } = require('electron/main');
  const fail = error => { console.error(error); app.exit(1); };
  process.on('uncaughtException', fail);
  process.on('unhandledRejection', fail);
  const { setTimeout: delay } = require('node:timers/promises');
  const pipe = `\\\\.\\pipe\\shizuru-subtitle-test-${randomUUID()}`;
  const profile = process.argv[2];
  const selector = process.argv[3] ?? 'p-prefix';
  const ost = process.argv.includes('--ost');
  const terminal = process.argv.includes('--ost-terminal');
  const musicTest = selector === 'music';
  const gameplay = selector.startsWith('collection-gameplay');
  const collection = selector.startsWith('collection') || musicTest;
  const collectionNoSubs = collection && selector.endsWith('-no-subs');
  const screenshots = collection && process.argv.includes('--screenshots');
  if (collection) process.env.SHIZURU_COLLECTION_ROOT = profile;
  const wheel = selector === 'wheel';
  const vm = selector === 'vm';
  const composition = selector === 'prefix-composition';
  const subtitleOnly = selector === 'rewrite-only';
  const noSubs = selector === 'rewrite-no-subs';
  const rewrite = selector === 'rewrite' || subtitleOnly || noSubs;
  const oldPresenter = rewrite && process.argv.includes('--old-presenter');
  const oldMusic = rewrite && process.argv.includes('--old-music');
  const rewriteCards = rewrite && ost && !oldPresenter && (!oldMusic || noSubs);
  const setPath = app.setPath.bind(app);
  app.setPath = (key, value) => setPath(key, key === 'userData' ? profile : value);

  function worker() {
    const child = Object.assign(new EventEmitter(), {
      pid: 123, exitCode: null, signalCode: null, stdin: new PassThrough(), stdout: new PassThrough(),
      stderr: new PassThrough(),
    });
    child.stdin.on('end', () => {
      if (collection && child === backend) child.send({ type: 'overlay-capture-stopped' });
      child.exitCode = 0;
      child.stdout.end();
      child.stderr.end();
      child.emit('exit', 0);
      child.emit('close', 0);
    });
    child.send = event => child.stdout.write(JSON.stringify(event) + '\n');
    return child;
  }

  const tracker = worker();
  const backend = worker();
  let backendEnv;
  let viewportWrites = 0;
  const events = new EventEmitter();
  const records = [];
  backend.stdin.on('data', bytes => {
    assert.ok(bytes.length <= 2048);
    const event = JSON.parse(bytes);
    if (event.type !== 'subtitle-placement') return viewportWrites++;
    assert.ok(collection);
    const record = { ...event, kind: 'placement' };
    records.push(record);
    events.emit('command', record);
  });
  let overlayPixels, subtitlePixels, panel, card = null;
  let frame;
  tracker.stdin.on('data', bytes => {
    if (!frame) {
      assert.equal(bytes.length, 16);
      const [kind, id, width, height] = [0, 4, 8, 12].map(offset => bytes.readInt32LE(offset));
      if (rewrite && !rewriteCards) assert.ok(kind < 16, 'unsupported presenter received music commands');
      frame = { kind, id, width, height };
      if ([2, 4, 8, 9, 10, 11, 12, 14, 17, 18].includes(kind)) return;
      if (kind === 0) overlayPixels = null;
      if (kind === 7) subtitlePixels = null;
      if (kind === 13) panel = null;
      if (kind === 16) card = null;
      if (kind === 15) {
        assert.equal(panel.id, id);
        panel.offset = width;
      }
    } else if (frame.kind === 17 && frame.token === undefined) {
      assert.equal(bytes.length, 24);
      frame.token = bytes.readInt32LE();
      frame.offset = bytes.readInt32LE(4);
      frame.until = Number(bytes.readBigInt64LE(8));
      frame.expires = Number(bytes.readBigInt64LE(16));
      return;
    } else if (frame.kind === 18) {
      assert.equal(bytes.length, 8);
      assert.equal(frame.width, card.token);
      assert.equal(frame.id, card.id);
      card.offset = frame.height;
      frame.expires = Number(bytes.readBigInt64LE());
    } else if (frame.kind === 14 && frame.offset === undefined) {
      assert.equal(bytes.length, 4);
      frame.offset = bytes.readInt32LE();
      return;
    } else if (frame.kind === 11) {
      assert.equal(bytes.length, 8);
      frame.expires = Number(bytes.readBigInt64LE());
    } else if (frame.kind === 10 && frame.hold === undefined) {
      assert.equal(bytes.length, 24);
      frame.hold = bytes.readInt32LE(0);
      frame.request = bytes.readInt32LE(4);
      frame.popupX = bytes.readInt32LE(8);
      frame.popupWidth = bytes.readInt32LE(16);
      return;
    } else if (frame.kind === 12 && frame.page_id === undefined) {
      assert.equal(bytes.length, 20);
      frame.page_id = bytes.readUInt32LE();
      frame.session_id = bytes.toString('hex', 4);
      return;
    } else if (frame.kind === 9 && frame.hold === undefined) {
      assert.equal(bytes.length, 4);
      frame.hold = bytes.readInt32LE(0);
      return;
    } else {
      const { width, height } = frame;
      assert.equal(bytes.length, width * height * 4);
      const pixel = (x, y) => bytes.readUInt32LE(4 * (y * width + x));
      if (frame.kind === 17) card = { ...frame, bytes };
      else if (frame.kind === 12) subtitlePixels = bytes;
      else if (collection) {
        if (frame.kind === 14) panel = { ...frame, bytes };
        else if (frame.kind === 8) subtitlePixels = bytes;
        else overlayPixels = bytes;
      }
      frame.pixels = frame.kind === 17 ? { marker: pixel(0, 0), body: pixel(width - 25, 25) }
        : frame.kind === 14 ? { hud: pixel(width - 25, 25) }
        : vm ? { boundary: pixel(1540, 703), guide: pixel(1494, 1019), status: pixel(10, 1070),
          corner: pixel(1491, 841), backing: pixel(1495, 845), english: pixel(1794, 1004), outside: pixel(1799, 1005),
          popup: pixel(1510, 530) }
        : collection ? { notice: pixel(width - 25, 25), status: pixel(10, height - 10),
        gutter: pixel(width - 25, 135), article: pixel(155, 80),
        popup: pixel(width - 30, 80), top: pixel(width / 2, Math.round(height * .065)) }
        : rewrite ? { top: pixel(width / 2, subtitleOnly ? 46 : 78), status: pixel(10, 10),
        cell: pixel(240, 560), scaledCell: pixel(300, 700), seam: pixel(338, 719) } :
        { top: pixel(960, 66), bottom: pixel(960, 960),
        first: pixel(739, 139), second: pixel(779, 139), lower: pixel(739, 219), later: pixel(779, 219),
        popup: pixel(540, 370), banner: pixel(820, 480) };
    }
    const complete = frame;
    frame = null;
    records.push(complete);
    events.emit('command', complete);
  });

  const waitFor = (kind, after = records.length, predicate = () => true) => {
    const match = event => event.kind === kind && predicate(event);
    const found = records.slice(after).find(match);
    if (found) return Promise.resolve(found);
    return new Promise(resolve => {
      const receive = event => {
        if (!match(event)) return;
        events.off('command', receive);
        resolve(event);
      };
      events.on('command', receive);
    });
  };
  const revision = 1;
  let epoch = 1;
  let page_id = 1;
  let hold = 0;
  let session_id = rewrite ? '0123456789abcdef'.repeat(2) : 'subtitle-fixture';
  const view = rewrite ? { pid: 123, revision, State: 'windowed', subtitleLayer: true, rewriteInput: true,
    rewriteSubtitles: true, musicLayer: !oldPresenter,
    ...(oldMusic ? { rewriteMusicPlacement: true } : oldPresenter ? {} : { rewriteMusicAboveEnglish: true }),
    hwnd: '100', X: 0, Y: 0, Width: 1280, Height: 720, Dpi: 96 }
    : { pid: 123, revision, State: 'fullscreen-window', subtitleLayer: true, collectionLayer: true, musicLayer: true,
    X: 0, Y: 0, Width: 1920, Height: 1080, Dpi: 96 };
  const bounds = (left, top) => ({ left, top, right: left + 40, bottom: top + 40 });
  const captureStart = composition ? 10 : 3;
  const presentation = composition
    ? { family: 'prefix-composition', entry: 'separator', prefix: '#E_8#M_2#B[7]#H[2]', capture_prefix: captureStart }
    : { family: 'P', entry: 'exact-start', value: '1' };
  const position = (position_revision, top, state = 'sampled', target = false) => backend.send({ type: 'active-page',
    session_id, page_id, state, position_revision, dismissal_bound: state === 'sampled', lookup_text: '日本',
    ...(target ? { position_source: 'native-qualified', presentation, voice_entry: composition ? 'separator' : undefined,
      lookup_indices: [captureStart, captureStart + 1] } : {}),
    cells: state === 'sampled' ? [740, 780].map((left, index) =>
      ({ char_index: index + (target ? captureStart : 0), ...bounds(left, top) })) : [] });
  const open = received_ns => backend.send({ type: 'active-page', session_id, page_id, state: 'pending', received_ns });
  const official = text => backend.send({ type: 'translation-page', session_id, page_id, output: 'official-en',
    state: 'available', text });
  const voice = (occurrence_id, state = 'pending') => backend.send({ type: 'active-voice', session_id,
    occurrence_id, state, captured_ns: '301' });
  const voiceResult = occurrence_id => backend.send({ type: 'translation-active-voice', session_id,
    occurrence_id, output: 'official-en', provider: 'cs3-active-voice', source: { record_index: 12 },
    state: 'available', text: '#3SCurrent line#252c' });
  const input = (gate, shift, keys, pointer) => tracker.send({ lookupInput: gate, epoch,
    lookupHold: hold, shift, keys, ...(pointer ? { pointer, pointerActive: true } : {}) });
  const hasSubtitle = event => event.pixels.top || event.pixels.bottom;
  const subtitleCommands = from => records.slice(from).filter(event => event.kind === 7 || event.kind === 8);
  let logPath;
  const logging = require('../overlay/diagnostic-log.cjs');
  logging.DiagnosticLog = class extends logging.DiagnosticLog {
    constructor(_directory, ...args) {
      if (collection) assert.equal(_directory, join(profile, 'logs'));
      super(collection ? _directory : profile, ...args);
      logPath = this.path;
    }
  };
  let lookupContents, panelContents, musicContents;
  const scrolls = [];
  const yomitan = require('../overlay/yomitan.cjs');
  const attachPopup = yomitan.attachPopup;
  let popupUrl;
  yomitan.loadYomitan = async () => {
    if (!wheel) return {};
    // Exercise the production popup observer and scroller with a local
    // extension. No dictionary, game, OS input or network access is involved.
    const directory = mkdtempSync(join(profile, 'fixture-'));
    writeFileSync(join(directory, 'manifest.json'), JSON.stringify({
      manifest_version: 3, name: 'Test popup', version: '1',
      web_accessible_resources: [{ resources: ['popup.html'], matches: ['file:///*'] }],
    }));
    writeFileSync(join(directory, 'popup.html'), `<!doctype html><body style="margin:0">
      <div id="content-scroll" style="height:80px;overflow:auto">
        <div id="dictionary-entries"><div style="height:176px;background:tan">Article</div></div>
      </div>
      <script src="entry.js"></script>`);
    writeFileSync(join(directory, 'entry.js'),
      "history.replaceState({state:{documentTitle:'Shizuru lookup '+location.search.slice(1)}}, '')");
    const session = require('electron/main').session.fromPartition('persist:fixture');
    const { url } = await session.extensions.loadExtension(directory, { allowFileAccess: true });
    popupUrl = new URL('popup.html', url).href;
    return { url, session };
  };
  yomitan.openSettings = async () => [{ title: 'Fixture dictionary' }];
  yomitan.attachPopup = (contents, runtime) => {
    lookupContents = contents;
    if (wheel) {
      const scroll = attachPopup(contents, runtime, console.error);
      return async (id, steps) => {
        const result = await scroll(id, steps);
        scrolls.push({ id, steps, ...result });
        events.emit('scrolled', scrolls.at(-1));
        return result;
      };
    }
    return async (id, steps) => { scrolls.push({ id, steps }); };
  };

  // Composite real premultiplied Electron frames in presenter z-order. The
  // native key-state gate is exercised separately in rewrite-presenter.cs.
  function saveFixture(directory, width, height, name, held = true) {
    if (!directory) return;
    const bitmap = Buffer.alloc(width * height * 4, Buffer.from([141, 125, 110, 255]));
    let counters;
    if (held) {
      counters = Buffer.alloc(bitmap.length);
      const stride = panel.width * 4;
      for (let y = 0; y < panel.height; y++) {
        panel.bytes.copy(counters, 4 * ((panel.offset + y + 1) * width - panel.width), y * stride, (y + 1) * stride);
      }
    }
    let notification;
    if (card) {
      notification = Buffer.alloc(bitmap.length);
      const stride = card.width * 4;
      const inset = width === 1280 ? 12 : 18;
      for (let y = 0; y < card.height; y++) {
        card.bytes.copy(notification, 4 * ((card.offset + y) * width + inset), y * stride, (y + 1) * stride);
      }
      const image = require('electron/main').nativeImage.createFromBitmap(card.bytes, { width: card.width, height: card.height });
      writeFileSync(join(directory, `${height}p-${name}-card.png`), image.toPNG());
    }
    for (const layer of [notification, counters, subtitlePixels, overlayPixels].filter(Boolean)) {
      assert.equal(layer.length, bitmap.length);
      for (let p = 0; p < bitmap.length; p += 4) {
        const rest = 1 - layer[p + 3] / 255;
        for (let i = p; i < p + 3; i++) bitmap[i] = Math.min(255, layer[i] + Math.round(rest * bitmap[i]));
      }
    }
    const image = require('electron/main').nativeImage.createFromBitmap(bitmap, { width, height });
    writeFileSync(join(directory, `${height}p-${name}.png`), image.toPNG());
  }

  let sequence = 0, coverReads = 0;
  const title = '星の見える丘で ～風に舞う花びら～';
  const album = '閃の軌跡III オリジナルサウンドトラック 上巻';
  const hashes = {};
  function track(key, fields = {}) {
    const observed_ms = Date.now();
    backend.send({ type: 'music', session_id, sequence: ++sequence, observed_ms, expires_ms: observed_ms + (rewrite ? 500 : 2500),
      state: key ? 'candidate' : 'unknown', track: key, title, album, cover: 'test', hashes: [hashes.test], ...fields });
    return observed_ms;
  }
  function installArt() {
    // Only this isolated fixture cache can supply bytes to the renderer.
    const dir = join(profile, '.local', 'ost-art');
    mkdirSync(dir, { recursive: true });
    const bytes = Buffer.alloc(128 * 128 * 4);
    for (let y = 0; y < 128; y++) for (let x = 0; x < 128; x++) {
      const color = Math.hypot(x - 74, y - 49) < 29 ? 0xffffde91
        : y > 112 - x * .33 ? 0xff1a4457 : y > 70 + x * .3 ? 0xff486675 : 0xff693f71 + y * 0x10100;
      bytes.writeUInt32LE(color, (y * 128 + x) * 4);
    }
    const image = require('electron/main').nativeImage.createFromBitmap(bytes, { width: 128, height: 128 });
    for (const [name, data] of Object.entries({ test: image.toPNG(), jpeg: image.toJPEG(95), damaged: image.toPNG().subarray(0, 16) })) {
      writeFileSync(join(dir, name + '.img'), data);
      hashes[name] = createHash('sha256').update(data).digest('hex');
    }
  }
  async function inspectCard({ expectedTitle = title, expectedAlbum = album, art = true } = {}) {
    const content = await musicContents.executeJavaScript(`(() => {
      const rect = element => element.getBoundingClientRect().toJSON();
      const fits = element => element.scrollHeight <= element.clientHeight + 1 && element.scrollWidth <= element.clientWidth + 1;
      return { text: title.textContent, album: album.textContent, image: rect(art), kind: document.querySelector('#kind').innerText,
        title: rect(title), labels: rect(labels), fits: fits(title) && fits(album), pointer: getComputedStyle(card).pointerEvents };
    })()`);
    assert.equal(content.text, expectedTitle);
    assert.equal(content.album, expectedAlbum);
    assert.match(content.kind, /Streaming candidate/);
    assert.equal(content.pointer, 'none');
    assert.equal(content.image.width, content.image.height);
    assert.equal(Boolean(content.image.width), art);
    assert.ok(content.fits && content.labels.top >= 4 && content.labels.bottom <= card.height - 4,
      JSON.stringify(content));
    assert.ok(art ? content.title.left > content.image.right : content.title.left <= 24);
  }

  async function exerciseCards(directory) {
    installArt();
    const start = records.length;
    const observed = track('one');
    if (!ost) {
      await delay(220);
      assert.equal(card, null);
      return;
    }
    const first = await waitFor(17, start);
    assert.equal(first.until, observed + 5000);
    assert.ok(first.until > first.expires && first.pixels.body && first.pixels.marker === 0);
    assert.equal(first.offset, 18);
    await inspectCard();
    saveFixture(directory, 1920, 1080, 'first', false);
    const renewed = records.length;
    track('one');
    const permit = await waitFor(18, renewed);
    assert.ok(permit.expires > first.expires);
    track(null, { session_id: 'other' });
    track(null, { sequence: 1 });
    assert.equal(records.slice(renewed).filter(row => row.kind === 17 || row.kind === 16).length, 0);
    track(null);
    await waitFor(16, renewed);
    const hidden = records.length;
    track('one');
    track('unknown-title', { title: null });
    track('obsolete', { expires_ms: Date.now() - 1 });
    await delay(180);
    assert.equal(records.slice(hidden).filter(row => row.kind === 17).length, 0);

    // Hold the first decode until a different text-only track is on screen.
    await musicContents.executeJavaScript(`
      window.decode = window.createImageBitmap;
      window.createImageBitmap = (...args) => new Promise(resolve => {
        window.finishDecode = () => resolve(window.decode(...args));
      }); void 0`);
    track('delayed');
    await musicContents.executeJavaScript(`new Promise(resolve => {
      const check = () => window.finishDecode ? resolve() : setTimeout(check, 10);
      check();
    })`);
    const next = records.length;
    track('uncertain', { title: '夕暮れの道', cover: null, album: null });
    await waitFor(17, next);
    await musicContents.executeJavaScript('window.createImageBitmap = window.decode; window.finishDecode(); void 0');
    await delay(200);
    await inspectCard({ expectedTitle: '夕暮れの道', expectedAlbum: '', art: false });
    assert.equal(records.slice(next).filter(row => row.kind === 17).length, 1);
    saveFixture(directory, 1920, 1080, 'title-only', false);
    for (const cover of ['missing', 'damaged']) {
      const fallback = records.length;
      track(cover, { cover, hashes: [hashes[cover] || hashes.test] });
      await waitFor(17, fallback);
      await inspectCard({ art: false });
    }
    saveFixture(directory, 1920, 1080, 'fallback', false);
    const last = records.length;
    track('short', { expires_ms: Date.now() + 850 });
    await waitFor(17, last);
    await waitFor(16);
    assert.equal(card, null);

    const resize = records.length;
    track('resize');
    const before = await waitFor(17, resize);
    tracker.send({ ...view, epoch: ++epoch, epoch_ns: '110', State: 'windowed', Width: 1280, Height: 720 });
    const after = await waitFor(17, resize, row => row.id === epoch);
    assert.equal(after.until, before.until);
    assert.equal(after.width, 400);
    const focus = records.length;
    tracker.send({ ...view, epoch: ++epoch, epoch_ns: '120', State: 'background' });
    await waitFor(16, focus);
    tracker.send({ ...view, epoch: ++epoch, epoch_ns: '130' });
    await waitFor(14, focus, row => row.id === epoch);
    track('resize');
    await delay(180);
    assert.equal(card, null);
    const detach = records.length;
    track('detach');
    await waitFor(17, detach);
    backend.send({ type: 'session-end', session_id });
    await waitFor(16, detach);
    assert.equal(card, null);
    // Start the rest of the fixture under a fresh attachment revision.
    view.revision += 2;
    backend.send({ type: 'session-start', session_id, pid: view.pid, game: 'sen3' });
    tracker.send({ ...view, epoch: ++epoch, epoch_ns: '140' });
    await waitFor(14, detach, row => row.id === epoch);
  }

  async function checkCollection() {
    let directory;
    if (screenshots) {
      const local = join(__dirname, '..', '.local');
      mkdirSync(local, { recursive: true });
      directory = musicTest ? join(local, 'i76', 'cards') : mkdtempSync(join(local, selector + '-'));
      mkdirSync(directory, { recursive: true });
      console.log('Synthetic collection screenshots', directory);
    }
    const inspect = () => panelContents.executeJavaScript(`(() => {
      const panel = document.getElementById('collection');
      const rect = element => element.getBoundingClientRect().toJSON();
      return { panel: rect(panel), table: rect(panel.querySelector('table')),
        rows: [...panel.querySelectorAll('tr')].map(row => [...row.cells].map(cell => cell.textContent)),
        warning: document.getElementById('collection-warning').innerText,
        scans: !panel.hasAttribute('data-gsm-yomitan-scan-disable'),
        pointer: getComputedStyle(panel).pointerEvents, tier: panel.dataset.tier };
    })()`);
    const selected = () => lookupContents.executeJavaScript(`({ request, query: lookupTarget.textContent,
      hidden: document.getElementById('collection').hidden })`);
    const commands = from => records.slice(from).map(record => record.kind);
    const zero = { total: 0, native: 0, english: 0, placement: 0 };
    const clean = { type: 'collection-counts', session: zero, pending: zero, gaps: 0 };
    backend.send(clean);
    await waitFor(14, 0, frame => frame.pixels.hud);
    assert.equal(panel.offset, 0);
    assert.ok(panel.height > 100 && panel.height < 320);
    assert.deepEqual((await inspect()).rows[1], ['Unique total', '0', '0']);
    saveFixture(directory, 1920, 1080, 'clean');
    if (musicTest) await exerciseCards(directory);
    const offline = records.length;
    backend.send({ ...clean, gaps: 1, unavailable: true });
    await waitFor(14, offline);
    const unavailable = await inspect();
    assert.deepEqual(unavailable.rows[1], ['Unique total', '—', '—']);
    assert.equal(unavailable.warning, 'Counts unavailable · 1 recording gap');
    saveFixture(directory, 1920, 1080, 'unavailable');
    const counts = { type: 'collection-counts', gaps: 2,
      session: { total: 1024, native: 1010, english: 33, placement: 14 },
      pending: { total: 4321, native: 3120, english: 1743, placement: 426 } };
    for (const [width, height] of [[1920, 1080], [1280, 720]]) {
      if (width === 1280) {
        const changed = records.length;
        tracker.send({ ...view, epoch: ++epoch, epoch_ns: '200', State: 'windowed', Width: width, Height: height });
        await waitFor(14, changed, frame => frame.width === 268 && frame.id === epoch);
        assert.ok(commands(changed).includes(13), 'retire the previous viewport panel');
        page_id++;
      }
      const start = records.length;
      open('301');
      if (!collectionNoSubs) {
        official('The river follows the old railway past the stone bridge. Take the path through the fields before sunset.');
        const attempt = { type: 'subtitle-area', session_id, page_id, viewport_epoch: epoch, source: 'windows-ocr' };
        backend.send({ ...attempt, attempt: 1, area: null, reason: 'no-reliable-area' });
        backend.send({ ...attempt, attempt: 2, reason: 'localized', area: { left: 0, top: 0, right: 1920, bottom: 1080 } });
        assert.ok((await waitFor('placement', start, event => event.reason === 'no-reliable-area')).eligible);
        assert.equal((await waitFor('placement', start, event => event.reason === 'no-safe-edge')).state, 'unavailable');
        assert.equal((await waitFor(8, start)).pixels.top, 0);
      }
      const recovered = records.length;
      position(1, 0, 'unavailable');
      position(2, 860);
      backend.send(counts);
      const gate = await waitFor(3, recovered, frame => frame.id > 0);
      const ordinary = await waitFor(2, recovered, frame => frame.pixels.notice);
      assert.equal(Boolean(ordinary.pixels.status), !gameplay);
      assert.equal(ordinary.pixels.gutter, 0, 'the counters are absent from the ordinary bitmap');
      assert.ok((await waitFor(14, recovered)).pixels.hud);
      assert.equal(panel.offset, 34);
      const status = await inspect();
      if (!collectionNoSubs) {
        const submitted = await waitFor('placement', recovered, event => event.state === 'submitted');
        assert.equal(submitted.edge, 'top');
        assert.equal(submitted.source, 'native-qualified');
        assert.equal(submitted.page_id, page_id);
        assert.ok((await waitFor(8, recovered)).pixels.top);
        assert.ok(width - panel.width + status.panel.left > submitted.bounds.top.right);
      } else assert.deepEqual(subtitleCommands(start), []);
      assert.equal(status.tier, 'orange');
      assert.deepEqual(status.rows, [['Failures', 'Session', 'Pending'], ['Unique total', '1024', '4321'],
        ['Native mapping', '1010', '3120'], ['English lookup', '33', '1743'], ['Subtitle placement', '14', '426']]);
      assert.equal(status.scans, false);
      assert.equal(status.pointer, 'none');
      assert.equal(status.warning, '2 recording gaps');
      assert.ok(status.table.right <= panel.width - 10 && status.panel.bottom <= panel.height + 1);
      if (musicTest && ost) {
        const before = records.length;
        const expectedTitle = width === 1920 ? 'Spiral of Erebos -Pre Opening Size-' : title;
        track('track-' + width, { title: expectedTitle, cover: 'jpeg', hashes: [hashes.jpeg] });
        await waitFor(17, before, row => row.id === epoch);
        await inspectCard({ expectedTitle });
        assert.ok(card.offset > (await waitFor('placement', recovered, row => row.state === 'submitted')).bounds.top.bottom);
        assert.ok(card.offset + card.height < height / 3);
        assert.ok(!commands(before).some(kind => [0, 2, 3, 7, 8, 13, 14, 'placement'].includes(kind)));
      }
      saveFixture(directory, width, height, 'notice');
      saveFixture(directory, width, height, 'released', false);
      await waitFor(15, recovered, frame => !frame.width); // Notice expires on its own.
      if (!gameplay) await waitFor(2, recovered, frame => !frame.pixels.notice);
      else assert.equal(overlayPixels, null);
      const kind = gameplay && width === 1920 ? 10 : 9;
      if (musicTest && ost) {
        const before = records.length;
        track('lookup-' + width);
        await waitFor(17, before);
      }
      const reading = records.length;
      input(gate.id, true, []);
      await waitFor(kind, reading);
      if (musicTest && ost) {
        assert.ok(commands(reading).includes(16));
        assert.equal(card, null);
      }
      for (const key of ['right', 'left', 'right', 'left']) {
        const change = records.length;
        if (kind === 10) input(gate.id, true, [], [key === 'right' ? 790 : 750, 870]);
        else input(gate.id, true, [key]);
        await waitFor(0, change); // The stale selection must be invalidated.
        await waitFor(kind, change);
        assert.equal((await selected()).query, key === 'right' ? '本' : '日本');
      }
      const releaseShift = async () => {
        const release = records.length;
        hold++;
        input(gate.id, false, []);
        await waitFor(0, release);
        if (!gameplay) await waitFor(2, release);
      };
      await releaseShift();
      const resume = records.length;
      input(gate.id, true, []);
      await waitFor(kind, resume);
      await lookupContents.executeJavaScript(`
        (() => {
          const frame = document.createElement('iframe');
          frame.className = 'yomitan-popup';
          Object.assign(frame.style, { position: 'fixed', left: '12px', top: '12px', width: 'min(20vw, 300px)',
            height: '96px', border: 'none', background: 'rgb(255, 238, 187)' });
          document.querySelector('iframe')?.remove();
          document.body.append(frame);
          const body = frame.contentDocument.body;
          Object.assign(body.style, { font: '16px Segoe UI', color: '#292122', padding: '4px 8px' });
          body.innerText = 'Dictionary fixture\\n日本  ·  にほん\\nJapan';
          window.dispatchEvent(new MessageEvent('message', { source: frame.contentWindow, origin: 'chrome-extension://fixture',
            data: { type: 'shizuru-yomitan-content', id: request, query: '日本', ready: true } }));
        })()`);
      await waitFor(kind, resume, frame => frame.pixels.article === 0xffffeebb);
      assert.ok(!commands(reading).some(kind => [7, 8, 13, 14, 15, 'placement'].includes(kind)),
        'nonintersecting selection, release and popup changes leave panel and subtitle untouched');
      const withPopup = await selected();
      assert.ok(withPopup.hidden);
      assert.equal(withPopup.query, '日本');
      const moved = records.length;
      await lookupContents.executeJavaScript(`Object.assign(document.querySelector('iframe').style,
        { left: 'auto', right: '12px' }); void 0`);
      await waitFor(kind, moved, frame => frame.pixels.popup === 0xffffeebb);
      await waitFor(15, moved, frame => frame.width === 102);
      assert.ok(panel.offset + status.panel.top > 108 && panel.offset + panel.height < height - 110);
      assert.ok(!commands(moved).some(kind => [13, 14].includes(kind)));
      saveFixture(directory, width, height, 'lookup');
      const changed = records.length;
      backend.send({ ...clean, pending: { ...zero, total: 50, native: 50 } });
      await waitFor(14, changed);
      const refreshed = await inspect();
      assert.equal(refreshed.tier, 'green');
      assert.equal(panel.offset, 102);
      assert.deepEqual(await selected(), withPopup);
      assert.ok(!commands(changed).some(kind => [0, 3, 7, 8, 13, 15, 'placement'].includes(kind)));
      const release = records.length;
      await releaseShift();
      await waitFor(15, release, frame => !frame.width);
      assert.ok(!commands(release).some(kind => [7, 8, 13, 14, 'placement'].includes(kind)));
    }
    if (musicTest && ost) {
      const before = records.length;
      track('shutdown');
      await waitFor(17, before);
    }
  }

  async function checkWheel() {
    const showPopup = id => lookupContents.executeJavaScript(`
      new Promise(resolve => {
        const popup = document.createElement('iframe');
        popup.className = 'yomitan-popup';
        Object.assign(popup.style, { position: 'fixed', left: '780px', top: '120px',
          width: '120px', height: '80px', border: 'none' });
        popup.onload = () => resolve();
        popup.src = ${JSON.stringify(popupUrl)} + '?${id}';
        document.querySelector('iframe')?.remove();
        document.body.append(popup);
      })`);
    const send = (gate, id, delta, fields) => tracker.send({ lookupInput: gate, epoch, lookupHold: hold,
      shift: true, keys: [], pointerActive: true, pointer: null, request: id, wheel: delta, ...fields });
    async function exercise(gate, pointer, expectedText) {
      const start = records.length;
      input(gate, true, [], pointer);
      const { request: id } = await waitFor(10, start, frame => frame.id === gate && !frame.popupWidth);
      assert.equal(await lookupContents.executeJavaScript('lookupTarget.textContent'), expectedText);
      await showPopup(id);
      await waitFor(10, start, frame => frame.request === id && frame.popupWidth === 120);
      const scroll = async (steps, before, after, key) => {
        const result = new Promise(resolve => events.once('scrolled', resolve));
        if (key) input(gate, true, [key]);
        else send(gate, id, -120 * steps);
        assert.deepEqual(await result, { id, steps, before, after, max: 96 });
      };
      // Scroll in place on the selected character, then throughout the client.
      await scroll(-1, 0, 0);
      await scroll(1, 0, 48);
      input(gate, true, [], [pointer[0] + 1, pointer[1]]);
      await scroll(1, 48, 96);
      input(gate, true, [], [750, 175]); // Gap.
      await scroll(1, 96, 96);
      input(gate, true, [], [1919, 1079]); // Clear pixel far from either target.
      await scroll(-1, 96, 48);
      input(gate, true, [], [800, 140]); // Another character underneath the popup.
      await delay(90);
      assert.equal(await lookupContents.executeJavaScript('request'), id);
      const moved = records.length;
      await lookupContents.executeJavaScript("popupFrame().style.left = '770px'");
      await waitFor(10, moved, frame => frame.request === id && frame.popupX === 770);
      await scroll(-1, 48, 0);
      await scroll(1, 0, 48, 'down');
      await scroll(-1, 48, 0, 'up');
      assert.equal(await lookupContents.executeJavaScript('request'), id);
      const count = scrolls.length;
      send(gate, id - 1, -120);
      send(gate, id, -120, { lookupHold: hold + 1 });
      send(gate, id, -120, { pointerActive: false });
      send(gate - 1, id, -120);
      const hide = records.length;
      await lookupContents.executeJavaScript("popupFrame().style.visibility = 'hidden'");
      await waitFor(0, hide);
      await waitFor(10, hide, frame => frame.request === id && !frame.popupWidth);
      send(gate, id, -120);
      await delay(80);
      assert.equal(scrolls.length, count);
      return id;
    }
    const start = records.length;
    open('101');
    position(1, 120);
    const gate = await waitFor(3, start, frame => frame.id > 0);
    const old = await exercise(gate.id, [750, 140], '日本');
    const released = records.length;
    hold++;
    input(gate.id, false, []);
    await waitFor(0, released);
    send(gate.id, old, -120, { lookupHold: hold - 1 });
    const grouped = records.length;
    const quest = fields => backend.send({ type: 'quest', session_id, occurrence_id: 1, surface: 'sheet',
      dismissal_bound: true, ...fields });
    quest({ state: 'pending', captured_ns: '102', block_count: 2 });
    for (const block_index of [0, 1]) {
      quest({ state: 'sampled', block_index, position_source: 'native-qualified', position_revision: 1,
        lookup_text: block_index ? '依頼' : '件名', cells: [740, 780].map((left, char_index) =>
          ({ char_index, ...bounds(left, block_index ? 200 : 120) })) });
    }
    const first = await waitFor(3, grouped, frame => frame.id > gate.id);
    const complete = await waitFor(3, grouped, frame => frame.id > first.id);
    const last = await exercise(complete.id, [750, 220], '依頼');
    const end = records.length;
    quest({ state: 'invalidated' });
    await waitFor(0, end);
    send(complete.id, last, -120);
    await showPopup(last);
    await delay(80);
    assert.equal(await lookupContents.executeJavaScript('request'), undefined);
    assert.equal(scrolls.length, 16);
    assert.ok(!records.slice(end).some(frame => frame.kind === 10));
    const logs = readFileSync(logPath, 'utf8').trim().split('\n').map(line => JSON.parse(line));
    const wheelLogs = logs.filter(row => row.type === 'mouse-lookup-scroll');
    assert.equal(wheelLogs.filter(row => row.request === old && row.page_id === 1).length, 6);
    assert.equal(wheelLogs.filter(row => row.request === last && row.surface === 'quest' && row.block_index === 1).length, 6);
  }

  async function checkRewriteCards() {
    // The native target can lag the provider at attachment.
    installArt();
    tracker.send({ ...view, State: 'no-target', Width: 0, Height: 0, epoch, epoch_ns: '99' });
    const first = records.length;
    const observed = track('rewrite:BGM001');
    await delay(noSubs ? 280 : 30);
    const last = noSubs ? track('rewrite:BGM001') : observed;
    tracker.send({ ...view, epoch: ++epoch, epoch_ns: '100' });
    if (!rewriteCards) return;
    const frame = await waitFor(17, first);
    assert.equal(frame.until, observed + 5000);
    assert.equal(frame.expires, last + 500);
    assert.deepEqual([frame.width, frame.height, frame.offset], [400, 108, noSubs || subtitleOnly ? 12 : 70]);
    await inspectCard();
    const next = records.length;
    track('rewrite:BGM001');
    assert.ok((await waitFor(18, next)).expires > frame.expires);
    track(null, { sequence: 1 });
    track(null, { session_id: 'obsolete' });
    assert.ok(card);
    track(null);
    await waitFor(16, next);
    const quiet = records.length;
    track('rewrite:BGM001');
    track('rewrite:BGM999', { title: null });
    await delay(100);
    assert.ok(!records.slice(quiet).some(row => row.kind === 17));

    // A stalled decode must leave a timely text card. Completing it later
    // must not replace that card, including on a same-track renewal.
    await musicContents.executeJavaScript(`
      window.decode = window.createImageBitmap;
      window.createImageBitmap = (...args) => new Promise(resolve => {
        window.finishDecode = () => resolve(window.decode(...args));
      }); void 0`);
    const delayed = records.length;
    track('rewrite:BGM002', { variant: 'vocal' });
    const renewal = setInterval(() => track('rewrite:BGM002', { variant: 'vocal' }), 200);
    try {
      await waitFor(17, delayed);
      await inspectCard({ art: false });
      await musicContents.executeJavaScript('window.createImageBitmap = window.decode; window.finishDecode(); void 0');
      await delay(100);
      await inspectCard({ art: false });
      assert.equal(records.slice(delayed).filter(row => row.kind === 17).length, 1);
    } finally {
      clearInterval(renewal);
    }
    const changed = records.length;
    track('rewrite:BGM002', { variant: 'instrumental', album: null, cover: null });
    await waitFor(17, changed);
    await inspectCard({ art: false, expectedAlbum: '' });
    const lost = records.length;
    tracker.send({ ...view, State: 'background', epoch: ++epoch, epoch_ns: '110' });
    await waitFor(16, lost);
    track('rewrite:BGM003');
    tracker.send({ ...view, epoch: ++epoch, epoch_ns: '120' });
    track('rewrite:BGM003');
    await delay(120);
    assert.ok(!records.slice(lost).some(row => row.kind === 17));
    const detach = records.length;
    track('rewrite:BGM001');
    await waitFor(17, detach);
    const old = session_id;
    backend.send({ type: 'session-end', session_id, game: 'rewrite' });
    await waitFor(16, detach);
    session_id = 'b'.repeat(32);
    sequence = 0;
    view.revision += 2;
    backend.send({ type: 'session-start', session_id, pid: view.pid, game: 'rewrite' });
    tracker.send({ ...view, epoch: ++epoch, epoch_ns: '130' });
    const fresh = records.length;
    track('rewrite:BGM001');
    track(null, { session_id: old, sequence: 1000 });
    await waitFor(17, fresh, row => row.id === epoch);
    track(null);
    await waitFor(16, fresh);
  }

  async function checkIndependentLayers(active, result, panel) {
    // Replay both event orderings with real offscreen surfaces. Preserve
    // each 500 ms lease without making this test depend on wall-clock sleeps.
    for (const scaled of [false, true]) {
      backend.send({ type: 'session-end', session_id, game: 'rewrite' });
      session_id = (scaled ? 'd' : 'c').repeat(32);
      view.revision += 2;
      backend.send({ type: 'session-start', session_id, pid: view.pid, game: 'rewrite' });
      tracker.send({ ...view, epoch: ++epoch, epoch_ns: '500', ...(scaled ? {
        X: -1750, Width: 1600, Height: 900, rewriteClient: { width: 1280, height: 720, awareness: 0, monitorDpi: 120 },
      } : {}) });
      const sample = (y = scaled ? 700 : 560, height = 30) => active('sampled', {
        position_revision: 1, position_source: 'native', dismissal_bound: true,
        lookup_text: subtitleOnly ? undefined : '日', cells: [{ index: 0, x: 240, y, width: 30, height }] });
      let key = 'before-page';
      const reads = coverReads;
      const start = records.length;
      const qualified = track(key);
      const renew = setInterval(() => track(key), 180);
      let map;
      try {
        const initial = await waitFor(17, start);
        const firstPixels = card.bytes;
        const pending = records.length;
        page_id++;
        active('pending');
        await waitFor(16, pending);
        track(key);
        assert.equal(card, null);
        sample();
        map = setInterval(() => active('renewed', { position_revision: 1 }), 70);
        const resumed = await waitFor(17, pending);
        assert.equal(resumed.token, initial.token);
        assert.equal(resumed.until, qualified + 5000);
        assert.equal(coverReads, reads + 1);
        assert.ok(resumed.pixels.body && card.bytes.equals(firstPixels));
        const log = readFileSync(logPath, 'utf8').trim().split('\n').map(line => JSON.parse(line));
        const frames = log.filter(row => row.session_id === session_id && ['music-frame', 'music-resume'].includes(row.type));
        assert.deepEqual(frames.map(row => row.type), ['music-frame', 'music-resume']);
        assert.equal(frames[0].sequence, frames[1].sequence);

        // The resumed card now meets wrapped English. Check alpha from
        // both real bitmaps inside the same client area, in either order.
        const text = 'A longer translation wrapping across the upper left quarter. '.repeat(5);
        const inset = scaled ? 18 : 12;
        const anchor = subtitleOnly ? inset : 70;
        const english = records.length;
        assert.equal(subtitleContents.ipc.listenerCount('subtitle-bounds'), 0);
        result({ text });
        const shown = await waitFor(12, english);
        const measured = await panel();
        assert.equal(measured.text, text);
        assert.ok(measured.overflow <= 1 && measured.notice === 'none' && measured.lineCount >= 3);
        function checkOverlap() {
          assert.equal(card.offset, anchor);
          for (let y = 0; y < card.height; y++) {
            for (let x = 0; x < card.width; x++) {
              if (card.bytes[4 * (y * card.width + x) + 3] &&
                  subtitlePixels[4 * ((y + anchor) * shown.width + inset + x) + 3]) return;
            }
          }
          assert.fail('real card and English bitmaps did not overlap');
        }
        function checkAnchored(from, token, until) {
          assert.equal(card.offset, anchor);
          assert.equal(card.token, token);
          assert.equal(card.until, until);
          for (const row of records.slice(from)) {
            assert.ok(row.kind !== 16 && row.kind !== 17, 'English cleared or restarted music');
            if (row.kind === 18) assert.deepEqual([row.width, row.height], [token, anchor]);
          }
        }
        checkOverlap();
        checkAnchored(english, initial.token, qualified + 5000);
        assert.equal(coverReads, reads + 1);
        const underlying = subtitlePixels;
        const end = records.length;
        key = null;
        track(key);
        await waitFor(16, end);
        assert.equal(card, null);
        assert.equal(subtitlePixels, underlying);
        key = 'after-english';
        const observed = track(key);
        const submitted = await waitFor(17, end);
        checkOverlap();
        assert.equal(subtitlePixels, underlying);
        assert.ok(!records.slice(end).some(row => row.kind === 7 || row.kind === 12));
        const withdrawal = records.length;
        result({ state: 'unavailable', reason: 'storage-changed' });
        await waitFor(7, withdrawal);
        track(key);
        await waitFor(11, records.length);
        checkAnchored(withdrawal, submitted.token, observed + 5000);

        // Japanese cells remain protected even without English.
        active('invalidated');
        page_id++;
        active('pending');
        sample(110, 100);
        const conflict = records.length;
        key = 'japanese-conflict';
        track(key, { cover: null });
        await delay(160);
        assert.ok(!records.slice(conflict).some(row => row.kind === 17));
      } finally {
        clearInterval(map);
        clearInterval(renew);
      }
      track(null);
      active('invalidated');
    }
  }

  async function checkRewrite() {
    if (ost) await checkRewriteCards();
    const active = (state, fields) => backend.send({ type: 'active-page', session_id, page_id, state,
      viewport_epoch: epoch, at: Date.now(), ...fields });
    const start = (y = 560) => {
      active('pending');
      active('sampled', { position_revision: 1, position_source: 'native', dismissal_bound: true,
        lookup_text: subtitleOnly ? undefined : '日本',
        cells: [240, 270].map((x, index) => ({ x, y, width: 30, height: 30, index })) });
    };
    const result = fields => backend.send({ type: 'translation-page', session_id, page_id, viewport_epoch: epoch,
      provider: 'rewrite-local', output: 'official-en', state: 'available', source: { storage_generation: 2 },
      method: subtitleOnly ? 'unique-voice' : 'record-only', timing: { lookup_ms: 13 }, ...fields });
    const literal = '#E[5]<Literal>\n#1P' + 'A wrapped subtitle. '.repeat(10);
    const panel = () => subtitleContents.executeJavaScript(`({
      text: officialSubtitle.textContent,
      cue: getComputedStyle(officialSubtitle, '::before').content,
      color: getComputedStyle(officialSubtitle, '::before').color,
      notice: getComputedStyle(officialSubtitle, '::after').content,
      top: officialSubtitle.getBoundingClientRect().top, height: officialSubtitle.offsetHeight,
      left: officialSubtitle.getBoundingClientRect().left, bottom: officialSubtitle.getBoundingClientRect().bottom,
      center: officialSubtitle.getBoundingClientRect().left + officialSubtitle.getBoundingClientRect().width / 2,
      lineCount: Math.round(officialSubtitle.firstChild.clientHeight /
        parseFloat(getComputedStyle(officialSubtitle.firstChild).lineHeight)),
      compact: officialSubtitle.firstChild.hasAttribute('data-compact'),
      overflow: officialSubtitle.firstChild.scrollHeight - officialSubtitle.firstChild.clientHeight
    })`);
    const renew = setInterval(() => active('renewed', { position_revision: 1 }), 70);
    try {
      const from = records.length;
      start();
      if (!noSubs) result({ text: literal });
      const gate = await waitFor(11, from);
      assert.equal(gate.height, Number(!subtitleOnly));
      if (noSubs) {
        assert.equal(subtitleContents, lookupContents, 'there was no subtitle renderer');
        if (rewriteCards) {
          track('no-subs');
          assert.equal((await waitFor(17, from)).offset, 12);
        }
        input(gate.id, true, [], [244, 563]);
        const lookup = await waitFor(10, from, command => command.request > 0);
        assert.equal(card, null);
        assert.ok(lookup.pixels.cell && !lookup.pixels.status && !lookup.pixels.top);
        assert.equal(await lookupContents.executeJavaScript('lookupTarget.textContent'), '日本');
        await waitFor(11, records.length);
        assert.ok(!records.slice(from).some(command => [7, 8, 12].includes(command.kind)));
        return;
      }
      const first = await waitFor(12, from);
      assert.equal(first.id, gate.id);
      assert.equal(first.page_id, page_id);
      assert.equal(first.session_id, session_id);
      assert.ok(first.pixels.top && !first.pixels.status && !first.pixels.cell);
      const shown = await panel();
      assert.equal(shown.text, literal);
      assert.equal(shown.cue, subtitleOnly ? 'none' : '"?"');
      if (!subtitleOnly) assert.equal(shown.color, 'rgb(255, 205, 114)');
      assert.equal(shown.notice, 'none');
      assert.ok(shown.lineCount > 2 && shown.overflow <= 1, 'authored second line wraps within the panel');
      assert.equal(shown.compact, false, 'fractional line rounding must not shrink a fitting subtitle');
      const reading = records.length;
      if (!subtitleOnly) {
        assert.ok(shown.top > 62, 'subtitle clears the top diagnostic panel');
        input(gate.id, true, [], [244, 563]);
        const lookup = await waitFor(10, reading, command => command.request > 0);
        assert.ok(lookup.pixels.status && lookup.pixels.cell && !lookup.pixels.top);
        assert.equal(await lookupContents.executeJavaScript('lookupTarget.textContent'), '日本');
        await lookupContents.executeJavaScript(`
          const popup = document.createElement('iframe');
          popup.className = 'yomitan-popup';
          Object.assign(popup.style, { position: 'fixed', left: '240px', top: '300px', width: '300px', height: '200px' });
          document.body.append(popup);
          window.dispatchEvent(new MessageEvent('message', { source: popup.contentWindow, origin: 'chrome-extension://fixture',
            data: { type: 'shizuru-yomitan-content', id: request, query: '日本', ready: true } }));
        `);
        await waitFor(10, reading, command => command.popupWidth > 0);
        if (rewriteCards) {
          track('during-lookup');
          tracker.send({ lookupInput: gate.id, epoch, lookupHold: hold, shift: true, keys: [], pointerActive: true,
            request: lookup.request, wheel: -120 });
          await waitFor(11, records.length);
          assert.deepEqual(scrolls.at(-1), { id: lookup.request, steps: 1 });
          assert.equal(card, null);
        }
      } else {
        assert.equal(lookupContents, undefined);
        assert.ok(!records.slice(from).some(command => [2, 10].includes(command.kind)));
      }
      await waitFor(11, reading);
      assert.ok(!records.slice(reading).some(command => [7, 12].includes(command.kind)));
      const withdrawn = records.length;
      result({ state: 'unavailable', reason: 'storage-changed' });
      await waitFor(7, withdrawn);
      result({ text: literal });
      assert.equal((await waitFor(11, withdrawn)).id, gate.id);
      assert.ok(!records.slice(withdrawn).some(command => command.kind === 0), 'withdrawal cannot interrupt the popup');
      if (!subtitleOnly) {
        const release = records.length;
        hold++;
        input(gate.id, false, []);
        await waitFor(10, release, command => command.hold === -1);
      }
      active('invalidated');
      page_id++;
      start();
      result({ text: 'Retired before paint' });
      active('invalidated');
      page_id++;
      start(375);
      result({ page_id: 2, text: 'Stale page' });
      result({ text: 'Very long line extending across the card column on a small viewport.\n'.repeat(200) });
      const next = await waitFor(12, withdrawn);
      assert.equal(next.page_id, 3);
      assert.ok(next.id > gate.id);
      const long = await panel();
      assert.ok(long.compact && long.overflow > 1 && long.height + long.top < 500);
      assert.equal(long.notice, '"TEXT CLIPPED"');
      if (rewriteCards) {
        assert.ok(long.left < 412);
        const clipped = records.length;
        track('clipped-subtitle');
        assert.equal((await waitFor(17, clipped)).offset, subtitleOnly ? 12 : 70);
        assert.ok(!records.slice(clipped).some(row => row.kind === 7 || row.kind === 12));
      }
      const lost = records.length;
      tracker.send({ ...view, State: 'background', epoch: ++epoch, epoch_ns: '200' });
      await waitFor(7, lost);
      if (!subtitleOnly) {
        // Reuse both real offscreen surfaces across a simulated DPI transition.
        // Python has already projected the adjacent edges to 300, 338 and 375.
        const scaled = records.length;
        tracker.send({ ...view, epoch: ++epoch, epoch_ns: '300', X: -1710, Y: 81, Width: 1600, Height: 900,
          rewriteClient: { width: 1280, height: 720, awareness: 0, monitorDpi: 120 } });
        page_id++;
        active('pending');
        active('sampled', { position_revision: 1, position_source: 'native', dismissal_bound: true,
          lookup_text: '日本', cells: [{ index: 0, x: 300, y: 700, width: 38, height: 38 },
            { index: 1, x: 338, y: 700, width: 37, height: 38 }] });
        result({ text: 'Scaled candidate occupying the corner of the music card.' });
        const english = await waitFor(12, scaled);
        assert.deepEqual([english.width, english.height, english.page_id], [1600, 900, page_id]);
        assert.ok(english.pixels.top && !english.pixels.scaledCell);
        const candidate = await panel();
        assert.ok(Math.abs(candidate.center - 800) < 1 && candidate.top >= 72);
        assert.equal(candidate.cue, '"?"');
        assert.equal(candidate.color, 'rgb(255, 205, 114)');
        const borders = await waitFor(10, scaled, frame => frame.hold === -1);
        assert.ok(borders.pixels.scaledCell && borders.pixels.seam && !borders.pixels.cell);
        if (rewriteCards) {
          assert.ok(candidate.left < 514);
          track('scaled');
          const large = await waitFor(17, scaled, row => row.id === epoch);
          assert.deepEqual([large.width, large.height, large.offset], [496, 128, 70]);
          await inspectCard();
        }
        input(english.id, true, [], [338, 719]);
        const highlighted = await waitFor(10, scaled, frame => frame.request > 0);
        assert.equal(card, null);
        assert.equal(highlighted.pixels.seam, 0xfffff0a1);
        const anchor = await lookupContents.executeJavaScript(`({
          suffix: lookupTarget.textContent, x: lookupTarget.getBoundingClientRect().left,
          y: lookupLine.getBoundingClientRect().top, width: lookupTarget.getBoundingClientRect().width
        })`);
        assert.equal(anchor.suffix, '本');
        assert.ok(Math.abs(anchor.x - 338) < 1 && anchor.y === 700 && Math.abs(anchor.width - 37) < 1);

        const back = records.length;
        tracker.send({ ...view, epoch: ++epoch, epoch_ns: '400' });
        await Promise.all([waitFor(0, back), waitFor(7, back)]);
        result({ viewport_epoch: epoch - 1, text: 'Stale page' });
        page_id++;
        start();
        result({ text: 'New page' });
        const restored = await waitFor(12, back);
        assert.deepEqual([restored.width, restored.height, restored.page_id], [1280, 720, page_id]);
        assert.ok(Math.abs((await panel()).center - 640) < 1);
        assert.equal(await lookupContents.executeJavaScript('lookupTarget.textContent'), '');
        if (rewriteCards) {
          track('restored');
          assert.equal((await waitFor(17, back, row => row.id === epoch)).offset, 70);
          const collision = records.length;
          page_id++;
          start();
          await waitFor(16, collision);
          track('restored');
          await delay(150);
          assert.ok(!records.slice(collision).some(row => row.kind === 17), 'page change revived a concealed card');
        }
      }
      const log = readFileSync(logPath, 'utf8');
      assert.doesNotMatch(log, /Literal|Very long line|Stale page/);
      assert.match(log, /"lookup_ms":13/);
    } finally {
      clearInterval(renew);
    }
    if (rewriteCards) await checkIndependentLayers(active, result, panel);
  }

  async function checkVm() {
    const { preview, png } = require('./vm-fixture.cjs');
    const show = (id, fields) => backend.send(preview(id, { session_id, ...fields }));
    assert.ok(viewportWrites, 'VM needs the viewport even without OCR or Auto placement');
    const start = records.length;
    backend.send({ type: 'vm-hook', session_id, state: 'ready' });
    show(25);
    const gate = await waitFor(3, start, event => event.id > 0);
    const english = await waitFor(8, start);
    assert.equal(english.pixels.backing, 0xffefe6d8);
    assert.equal(english.pixels.english, 0xff123456);
    assert.equal(english.pixels.outside, 0);
    assert.equal(english.pixels.boundary, 0);
    const guide = await waitFor(2, start, event => event.pixels.boundary);
    assert.ok(guide.pixels.status && guide.pixels.guide && !guide.pixels.english);
    assert.ok(await lookupContents.executeJavaScript(
      'context.getImageData(1541, 697, 14, 16).data.every(value => value === 0)'));
    input(gate.id, true, [], [1559, 702]);
    const selected = await waitFor(10, start, event => event.request > 0);
    assert.equal(await lookupContents.executeJavaScript('lookupTarget.textContent'), '野川');
    await lookupContents.executeJavaScript(`
      const vmPopup = document.createElement('iframe');
      vmPopup.className = 'yomitan-popup';
      Object.assign(vmPopup.style, {position:'fixed', left:'1280px', top:'290px', width:'640px', height:'390px',
        border:'0', background:'tan'});
      document.body.append(vmPopup);
      function vmReply(id) {
        window.dispatchEvent(new MessageEvent('message', {source:vmPopup.contentWindow,
          origin:'chrome-extension://fixture', data:{type:'shizuru-yomitan-content', id, query:'野川', ready:true}}));
      }
      vmReply(request);
    `);
    await waitFor(10, start, event => event.popupWidth === 640 && event.pixels.popup);
    assert.deepEqual(subtitleCommands(start), [english]);
    const conflict = records.length;
    await lookupContents.executeJavaScript("vmPopup.style.top = '630px'");
    await waitFor(7, conflict);
    await lookupContents.executeJavaScript("vmPopup.style.top = '290px'");
    assert.equal((await waitFor(8, conflict)).pixels.english, 0xff123456);

    // Hold a real decoded bitmap over a card change. The older image must
    // neither reach the presenter nor overwrite the new renderer canvas.
    await subtitleContents.executeJavaScript(`
      const decode = window.createImageBitmap.bind(window);
      let releaseStrip, started;
      const waiting = new Promise(resolve => { started = resolve; });
      window.createImageBitmap = async blob => {
        window.createImageBitmap = decode;
        const bitmap = await decode(blob);
        return new Promise(resolve => { releaseStrip = () => resolve(bitmap); started(); });
      };
      true;
    `);
    const changed = records.length;
    show(26);
    await subtitleContents.executeJavaScript('waiting');
    await waitFor(7, changed);
    show(27, { card_key: 43, english_png: png(0x78) });
    assert.equal((await waitFor(8, changed)).pixels.english, 0xff783456);
    await subtitleContents.executeJavaScript('releaseStrip()');
    input(gate.id, true, [], [1559, 702]);
    await lookupContents.executeJavaScript(`vmReply(${selected.request})`);
    await delay(100);
    assert.deepEqual(subtitleCommands(changed).map(event => event.kind), [7, 8]);
    assert.equal(await subtitleContents.executeJavaScript('context.getImageData(1500,850,1,1).data[0]'), 0x78);
    assert.equal(await lookupContents.executeJavaScript('lookupTarget.textContent'), '');
    assert.ok(!records.slice(changed).some(frame => frame.kind === 10));
    const dismissed = records.length;
    show(27, { state: 'invalidated', reason: 'hidden' });
    await Promise.all([waitFor(7, dismissed), waitFor(3, dismissed, event => event.id === 0)]);
    const raw = readFileSync(logPath, 'utf8');
    assert.doesNotMatch(raw, /iVBOR|english_png|lookup_text|𠮷|野川/);
    const logs = raw.trim().split('\n').map(line => JSON.parse(line));
    assert.ok(logs.some(row => row.type === 'vm-selection' && row.input === 'mouse' && row.card_key === 0 &&
      row.occurrence_id === 25 && row.captured_index === 1 && row.block_index === 0 && row.source === 'estimated'));
    assert.ok(logs.some(row => row.type === 'vm-popup' && row.request === selected.request &&
      row.visible && row.matched && row.captured_index === 1));
    assert.ok(logs.some(row => row.type === 'vm-strip-submitted' && row.occurrence_id === 25 && row.card_key === 0));
    assert.ok(!logs.some(row => row.type === 'vm-strip-submitted' && row.occurrence_id === 26));
  }

  async function check() {
    open('101');
    const start = records.length;
    official('The subtitle stays across targets.');
    await delay(100);
    assert.equal(records.slice(start).some(record => record.kind === 8), false,
      'Auto keeps a late official result hidden until placement evidence exists');
    position(1, 120, 'sampled', true);
    const [gate, english] = await Promise.all([waitFor(3, start, record => record.id > 0), waitFor(8, start)]);
    assert.ok(english.pixels.bottom);
    assert.equal(english.pixels.top, 0);
    assert.equal(english.pixels.first, 0);
    assert.equal(english.pixels.banner, 0);
    await waitFor(2, start, record => record.pixels.banner);
    const lookupStart = records.length;
    voice(1);
    voiceResult(1);
    input(gate.id, true, []);
    const keyboardFrame = await waitFor(9, lookupStart);
    assert.equal(keyboardFrame.hold, hold);
    assert.ok(keyboardFrame.pixels.first);
    assert.equal(keyboardFrame.pixels.banner, 0);
    assert.equal(hasSubtitle(keyboardFrame), 0);

    await lookupContents.executeJavaScript(`
      const fixturePopup = document.createElement('iframe');
      fixturePopup.className = 'yomitan-popup';
      Object.assign(fixturePopup.style, { position: 'fixed', left: '520px', top: '350px',
        width: '80px', height: '80px', background: 'rgb(250, 20, 40)' });
      document.body.append(fixturePopup);
      function fixtureResult(id, query) {
        window.dispatchEvent(new MessageEvent('message', { source: fixturePopup.contentWindow,
          origin: 'chrome-extension://fixture', data: { type: 'shizuru-yomitan-content', id, query, ready: true } }));
      }
      fixtureResult(request);
    `);
    const oldId = await lookupContents.executeJavaScript('request');
    await waitFor(9, lookupStart, record => record.pixels.popup);
    input(gate.id, true, ['down']);
    await delay(100);
    assert.deepEqual(scrolls, [{ id: oldId, steps: 1 }]);

    const mouseStart = records.length;
    input(gate.id, true, [], [800, 140]);
    const mouseFrame = await waitFor(9, mouseStart);
    assert.ok(records.slice(mouseStart, records.indexOf(mouseFrame)).some(record => record.kind === 0));
    assert.ok(mouseFrame.pixels.second);
    assert.equal(mouseFrame.pixels.popup, 0);
    assert.equal(mouseFrame.pixels.first, 0);
    assert.equal(hasSubtitle(mouseFrame), 0);
    await lookupContents.executeJavaScript(`fixtureResult(${oldId})`);
    assert.equal(await lookupContents.executeJavaScript("fixturePopup.hasAttribute('data-shizuru-popup-ready')"), false);
    input(gate.id, true, ['down']);
    await delay(100);
    assert.equal(scrolls.length, 1);

    const miss = records.length;
    input(gate.id, true, [], [700, 350]);
    await waitFor(0, miss);
    const keyboardAgain = records.length;
    input(gate.id, true, ['right']);
    await waitFor(9, keyboardAgain);
    const release = records.length;
    hold++;
    input(gate.id, false, []);
    await waitFor(0, release);
    await waitFor(2, release, record => record.pixels.banner);
    const repressed = records.length;
    input(gate.id, true, []);
    await waitFor(9, repressed, record => record.hold === hold);
    voice(1, 'invalidated');
    assert.deepEqual(subtitleCommands(lookupStart), [], 'lookup transitions leave the independent English layer alone');

    const replacedGeometry = records.length;
    position(2, 125);
    const revisedGate = await waitFor(3, replacedGeometry, record => record.id > gate.id);
    await waitFor(0, replacedGeometry);
    input(gate.id, true, [], [800, 140]);
    await delay(100);
    assert.ok(!records.slice(replacedGeometry).some(record => record.kind === 9));
    assert.deepEqual(subtitleCommands(replacedGeometry), [], 'safe equivalent Auto placement stays visible');

    const relocated = records.length;
    position(3, 960);
    await waitFor(3, relocated, record => record.id > revisedGate.id);
    await waitFor(7, relocated);
    const moved = await waitFor(8, relocated);
    assert.ok(moved.pixels.top);
    assert.equal(moved.pixels.bottom, 0);
    const unsafe = records.length;
    position(4, 0, 'unavailable');
    await waitFor(7, unsafe);
    assert.equal(records.slice(unsafe).some(record => record.kind === 8), false);

    const restored = records.length;
    position(5, 960);
    await waitFor(8, restored);
    const nextPage = records.length;
    page_id++;
    open('102');
    await waitFor(7, nextPage);
    backend.send({ type: 'translation-page', session_id, page_id: page_id - 1, output: 'official-en',
      state: 'available', text: 'Stale occurrence' });
    await delay(100);
    assert.equal(records.slice(nextPage).some(record => record.kind === 8), false,
      'a retired page cannot restore its subtitle');
    official('New occurrence');
    position(1, 120, 'sampled', composition);
    await waitFor(8, nextPage);
    if (composition) {
      const nextGate = await waitFor(3, nextPage, record => record.id > revisedGate.id);
      assert.equal(records.slice(nextPage).some(record => record.kind === 2 && record.pixels.banner), false);
      const releaseAcrossGate = records.length;
      hold++;
      input(revisedGate.id, false, []);
      await waitFor(2, releaseAcrossGate, record => record.pixels.banner);
      assert.equal(records.slice(releaseAcrossGate).some(record => record.kind === 9), false);
      const newHold = records.length;
      input(nextGate.id, true, []);
      await waitFor(9, newHold, record => record.hold === hold);
    }
    const focus = records.length;
    tracker.send({ ...view, State: 'background', epoch: ++epoch, epoch_ns: '200' });
    await waitFor(7, focus);
    tracker.send({ ...view, epoch: ++epoch, epoch_ns: '300' });
    await delay(100);
    assert.equal(records.slice(focus).some(record => record.kind === 8 || record.kind === 9), false);

    // A fresh ordinary lookup has no English. Let the independent line use
    // the subtitle window and verify the actual bitmap while Shift is held.
    const fresh = records.length;
    page_id++;
    open('301');
    position(1, 120);
    const freshGate = await waitFor(3, fresh, record => record.id > 0);
    input(freshGate.id, true, []);
    await waitFor(9, fresh);
    const voiceStart = records.length;
    const writesBefore = viewportWrites;
    voice(2);
    voiceResult(2);
    const line = await waitFor(8, voiceStart);
    assert.ok(line.pixels.top);
    assert.equal(line.pixels.bottom, 0);
    assert.equal(line.pixels.first, 0);
    voice(2, 'invalidated');
    await waitFor(7, voiceStart);
    voiceResult(2);
    voice(3);
    voiceResult(3);
    voice(3, 'invalidated'); // Retired before its bitmap arrives.
    await delay(100);
    assert.deepEqual(subtitleCommands(voiceStart).map(event => event.kind), [8, 7]);
    assert.equal(records.slice(voiceStart).some(event => [0, 3].includes(event.kind)), false);
    assert.equal(viewportWrites, writesBefore, 'Active Voice never requests placement');
    const voiceAgain = records.length;
    voice(4);
    voiceResult(4);
    await waitFor(8, voiceAgain);
    const notebookStart = records.length;
    const notebook = fields => backend.send({ type: 'notebook', session_id, occurrence_id: page_id,
      dismissal_bound: true, ...fields });
    notebook({ state: 'pending', captured_ns: '302' });
    await waitFor(3, notebookStart, record => record.id === 0);
    await waitFor(0, notebookStart);
    notebook({ state: 'sampled', position_source: 'native-qualified', position_revision: 1, lookup_text: '検証',
      cells: [740, 780].map((left, char_index) => ({ char_index, ...bounds(left, 120) })) });
    const notebookGate = await waitFor(3, notebookStart, record => record.id > freshGate.id);
    input(notebookGate.id, true, []);
    await waitFor(9, notebookStart, record => record.id === notebookGate.id && record.pixels.first);
    assert.equal(await lookupContents.executeJavaScript('lookupTarget.textContent'), '検証');
    const notebookId = await lookupContents.executeJavaScript('fixtureResult(request, "仮の見出し"); request');
    await waitFor(9, notebookStart, record => record.id === notebookGate.id && record.pixels.popup);
    const pointer = records.length;
    input(notebookGate.id, true, [], [800, 140]);
    await waitFor(9, pointer, record => record.pixels.second && !record.pixels.popup);
    assert.equal(await lookupContents.executeJavaScript('lookupTarget.textContent'), '証');
    const exited = records.length;
    notebook({ state: 'invalidated' });
    await waitFor(0, exited);
    await waitFor(3, exited, record => record.id > notebookGate.id);
    input(notebookGate.id, true, []);
    await lookupContents.executeJavaScript(`fixtureResult(${notebookId})`);
    await delay(100);
    assert.equal(await lookupContents.executeJavaScript('lookupTarget.textContent'), '');
    assert.equal(records.slice(exited).some(record => record.kind === 9), false);
    assert.deepEqual(subtitleCommands(notebookStart), [], 'notebook input leaves Active Voice visible');
    assert.equal(viewportWrites, writesBefore, 'notebook lookup never requests subtitle placement');
    for (const type of ['book', 'profile']) {
      const start = records.length;
      const display = fields => backend.send({ type, session_id, occurrence_id: page_id, dismissal_bound: true, ...fields });
      display({ state: 'pending', captured_ns: '302', block_count: 2 });
      display({ state: 'sampled', position_source: 'native-qualified', position_revision: 1, block_index: 0,
        lookup_text: '目次', cells: [740, 780].map((left, char_index) => ({ char_index, ...bounds(left, 120) })) });
      const first = await waitFor(3, start, record => record.id > 0);
      display({ state: 'sampled', position_source: 'native-qualified', position_revision: 1, block_index: 1,
        lookup_text: '𠮷\n川', lookup_indices: [5, 6, 7], cells: [740, 780].map((left, i) =>
          ({ char_index: 5 + 2 * i, ...bounds(left, 200) })) });
      const complete = await waitFor(3, start, record => record.id > first.id);
      input(complete.id, true, []);
      await waitFor(9, start, record => record.id === complete.id && record.pixels.first);
      assert.equal(await lookupContents.executeJavaScript('lookupTarget.textContent'), '目次');
      const titleId = await lookupContents.executeJavaScript('fixtureResult(request, "目次"); request');
      await waitFor(9, start, record => record.id === complete.id && record.pixels.popup);
      const keyboard = records.length;
      input(complete.id, true, ['right', 'right']);
      await waitFor(9, keyboard, record => record.id === complete.id && record.pixels.lower && !record.pixels.popup);
      assert.equal(await lookupContents.executeJavaScript('lookupTarget.textContent'), '𠮷川');
      await lookupContents.executeJavaScript(`fixtureResult(${titleId})`);
      assert.equal(await lookupContents.executeJavaScript("fixturePopup.hasAttribute('data-shizuru-popup-ready')"), false);
      const pointer = records.length;
      input(complete.id, true, [], [800, 220]);
      await waitFor(9, pointer, record => record.id === complete.id && record.pixels.later);
      assert.equal(await lookupContents.executeJavaScript('lookupTarget.textContent'), '川');
      const close = records.length;
      display({ state: 'invalidated' });
      await waitFor(0, close);
      await waitFor(3, close, record => record.id > complete.id);
      assert.deepEqual(subtitleCommands(start), [], 'dictionary blocks leave Active Voice visible');
      assert.equal(viewportWrites, writesBefore, 'dictionary blocks never request placement');
    }
    const clearedVoice = records.length;
    voice(4, 'invalidated');
    await waitFor(7, clearedVoice);
    const battleStart = records.length;
    const battle = fields => backend.send({ type: 'battle', session_id, occurrence_id: page_id,
      dismissal_bound: true, ...fields });
    const battleResult = () => backend.send({ type: 'translation-battle', session_id, occurrence_id: page_id,
      output: 'official-en', provider: 'cs3-battle', state: 'available', text: '#3SBattle fixture#252c' });
    battle({ state: 'pending', captured_ns: '303' });
    battleResult();
    const panel = await waitFor(8, battleStart);
    assert.ok(panel.pixels.top);
    assert.equal(panel.pixels.bottom, 0);
    battle({ state: 'sampled', position_source: 'native-qualified', position_revision: 1, lookup_text: '実験',
      cells: [740, 780].map((left, char_index) => ({ char_index, ...bounds(left, 120) })) });
    const battleGate = await waitFor(3, battleStart, record => record.id > notebookGate.id);
    input(battleGate.id, true, [], [800, 140]);
    await waitFor(9, battleStart, record => record.id === battleGate.id && record.pixels.second);
    assert.equal(await lookupContents.executeJavaScript('lookupTarget.textContent'), '験');
    const battleId = await lookupContents.executeJavaScript('fixtureResult(request, "仮の見出し"); request');
    await waitFor(9, battleStart, record => record.id === battleGate.id && record.pixels.popup);
    const back = records.length;
    input(battleGate.id, true, ['left']);
    await waitFor(9, back, record => record.pixels.first && !record.pixels.popup);
    assert.equal(await lookupContents.executeJavaScript('lookupTarget.textContent'), '実験');
    assert.deepEqual(subtitleCommands(battleStart), [panel], 'battle English remains continuous during lookup');
    const closedPanel = records.length;
    battle({ state: 'invalidated' });
    await Promise.all([waitFor(0, closedPanel), waitFor(7, closedPanel)]);
    battleResult();
    await delay(100);
    assert.deepEqual(subtitleCommands(closedPanel).map(record => record.kind), [7]);
    assert.equal(viewportWrites, writesBefore, 'battle English does not request Auto placement');
    const raw = readFileSync(logPath, 'utf8');
    assert.doesNotMatch(raw, /検証|実験|目次|𠮷|仮の見出し|Battle fixture|lookup_text/);
    const logs = raw.trim().split('\n').map(line => JSON.parse(line));
    assert.deepEqual(logs.filter(e => e.type === 'notebook-selection').map(e => [e.input, e.captured_index]),
      [['keyboard', 0], ['mouse', 1]]);
    assert.ok(logs.some(e => e.type === 'notebook-popup' && e.occurrence_id === page_id &&
      e.request === notebookId && e.visible));
    for (const type of ['book', 'profile']) {
      assert.deepEqual(logs.filter(e => e.type === `${type}-selection`).map(e => [e.input, e.block_index, e.captured_index]),
        [['keyboard', 0, 0], ['keyboard', 1, 5], ['mouse', 1, 7]]);
      assert.ok(logs.some(e => e.type === `${type}-popup` && e.block_index === 0 && e.visible));
    }
    assert.deepEqual(logs.filter(e => e.type === 'battle-selection').map(e => [e.input, e.captured_index]),
      [['mouse', 1], ['keyboard', 0]]);
    assert.ok(logs.some(e => e.type === 'battle-popup' && e.occurrence_id === page_id &&
      e.request === battleId && e.visible));
    const voiceLogs = logs.filter(event => event.type === 'translation-active-voice');
    assert.ok(voiceLogs.length && voiceLogs.every(event => !('text' in event) && event.source.record_index === 12));
    const ready = logs.find(event => event.type === 'test-target-ready' && event.page_id === 1);
    assert.equal(ready.session_id, session_id);
    assert.equal(ready.source, 'native-qualified');
    assert.ok(ready.form.includes(composition ? presentation.prefix : '#1P'));
    const selections = logs.filter(event => event.type === 'test-target-selection' && event.page_id === 1);
    assert.ok(selections.every(event => event.form === ready.form && event.source === ready.source));
    const first = selections.find(event => event.request === oldId);
    assert.deepEqual([first.input, first.captured_index, first.lookup_index], ['keyboard', captureStart, 0]);
    const mouse = selections.find(event => event.input === 'mouse');
    assert.deepEqual([mouse.captured_index, mouse.lookup_index], [captureStart + 1, 1]);
    assert.ok(logs.some(event => event.type === 'test-target-popup' && event.request === oldId && event.visible));
  }

  let socket, subtitleContents;
  const timeout = setTimeout(() => fail(new Error(`Fixture timed out after commands ${records.map(row => row.kind)}`)), musicTest ? 25000 : 15000);
  const server = createServer(peer => { socket = peer; server.close(); });
  server.listen(pipe, () => {
    require('node:child_process').spawn = (program, args, options) => {
      if (program.endsWith('Presenter.exe')) {
        if (rewrite) assert.deepEqual(args, ['--rewrite']);
        else setImmediate(() => tracker.send({ mouseCapability: true, popupWheel: wheel || gameplay || vm }));
        return tracker;
      }
      if (args[1] === 'shizuru.sen3_archive') {
        assert.ok(collection);
        assert.equal(backend.exitCode, 0);
        assert.deepEqual(args, ['-m', 'shizuru.sen3_archive', 'finalize', backendEnv.SHIZURU_COLLECTION_LAUNCH]);
        assert.equal(options.env, backendEnv);
        const log = readFileSync(logPath, 'utf8').trim().split('\n').map(line => JSON.parse(line));
        assert.equal(log[0].mode, gameplay ? 'full' : 'failed');
        assert.equal(log.at(-1).type, 'session-summary');
        const last = records.filter(event => event.kind === 'placement').at(-1);
        if (collectionNoSubs) assert.equal(last, undefined);
        else {
          assert.equal(last.state, 'cleared');
          assert.equal(last.reason, 'shutdown');
          assert.ok(log.some(event => event.type === 'subtitle-placement' && event.reason === 'shutdown'));
        }
        assert.equal(panel, null);
        assert.equal(card, null);
        writeFileSync(join(profile, 'finalized'), '');
        const child = new EventEmitter();
        setImmediate(() => child.emit('exit', 0));
        return child;
      }
      if (collection) {
        backendEnv = options.env;
        assert.ok(args.includes('--specimens') && args.includes('--overlay-log'));
        assert.match(backendEnv.SHIZURU_COLLECTION_LAUNCH, /^[0-9a-f]{32}$/);
        assert.equal(backendEnv.SHIZURU_COLLECTION_LOG, logPath);
        assert.equal(backendEnv.SHIZURU_COLLECTION_ROOT, profile);
        assert.equal(backendEnv.SHIZURU_SUBTITLE_POSITION, collectionNoSubs ? 'off' : 'auto');
      }
      setImmediate(() => {
        const observeMusic = ost || terminal;
        assert.equal(args.includes('--ost'), observeMusic);
        assert.equal(args.includes('--overlay-ost-cards'), ost);
        if (collection || rewrite) assert.equal(Boolean(musicContents), ost);
        const marker = rewrite ? 'rewrite: OST streaming candidate [bgm] fixture — 試験\n'
          : 'sen3: OST streaming candidate [bgm-read] fixture — 試験\n';
        if (observeMusic) backend.stderr.write(marker);
        if (rewrite) {
          assert.deepEqual(args, ['-m', 'shizuru', '--game', 'rewrite', '--overlay-backend',
            ...(observeMusic ? ['--ost'] : []), ...(ost ? ['--overlay-ost-cards'] : []), '--overlay-log',
            ...(subtitleOnly ? [] : ['--overlay-lookup']),
            ...(noSubs ? [] : ['--overlay-rewrite-english', subtitleOnly ? 'strict' : 'record-candidate'])]);
        }
        backend.send({ type: 'session-start', session_id, pid: view.pid, game: rewrite ? 'rewrite' : 'sen3' });
        if (!rewrite || !ost) tracker.send({ ...view, epoch, epoch_ns: '100' });
        if (!rewrite) backend.send({ type: 'mouse-lookup', session_id, state: 'ready' });
        void (collection ? checkCollection() : rewrite ? checkRewrite() : wheel ? checkWheel() : vm ? checkVm() : check()).then(() => {
          const log = readFileSync(logPath, 'utf8').trim().split('\n').map(line => JSON.parse(line));
          assert.equal(log[0].configuration.ost, observeMusic ? true : undefined);
          assert.equal(log[0].configuration.ost_cards, observeMusic ? ost : undefined);
          if ((musicTest && ost) || rewriteCards) assert.ok(log.some(row => row.type === 'music-frame' && row.art_supplied));
          else assert.ok(!records.some(row => [16, 17, 18].includes(row.kind)));
          if (rewrite && ost && !rewriteCards) assert.ok(log.some(row => row.source === 'overlay' &&
            /OST cards unavailable.*npm.cmd --prefix overlay run build:native.*terminal announcements/.test(row.message)));
          if (oldMusic && !noSubs && ost) assert.ok(log.some(row => row.source === 'overlay' &&
            /to show Rewrite\+ cards above English/.test(row.message)));
          assert.equal(log.filter(row => row.type === 'console' && row.source === 'backend' &&
            row.stream === 'stderr' && row.message === marker).length, observeMusic ? 1 : 0);
          clearTimeout(timeout);
          console.log(`Overlay frames and logs verified for ${selector}.`);
          socket.end();
        }).catch(fail);
      });
      return backend;
    };
    if (rewrite || collection || vm) {
      const surface = require('../overlay/surface.cjs');
      const create = surface.createSurface;
      surface.createSurface = (...args) => {
        const window = create(...args);
        if (args[1]?.height === 128) {
          assert.ok(!window.isFocusable() && !window.isVisible());
          musicContents = window.webContents;
        } else if (collection && args[1]?.height === 320) {
          assert.ok(!window.isFocusable() && !window.isVisible());
          panelContents = window.webContents;
        } else if (rewrite || vm) subtitleContents = window.webContents;
        return window;
      };
    }
    if (musicTest || rewriteCards) {
      const music = require('../overlay/music.cjs');
      const readCover = music.readCover;
      music.readCover = (_root, event) => {
        coverReads++;
        return readCover(profile, event);
      };
    }
    const flags = collection ? ['--specimens', '--yomitan', ...(gameplay ? ['--gameplay', '--mouse-lookup'] : ['--indices'])]
      : rewrite ? ['--game', 'rewrite', ...(noSubs ? ['--gameplay', '--yomitan'] : subtitleOnly ? ['--gameplay']
      : ['--indices', '--yomitan', '--rewrite-policy', 'record-candidate'])]
      : ['--indices', '--yomitan', '--mouse-lookup', ...(wheel ? [] : vm ? ['--subtitle-position', 'bottom'] : ['--test-target', selector])];
    process.argv.splice(2, Infinity, `--control-pipe=${pipe}`, '--full-client', ...(noSubs || collectionNoSubs ? [] : ['--official-english']),
      ...(collection && !gameplay ? [] : ['--log']), ...flags, ...(ost ? ['--ost'] : []),
      ...(terminal ? ['--ost-terminal'] : []));
    require('../overlay/main.cjs');
  });
}
