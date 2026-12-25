// Offscreen software bitmaps and the Win32 frame pipe follow kiseki-texthooker lookup/main.cjs
// and Rewrite Reader src/main.cjs.
const { app } = require('electron/main');
const { spawn, spawnSync } = require('node:child_process');
const { randomUUID } = require('node:crypto');
const { existsSync, mkdirSync } = require('node:fs');
const { createConnection } = require('node:net');
const { join, resolve } = require('node:path');
const { createInterface } = require('node:readline');
const { DiagnosticLog, forwardStream } = require('./diagnostic-log.cjs');
const { parseOptions } = require('./options.cjs');
const { OverlayState } = require('./state.cjs');
const { configureSurface, createSurface } = require('./surface.cjs');
const { LookupState, popupRect } = require('./lookup-state.cjs');
const { RewriteState, RewriteLookup } = require('./rewrite.cjs');
const { sameVisibleSubtitle } = require('./subtitle-placement.js');
const { MusicCards, readCover, musicSize, musicOffset } = require('./music.cjs');
const { collectionSize, collectionOffset, collectionSettings, collectionEnvironment,
  finalizeCollection, PlacementRecorder } = require('./collection.cjs');

const root = resolve(__dirname, '..');
const python = join(root, '.venv', 'Scripts', 'python.exe');
const presenter = join(__dirname, 'native', 'bin', 'Release', 'net10.0-windows', 'Presenter.exe');
const controlPipe = process.argv.slice(2).find(arg => arg.startsWith('--control-pipe='))?.slice(15);
const values = parseOptions(process.argv.slice(2).filter(arg => !arg.startsWith('--control-pipe=')));
let collection;
try {
  collection = collectionSettings(values, root);
} catch (error) {
  console.error(error.message);
  app.exit(1);
}
const logMode = collection?.logMode ?? values.log;
const rewrite = values.game === 'rewrite';
const observeMusic = values.ost || values['ost-terminal'];
let music = values.ost ? new MusicCards({ distinctVariants: rewrite }) : null;
const State = rewrite ? RewriteState : OverlayState;
const state = new State({
  ...(rewrite ? { game: 'rewrite' } : {}),
  ...(collection ? { collection: true } : {}),
  fullClient: Boolean(values['full-client']),
  gameplay: Boolean(values.gameplay),
  boundaries: !values.gameplay && !values['no-boundaries'],
  indices: Boolean(values.indices),
  testTarget: values['test-target'],
  status: !values.gameplay && !values['no-status'],
  ...(values.yomitan ? { lookup: true } : {}),
  ...(values['rewrite-policy'] ? { subtitlePosition: 'top', rewritePolicy: values['rewrite-policy'] }
    : values['official-english'] ? { subtitlePosition: values['subtitle-position'] ?? 'auto' } : {}),
});
const autoSubtitles = state.options.subtitlePosition === 'auto';
const placements = collection && state.options.subtitlePosition ? new PlacementRecorder(sendPlacement) : null;
const lookup = rewrite ? new RewriteLookup() : new LookupState();
const profile = join(root, '.local', 'overlay-electron');
mkdirSync(profile, { recursive: true });
app.setPath('userData', profile);
configureSurface();

const overlayLayer = { concealCommand: 0, concealed: true };
const subtitleLayer = { concealCommand: 7, concealed: true };
const collectionLayer = { concealCommand: 13, concealed: true };
const musicLayer = { concealCommand: 16, concealed: true };
const layers = [overlayLayer, subtitleLayer, collectionLayer, musicLayer];
let backendChild;
let collectionEnv;
let tracker;
let stopping = false;
let token = 0;
let writingFrame = false;
let lookupHold;
let targetLookupHeld = false;
let scrollPopup;
let lookupBlocked;
let mapExpiry;
let mapTimeout;
let noticeTimeout;
let musicTimeout;
let awaitingMusicTarget;
let lastViewport;
let lastSuppression;
let log;
let viewportWriting = false;
let viewportPending;
let ocrHeld = false;
let ocrGesture = 0;
let pendingShift;
let mouseId;
let mouseCapability = false;
let mouseWheel = false;
let mouseReady = false;
const frameTiming = { scenes_painted: 0, bitmaps_sent: 0, bytes_sent: 0,
  first_bitmap_total_ms: 0, first_bitmap_max_ms: 0, pipe_total_ms: 0, pipe_max_ms: 0,
  equivalent_updates_skipped: 0 };

function sendViewport(snapshot) {
  // The VM observer renews a selected preview on a fresh foreground epoch,
  // including dictionary-only and fixed-position English sessions.
  if ((!rewrite && !values.specimens && !values.ocr && !state.options.lookup && !state.options.subtitlePosition) || stopping) return;
  if (snapshot) viewportPending = rewrite ? { ...snapshot, session_id: state.session.session_id } : snapshot;
  if (!backendChild || viewportWriting || !viewportPending) return;
  const current = viewportPending;
  viewportPending = undefined;
  viewportWriting = true;
  const requested = autoSubtitles && state.official?.state === 'available' &&
    typeof state.official.text === 'string' && state.official.text.trim();
  backendChild.stdin.write(`${JSON.stringify({ ...current, full_client: state.options.fullClient,
    shift: ocrHeld, ocr_gesture: ocrGesture, ...(requested ? {
      subtitle_session: state.official.session_id, subtitle_page: state.official.page_id,
    } : {}) })}\n`, error => {
    viewportWriting = false;
    if (!error) sendViewport();
  });
}

function overlayMessage(message, fullOnly = false) {
  console.error(message);
  log?.console('overlay', 'stderr', `${message}\n`, fullOnly);
}

function sendPlacement(event) {
  log.record(event.type, event);
  const line = JSON.stringify(event) + '\n';
  if (Buffer.byteLength(line) > 2048 || !backendChild?.stdin.writable) {
    overlayMessage(`Placement evidence could not be forwarded for session ${event.session_id} page ${event.page_id}.`);
    return;
  }
  backendChild.stdin.write(line);
}

function spawnChild(executable, parameters, label, source, env) {
  const child = spawn(executable, parameters, {
    cwd: root, env, windowsHide: true, stdio: ['pipe', 'pipe', log ? 'pipe' : 'inherit'],
  });
  if (log) {
    forwardStream(child.stderr, process.stderr, message => log.console(source, 'stderr', message));
    child.once('close', () => { child.diagnosticsClosed = true; });
  }
  child.on('error', fail);
  child.stdin.on('error', fail);
  child.on('exit', code => {
    if (!stopping) fail(new Error(`${label} disconnected (exit ${code}).`));
  });
  child.stdout.on('end', () => {
    if (!stopping) fail(new Error(`${label} closed its event stream.`));
  });
  return child;
}

