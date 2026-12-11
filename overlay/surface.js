const canvas = document.querySelector('canvas');
const context = canvas.getContext('2d');
const officialSubtitle = document.getElementById('official-subtitle');
let pendingScene;

function subtitleText(text) {
  // This is a display projection. Keep the provider's resource text intact.
  // A leading expression/motion/balloon group can adjoin the first English word.
  return text.replace(/#[0-9]+R[^#\n]+#/gu, '')
    .replace(/^#1U#K(?=[A-Z])/gmu, '')
    .replace(/^#E(?:_[0-9]+|\[(?:[0-9]+|[AI])\])#M_(?:[0-9]+|A)#B_[0-9]+/gmu, '')
    .replace(/#(?:E\[(?:[0-9]+|[AI])\]|B\[[0-9]+\]|0T#2F|(?:[EMB]_[0-9]+|M_A|k|[0-9]*[KU])(?![A-Za-z0-9_]))/gu, '')
    .replace(/^#3K(?=[A-Z])|^#4S(?![A-Za-z0-9_[\]])|(?<=\S)#(?:18|1000)W(?![A-Za-z0-9_[\]])/gmu, '');
}

function drawSubtitle(subtitle, status) {
  const text = subtitle ? subtitleText(subtitle.text) : '';
  const position = subtitle?.position ?? 'top';
  officialSubtitle.hidden = !text.trim() || (position === 'auto' && !subtitle.area);
  officialSubtitle.toggleAttribute('data-status', Boolean(status));
  if (officialSubtitle.textContent !== text) officialSubtitle.textContent = text;
  if (officialSubtitle.hidden || position !== 'auto') {
    officialSubtitle.dataset.position = position;
    return;
  }
  // Both probes and the final choice happen before this scene's bitmap is tagged.
  // Measure the wrapped box with the same CSS used for the manual positions.
  const measure = edge => {
    officialSubtitle.dataset.position = edge;
    const { left, right, top, bottom } = officialSubtitle.getBoundingClientRect();
    return top >= 0 && bottom <= innerHeight && left >= 0 && right <= innerWidth
      ? { left, right, top, bottom } : null;
  };
  const bounds = { top: measure('top'), bottom: measure('bottom') };
  const edge = pickSubtitlePosition(bounds, subtitle.area);
  officialSubtitle.hidden = edge === null;
  if (edge) officialSubtitle.dataset.position = edge;
  return bounds;
}

function drawScene() {
  if (!pendingScene || innerWidth !== pendingScene.width || innerHeight !== pendingScene.height) return;
  const { token, width, height, boundaries, indices, cells = [], status, selection, notice, targetBanner,
    subtitle, subtitleStatus = status } = pendingScene;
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
  if (targetBanner) {
    const y = Math.round(height * 0.38);
    const center = width / 2;
    context.font = 'bold 30px "Segoe UI", sans-serif';
    const message = 'TARGET PAGE — TEST IT!';
    const bannerWidth = Math.ceil(context.measureText(message).width) + 52;
    context.fillStyle = 'rgba(15, 22, 30, 0.96)';
    context.fillRect(center - bannerWidth / 2, y, bannerWidth, 78);
    context.fillStyle = '#ffdf87';
    context.textAlign = 'center';
    context.fillText(message, center, y + 7);
    context.font = '18px "Segoe UI", sans-serif';
    context.fillText(targetBanner, center, y + 48);
    context.textAlign = 'start';
  }
  if (selection) {
    const { x, y, width, height } = selection.box;
    context.lineWidth = 2;
    context.strokeStyle = '#fff0a1';
    context.strokeRect(x, y, width, height);
  }
  const bounds = drawSubtitle(subtitle, subtitleStatus);
  if (bounds) window.shizuru.subtitleBounds(token, bounds);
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
  if (!scene) {
    drawSubtitle(null, null);
    context.clearRect(0, 0, canvas.width, canvas.height);
    return;
  }
  drawScene();
});
