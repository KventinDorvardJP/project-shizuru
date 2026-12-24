const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('shizuru', {
  onScene: draw => ipcRenderer.on('scene', (_event, scene) => draw(scene)),
  dismissLookup: dismiss => ipcRenderer.on('dismiss-lookup', dismiss),
  popup: status => ipcRenderer.send('lookup-popup', status),
  subtitleBounds: (token, bounds, decision, visibleBox) => ipcRenderer.send('subtitle-bounds', token, bounds, decision, visibleBox),
});