function readEvents(child, handle) {
  createInterface({ input: child.stdout }).on('line', line => {
    try {
      handle(JSON.parse(line));
    } catch (error) {
      fail(error);
    }
  });
}

function command(kind, argument = 0, width = 0, height = 0) {
  const header = Buffer.alloc(16);
  for (const [index, value] of [kind, argument, width, height].entries()) header.writeInt32LE(value, index * 4);
  tracker.stdin.write(header);
}

function mapExpired() {
  if (!rewrite || !state.expire()) return false;
  overlayMessage(`Rewrite+ ${readingLabel()} native map expired.`);
  update();
  return true;
}

function checkMapDeadline() {
  if (stopping || mapExpired() || !state.map) return;
  const remaining = Math.min(state.map.deadline - performance.now(), state.map.expires - Date.now());
  mapTimeout = setTimeout(checkMapDeadline, Math.max(1, Math.ceil(remaining)));
}

function syncMap(changed) {
  const { map } = state;
  if (!changed && mapExpiry === map?.expires) return;
  clearTimeout(mapTimeout);
  mapExpiry = map?.expires;
  if (!map) {
    command(3);
    return;
  }
  // Grant/renew a map independently of its bitmap or the dictionary. A
  // stalled renderer cannot keep even the index-only diagnostic on screen.
  command(11, lookup.gate, state.view.epoch, lookup.page ? 1 : 0);
  const expiry = Buffer.alloc(8);
  expiry.writeBigInt64LE(BigInt(mapExpiry));
  tracker.stdin.write(expiry);
  checkMapDeadline();
}

function enableMouseIfReady() {
  if (!mouseCapability || !mouseReady) return;
  command(6, 1, state.revision);
  overlayMessage('CS3 mouse lookup qualified. Hold Shift on a fresh page with eligible cells in 1920×1080 borderless.');
}

function conceal(layer) {
  layer.presented = null;
  if (layer.concealed) return;
  command(layer.concealCommand);
  layer.concealed = true;
}

function renderLayer(layer, next, key) {
  // A fresh total atomically replaces the current panel. The native presenter
  // alone owns Left Ctrl visibility, including while this frame is in flight.
  if (layer !== collectionLayer || !key || next.epoch !== layer.presented?.epoch) {
    conceal(layer);
  }
  clearTimeout(layer.timeout);
  const { webContents } = layer.surface;
  layer.waiting = Boolean(key);
  if (layer === overlayLayer && !next?.selection && layer.scene?.selection) {
    webContents.send('dismiss-lookup');
    overlayMessage('Lookup cleared.');
  }
  if (!key) {
    layer.scene = null;
    webContents.stopPainting();
    webContents.send('scene', null);
    return;
  }
  token = token % 0xFFFFFF + 1;
  layer.scene = { ...next, key, token, requestedAt: performance.now() };
  if (layer.width !== next.width) {
    layer.width = next.width;
    layer.surface.setContentSize(next.width, next.height);
  }
  webContents.startPainting();
  webContents.send('scene', layer.scene);
  layer.timeout = setTimeout(() => suppressFrame(layer, 'no current 1× overlay bitmap arrived'), 4000);
}

function moveCollection() {
  const panel = collectionLayer.presented;
  if (!panel) return;
  const offset = collectionOffset(panel, overlayLayer.scene);
  if (offset === panel.offset) return;
  panel.offset = offset;
  command(15, panel.epoch, offset);
}

function updateCollection(next) {
  const key = next?.collectionKey ?? null;
  if ((collectionLayer.scene?.key ?? null) !== key) {
    renderLayer(collectionLayer, key && { collection: next.collection, epoch: next.epoch,
      clientWidth: next.width, clientHeight: next.height, ...collectionSize(next.width) }, key);
  }
  moveCollection();
}

function disableMusic(reason) {
  clearTimeout(musicTimeout);
  clearTimeout(musicLayer.timeout);
  if (!music || stopping) return;
  music = null;
  if (state.view?.musicLayer === true) conceal(musicLayer);
  musicLayer.scene = null;
  musicLayer.waiting = false;
  overlayMessage(`OST cards unavailable. ${reason} Continuing with terminal announcements.`);
}

function mutedRewriteViewport() {
  // SetTarget can report no window before a first foreground measurement.
  // Keep the original deadlines while waiting, never across a later loss.
  return state.view && !(awaitingMusicTarget && state.view.State === 'no-target') && state.presentation();
}

function observeCard(event) {
  if (!music || stopping) return;
  const previous = music.card;
  music.observe(event);
  // Retain the track identity, but never queue an announcement for the
  // next focus or the end of a lookup. The first snapshot may still be due.
  if (rewrite && (targetLookupHeld || mutedRewriteViewport())) music.card = null;
  const card = music.current();
  if (card && card !== previous) {
    // Do not wait on storage for dialogue or for more than one observation
    // interval for a card. A late image can never replace another track.
    const artDeadline = performance.now() + 250;
    const fallback = setTimeout(() => ready(null), 250);
    function ready(art) {
      clearTimeout(fallback);
      if (stopping || music?.current() !== card || card.art !== undefined) return;
      card.decodeBudget = artDeadline - performance.now();
      card.art = card.decodeBudget > 0 ? art : null;
      updateMusic();
    }
    readCover(root, event).then(ready, () => ready(null));
  }
  updateMusic();
}

function musicGuard(scene, card, frame) {
  const guard = Buffer.alloc(frame ? 24 : 8);
  if (frame) {
    guard.writeInt32LE(scene.token);
    guard.writeInt32LE(scene.offset, 4);
    guard.writeBigInt64LE(BigInt(card.until), 8);
  }
  scene.expires = card.expires;
  guard.writeBigInt64LE(BigInt(card.expires), guard.length - 8);
  tracker.stdin.write(guard);
}

