// Electron launcher adapted from kiseki-texthooker lookup/launch.cjs.
const { spawn } = require('node:child_process');
const { randomUUID } = require('node:crypto');
const { createServer } = require('node:net');
const { parseArgs } = require('node:util');

function launch() {
  const { values } = parseArgs({ options: {
    help: { type: 'boolean', short: 'h' },
    'full-client': { type: 'boolean' },
    indices: { type: 'boolean' },
    'no-status': { type: 'boolean' },
    'no-boundaries': { type: 'boolean' },
  } });
  if (values.help) {
    console.log('npm --prefix overlay start -- --full-client [--indices] [--no-status] [--no-boundaries]');
    console.log('--full-client confirms the game uses an unletterboxed windowed viewport.');
    return;
  }
  if (process.platform !== 'win32' || process.arch !== 'x64') throw new Error('Use Windows x64.');
  const executable = require('electron');
  const env = { ...process.env };
  delete env.ELECTRON_RUN_AS_NODE;
  env.ELECTRON_NO_ATTACH_CONSOLE = '1';
  // On Windows, a GUI Electron process can receive a dummy process.stdin even with
  // a redirected handle. Use a private named pipe to signal shutdown and parent death.
  const pipe = String.raw`\\.\pipe\shizuru-${randomUUID()}`;
  let socket;
  let stopping = false;
  const server = createServer(peer => {
    socket = peer;
    server.close();
    peer.on('error', () => {});
    if (stopping) peer.end();
  });
  const stop = () => {
    stopping = true;
    socket?.end();
  };
  server.on('error', error => {
    console.error(`Overlay launch failed: ${error.message}`);
    process.exitCode = 1;
  });
  server.listen(pipe, () => {
    const child = spawn(executable, [__dirname, `--control-pipe=${pipe}`, ...process.argv.slice(2)], {
      env, stdio: ['ignore', 'pipe', 'pipe'],
    });
    child.stdout.pipe(process.stdout);
    child.stderr.pipe(process.stderr);
    child.on('error', error => { console.error(error.message); process.exitCode = 1; server.close(); });
    child.on('exit', code => {
      server.close();
      socket?.destroy();
      process.exitCode = code ?? 1;
      // Let buffered diagnostics drain, even if an inherited Windows handle keeps
      // the stream open after the child process has exited.
      const deadline = setTimeout(() => {
        child.stdout.destroy();
        child.stderr.destroy();
      }, 1000);
      child.once('close', () => clearTimeout(deadline));
    });
  });
  process.on('SIGINT', stop);
  process.on('SIGTERM', stop);
}

try {
  launch();
} catch (error) {
  console.error(`Overlay launch failed: ${error.message}`);
  process.exitCode = 1;
}
