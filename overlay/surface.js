const canvas = document.querySelector('canvas');
const context = canvas.getContext('2d');
let pendingScene;

function drawScene() {
  if (!pendingScene || innerWidth !== pendingScene.width || innerHeight !== pendingScene.height) return;
  const { token, width, height, boundaries, indices, cells, status, selection, notice } = pendingScene;
  pendingScene = null;
  if (canvas.width !== width) canvas.width = width;
  if (canvas.height !== height) canvas.height = height;
  context.clearRect(0, 0, canvas.width, canvas.height);
  context.lineWidth = 1;
  context.strokeStyle = 'rgba(44, 235, 226, 0.85)';
  context.fillStyle = '#a9fff5';
  context.font = '10px Consolas, monospace';
  context.textBaseline = 'top';
  for (const cell of cells) {
    if (boundaries) {
      const left = Math.round(cell.x) + 0.5;
      const top = Math.round(cell.y) + 0.5;
      context.strokeRect(left, top, Math.round(cell.x + cell.width) + 0.5 - left,
        Math.round(cell.y + cell.height) + 0.5 - top);
    }
    if (indices) {
      context.strokeStyle = '#072627';
      context.strokeText(String(cell.index), cell.x + 2, cell.y + 1);
      context.fillText(String(cell.index), cell.x + 2, cell.y + 1);
      context.strokeStyle = 'rgba(44, 235, 226, 0.85)';
    }
  }
  if (status) {
    context.font = '11px Consolas, monospace';
    const panelWidth = Math.min(width - 16, Math.ceil(Math.max(...status.map(line => context.measureText(line).width))) + 16);
    if (panelWidth > 0) {
      const panelHeight = 12 + status.length * 14;
      const y = Math.max(2, height - panelHeight - 8);
      context.fillStyle = 'rgba(5, 23, 26, 0.83)';
      context.fillRect(8, y, panelWidth, panelHeight);
      context.fillStyle = '#b4fff4';
      status.forEach((line, index) => context.fillText(line, 16, y + 6 + index * 14, Math.max(1, panelWidth - 16)));
    }
  }
  if (notice) {
    const message = 'Native text positioning unavailable';
    context.font = '13px "Segoe UI", sans-serif';
    const noticeWidth = Math.ceil(context.measureText(message).width) + 24;
    const x = width - noticeWidth - 12;
    context.fillStyle = 'rgba(24, 21, 17, 0.88)';
    context.fillRect(x, 12, noticeWidth, 28);
    context.fillStyle = '#ffe8bb';
    context.fillText(message, x + 12, 18);
  }
  if (selection) {
    const { x, y, width, height } = selection.box;
    context.lineWidth = 2;
    context.strokeStyle = '#fff0a1';
    context.strokeRect(x, y, width, height);
  }
  setLookupSelection(selection);
  // Tag this bitmap so paint events from older scenes cannot present stale cells.
  const marker = context.createImageData(1, 1);
  marker.data.set([token >> 16, (token >> 8) & 0xff, token & 0xff, 255]);
  context.putImageData(marker, 0, 0);
}

window.addEventListener('resize', drawScene);
window.shizuru.dismissLookup(() => { pendingScene = null; });
window.shizuru.onScene(scene => {
  pendingScene = scene;
  drawScene();
});
