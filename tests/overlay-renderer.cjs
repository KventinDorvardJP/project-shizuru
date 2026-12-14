const assert = require('node:assert/strict');
const { join } = require('node:path');

const overlay = join(__dirname, '..', 'overlay');
if (process.versions.electron) {
  const { app } = require('electron/main');
  const { configureSurface, createSurface } = require(join(overlay, 'surface.cjs'));
  const fail = error => { console.error(error); app.exit(1); };
  process.on('uncaughtException', fail);
  process.on('unhandledRejection', fail);
  configureSurface();
  app.setPath('userData', process.argv[2]);
  const timeout = setTimeout(() => fail(new Error('Timed out waiting for 1× offscreen frames.')), 10000);
  app.whenReady().then(async () => {
    const window = createSurface();
    const contents = window.webContents;
    await window.loadFile(join(overlay, 'surface.html'));
    assert.deepEqual(await contents.executeJavaScript("[0, 1, 3, 4].map(index => utf16Offset('𠮷文\\n次', index))"), [0, 2, 4, 5]);
    const projected = await contents.executeJavaScript(`
      setLookupSelection({id: 9, text: '𠮷文\\n次', box: {index: 4, lookupIndex: 1, x: 10, y: 20, width: 25, height: 35}});
      const second = [lookupBefore.textContent, lookupTarget.textContent];
      setLookupSelection({id: 10, text: '𠮷文\\n次', box: {index: 6, lookupIndex: 3, x: 10, y: 20, width: 25, height: 35}});
      [second, [lookupBefore.textContent, lookupTarget.textContent]];
    `);
    assert.deepEqual(projected, [['𠮷', '文次'], ['𠮷文', '次']]);
    // A synthetic popup frame exercises the renderer without a real dictionary or profile.
    const rewrite = await contents.executeJavaScript(`
      (() => {
        const frame = document.createElement('iframe');
        frame.className = 'yomitan-popup';
        document.body.append(frame);
        const reply = id => {
          window.dispatchEvent(new MessageEvent('message', {
            source: frame.contentWindow, origin: 'chrome-extension://fixture',
            data: { type: 'shizuru-yomitan-content', id, ready: true, query: '海' },
          }));
          return frame.hasAttribute('data-shizuru-popup-ready');
        };
        const text = '「青空と海」';
        const box = { index: 3, x: 270, y: 602, width: 30, height: 30 };
        setLookupSelection({ id: 11, text, box }, true);
        const wrap = [lookupBefore.textContent, lookupTarget.textContent];
        setLookupSelection({ id: 12, text, box: { ...box, index: 4, x: 300 } }, true);
        const visible = [reply(11), reply(12)];
        setLookupSelection(null);
        visible.push(reply(12));
        frame.remove();
        return { wrap, visible, cleared: lookupTarget.textContent };
      })()
    `);
    assert.deepEqual(rewrite, { wrap: ['「青空', 'と海」'], visible: [false, true, false], cleared: '' });
    assert.equal(await contents.executeJavaScript(String.raw`
      subtitleText('#E[5]#M_A#B_0Official rewrite#18W.\n#4S Second #99Z, #keep, #4Slight and #M_90test.<em>')
    `), 'Official rewrite.\n Second #99Z, #keep, #4Slight and #M_90test.<em>');
    assert.equal(await contents.executeJavaScript(
      "subtitleText('#E_0#M_0#B[7]Third...#K#0T#2Fcontinue. #B[?]')"), 'Third...continue. #B[?]');
    assert.equal(await contents.executeJavaScript(String.raw`
      subtitleText('#3KFirst\n#E[A]#M_4#B_0Second\n#3Knight #E[Z]')
    `), 'First\nSecond\n#3Knight #E[Z]');
    const projectionCases = [
      ['#TR-Ready?!\n#1POpen it.#2P', 'R-Ready?!\nOpen it.'],
      ['#e[4]#E[Q]#M[A]#B[7]#H[2]First#20W#3CThen#0C.', 'FirstThen.'],
      ['#E[111D]#M[0[autoM0]]#B[0[autoB0]]Start\n\n#7SNext.', 'Start\n\nNext.'],
      ['#E_0#M_A#B_0lowercase.\n#E[5]#M[0]#B_025 pieces.\n#1U#KSTOP.', 'lowercase.\n25 pieces.\nSTOP.'],
      ['#1P42 pieces. #K#0T16 then #3Cturn red#0C.\n#2F#20Wlowercase.', '42 pieces. 16 then turn red.\nlowercase.'],
      ['#1P9AM departure.\n#2P13:05 arrival.', '9AM departure.\n13:05 arrival.'],
      ['#3K#F125 crates.\n#2K#F8 boxes.', '125 crates.\n8 boxes.'],
      ['#KA#0Tfterward, wait.\n#KS#1Ttill.', 'Afterward, wait.\nStill.'],
      ['Base#4Rannotation##2FNext\r\nLine#600W.', 'BaseNext\r\nLine.'],
      ['#1K#F#0TStart. #99Z #160I', 'Start. #99Z #160I'],
      ['#Team #Keep #KEEP #CPU #Fête #4Slight #1Place ##1POn #42', '#Team #Keep #KEEP #CPU #Fête #4Slight #1Place ##1POn #42'],
      ['Seat #1P. Follow #KPop and #TMobile.', 'Seat #1P. Follow #KPop and #TMobile.'],
      ['#1P42\n#2P07-AB\nParts #1P42 #M_Agency #3Cats #toString[9]', '#1P42\n#2P07-AB\nParts #1P42 #M_Agency #3Cats #toString[9]'],
      ['#1P42AM\n#2P08:70\n#1P9AMP\n#1P9AM-AB\nPart #1P9AM.', '#1P42AM\n#2P08:70\n#1P9AMP\n#1P9AM-AB\nPart #1P9AM.'],
      ['#F125 crates.\n#K#F125 crates.\n#3K#F125-AB\n#KAb#0Tlowercase.\n#KA#0T42', '#F125 crates.\n#F125 crates.\n#F125-AB\nAb#0Tlowercase.\nA#0T42'],
      ['#E[3]] #B[?] #M_90test #B[x[3]] #constructor[4] #X[a#1PNo]\n#E[unfinished #2POpen\n#3PAfter', '#E[3]] #B[?] #M_90test #B[x[3]] #constructor[4] #X[a#1PNo]\n#E[unfinished #2POpen\nAfter'],
      ['Base#4Runclosed\n#TNext', 'Base#4Runclosed\nNext'],
      ['Room #42 remains open.\nUse < or > as written.', 'Room #42 remains open.\nUse < or > as written.'],
    ];
    assert.deepEqual(await contents.executeJavaScript(
      `${JSON.stringify(projectionCases.map(([text]) => text))}.map(subtitleText)`
    ), projectionCases.map(([, expected]) => expected));
    const decisions = await contents.executeJavaScript(`
      (() => {
        const area = {left: 0, top: 30, right: innerWidth, bottom: innerHeight - 30};
        return [
          {text: 'Short', position: 'auto', area: {...area, top: 170, bottom: 250}},
          {text: 'Short', position: 'auto', area},
          {text: 'Short', position: 'auto'},
          {text: 'Short', position: 'top', area},
          {text: 'Short', position: 'bottom', area},
        ].map(subtitle => {
          drawSubtitle(subtitle, null);
          return officialSubtitle.hidden ? 'hidden' : officialSubtitle.dataset.position;
        });
      })()
    `);
    assert.deepEqual(decisions, ['top', 'hidden', 'hidden', 'top', 'bottom']);
    const tokens = [0xF18943, 0x353807, 0xE70735];
    const subtitleBounds = new Map();
    contents.ipc.on('subtitle-bounds', (event, token, bounds) => {
      assert.equal(event.senderFrame, contents.mainFrame);
      subtitleBounds.set(token, bounds);
    });
    assert.equal(await contents.executeJavaScript("subtitleText('#1U#KFirst? #Keep')"), 'First? #Keep');
    const wrapped = 'The official text can wrap while preserving the authored line break. '.repeat(3);
    const subtitles = [
      { text: '#E_0#M_0#B[7]#TOfficial English.#100W\n#2P<Literal text>', position: 'auto',
        area: { left: 100, top: 495, right: 1180, bottom: 710 } },
      { text: wrapped + '\nSecond authored line.', position: 'auto',
        area: { left: 0, top: 170, right: 1920, bottom: 250 } },
      null,
    ];
    let scene = 0;
    const send = () => {
      const width = scene === 1 ? 1920 : 1280;
      const height = scene === 1 ? 1080 : 720;
      window.setContentSize(width, height);
      contents.startPainting();
      contents.send('scene', {
        width, height, token: tokens[scene], boundaries: true, indices: false,
        status: scene !== 2 ? null : ['Session fixture', 'Backend unavailable', 'Overlay waiting',
          'Native visibility unverified', 'Backend detail repeated lines'],
        cells: scene === 0 ? [{ index: 0, x: 80, y: 80, width: 20, height: 20 }] : [],
        notice: scene === 1 ? { expires: 2500 } : null,
        subtitle: subtitles[scene],
        selection: scene !== 2 ? { id: scene + 1, text: '𠮷文\n次',
          box: { index: 3, x: scene === 1 ? 1870 : 120, y: scene === 1 ? 1030 : 120,
            width: 20, height: 20 } } : null,
      });
    };
    contents.on('paint', async (_event, _dirty, image) => {
      const marker = image.crop({ x: 0, y: 0, width: 1, height: 1 }).toBitmap({ scaleFactor: 1 });
      if (marker.length !== 4 || marker.readUInt32LE(0) !== 0xFF000000 + tokens[scene]) return;
      const { width, height } = image.getSize(1);
      assert.deepEqual({ width, height }, scene === 1 ? { width: 1920, height: 1080 } : { width: 1280, height: 720 });
      const bitmap = image.toBitmap({ scaleFactor: 1 });
      assert.equal(bitmap.readUInt32LE(0), marker.readUInt32LE(0));
      assert.deepEqual(image.getScaleFactors(), [1]);
      assert.equal(bitmap.length, width * height * 4);
      const pixel = (x, y) => bitmap.readUInt32LE(4 * (y * width + x));
      assert.equal(pixel(90, 90), 0);
      assert.equal(Boolean(pixel(80, 90)), scene === 0);
      assert.equal(Boolean(pixel(120, 130)), scene === 0);
      assert.equal(Boolean(pixel(10, 709)), scene === 2);
      assert.equal(Boolean(pixel(640, 45)), scene === 0);
      if (scene === 1) {
        assert.ok(pixel(1870, 1040));
        assert.ok(pixel(1900, 20));
        assert.equal(pixel(1880, 1040), 0);
        assert.ok(pixel(960, 1010));
      }
      contents.stopPainting();
      const panel = await contents.executeJavaScript(`
        ({
          text: officialSubtitle.textContent, hidden: officialSubtitle.hidden,
          height: officialSubtitle.offsetHeight, position: officialSubtitle.dataset.position,
          handlesInput: getComputedStyle(officialSubtitle).pointerEvents !== 'none',
          scans: !officialSubtitle.hasAttribute('data-gsm-yomitan-scan-disable'),
          childCount: officialSubtitle.childElementCount, lookup: lookupTarget.textContent
        })
      `);
      assert.equal(panel.hidden, scene === 2);
      assert.equal(panel.handlesInput, false);
      assert.equal(panel.scans, false);
      assert.equal(panel.childCount, 0);
      assert.equal(panel.lookup, scene === 2 ? '' : '次');
      if (scene === 0) assert.equal(panel.text, 'Official English.\n<Literal text>');
      if (scene === 1) {
        assert.equal(panel.text, subtitles[1].text);
        assert.ok(panel.height > 120);
        assert.equal(panel.position, 'bottom');
      }
      if (scene !== 2) {
        const { top, bottom } = subtitleBounds.get(tokens[scene]);
        assert.equal(Math.round(bottom.bottom - bottom.top), panel.height);
        assert.equal(Math.round(top.bottom - top.top), panel.height);
      }
      if (scene === 2) assert.equal(panel.text, '');
      scene++;
      if (scene < tokens.length) {
        setImmediate(send);
      } else {
        clearTimeout(timeout);
        console.log('Electron rendered 1× 720p → 1080p → 720p scenes with Auto placement, retirement and lookup.');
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