function updateMusic() {
  if (!music || stopping) return;
  clearTimeout(musicTimeout);
  const scene = musicLayer.scene;
  let card = music.current();
  if (rewrite && card && !state.bindMusicPage(card)) card = music.card = null;
  if (card) {
    const remaining = Math.min(Math.min(card.expires, card.until) - Date.now(),
      Math.min(card.deadline, card.limit) - performance.now());
    musicTimeout = setTimeout(updateMusic, Math.max(1, Math.ceil(remaining)));
  }
  if (rewrite && card?.submitted && scene && state.page?.state === 'pending') {
    // The Japanese body is unmeasured. Keep the original offscreen scene
    // and token, but never leave its native window over unverified text.
    conceal(musicLayer);
    return;
  }
  const obstacles = card && card.art !== undefined && !ocrHeld && !lookup.selection() &&
    state.musicObstacles({ reopening: card.submitted && !scene });
  // Rewrite+ stacks the card above English. Only Sen3 needs subtitle
  // measurements to place or renew a card.
  const subtitle = !rewrite && subtitleLayer.scene;
  const view = state.view;
  const offset = obstacles && (!subtitle || subtitle.visibleBox !== undefined)
    ? musicOffset(view.Width, [...obstacles, subtitle?.visibleBox]) : null;
  if (offset === null) {
    if (rewrite && obstacles) music.card = null; // A measured conflict is final.
    if (scene) renderLayer(musicLayer, null, null);
    return;
  }
  const key = `${view.epoch}:${card.id}`;
  if (key !== scene?.key) {
    const { title, album, art } = card;
    // Waiting for a safe corner or resizing a submitted card doesn't
    // make verified bytes late. It still consumes the five-second limit.
    const artUntil = Date.now() + card.decodeBudget;
    renderLayer(musicLayer, { music: { title, album, art, artUntil }, epoch: view.epoch,
      offset, ...musicSize(view.Width) }, key);
  } else if (rewrite && musicLayer.concealed && !musicLayer.waiting) {
    // Same card, epoch and now-validated page. Repaint the existing bitmap
    // without another scene, decode, artwork read or qualification.
    scene.offset = offset;
    scene.requestedAt = performance.now();
    musicLayer.waiting = true;
    musicLayer.surface.webContents.startPainting();
    musicLayer.surface.webContents.invalidate();
  } else if (scene.offset !== offset || scene.expires !== card.expires) {
    scene.offset = offset;
    if (musicLayer.presented === scene) {
      command(18, scene.epoch, scene.token, offset);
      musicGuard(scene, card, false);
    }
  }
}

function updateSubtitle(next) {
  const key = next?.subtitleKey ? JSON.stringify([next.subtitleKey, next.subtitle.area]) : null;
  if ((subtitleLayer.scene?.key ?? null) === key) return;
  if (sameVisibleSubtitle(subtitleLayer.presented, next)) {
    subtitleLayer.scene.key = key;
    if (next.subtitlePage) subtitleLayer.scene.evidenceArea = next.subtitle.area;
    frameTiming.equivalent_updates_skipped++;
    return;
  }
  renderLayer(subtitleLayer, next && { subtitle: next.subtitle, subtitleKey: next.subtitleKey,
    ...(next.subtitlePage ? { subtitlePage: next.subtitlePage } : {}),
    ...(rewrite && next.subtitle ? { lookupGate: lookup.gate, sessionId: state.map.session_id, pageId: state.map.page_id } : {}),
    watchMusic: !rewrite && Boolean(music), subtitleStatus: Boolean(next.status), width: next.width, height: next.height, epoch: next.epoch }, key);
}

function readingIdentity() {
  const session_id = state.session.session_id;
  const description = state.description;
  const block = selectedBlock();
  return description ? { session_id, surface: description.type, occurrence_id: description.occurrence_id,
    ...(state.vm ? { card_key: state.vm.card_key } : {}),
    ...(block ? { block_index: block.block_index } : {}) }
    : { session_id, page_id: state.page.page_id };
}

function selectedBlock() {
  return state.description?.blocks?.[lookup.selection()?.box.blockIndex];
}

function readingLabel() {
  const description = state.description;
  const block = selectedBlock();
  return description ? `${description.type} ${description.occurrence_id}${block ? ` block ${block.block_index}` : ''}`
    : `page ${state.page?.page_id ?? '—'}`;
}

function update() {
  if (rewrite) state.expire();
  const suppression = state.reading && state.presentation();
  const occurrence = suppression && `session ${state.session.session_id} ${readingLabel()}`;
  const suppressionLog = suppression && `Overlay suppressed (${occurrence}): ${suppression}.`;
  if (suppressionLog !== lastSuppression && suppressionLog) {
    overlayMessage(suppressionLog);
    if (!state.description) log?.suppression(state.session.session_id, state.page.page_id, suppression);
  }
  lastSuppression = suppressionLog;
  const candidate = state.lookupPage();
  const changed = lookup.setPage(candidate?.key === lookupBlocked ? null : candidate, state.map?.key);
  if (rewrite) {
    if (changed) targetLookupHeld = false;
    syncMap(changed);
  } else if (changed) {
    command(3, lookup.page ? lookup.gate : 0, state.view?.epoch ?? 0);
  }
  const selection = lookup.selection();
  const next = state.scene(selection, undefined, { lookupHeld: targetLookupHeld, lookupBlocked: !lookup.page,
    logInterrupted: collection && log.fd === undefined, popupBounds: lookup.popupBounds });
  const key = next?.overlayKey ?? null;
  if ((overlayLayer.scene?.key ?? null) !== key) {
    const targetKey = next?.target ? lookup.page.key : undefined;
    if (targetKey !== undefined && targetKey !== overlayLayer.scene?.targetKey) {
      const { session_id } = state.session;
      const { page_id, position_source: source } = state.page;
      overlayMessage(`Test target ready: session ${session_id}, page ${page_id}, ${next.target} (${source}).`);
      log?.record('test-target-ready', { session_id, page_id, form: next.target, source,
        viewport_epoch: state.view.epoch, position_revision: state.positionRevision });
    }
    if (selection) overlayMessage(`Lookup ${readingLabel()} cell ${selection.box.index}, request ${selection.id}.`);
    const wheel = selection && (rewrite || (mouseWheel && mouseReady && state.view.State === 'fullscreen-window'));
    // A notice or status repaint can keep the same dictionary request. The
    // renderer won't repeat an unchanged popup's bounds for that selection.
    const previous = selection && overlayLayer.scene?.selection?.id === selection.id ? overlayLayer.scene : null;
    renderLayer(overlayLayer, next && { ...next, targetKey, subtitle: null, subtitlePage: undefined, collection: null,
      lookupGate: lookup.gate, lookupHold, wheel: Boolean(wheel), watchPopup: Boolean(wheel || collection || state.vm?.subtitle),
      popupRect: wheel ? previous?.popupRect : null, collectionPopup: previous?.collectionPopup }, key);
  }
  if (collection) updateCollection(next);
  updateSubtitle(next);
  updateMusic();
  placements?.observe(state, subtitleLayer.scene);
  clearTimeout(noticeTimeout);
  if (next?.notice) noticeTimeout = setTimeout(update, Math.max(1, Math.ceil(next.notice.expires - performance.now()) + 1));
}

