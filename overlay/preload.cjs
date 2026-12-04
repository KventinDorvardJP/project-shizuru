const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('shizuru', {
  onScene: draw => ipcRenderer.on('scene', (_event, scene) => draw(scene)),
});
