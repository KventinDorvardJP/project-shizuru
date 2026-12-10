// Measure the installed official pages in #21's actual offscreen DOM.
// Text travels only through a local child pipe. Emit numeric bounds and edge decisions.
const { spawnSync } = require('node:child_process');
const { join, resolve } = require('node:path');
const root = resolve(__dirname, '../../..');
const overlay = join(root, 'overlay');
if (!process.versions.electron) {
  const executable = require(join(overlay, 'node_modules/electron'));
  const env = { ...process.env, ELECTRON_NO_ATTACH_CONSOLE: '1' };
  delete env.ELECTRON_RUN_AS_NODE;
  const child = spawnSync(executable, [__filename, ...process.argv.slice(2)], { env, stdio: 'inherit' });
  if (child.error) throw child.error;
  process.exitCode = child.status ?? 1;
} else {
  const { app } = require('electron/main');
  const { configureSurface, createSurface } = require(join(overlay, 'surface.cjs'));
  app.setPath('userData', join(root, '.local/i22-wrap-profile'));
  configureSurface();
  app.whenReady().then(async () => {
    const args = process.argv.slice(2);
    const input = spawnSync(join(root, '.venv/Scripts/python.exe'),
      [join(__dirname, 'replay.py'), '--renderer-input', ...args], { encoding: 'utf8', windowsHide: true });
    if (input.error) throw input.error;
    if (input.status !== 0) throw new Error(input.stderr);
    const pages = JSON.parse(input.stdout);
    const window = createSurface();
    await window.loadFile(join(overlay, 'surface.html'));
    const observations = await window.webContents.executeJavaScript(`(() => {
      if (innerWidth !== 1920 || innerHeight !== 1080) throw new Error("unexpected client");
      return ${JSON.stringify(pages)}.flatMap(({page, group, text, areas, control, measured}) =>
        Object.entries(areas).map(([model, area]) => {
          const bounds = drawSubtitle({text, position: 'auto', area}, ${!args.includes('--live-log')});
          const edge = officialSubtitle.hidden ? 'hidden' : officialSubtitle.dataset.position;
          const single = model === 'draw' && bounds && pickSubtitlePosition(bounds, control.first);
          const box = single && bounds[single];
          const crossed = box && control.runs.find(([top, bottom, left, right]) =>
            box.left < right && box.right > left && box.top < bottom && box.bottom > top);
          const chosen = bounds?.[edge];
          const clearance = chosen && measured && Math.max(measured[0] - chosen.bottom, chosen.top - measured[1]);
          return {page, group, model, edge, bounds, ...(Number.isFinite(clearance) && {drawClearance: clearance}),
            ...(crossed && {unsafeSingle: {single, crossed, first: control.first}})};
        }));
    })()`);
    const counts = {};
    for (const row of observations) {
      const key = [row.group, row.model, row.edge].join(' ');
      counts[key] = (counts[key] ?? 0) + 1;
      if (row.unsafeSingle) {
        const failure = row.group + ' first-cell overlap';
        counts[failure] = (counts[failure] ?? 0) + 1;
      }
      if (args.includes('--live-log') || [5, 19, 28, 151, 178, 238, 249, 252, 264].includes(row.page) ||
          (row.unsafeSingle && counts[row.group + ' first-cell overlap'] === 1)) {
        console.log(JSON.stringify(row));
      }
    }
    console.log(JSON.stringify(counts));
    app.exit(0);
  }).catch(error => { console.error(error.message); app.exit(1); });
}
