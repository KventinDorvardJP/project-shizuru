// Electron launcher adapted from kiseki-texthooker lookup/launch.cjs.
const { spawn } = require('node:child_process');
const { randomUUID } = require('node:crypto');
const { createServer } = require('node:net');
const { parseOptions } = require('./options.cjs');

function launch() {
  const values = parseOptions(process.argv.slice(2));
  if (values.help) {
    console.log('npm --prefix overlay start -- --full-client [--indices] [--no-status] [--no-boundaries] [--log | --log=failed]');
    console.log('For Rewrite+ use --game rewrite --full-client with --indices or --gameplay and --yomitan, --official-english or both.');
    console.log('Rewrite+ shows English at top center. --rewrite-policy strict (default) or record-candidate selects the page checks.');
    console.log('In Rewrite+, hold Shift and hover with the game cursor. Scroll with the wheel over the popup.');
    console.log('--full-client confirms the game fills its physical client without letterboxing.');
    console.log('--gameplay shows enabled subtitles, active lookup and brief native positioning failure notices.');
    console.log('--test-target p-prefix or --test-target prefix-composition highlights native pages ready for lookup.');
    console.log('Test targets require --full-client --indices --yomitan, status and borders.');
    console.log('--shadow-native reports the additional native mapper in diagnostic output.');
    console.log('--ost enables music announcements for CS3 or Rewrite+ in the terminal and brief cards with --full-client.');
    console.log('--ost-terminal enables terminal announcements for CS3 or Rewrite+ BGM.');
    console.log('--specimens collects private CS3 evidence and a session archive with a diagnostic log (--log=failed by default).');
    console.log('Hold Left Ctrl to view saved failure counts during CS3 collection.');
    console.log('--ocr enables local Japanese OCR for lookup or specimen collection.');
    console.log('--hybrid-ocr tries a textbox crop, full-client Windows OCR and optional local PP-OCRv5.');
    console.log('--full-client --yomitan enables lookup at 1280×720 or 1920×1080. Rewrite+ also supports a windowed 720p client scaled to 1600×900 at 125%.');
    console.log('--mouse-lookup adds Shift-held pointer targeting to Yomitan in 1920×1080 borderless CS3.');
    console.log('For CS3, --full-client --official-english enables subtitles from .local/cs3-localization.json.gz.');
    console.log('--official-index <path> selects a prepared index. --subtitle-position auto|top|bottom defaults to auto.');
    console.log('--yomitan-settings [--import-dictionary <local zip>] opens the isolated Yomitan profile.');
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
