const canvas = document.querySelector('canvas');
const context = canvas.getContext('2d');

window.shizuru.onScene(({ token, width, height, boundaries, indices, cells, status, selection }) => {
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
});