function suppressFrame(layer, reason) {
  if (layer === musicLayer) {
    overlayMessage(`OST card suppressed (${reason}).`);
    if (music) music.card = null;
    updateMusic();
    return;
  }
  const session = state.session.session_id;
  const description = layer === overlayLayer ? state.description : state.vm;
  const label = description ? readingLabel() : `page ${state.page?.page_id ?? '—'}`;
  overlayMessage(`Overlay suppressed (session ${session} ${label}): ${reason}.`);
  if (!description) log?.suppression(session, state.page?.page_id, reason);
  layer.waiting = false;
  clearTimeout(layer.timeout);
  layer.surface.webContents.stopPainting();
  conceal(layer);
  if (layer.scene?.subtitlePage) {
    layer.scene.frameError = reason;
    placements.observe(state, layer.scene);
  }
  if (rewrite && state.map) {
    if (layer === subtitleLayer) state.official = { state: 'unavailable', reason };
    else state.retire(reason);
    update();
  } else if (layer === overlayLayer && lookup.page) {
    lookupBlocked = lookup.page.key;
    update();
  }
}

function paint(layer, image) {
  const { scene } = layer;
  if (stopping || !scene || (!layer.waiting && !scene.selection) || image.isEmpty()) return;
  if (mapExpired()) return;
  if (layer === musicLayer && !music?.current()) return updateMusic();
  const rewriteSubtitle = rewrite && layer === subtitleLayer;
  if (rewriteSubtitle && (!state.map || scene.lookupGate !== lookup.gate)) return;
  if (writingFrame) {
    layer.missed = true;
    return;
  }
  const marker = image.crop({ x: 0, y: 0, width: 1, height: 1 }).toBitmap({ scaleFactor: 1 });
  if (marker.length !== 4 || marker.readUInt32LE(0) !== (0xFF000000 + scene.token)) return;
  const size = image.getSize(1);
  const scales = image.getScaleFactors();
  const { width, height, epoch } = scene;
  if (size.width !== width || size.height !== height || !scales.includes(1)) {
    suppressFrame(layer, `compositor supplied ${size.width}×${size.height} at ${scales}× for ${width}×${height}`);
    return;
  }
  let bitmap = image.toBitmap({ scaleFactor: 1 });
  if (bitmap.length !== width * height * 4) {
    if (layer === musicLayer) return suppressFrame(layer, 'unexpected byte count');
    fail(new Error('Unexpected byte count in the overlay bitmap.'));
    return;
  }
  bitmap.fill(0, 0, 4);
  if (layer === collectionLayer) {
    // Keep the measured bottom edge for collision checks. This runs only on
    // changes to the small panel, never on pointer or Shift transitions.
    let alpha = bitmap.length - 1;
    while (alpha >= 0 && !bitmap[alpha]) alpha -= 4;
    if (alpha < 0) return suppressFrame(layer, 'empty collection bitmap');
    scene.pixelHeight = Math.floor(alpha / (width * 4)) + 1;
    scene.offset = collectionOffset(scene, overlayLayer.scene);
    bitmap = bitmap.subarray(0, width * scene.pixelHeight * 4);
  }
  const sentAt = performance.now();
  if (layer.waiting) {
    const elapsed = sentAt - scene.requestedAt;
    frameTiming.scenes_painted++;
    frameTiming.first_bitmap_total_ms += elapsed;
    frameTiming.first_bitmap_max_ms = Math.max(frameTiming.first_bitmap_max_ms, elapsed);
  }
  layer.waiting = false;
  writingFrame = true;
  layer.concealed = false;
  layer.presented = scene;
  clearTimeout(layer.timeout);
  if (!scene.selection) layer.surface.webContents.stopPainting();
  const guardedLookup = scene.selection && scene.lookupHold !== undefined;
  const popupFrame = scene.mapped || (guardedLookup && scene.wheel);
  const kind = layer === musicLayer ? 17 : layer === collectionLayer ? 14 : rewriteSubtitle ? 12 : popupFrame ? 10
    : layer === subtitleLayer ? 8 : guardedLookup ? 9 : scene.selection ? 4 : 2;
  command(kind, rewriteSubtitle || scene.mapped || scene.selection ? scene.lookupGate : epoch, width, scene.pixelHeight ?? height);
  if (layer === musicLayer) {
    musicGuard(scene, music.card, true);
    const resumed = rewrite && music.card.submitted;
    music.card.submitted = true;
    log?.record(resumed ? 'music-resume' : 'music-frame', { session_id: music.session, sequence: music.card.id, viewport_epoch: epoch,
      width, height, offset: scene.offset, art_supplied: Boolean(scene.music.art),
      expires_ms: scene.expires, until_ms: music.card.until });
  } else if (layer === collectionLayer) {
    const offset = Buffer.alloc(4);
    offset.writeInt32LE(scene.offset);
    tracker.stdin.write(offset);
  } else if (rewriteSubtitle) {
    // A clear can be queued behind this bitmap. The presenter also checks
    // the host's independent page permit after the last byte arrives.
    const guard = Buffer.alloc(20);
    guard.writeUInt32LE(scene.pageId);
    guard.write(scene.sessionId, 4, 16, 'hex');
    tracker.stdin.write(guard);
  } else if (popupFrame) {
    const guard = Buffer.alloc(24);
    guard.writeInt32LE(scene.selection ? scene.lookupHold : -1);
    guard.writeInt32LE(scene.selection?.id ?? 0, 4);
    scene.popupRect?.forEach((value, index) => guard.writeInt32LE(value, 8 + index * 4));
    tracker.stdin.write(guard);
  } else if (guardedLookup) {
    const hold = Buffer.alloc(4);
    hold.writeInt32LE(scene.lookupHold);
    tracker.stdin.write(hold);
  }
  tracker.stdin.write(bitmap, error => {
    writingFrame = false;
    if (!error && !stopping && layer.scene === scene && scene.subtitle?.position === 'vm' && state.vm) {
      log?.record('vm-strip-submitted', { session_id: state.session.session_id, occurrence_id: state.vm.occurrence_id,
        card_key: state.vm.card_key, viewport_epoch: scene.epoch, left: scene.subtitle.left, top: scene.subtitle.top });
    }
    if (!stopping && layer === subtitleLayer && scene.subtitlePage && layer.scene === scene) {
      if (error) scene.frameError = 'presenter-write-failed';
      else scene.submitted = true;
      placements.observe(state, scene);
    }
    if (error) {
      fail(error);
    } else {
      const elapsed = performance.now() - sentAt;
      frameTiming.bitmaps_sent++;
      frameTiming.bytes_sent += bitmap.length;
      frameTiming.pipe_total_ms += elapsed;
      frameTiming.pipe_max_ms = Math.max(frameTiming.pipe_max_ms, elapsed);
    }
    for (const candidate of layers) {
      if (!stopping && (candidate.waiting || (candidate.missed && candidate.scene?.selection))) {
        candidate.surface.webContents.invalidate();
      }
      candidate.missed = false;
    }
  });
}

