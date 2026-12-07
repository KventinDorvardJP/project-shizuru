const assert = require('node:assert/strict');
const { EventEmitter } = require('node:events');
const { PassThrough } = require('node:stream');
const { spawn } = require('node:child_process');
const { createServer } = require('node:net');
const { randomUUID } = require('node:crypto');
const { join } = require('node:path');
const { mkdtempSync, rmSync } = require('node:fs');
const { tmpdir } = require('node:os');

if (process.versions.electron) {
  const { app, BrowserWindow } = require('electron/main');
  const pipe = '\\\\.\\pipe\\shizuru-resize-test-' + randomUUID();
  const profile = process.argv[2];
  const setPath = app.setPath.bind(app);
  app.setPath = (key, value) => setPath(key, key === 'userData' ? profile : value);
  const resize = BrowserWindow.prototype.setContentSize;
  BrowserWindow.prototype.setContentSize = function(width, height) {
    // Leave the compositor at 1080p when the first scene needs a 720p viewport.
    if (width !== 1280) resize.call(this, width, height);
  };

  function worker() {
    const child = Object.assign(new EventEmitter(), {
      pid: 123, exitCode: null, signalCode: null, stdin: new PassThrough(), stdout: new PassThrough(),
    });
    child.stdin.on('end', () => {
      child.exitCode = 0;
      child.stdout.end();
      child.emit('exit', 0);
    });
    child.send = event => child.stdout.write(JSON.stringify(event) + '\n');
    return child;
  }

  const tracker = worker();
  const backend = worker();
  backend.stdin.resume();
  const session = { type: 'session-start', session_id: 'fixture', pid: 123 };
  const view = { pid: 123, revision: 1, epoch: 1, epoch_ns: '100', State: 'windowed',
    X: 0, Y: 0, Width: 1280, Height: 720, Dpi: 96 };
  let suppressed = false;
  const report = console.error;
  const deadline = setTimeout(() => {
    report('Timed out waiting for the overlay to recover from a missing resize.');
    app.exit(1);
  }, 12000);
  const server = createServer(socket => {
    server.close();
    tracker.stdin.on('data', bytes => {
      if (bytes.length !== 1920 * 1080 * 4) return;
      assert.equal(suppressed, true, 'presentation requires a matched resize');
      clearTimeout(deadline);
      console.log('Overlay suppressed a missing resize and resumed at 1080p.');
      socket.end();
    });
    console.error = message => {
      report(message);
      if (String(message).includes('no current 1× overlay bitmap arrived')) {
        suppressed = true;
        setImmediate(() => tracker.send({ ...view, epoch: 2, epoch_ns: '200',
          State: 'fullscreen-window', Width: 1920, Height: 1080 }));
      }
    };
  });
  server.listen(pipe, () => {
    require('node:child_process').spawn = program => {
      if (program.endsWith('Presenter.exe')) return tracker;
      setImmediate(() => {
        backend.send(session);
        tracker.send(view);
      });
      return backend;
    };
    process.argv.splice(2, Infinity, `--control-pipe=${pipe}`, '--full-client');
    require('../overlay/main.cjs');
  });
} else {
  const executable = require('../overlay/node_modules/electron');
  const profile = mkdtempSync(join(tmpdir(), 'shizuru-resize-test-'));
  const env = { ...process.env, ELECTRON_NO_ATTACH_CONSOLE: '1' };
  delete env.ELECTRON_RUN_AS_NODE;
  const child = spawn(executable, [__filename, profile], { env, stdio: ['ignore', 'pipe', 'pipe'] });
  child.stdout.pipe(process.stdout);
  child.stderr.pipe(process.stderr);
  child.on('close', code => {
    rmSync(profile, { recursive: true, force: true, maxRetries: 4 });
    process.exitCode = code ?? 1;
  });
}
