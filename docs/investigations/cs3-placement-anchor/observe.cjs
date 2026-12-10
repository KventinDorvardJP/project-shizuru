// Explicit diagnostic entry. Reuse both production launchers and their shutdown pipe.
// Redirect only the next stage's entry point in this process.
const cp = require('node:child_process');
const path = require('node:path');
const overlay = path.resolve(__dirname, '../../../overlay');
const spawn = cp.spawn;
if (process.versions.electron) {
  cp.spawn = (exe, args, options) => {
    if (args[0] === '-m' && args[1] === 'shizuru' && args[2] === '--overlay-backend') {
      return spawn(exe, [path.join(__dirname, 'observe.py'), ...args.slice(2)], options);
    }
    return spawn(exe, args, options);
  };
  require(path.join(overlay, 'main.cjs'));
} else {
  cp.spawn = (exe, args, options) => spawn(exe,
    args[0] === overlay ? [__filename, ...args.slice(1)] : args, options);
  process.stdin.on('data', () => { process.stdin.pause(); process.emit('SIGINT'); });
  require(path.join(overlay, 'launch.cjs'));
}
cp.spawn = spawn;
