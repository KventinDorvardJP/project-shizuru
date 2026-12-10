// One synthetic 1080p pointer hit through the installed local dictionary.
// Supply a JMdict zip when the private fixture profile is empty.
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const { join, resolve } = require('node:path');
const root = resolve(__dirname, '../../..');
if (!process.versions.electron) {
  const env = { ...process.env, ELECTRON_NO_ATTACH_CONSOLE: '1' };
  delete env.ELECTRON_RUN_AS_NODE;
  const child = spawnSync(require(join(root, 'overlay/node_modules/electron')),
    [__filename, ...process.argv.slice(2)], { env, stdio: 'inherit' });
  if (child.error) throw child.error;
  process.exitCode = child.status ?? 1;
} else {
  const { app } = require('electron/main');
  const { configureSurface, createSurface } = require('../../../overlay/surface.cjs');
  const { loadYomitan, openSettings, attachPopup } = require('../../../overlay/yomitan.cjs');
  const { PointerLookup } = require('./pointer.cjs');
  configureSurface();
  app.setPath('userData', join(root, '.local/i25-popup-profile'));
  app.on('window-all-closed', () => {});
  app.whenReady().then(async () => {
    const runtime = await loadYomitan(root, console.log);
    const archive = process.argv[2] && resolve(process.argv[2]);
    const dictionaries = await openSettings(runtime, { show: false, archive, message: console.log });
    assert.ok(dictionaries.length, 'Pass the local JMdict ZIP path');
    const window = createSurface(runtime.session);
    const contents = window.webContents;
    attachPopup(contents, runtime, console.log);
    const lookup = new PointerLookup();
    lookup.setPage({ key: 'fixture:1:1:1', text: '𠮷\n東京', indices: [0, 1, 7, 8],
      cells: [{ index: 7, x: 900, y: 300, width: 30, height: 40 }] });
    lookup.input({ lookupInput: lookup.gate, shift: true, keys: [], pointer: [914, 319] });
    const selection = lookup.selection();
    assert.equal(selection.box.lookupIndex, 2);
    contents.ipc.on('lookup-popup', (_, popup) => {
      if (!popup.visible || !lookup.setPopup(popup.id, true)) return;
      assert.match(popup.query, /^東京/u);
      console.log(JSON.stringify({ captured: selection.box.index, projected: selection.box.lookupIndex, popup }));
      app.exit(0);
    });
    await window.loadFile(join(root, 'overlay/surface.html'));
    // Give the GSM content script time to install its lookup-point listener.
    await new Promise(done => setTimeout(done, 1800));
    contents.startPainting();
    contents.send('scene', { width: 1920, height: 1080, token: 1, boundaries: true, indices: true,
      cells: [], status: null, selection });
    setTimeout(() => { console.error('No current popup'); app.exit(1); }, 10000);
  }).catch(error => { console.error(error); app.exit(1); });
}
