const { app, BrowserWindow } = require('electron/main');
const { join } = require('node:path');
const { MAX_WIDTH, MAX_HEIGHT } = require('./state.cjs');

function configureSurface() {
  app.disableHardwareAcceleration();
  app.commandLine.appendSwitch('force-device-scale-factor', '1');
  app.commandLine.appendSwitch('force-color-profile', 'srgb');
}

function createSurface(lookupSession) {
  const window = new BrowserWindow({
    width: MAX_WIDTH, height: MAX_HEIGHT, useContentSize: true, enableLargerThanScreen: true,
    show: false, frame: false, transparent: true, focusable: false, backgroundColor: '#00000000',
    webPreferences: {
      offscreen: true, sandbox: true, contextIsolation: true, backgroundThrottling: false,
      session: lookupSession,
      preload: join(__dirname, 'preload.cjs'),
    },
  });
  // Windows may constrain initial HWND placement to the desktop work area.
  window.setContentSize(MAX_WIDTH, MAX_HEIGHT);
  window.webContents.setFrameRate(12);
  window.webContents.stopPainting();
  return window;
}

module.exports = { configureSurface, createSurface };