async function stop(code) {
  if (stopping) return;
  stopping = true;
  placements?.clear('shutdown');
  log?.record('overlay-stopping', { exit_code: code });
  const { surface } = overlayLayer;
  clearTimeout(mapTimeout);
  clearTimeout(musicTimeout);
  music?.reset();
  if (music && tracker?.stdin.writable) conceal(musicLayer);
  if (collection && tracker?.stdin.writable) conceal(collectionLayer);
  if (state.vm && tracker?.stdin.writable) {
    conceal(overlayLayer);
    conceal(subtitleLayer);
  }
  if ((rewrite ? state.map : lookup.page) && tracker?.stdin.writable) command(3);
  if (lookup.setPage(null) && surface && !surface.isDestroyed() && !surface.webContents.isDestroyed()) {
    surface.webContents.send('dismiss-lookup');
  }
  state.end();
  for (const layer of layers) clearTimeout(layer.timeout);
  clearTimeout(noticeTimeout);
  // Closing either child pipe is also sufficient if the Electron process is killed.
  await Promise.all([tracker, backendChild].filter(Boolean).map(child => new Promise(done => {
    // In logging modes an exited child can still have buffered stdout/stderr.
    if (child.diagnosticsClosed || !child.pid ||
        (!log && (child.exitCode !== null || child.signalCode !== null))) return done();
    const event = log ? 'close' : 'exit';
    let finished = false;
    const finish = () => {
      if (finished) return;
      finished = true;
      clearTimeout(deadline);
      child.removeListener(event, finish);
      child.removeListener('overlay-capture-stopped', finishAcknowledged);
      child.removeListener('exit', finishAcknowledged);
      child.stdout.destroy();
      child.stderr?.destroy();
      child.stdin.destroy();
      done();
    };
    const finishAcknowledged = () => {
      if (child.captureStopped && child.exitCode === 0) setImmediate(finish);
    };
    const deadline = setTimeout(() => {
      if (log) overlayMessage('Timed out draining an overlay child. Its final output may be incomplete.');
      child.kill();
      child.stderr?.destroy();
      finish();
    }, collection && child === backendChild ? 60000 : 5000);
    child.once(event, finish);
    if (log && child === backendChild && (collection || rewrite || state.options.lookup || state.options.subtitlePosition)) {
      child.once('overlay-capture-stopped', finishAcknowledged);
      child.once('exit', finishAcknowledged);
      finishAcknowledged();
    }
    if (child.exitCode === null && child.signalCode === null) child.stdin.end();
  })));
  if (collection && backendChild && backendChild.exitCode !== 0) {
    overlayMessage('Collection backend did not exit cleanly. Some evidence may be incomplete.');
    code = 1;
  }
  log?.record('presentation-timing', frameTiming);
  log?.finish(code);
  for (const layer of layers) layer.surface?.destroy();
  if (collection && backendChild?.pid) {
    try {
      if (backendChild.exitCode === null && backendChild.signalCode === null) {
        throw new Error('Backend exit unconfirmed. Archive finalization deferred.');
      }
      console.error(`Finalizing private CS3 archives for collection ${collection.launch}.`);
      await finalizeCollection(python, root, collectionEnv);
    } catch (error) {
      console.error(`Collection ${collection.launch} could not finish. ${error.message}`);
      console.error('After exit, run .\\.venv\\Scripts\\python.exe -m shizuru.sen3_archive recover from the repository with the same collection root.');
      code = 1;
    }
  }
  app.exit(code);
}

function fail(error) {
  if (stopping) return;
  overlayMessage(`Overlay stopped: ${error instanceof Error ? error.message : String(error)}`);
  void stop(1);
}

