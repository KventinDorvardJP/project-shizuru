// Explicit research entry using the production launcher, options and shutdown pipe.
const cp = require('node:child_process');
const { randomUUID } = require('node:crypto');
const path = require('node:path');
const root = path.resolve(__dirname, '../../..');
const overlay = path.join(root, 'overlay');
const spawn = cp.spawn;
if (process.versions.electron) {
  const lookup = require(path.join(overlay, 'lookup-state.cjs'));
  lookup.LookupState = require('./pointer.cjs').PointerLookup;
  cp.spawn = (exe, args, options) => {
    if (args[0] === '-m' && args[1] === 'shizuru' && args[2] === '--overlay-backend') {
      return spawn(exe, [path.join(__dirname, 'backend.py'), ...args.slice(2)], options);
    }
    if (exe === path.join(overlay, 'native/bin/Release/net10.0-windows/Presenter.exe')) {
      return spawn(path.join(root, '.local/i25-presenter/bin/Release/net10.0-windows/Presenter.exe'), args, options);
    }
    return spawn(exe, args, options);
  };
  require(path.join(overlay, 'main.cjs'));
} else {
  const values = require(path.join(overlay, 'options.cjs')).parseOptions(process.argv.slice(2));
  if (!['full-client', 'indices', 'yomitan', 'hybrid-ocr', 'official-english', 'log'].every(k => values[k]) ||
      values.specimens || values['no-status'] || values['no-boundaries'] || values['shadow-native']) {
    throw new Error('Use the combined diagnostic flags listed in the study.');
  }
  process.env.SHIZURU_MOUSE_STUDY = 'Local\\ShizuruMouse-' + randomUUID();
  cp.spawn = (exe, args, options) => spawn(exe, args[0] === overlay ? [__filename, ...args.slice(1)] : args, options);
  require(path.join(overlay, 'launch.cjs'));
}
cp.spawn = spawn;
