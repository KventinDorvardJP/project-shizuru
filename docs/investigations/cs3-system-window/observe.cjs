// Use the normal overlay, control pipe and backend shutdown sequence.
const cp = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const overlay = path.resolve(__dirname, '../../../overlay');
const spawn = cp.spawn;
if (process.versions.electron) {
  cp.spawn = (exe, args, options) => spawn(exe,
    args.slice(0, 3).join(' ') === '-m shizuru --overlay-backend'
      ? [path.join(__dirname, 'observe.py'), ...args.slice(2)] : args, options);
  require(path.join(overlay, 'main.cjs'));
} else {
  cp.spawn = (exe, args, options) => spawn(exe,
    args[0] === overlay ? [__filename, ...args.slice(1)] : args, options);
  require(path.join(overlay, 'launch.cjs'));
  // A hidden, agent-managed launch can use a fresh local stop file instead of Ctrl+C.
  const stop = process.env.SHIZURU_SYSTEM_STOP;
  if (stop) {
    const timer = setInterval(() => {
      if (fs.existsSync(stop)) {
        clearInterval(timer);
        process.emit('SIGINT');
      }
    }, 200);
    timer.unref();
  }
}
cp.spawn = spawn;