async function start() {
  if (process.versions.electron !== '44.10.1') throw new Error('Use Electron 44.10.1.');
  let runtime;
  if (values.yomitan || values['yomitan-settings']) {
    const { loadYomitan, openSettings } = require('./yomitan.cjs');
    const show = Boolean(values['yomitan-settings']);
    try {
      const archive = values['import-dictionary'] && resolve(root, values['import-dictionary']);
      if (values['import-dictionary'] !== undefined && (!/\.zip$/iu.test(archive) || !existsSync(archive))) {
        throw new Error('--import-dictionary requires an existing local ZIP.');
      }
      runtime = await loadYomitan(root, overlayMessage);
      const dictionaries = await openSettings(runtime, { show, archive, message: overlayMessage });
      overlayMessage(`Shizuru profile dictionaries ${dictionaries.map(dictionary => dictionary.title).join(', ') || '(empty)'}.`);
      if (!show && !dictionaries.length) throw new Error('Import and enable a Japanese dictionary with --yomitan-settings.');
    } catch (error) {
      if (show) throw error;
      overlayMessage(`Lookup unavailable. ${error.message} Continuing with dialogue capture.`);
      if (rewrite) overlayMessage('See README.md for GSM Yomitan setup. Enable a Japanese dictionary with --yomitan-settings.');
      if (values['mouse-lookup']) overlayMessage('Mouse lookup requires an active Yomitan profile.');
      state.options.lookup = false;
      runtime = undefined;
    }
    if (show) {
      app.once('window-all-closed', () => void stop(0));
      return;
    }
    if (stopping) return;
  }
  if (!existsSync(python) || !existsSync(presenter)) throw new Error('Complete the overlay setup in README.md.');
  const surface = createSurface(runtime?.session);
  overlayLayer.surface = surface;
  const contents = surface.webContents;
  if (runtime) {
    scrollPopup = require('./yomitan.cjs').attachPopup(contents, runtime, overlayMessage);
    contents.ipc.on('lookup-popup', (event, popup) => {
      if (stopping || event.senderFrame !== contents.mainFrame || mapExpired() ||
          !lookup.setPopup(popup.id, popup.visible, popup.bounds)) return;
      if (collection && overlayLayer.scene?.selection?.id === popup.id) {
        overlayLayer.scene.collectionPopup = popup.visible ? popup.bounds : null;
        moveCollection();
      }
      if (overlayLayer.scene?.wheel) {
        const { scene } = overlayLayer;
        const rect = popup.visible ? popupRect(popup.bounds, state.view) : null;
        if (scene?.selection?.id !== popup.id) return;
        if (rect || scene.popupRect) {
          // Tag a fresh bitmap. Never activate a wheel rectangle using an
          // earlier selection-only paint racing this asynchronous reply.
          renderLayer(overlayLayer, { ...scene, popupRect: rect }, scene.key);
        }
        if (rewrite && logMode === 'full') log.record('rewrite-popup', { ...readingIdentity(), request: popup.id,
          captured_index: scene.selection.box.index, visible: popup.visible, query: popup.query, bounds: rect });
      }
      const form = state.testTarget();
      if (form) {
        log?.record('test-target-popup', { session_id: state.session.session_id, page_id: state.page.page_id,
          form, source: state.page.position_source, request: popup.id, visible: popup.visible });
      }
      if (state.description) {
        const details = { ...readingIdentity(), request: popup.id, visible: popup.visible };
        if (state.vm && popup.visible) {
          // Record evidence of correspondence without logging either string.
          const { text, box } = lookup.selection();
          const suffix = Array.from(text).slice(box.index).join('').replace(/[\r\n]/gu, '');
          details.captured_index = box.index;
          details.matched = typeof popup.query === 'string' && popup.query.length > 0 && suffix.startsWith(popup.query);
        }
        log?.record(`${state.description.type}-popup`, details);
      }
      if (state.vm?.subtitle) update();
      if (popup.visible) {
        const label = state.description ? readingLabel() : popup.query;
        overlayMessage(`Yomitan result ${popup.id}: ${label} at ${JSON.stringify(popup.bounds)}.`, true);
        if (pendingShift && pendingShift.page === state.readingId) {
          log?.record('lookup-first-popup', { ...readingIdentity(),
            viewport_epoch: state.view.epoch, gesture: ocrGesture, source: (selectedBlock() ?? state.reading).position_source,
            provider: (selectedBlock() ?? state.reading).provider, shift_to_popup_ms: performance.now() - pendingShift.time });
        }
        pendingShift = undefined;
      }
    });
  }
  if (state.options.subtitlePosition) subtitleLayer.surface = createSurface();
  if (collection) collectionLayer.surface = createSurface(undefined, collectionSize(1920));
  if (music) {
    try { musicLayer.surface = createSurface(undefined, musicSize(1920)); }
    catch { disableMusic('Could not create the offscreen surface.'); }
  }
  await Promise.all(layers.filter(layer => layer.surface).map(layer => {
    const renderer = layer.surface.webContents;
    if (layer === subtitleLayer && !rewrite) renderer.ipc.on('subtitle-bounds', (event, id, bounds, decision, visibleBox) => {
      if (!stopping && event.senderFrame === renderer.mainFrame && layer.scene?.token === id) {
        if (decision?.invalidStrip) return suppressFrame(layer, 'VM English image unavailable');
        layer.scene.subtitleBounds = bounds;
        layer.scene.visibleBox = visibleBox;
        updateMusic();
        if (layer.scene.subtitlePage) {
          layer.scene.subtitleDecision = decision;
          placements.observe(state, layer.scene);
        }
      }
    });
    renderer.on('paint', (_event, _dirty, image) => paint(layer, image));
    if (layer === musicLayer) {
      renderer.on('render-process-gone', () => disableMusic('The card renderer exited.'));
      return layer.surface.loadFile(join(__dirname, 'music.html')).catch(() => disableMusic('Could not load the card.'));
    }
    renderer.on('render-process-gone', (_event, detail) => fail(new Error(`Renderer exited (${detail.reason}).`)));
    return layer.surface.loadFile(join(__dirname, 'surface.html'));
  }));
  if (stopping) return;
  mouseId = values['mouse-lookup'] && runtime ? randomUUID() : undefined;
  tracker = spawnChild(presenter, rewrite ? ['--rewrite'] : mouseId ? [mouseId] : [], 'Native presenter', 'presenter');
  if (values.ocr && runtime) command(5);
  readEvents(tracker, snapshot => {
    if (snapshot.mouseTiming) {
      log?.record('mouse-lookup-timing', snapshot);
      return;
    }
    if (stopping) return;
    if (snapshot.mouseCapability !== undefined) {
      mouseCapability = snapshot.mouseCapability === true;
      mouseWheel = mouseCapability && snapshot.popupWheel === true;
      if (mouseCapability && !mouseWheel) overlayMessage('Rebuild the native presenter for CS3 popup wheel scrolling.');
      enableMouseIfReady();
      return;
    }
    if (snapshot.mouseFailure !== undefined) {
      if (snapshot.revision !== state.revision) return;
      mouseReady = false;
      lookup.clearPointer();
      update();
      overlayMessage(`Mouse lookup unavailable (${snapshot.mouseFailure}). Keyboard lookup remains available.`);
      return;
    }
    if (snapshot.lookupInput !== undefined) {
      if (rewrite || (mouseWheel && mouseReady && snapshot.pointerActive)) {
        if (snapshot.epoch === state.view?.epoch && !mapExpired()) {
          if (snapshot.wheel !== undefined && snapshot.lookupHold !== lookupHold) return;
          lookup.route(snapshot, () => overlayLayer.scene?.popupRect, onInput);
        }
      } else if (snapshot.wheel === undefined) onInput(snapshot);
      return;
    }
    function onInput(snapshot) {
      if (stopping || mapExpired()) return;
      if (snapshot.epoch !== undefined && snapshot.epoch !== state.view?.epoch) return;
      lookupHold = snapshot.lookupHold;
      if (snapshot.shift && music?.card) {
        music.card = null;
        updateMusic();
      }
      // Physical Shift belongs to the viewport. A release can arrive on the
      // previous gate while the presenter is switching to a fresh page.
      const targetHoldChanged = (values['test-target'] || (rewrite && music)) && targetLookupHeld !== snapshot.shift;
      if (targetHoldChanged) targetLookupHeld = snapshot.shift;
      if (values.ocr && ocrHeld !== snapshot.shift) {
        ocrHeld = snapshot.shift;
        if (ocrHeld) ocrGesture++;
        pendingShift = ocrHeld ? { time: performance.now(), page: state.readingId } : undefined;
        sendViewport(state.view);
      }
      if (!rewrite && snapshot.pointerActive && !mouseReady) {
        if (targetHoldChanged) update();
        return;
      }
      const previous = lookup.request;
      const steps = lookup.input(snapshot);
      if (lookup.request !== previous) {
        const selection = lookup.selection();
        if (logMode === 'full' && selection && (rewrite || state.description || (snapshot.pointerActive && lookup.pointerSelected))) {
          const block = selectedBlock();
          const type = rewrite ? 'rewrite-selection' : state.description ? `${state.description.type}-selection` : 'mouse-lookup-selection';
          log?.record(type, { ...readingIdentity(),
            viewport_epoch: snapshot.epoch, position_revision: block?.position_revision ?? state.readingRevision,
            input: rewrite ? 'cursor' : lookup.pointerSelected ? 'mouse' : 'keyboard',
            source: (block ?? state.reading).position_source, captured_index: selection.box.index, request: selection.id });
        }
        const form = selection && state.testTarget();
        if (form) {
          const input = lookup.pointerSelected ? 'mouse' : 'keyboard';
          log?.record('test-target-selection', { session_id: state.session.session_id, page_id: state.page.page_id,
            form, source: state.page.position_source, input, captured_index: selection.box.index,
            lookup_index: selection.box.lookupIndex ?? selection.box.index, request: selection.id,
            viewport_epoch: state.view.epoch, position_revision: state.positionRevision });
        }
      }
      if (lookup.request !== previous || targetHoldChanged) update();
      if (steps) {
        const { id } = lookup.selection();
        void scrollPopup(id, steps).then(result => {
          if (!stopping && lookup.request === id && result && log && !mapExpired()) {
            if (snapshot.wheel !== undefined && logMode === 'full') {
              log.record(rewrite ? 'rewrite-scroll' : 'mouse-lookup-scroll', { ...readingIdentity(),
                request: id, input: 'wheel', steps, ...result });
            }
            overlayMessage(`Lookup scroll ${id}: ${result.before} to ${result.after}, max ${result.max}.`);
          }
        }).catch(error => { if (!stopping && lookup.request === id) overlayMessage(`Lookup scroll: ${error.message}`); });
      }
    }
    if (state.view?.epoch !== snapshot.epoch) {
      targetLookupHeld = false;
      ocrHeld = false;
      pendingShift = undefined;
    }
    const previousView = state.view;
    state.viewport(snapshot);
    if (music && state.view === snapshot) {
      if (snapshot.musicLayer !== true) disableMusic('Rebuild the native presenter with npm.cmd --prefix overlay run build:native.');
      else if (rewrite && state.options.rewritePolicy && snapshot.rewriteMusicAboveEnglish !== true) {
        disableMusic('Rebuild the native presenter with npm.cmd --prefix overlay run build:native to show Rewrite+ cards above English.');
      } else if (rewrite) {
        if (mutedRewriteViewport() || (!awaitingMusicTarget && previousView?.epoch !== snapshot.epoch)) music.card = null;
        if (snapshot.State !== 'no-target') awaitingMusicTarget = false;
      } else if (!['windowed', 'fullscreen-window'].includes(snapshot.State)) music.card = null;
    }
    if (collection && state.view === snapshot && snapshot.collectionLayer !== true) {
      fail(new Error('Rebuild the native presenter for the Left Ctrl collection panel with npm --prefix overlay run build:native.'));
      return;
    }
    if (rewrite && state.view === snapshot && snapshot.rewriteInput !== true) {
      fail(new Error('Rebuild the native presenter for Rewrite+ lookup.'));
      return;
    }
    if (state.options.rewritePolicy && state.view === snapshot && snapshot.rewriteSubtitles !== true) {
      overlayMessage('Rewrite+ English unavailable. Rebuild the native presenter with npm --prefix overlay run build:native.');
      state.options.rewritePolicy = state.options.subtitlePosition = undefined;
    }
    if (state.options.subtitlePosition && state.view === snapshot && snapshot.subtitleLayer !== true) {
      fail(new Error('Rebuild the native presenter for official English presentation.'));
      return;
    }
    if (state.view === snapshot) sendViewport(snapshot);
    if (mouseId && !mouseCapability && state.view === snapshot) {
      mouseId = undefined;
      mouseReady = false;
      overlayMessage('Mouse lookup unavailable. Rebuild the native presenter. Keyboard lookup remains available.');
    }
    const viewport = state.viewportStatus();
    if (viewport !== lastViewport) {
      overlayMessage(`Overlay viewport: ${viewport}.`);
      if (mouseId && viewport === 'full-client windowed') {
        overlayMessage('Mouse lookup requires 1920×1080 borderless CS3. Keyboard lookup remains available.');
      }
      lastViewport = viewport;
    }
    update();
  });
  const parameters = ['-m', 'shizuru', ...(rewrite ? ['--game', 'rewrite'] : []), '--overlay-backend'];
  if (observeMusic) parameters.push('--ost');
  if (music) parameters.push('--overlay-ost-cards');
  if (values['shadow-native']) parameters.push('--shadow-native');
  if (values.specimens) parameters.push('--specimens');
  if (values.ocr && (runtime || values.specimens)) {
    parameters.push('--overlay-ocr');
    if (values['hybrid-ocr']) parameters.push('--overlay-hybrid-ocr');
  }
  if (log) parameters.push('--overlay-log');
  if (runtime) parameters.push('--overlay-lookup');
  if (mouseId) parameters.push('--overlay-mouse-lookup', mouseId);
  if (state.options.rewritePolicy) {
    parameters.push('--overlay-rewrite-english', state.options.rewritePolicy);
  } else if (state.options.subtitlePosition) {
    parameters.push('--overlay-official-index',
      resolve(root, values['official-index'] ?? '.local/cs3-localization.json.gz'));
  }
  if (autoSubtitles) parameters.push('--overlay-auto-subtitles');
  if (collection) collectionEnv = collectionEnvironment(collection, log, state.options.subtitlePosition);
  backendChild = spawnChild(python, parameters, 'Capture backend', 'backend', collectionEnv);
  sendViewport();
  readEvents(backendChild, event => {
    if (event.type === 'music') {
      observeCard(event);
      return;
    }
    if (event.type === 'collection-counts') {
      if (!collection) return;
      log.record(event.type, event);
      if (!stopping) {
        state.backend(event);
        update();
      }
      return;
    }
    if (event.type === 'overlay-capture-stopped') {
      backendChild.captureStopped = true;
      backendChild.emit('overlay-capture-stopped');
      return;
    }
    if (event.type === 'mouse-lookup') {
      if (stopping || !mouseId || event.session_id !== state.session?.session_id) return;
      const { type, ...detail } = event;
      log?.record('mouse-lookup-adapter', detail);
      mouseReady = event.state === 'ready';
      if (!mouseReady) {
        if (mouseCapability) command(6, 0, state.revision);
        lookup.clearPointer();
        update();
        overlayMessage(`Mouse lookup unavailable (${event.reason}). Keyboard lookup remains available.`);
      } else enableMouseIfReady();
      return;
    }
    if (event.type === 'vm' || event.type === 'vm-hook') {
      if (stopping || !state.session || event.session_id !== state.session.session_id) return;
      // Never spread the payload into logs. It contains both private text and
      // the original localized pixels, neither of which belongs in diagnostics.
      const { type, session_id, state: status, reason, occurrence_id, captured_ns, viewport_epoch, card_key } = event;
      const detail = { session_id, state: status, reason, occurrence_id, captured_ns, viewport_epoch, card_key };
      if (type === 'vm') {
        const previous = state.vm;
        state.backend(event);
        if (status === 'displayed') {
          const vm = state.vm !== previous ? state.vm : null;
          Object.assign(detail, { accepted: Boolean(vm), position_source: vm?.position_source,
            block_count: vm?.blocks.length, cell_count: vm?.cells.length, english: Boolean(vm?.subtitle) });
        }
        update();
      }
      log?.record(type, detail);
      console.error(JSON.stringify({ type, ...detail }));
      return;
    }
    if (['notebook', 'notebook-hook', 'notebook-ocr', 'notebook-native',
      'book', 'book-hook', 'book-ocr', 'book-native',
      'profile', 'profile-hook', 'profile-ocr', 'profile-native',
      'quest', 'quest-hook', 'quest-native',
      'battle', 'battle-hook', 'battle-ocr', 'battle-native'].includes(event.type)) {
      if (stopping || event.session_id !== state.session?.session_id) return;
      const { type, cells, text, identity, lookup_text, lookup_indices, ...detail } = event;
      if (cells) detail.cell_count = cells.length;
      log?.record(type, detail);
      console.error(JSON.stringify({ type, ...detail }));
      if (['notebook', 'battle', 'book', 'profile', 'quest'].includes(type)) {
        state.backend(event);
        update();
      }
      return;
    }
    if (event.type === 'active-voice-hook' || event.type === 'active-voice' ||
        event.type === 'translation-active-voice' || event.type === 'translation-provider' ||
        event.type === 'translation-page' || event.type === 'translation-battle' ||
        event.type === 'translation-quest') {
      if (stopping || event.session_id !== state.session?.session_id) return;
      const { type, text, ...metadata } = event;
      log?.record(type, metadata);
      if (type === 'active-voice-hook') {
        if (event.state !== 'ready') overlayMessage('Active Voice display observer unavailable.');
      } else if (type === 'translation-provider') {
        const label = event.provider === 'cs3-active-voice' ? 'Active Voice English'
          : event.provider === 'cs3-quest' ? 'Quest English'
          : event.provider === 'cs3-battle' ? 'Battle panel English' : 'Local official English';
        overlayMessage(event.state === 'ready' ? `${label} is ready.`
          : `${label} unavailable (${event.reason}).`, event.state === 'ready');
      } else {
        state.backend(event);
        if (rewrite && state.official === event && event.state === 'unavailable') {
          overlayMessage(`Rewrite+ ${readingLabel()} English unavailable (${event.reason}).`);
        }
        if (type === 'translation-page' && autoSubtitles) sendViewport(state.view);
        update();
      }
      return;
    }
    if (event.type === 'subtitle-area') {
      if (stopping) return;
      const { type, ...detail } = event;
      log?.record(type, detail);
      state.backend(event);
      update();
      return;
    }
    if (event.type === 'position-shadow') {
      log?.backend(event);
      console.error(JSON.stringify(event));
      return;
    }
    if (event.type === 'position-ocr' || event.type === 'position-native') {
      const { type, ...detail } = event;
      log?.record(type, detail);
      console.error(JSON.stringify(event));
      if (event.type === 'position-native') {
        state.backend(event);
        update();
      }
      return;
    }
    if (log) {
      if (event.type === 'terminal-dialogue') {
        process.stderr.write(event.message);
        log.console('capture', 'stdout', event.message, true);
        return;
      }
      log.backend(event);
      if (rewrite && logMode === 'full' && event.type === 'active-page' && event.state !== 'renewed') {
        const { type, cells, text, lookup_text, terminal_diagnostic, ...detail } = event;
        const row_starts = Array.isArray(cells) ? cells.flatMap((cell, i) =>
          i === 0 || cell?.y !== cells[i - 1]?.y ? [cell?.index] : []) : undefined;
        log.record('rewrite-map', { ...detail, cell_count: cells?.length, row_starts });
      }
      if (event.terminal_diagnostic !== undefined) {
        const message = `${event.terminal_diagnostic}\n`;
        process.stderr.write(message);
        log.console('backend', 'stderr', message, true);
        delete event.terminal_diagnostic;
        delete event.text;
      }
    }
    if (stopping) return;
    const previous = state.revision;
    state.backend(event);
    if (state.revision !== previous) {
      awaitingMusicTarget = true;
      music?.reset(state.session?.session_id);
      updateMusic();
      mouseReady = false;
      command(1, state.session?.pid ?? 0, state.revision);
    }
    update();
  });
}

