const { BrowserWindow, session, webFrameMain } = require('electron/main');
const { existsSync, readFileSync } = require('node:fs');
const { join, resolve } = require('node:path');
const { setTimeout: delay } = require('node:timers/promises');

const version = '26.10.12.0';

async function loadYomitan(root, message) {
  const path = resolve(root, process.env.SHIZURU_YOMITAN_DIR ??
    '../rewrite-reader/.local/gsm/GSM_Overlay/yomitan');
  if (!existsSync(join(path, 'manifest.json'))) throw new Error(`GSM Yomitan bundle missing at ${path}. See README.md.`);
  const manifest = JSON.parse(readFileSync(join(path, 'manifest.json'), 'utf8'));
  if (manifest.name !== 'Yomitan for GSM Overlay' || manifest.version !== version) {
    throw new Error(`Expected GSM Yomitan ${version} from the revision in README.md.`);
  }
  const lookupSession = session.fromPartition('persist:shizuru-yomitan');
  lookupSession.webRequest.onBeforeRequest({ urls: ['http://*/*', 'https://*/*'] },
    (_details, callback) => callback({ cancel: true }));
  const extension = await lookupSession.extensions.loadExtension(path, { allowFileAccess: true });
  message(`Loaded ${extension.name} ${extension.version} in the Shizuru profile.`);
  return { session: lookupSession, url: extension.url };
}

// The isolated settings page and local file import follow kiseki-texthooker/lookup/dictionaries.cjs.
async function openSettings(runtime, { show, archive, message }) {
  const window = new BrowserWindow({ width: 1000, height: 750, show: false,
    webPreferences: { session: runtime.session, sandbox: true, contextIsolation: true } });
  const contents = window.webContents;
  const run = source => contents.executeJavaScript(source);
  const list = () => run(`(async () => {
    const {result, error} = await chrome.runtime.sendMessage({action: 'getDictionaryInfo'});
    if (!Array.isArray(result)) throw new Error(error?.message ?? 'Dictionary list unavailable.');
    return result;
  })()`);
  try {
    await window.loadURL(new URL('settings.html', runtime.url).href);
    for (let attempt = 0; !(await run("document.documentElement.dataset.loaded === 'true'")); attempt++) {
      if (attempt === 50) throw new Error('Yomitan settings did not finish loading.');
      await delay(200);
    }
    let dictionaries = await list();
    if (archive && dictionaries.length === 0) {
      const debuggerClient = contents.debugger;
      debuggerClient.attach('1.3');
      try {
        const { root } = await debuggerClient.sendCommand('DOM.getDocument');
        const { nodeId } = await debuggerClient.sendCommand('DOM.querySelector', {
          nodeId: root.nodeId, selector: '#dictionary-import-file-input',
        });
        await debuggerClient.sendCommand('DOM.setFileInputFiles', { nodeId, files: [archive] });
      } finally {
        debuggerClient.detach();
      }
      await run(`(() => {
        const input = document.getElementById('dictionary-import-file-input');
        if (input.files.length) input.dispatchEvent(new Event('change', {bubbles: true}));
      })()`);
      message('Importing the local dictionary into the empty Shizuru profile.');
      for (let attempt = 0; attempt < 900; attempt++) {
        await delay(200);
        const result = await run(`(() => {
          const error = document.getElementById('dictionary-error');
          const progress = document.querySelector('.dictionary-import-progress');
          return { error: error?.hidden ? '' : error?.textContent.trim(), busy: !progress?.hidden };
        })()`);
        if (result.error) throw new Error(result.error);
        if (!result.busy && (dictionaries = await list()).length) break;
      }
      if (!dictionaries.length) throw new Error('Yomitan did not finish importing the dictionary.');
    }
    if (show) window.show();
    else window.destroy();
    return dictionaries;
  } catch (error) {
    window.destroy();
    throw error;
  }
}

// Adapted from Rewrite Reader's popup observer. The pinned GSM frontend captures the
// source document title before the search and passes it to the popup's history state.
function observeEntries() {
  const entries = document.getElementById('dictionary-entries');
  if (!entries) return;
  let paint;
  const publish = () => {
    cancelAnimationFrame(paint);
    paint = requestAnimationFrame(() => {
      const title = history.state?.state?.documentTitle;
      const id = Number(/^Shizuru lookup (\d+)$/.exec(title)?.[1]);
      if (!Number.isSafeInteger(id)) return;
      const query = new URLSearchParams(location.search).get('query');
      window.parent.postMessage({ type: 'shizuru-yomitan-content', id, query,
        ready: entries.childElementCount > 0 }, '*');
    });
  };
  new MutationObserver(publish).observe(entries, { childList: true });
  publish();
}

function attachPopup(contents, runtime, report) {
  const popupUrl = new URL('popup.html', runtime.url).href;
  const isPopup = frame => frame?.url.split('?')[0] === popupUrl;
  contents.on('did-frame-finish-load', (_event, mainFrame, processId, routingId) => {
    const frame = mainFrame ? null : webFrameMain.fromId(processId, routingId);
    if (isPopup(frame)) void frame.executeJavaScript(`(${observeEntries})()`)
      .catch(error => { if (!frame.detached) report(`Yomitan popup observer: ${error.message}`); });
  });
  return async (id, steps) => {
    const frame = contents.mainFrame.frames.find(isPopup);
    if (!frame) return null;
    return frame.executeJavaScript(`(() => {
      if (history.state?.state?.documentTitle !== ${JSON.stringify(`Shizuru lookup ${id}`)} ||
          !document.getElementById('dictionary-entries')?.childElementCount) return null;
      const content = document.getElementById('content-scroll');
      if (!content) return null;
      const before = content.scrollTop;
      content.scrollBy({ top: ${steps * 48}, behavior: 'instant' });
      return { before, after: content.scrollTop, max: content.scrollHeight - content.clientHeight };
    })()`);
  };
}

module.exports = { loadYomitan, openSettings, attachPopup };
