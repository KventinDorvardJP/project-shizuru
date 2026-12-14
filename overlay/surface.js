const canvas = document.querySelector('canvas');
const context = canvas.getContext('2d');
const officialSubtitle = document.getElementById('official-subtitle');
let pendingScene;

const subtitleRuby = /#[0-9]+R[^#\r\n]+#/y;
const subtitleBracket = /#([A-Za-z][A-Za-z0-9_]*)\[/y;
const subtitleUnderscore = /#[EeMBH]_[0-9A-Z](?![\p{Ll}\p{N}_\[\]])/uy;
const subtitleSimple = /#([0-9]*)([CcFKkPSsTUW])(?![\p{N}_\[\]])/uy;
const subtitleBracketValues = new Map([
  ['E', /^(?:[0-9]*[A-NPQV]|([A-NPQV])\1+[0-9A-NPQV]?)$/],
  ['e', /^E$/],
  ['M', /^[AE-H]$/],
  ['B', /^[AB]$/],
]);
const subtitleAutoValue = /^[0-9A-Z]*\[auto[0-9A-Z]+\][0-9A-Z]*$/;

function subtitleBracketEnd(text, start) {
  let depth = 1;
  let end = start;
  for (; end < text.length && !/[\r\n]/.test(text[end]); end++) {
    if (text[end] === '[') depth++;
    if (text[end] === ']' && --depth === 0) return { end: end + 1, closed: true };
  }
  // Preserve an unfinished bracket expression through the end of its authored line.
  return { end, closed: false };
}

function subtitleCommandAt(text, start, afterCommand) {
  if (text[start + 1] === '#') return { end: start + 2, remove: false };

  subtitleRuby.lastIndex = start;
  if (subtitleRuby.test(text)) return { end: subtitleRuby.lastIndex, remove: true };

  subtitleBracket.lastIndex = start;
  const bracket = subtitleBracket.exec(text);
  if (bracket) {
    const valueStart = subtitleBracket.lastIndex;
    const { end, closed } = subtitleBracketEnd(text, valueStart);
    const family = bracket[1];
    const value = text.slice(valueStart, end - 1);
    const remove = closed && text[end] !== ']' && (
      (family.length === 1 && 'EeMBH'.includes(family) && /^[0-9]+$/.test(value)) ||
      subtitleBracketValues.get(family)?.test(value) ||
      (family.length === 1 && 'EMB'.includes(family) && subtitleAutoValue.test(value))
    );
    return { end, remove };
  }

  subtitleUnderscore.lastIndex = start;
  if (subtitleUnderscore.test(text)) return { end: subtitleUnderscore.lastIndex, remove: true };

  subtitleSimple.lastIndex = start;
  const simple = subtitleSimple.exec(text);
  if (simple) {
    const [, number, family] = simple;
    const end = subtitleSimple.lastIndex;
    const tail = text.slice(end);
    // A numeric F in an adjacent chain can run straight into lowercase body text.
    if (/^\p{Ll}/u.test(tail)) return { end, remove: Boolean(number) && family === 'F' && afterCommand };
    // The bare controls can adjoin a capitalized word or initial (e.g. #TR-).
    // Keep uninterrupted uppercase hashtags when there is no decimal argument.
    const bare = 'CFKkPTU'.includes(family) &&
      (!/^\p{Lu}/u.test(tail) || (!'CU'.includes(family) && !/^\p{Lu}{2}/u.test(tail)));
    return { end, remove: Boolean(number) || bare };
  }
  return { end: start + 1, remove: false };
}

function subtitleText(text) {
  // Project the display from the original source once. Joining literal spans cannot make
  // a new command, and no command consumes the adjoining body or authored line break.
  let result = '';
  let literalStart = 0;
  for (let start = text.indexOf('#'); start >= 0;) {
    const { end, remove } = subtitleCommandAt(text, start, start === literalStart && start !== 0);
    if (remove) {
      result += text.slice(literalStart, start);
      literalStart = end;
    }
    start = text.indexOf('#', end);
  }
  return result + text.slice(literalStart);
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