if (!controlPipe) {
  console.error('Start the overlay with npm --prefix overlay start.');
  app.exit(1);
} else if (!app.requestSingleInstanceLock()) {
  console.error('A Shizuru diagnostic overlay is already running.');
  app.exit(1);
} else {
  if (logMode) {
    const revision = spawnSync('git', ['rev-parse', 'HEAD'], {
      cwd: root, encoding: 'utf8', windowsHide: true, timeout: 2000,
    });
    if (collection && !values.log) console.error('CS3 specimen collection includes a private failure log (--log=failed).');
    log = new DiagnosticLog(collection?.logs ?? join(root, '.local', 'logs'), logMode, {
      ...(collection ? { collection_launch: collection.launch } : {}),
      git_head: revision.status === 0 ? revision.stdout.trim() : 'unknown',
      electron: process.versions.electron ?? 'unknown',
      shadow_native: Boolean(values['shadow-native']),
      ocr: Boolean(values.ocr),
      hybrid_ocr: Boolean(values['hybrid-ocr']),
      mouse_lookup: Boolean(values['mouse-lookup']),
      ...(observeMusic ? { ost: true, ost_cards: Boolean(music) } : {}),
      ...state.options,
    }, message => console.error(message));
  }
  process.on('uncaughtException', fail);
  process.on('unhandledRejection', fail);
  app.on('window-all-closed', () => {});
  const parent = createConnection(controlPipe);
  parent.on('end', () => void stop(0));
  parent.on('error', fail);
  parent.resume();
  process.on('SIGINT', () => void stop(0));
  process.on('SIGTERM', () => void stop(0));
  app.whenReady().then(() => stopping ? undefined : start()).catch(fail);
}
