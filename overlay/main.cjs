// Offscreen software bitmaps and the Win32 frame pipe follow kiseki-texthooker lookup/main.cjs
// and Rewrite Reader src/main.cjs. Only local diagnostic scenes are rendered.
const { app } = require('electron/main');
const { spawn } = require('node:child_process');
const { existsSync, mkdirSync } = require('node:fs');
const { createConnection } = require('node:net');
const { join, resolve } = require('node:path');
const { createInterface } = require('node:readline');
const { OverlayState, viewportStatus } = require('./state.cjs');
const { configureSurface, createSurface } = require('./surface.cjs');

const root = resolve(__dirname, '..');
const python = join(root, '.venv', 'Scripts', 'python.exe');
const presenter = join(__dirname, 'native', 'bin', 'Release', 'net10.0-windows', 'Presenter.exe');
const args = new Set(process.argv.slice(2));
const controlPipe = process.argv.slice(2).find(arg => arg.startsWith('--control-pipe='))?.slice(15);
const state = new OverlayState({
  fullClient: args.has('--full-client'),
  boundaries: !args.has('--no-boundaries'),
  indices: args.has('--indices'),
  status: !args.has('--no-status'),
});
const profile = join(root, '.local', 'overlay-electron');
mkdirSync(profile, { recursive: true });
app.setPath('userData', profile);
configureSurface();

let surface;
let backendChild;
let tracker;
let stopping = false;
let scene;
let sceneKey;
let token = 0;
let waitingForFrame = false;
let writingFrame = false;
let clearQueued = false;
let paintTimeout;
let lastViewport;
let lastSuppression;

function spawnChild(executable, parameters, label) {
  const child = spawn(executable, parameters, { cwd: root, windowsHide: true, stdio: ['pipe', 'pipe', 'inherit'] });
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
    if (stopping) return;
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

function conceal() {
  if (clearQueued) return;
  command(0);
  clearQueued = true;
}

function update() {
  const suppression = state.page && state.presentation();
  const occurrence = suppression && `session ${state.session.session_id} page ${state.page.page_id}`;
  const suppressionLog = suppression && `Overlay suppressed (${occurrence}): ${suppression}.`;
  if (suppressionLog !== lastSuppression && suppressionLog) console.error(suppressionLog);
  lastSuppression = suppressionLog;
  const next = state.scene();
  if (sceneKey === next?.key) return;
  sceneKey = next?.key;
  conceal();
  clearTimeout(paintTimeout);
  waitingForFrame = Boolean(next);
  if (!next) {
    surface.webContents.stopPainting();
    scene = null;
    return;
  }
  token = token % 0xFFFFFF + 1;
  scene = { ...next, token };
  surface.webContents.startPainting();
  surface.webContents.send('scene', scene);
  paintTimeout = setTimeout(() => fail(new Error('No current 1× overlay bitmap arrived.')), 4000);
}

function paint(_event, _dirty, image) {
  if (stopping || !waitingForFrame || writingFrame || image.isEmpty()) return;
  const size = image.getSize(1);
  const scales = image.getScaleFactors();
  const { width, height, epoch } = scene;
  if (size.width < width || size.height < height || !scales.includes(1)) {
    const identity = `session ${state.session.session_id} page ${state.page?.page_id ?? '—'}`;
    console.error(`Overlay suppressed (${identity}): compositor supplied ${size.width}×${size.height} at ${scales}× for ${width}×${height}.`);
    waitingForFrame = false;
    clearTimeout(paintTimeout);
    surface.webContents.stopPainting();
    return;
  }
  const marker = image.crop({ x: 0, y: 0, width: 1, height: 1 }).toBitmap({ scaleFactor: 1 });
  if (marker.length !== 4 || marker.readUInt32LE(0) !== (0xFF000000 + scene.token)) return;
  const bitmap = image.crop({ x: 0, y: 0, width, height }).toBitmap({ scaleFactor: 1 });
  if (bitmap.length !== width * height * 4) {
    fail(new Error('Unexpected byte count in the overlay bitmap.'));
    return;
  }
  bitmap.fill(0, 0, 4);
  waitingForFrame = false;
  writingFrame = true;
  clearQueued = false;
  clearTimeout(paintTimeout);
  surface.webContents.stopPainting();
  command(2, epoch, width, height);
  tracker.stdin.write(bitmap, error => {
    writingFrame = false;
    if (error) fail(error);
    if (!stopping && waitingForFrame) surface.webContents.invalidate();
  });
}

async function stop(code) {
  if (stopping) return;
  stopping = true;
  state.end();
  clearTimeout(paintTimeout);
  // Closing either child pipe is also sufficient if the Electron process is killed.
  await Promise.all([tracker, backendChild].filter(Boolean).map(child => new Promise(done => {
    if (child.exitCode !== null || child.signalCode !== null || !child.pid) return done();
    const finish = () => {
      clearTimeout(deadline);
      child.removeListener('exit', finish);
      child.stdout.destroy();
      child.stdin.destroy();
      done();
    };
    const deadline = setTimeout(() => {
      child.kill();
      finish();
    }, 5000);
    child.once('exit', finish);
    child.stdin.end();
  })));
  surface?.destroy();
  app.exit(code);
}

function fail(error) {
  if (stopping) return;
  console.error(`Overlay stopped: ${error instanceof Error ? error.message : String(error)}`);
  void stop(1);
}

async function start() {
  if (process.versions.electron !== '44.10.1') throw new Error('Use Electron 44.10.1.');
  if (!existsSync(python) || !existsSync(presenter)) throw new Error('Complete the overlay setup in README.md.');
  surface = createSurface();
  const contents = surface.webContents;
  contents.on('paint', paint);
  contents.on('render-process-gone', (_event, detail) => fail(new Error(`Renderer exited (${detail.reason}).`)));
  await surface.loadFile(join(__dirname, 'surface.html'));
  if (stopping) return;
  tracker = spawnChild(presenter, [], 'Native presenter');
  readEvents(tracker, snapshot => {
    state.viewport(snapshot);
    const viewport = viewportStatus(state.view, state.options.fullClient);
    if (viewport !== lastViewport) {
      console.error(`Overlay viewport: ${viewport}.`);
      lastViewport = viewport;
    }
    update();
  });
  backendChild = spawnChild(python, ['-m', 'shizuru', '--overlay-backend'], 'Capture backend');
  readEvents(backendChild, event => {
    const previous = state.revision;
    state.backend(event);
    if (state.revision !== previous) command(1, state.session?.pid ?? 0, state.revision);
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
  process.on('uncaughtException', fail);
  process.on('unhandledRejection', fail);
  const parent = createConnection(controlPipe);
  parent.on('end', () => void stop(0));
  parent.on('error', fail);
  parent.resume();
  process.on('SIGINT', () => void stop(0));
  process.on('SIGTERM', () => void stop(0));
  app.whenReady().then(() => stopping ? undefined : start()).catch(fail);
}
