const assert = require('node:assert/strict');
const { join } = require('node:path');

const overlay = join(__dirname, '..', 'overlay');
if (process.versions.electron) {
  const { app } = require('electron/main');
  const { configureSurface, createSurface } = require(join(overlay, 'surface.cjs'));
  const fail = error => { console.error(error); app.exit(1); };
  process.on('uncaughtException', fail);
  configureSurface();
  app.setPath('userData', process.argv[2]);
  const timeout = setTimeout(() => fail(new Error('Timed out waiting for 1× offscreen frames.')), 10000);
  app.whenReady().then(async () => {
    const window = createSurface();
    const contents = window.webContents;
    await window.loadFile(join(overlay, 'surface.html'));
    assert.deepEqual(await contents.executeJavaScript("[0, 1, 3, 4].map(index => utf16Offset('𠮷文\\n次', index))"), [0, 2, 4, 5]);
    const projected = await contents.executeJavaScript(`
      setLookupSelection({id: 9, text: '𠮷文\\n次', box: {index: 7, lookupIndex: 1, x: 10, y: 20, width: 25, height: 35}});
      [lookupBefore.textContent, lookupTarget.textContent];
    `);
    assert.deepEqual(projected, ['𠮷', '文次']);
    const tokens = [0xF18943, 0x353807];
    let scene = 0;
    const send = () => {
      contents.startPainting();
      contents.send('scene', {
        width: 1280, height: 720, token: tokens[scene], boundaries: true, indices: false,
        status: scene === 0 ? null : ['Session fixture', 'Backend unavailable', 'Overlay waiting',
          'Native visibility unverified', 'Backend detail repeated lines'],
        cells: scene === 0 ? [{ index: 0, x: 80, y: 80, width: 20, height: 20 }] : [],
        selection: scene === 0 ? { id: 1, text: '𠮷文\n次',
          box: { index: 3, x: 120, y: 120, width: 20, height: 20 } } : null,
      });
    };
    contents.on('paint', (_event, _dirty, image) => {
      const marker = image.crop({ x: 0, y: 0, width: 1, height: 1 }).toBitmap({ scaleFactor: 1 });
      if (marker.length !== 4 || marker.readUInt32LE(0) !== 0xFF000000 + tokens[scene]) return;
      const bitmap = image.crop({ x: 0, y: 0, width: 1280, height: 720 }).toBitmap({ scaleFactor: 1 });
      assert.equal(bitmap.readUInt32LE(0), marker.readUInt32LE(0));
      assert.deepEqual(image.getSize(1), { width: 1920, height: 1080 });
      assert.deepEqual(image.getScaleFactors(), [1]);
      assert.equal(bitmap.length, 1280 * 720 * 4);
      assert.equal(bitmap.readUInt32LE(4 * (90 * 1280 + 90)), 0);
      assert.equal(Boolean(bitmap.readUInt32LE(4 * (90 * 1280 + 80))), scene === 0);
      assert.equal(Boolean(bitmap.readUInt32LE(4 * (130 * 1280 + 120))), scene === 0);
      assert.equal(Boolean(bitmap.readUInt32LE(4 * (709 * 1280 + 10))), scene === 1);
      contents.stopPainting();
      scene++;
      if (scene < tokens.length) {
        setImmediate(send);
      } else {
        clearTimeout(timeout);
        console.log('Electron produced a 1× 1920×1080 bitmap with a transparent 720p outline and cleared it.');
        app.exit(0);
      }
    });
    send();
  }).catch(fail);
} else {
  const { spawn } = require('node:child_process');
  const { mkdtempSync, rmSync } = require('node:fs');
  const { tmpdir } = require('node:os');
  const executable = require(join(overlay, 'node_modules', 'electron'));
  const profile = mkdtempSync(join(tmpdir(), 'shizuru-overlay-test-'));
  const env = { ...process.env, ELECTRON_NO_ATTACH_CONSOLE: '1' };
  delete env.ELECTRON_RUN_AS_NODE;
  const child = spawn(executable, [__filename, profile], { env, stdio: ['ignore', 'pipe', 'pipe'] });
  child.stdout.pipe(process.stdout);
  child.stderr.pipe(process.stderr);
  child.on('error', error => console.error(error));
  child.on('close', code => {
    rmSync(profile, { recursive: true, force: true, maxRetries: 4 });
    process.exitCode = code ?? 1;
  });
}
