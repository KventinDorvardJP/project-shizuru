let canvas, context, officialSubtitle, pendingScene;
let collectionPanel, collectionWarning, collectionNotice;

const subtitleRuby = /#[0-9]+R[^#\r\n]+#/y;
const subtitleBracket = /#([A-Za-z][A-Za-z0-9_]*)\[/y;
const subtitleUnderscore = /#([EeMBH])_[0-9A-Z](?![_\[\]])/y;
const subtitleSimple = /#([0-9]*)([CcFKkPSsTUW])(?![_\[\]])/y;
const subtitleBracketValues = new Map([
  ['E', /^(?:[0-9]*[A-NPQV]|([A-NPQV])\1+[0-9A-NPQV]?)$/],
  ['e', /^E$/],
  ['M', /^[AE-H]$/],
  ['B', /^[AB]$/],
]);
const subtitleAutoValue = /^[0-9A-Z]*\[auto[0-9A-Z]+\][0-9A-Z]*$/;
const subtitleQuantity = /^[0-9]+(?=,?[ \t]+[\p{L}\p{N}]|-[a-z])/u;
const subtitleClock = /^(?:(?:0?[1-9]|1[0-2])(?::[0-5][0-9])?[ \t]*(?:AM|PM)|(?:[01]?[0-9]|2[0-3]):[0-5][0-9])(?![\p{L}\p{N}_:-])/iu;

function subtitleLineStart(text, start) {
  return start === 0 || /[\r\n]/.test(text[start - 1]);
}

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

function subtitleCommandAt(text, start, previous) {
  const previousFamily = previous?.end === start ? previous.family : undefined;
  if (text[start + 1] === '#') return { end: start + 2, remove: false };

  subtitleRuby.lastIndex = start;
  if (subtitleRuby.test(text)) return { end: subtitleRuby.lastIndex, family: 'R', remove: true };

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
    return { end, family, remove };
  }

  subtitleUnderscore.lastIndex = start;
  const underscore = subtitleUnderscore.exec(text);
  if (underscore) {
    const family = underscore[1];
    const end = subtitleUnderscore.lastIndex;
    const joinedBody = /^[\p{Ll}\p{N}]/u.test(text.slice(end));
    const remove = !joinedBody || (family === 'B' && previousFamily === 'M');
    return { end, family, remove };
  }

  subtitleSimple.lastIndex = start;
  const simple = subtitleSimple.exec(text);
  if (simple) {
    const [, number, family] = simple;
    const end = subtitleSimple.lastIndex;
    const tail = text.slice(end);
    const separated = /[\p{Zs}\t]/u.test(text.charAt(start - 1));
    // Installed P forms start a line or directly adjoin another span. In prose,
    // a separated spelling can instead be a literal label such as a seat number.
    if (separated && family === 'P') return { end, family, remove: false };
    const pairedColor = family === 'C' && /^[^#\r\n]+#[0-9]+C(?![\p{Ll}\p{N}_\[\]])/u.test(tail);
    if (/^[\p{Ll}\p{N}]/u.test(tail)) {
      // Without a second control boundary, a short letter/digit identifier is ambiguous.
      const leadingK = previous?.family === 'K' && subtitleLineStart(text, previous.start);
      // A leading bare K can leave one authored capital before a numeric T.
      const afterInitial = family === 'T' && leadingK && previous.end === previous.start + 2 &&
        previous.end + 1 === start && /\p{Lu}/u.test(text[previous.end]) && /^\p{Ll}/u.test(tail);
      const leadingNumber = subtitleLineStart(text, start) &&
        (('KPSW'.includes(family) && subtitleQuantity.test(tail)) || (family === 'P' && subtitleClock.test(tail)));
      const chainedQuantity = family === 'F' && leadingK && previousFamily === 'K' &&
        previous.end > previous.start + 2 && subtitleQuantity.test(tail);
      const remove = number ? Boolean(previousFamily || pairedColor || leadingNumber || afterInitial) : chainedQuantity;
      return { end, family, remove };
    }
    // The bare controls can adjoin a capitalized word or initial (e.g. #TR-).
    // Keep hashtags separated from the preceding prose and uninterrupted uppercase hashtags.
    const bare = 'CFKkPTU'.includes(family) &&
      (!/^\p{Lu}/u.test(tail) ||
        (!separated && !'CU'.includes(family) && (previousFamily || !/^\p{Lu}{2}/u.test(tail))));
    return { end, family, remove: Boolean(number || bare) };
  }
  return { end: start + 1, remove: false };
}

function subtitleText(text) {
  // Project the display from the original source once. Joining literal spans cannot make
  // a new command, and no command consumes the adjoining body or authored line break.
  let result = '';
  let literalStart = 0;
  let previous;
  for (let start = text.indexOf('#'); start >= 0;) {
    const { end, family, remove } = subtitleCommandAt(text, start, previous);
    if (remove) {
      result += text.slice(literalStart, start);
      literalStart = end;
      previous = { start, end, family };
    }
    start = text.indexOf('#', end);
  }
  return result + text.slice(literalStart);
}

function drawSubtitle(subtitle, status) {
  officialSubtitle.toggleAttribute('data-status', Boolean(status));
  officialSubtitle.toggleAttribute('data-rewrite', Boolean(subtitle?.rewrite));
  officialSubtitle.toggleAttribute('data-uncertain', Boolean(subtitle?.uncertain));
  officialSubtitle.removeAttribute('data-clipped');
  if (subtitle?.rewrite) {
    // Siglus literals are plain text. Keep the uncertainty cue and any
    // clipping notice outside the localized body and the CS3 projection.
    const body = document.createElement('span');
    body.textContent = subtitle.text;
    officialSubtitle.replaceChildren(body);
    officialSubtitle.hidden = false;
    officialSubtitle.dataset.position = 'top';
    // Chromium can round the same fractional line box to adjacent integer
    // scroll and client sizes. A genuinely hidden line exceeds this by far.
    const tooTall = () => body.scrollHeight > body.clientHeight + 1;
    if (tooTall()) body.setAttribute('data-compact', '');
    if (tooTall() || body.scrollWidth > body.clientWidth + 1) {
      officialSubtitle.setAttribute('data-clipped', '');
    }
    return;
  }
  const text = subtitle ? subtitleText(subtitle.text) : '';
  const position = subtitle?.position ?? 'top';
  officialSubtitle.hidden = !text.trim() || (position === 'auto' && !subtitle.area);
  if (officialSubtitle.firstElementChild || officialSubtitle.textContent !== text) officialSubtitle.textContent = text;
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

function drawCollection(collection, notice, selection, status) {
  positionCollection = null;
  if (!collection) {
    collectionPanel.hidden = true;
    return;
  }
  collectionPanel.hidden = false;
  collectionPanel.dataset.tier = collection.tier;
  for (const row of collectionPanel.querySelectorAll('[data-count]')) {
    const key = row.dataset.count;
    row.cells[1].textContent = collection.unavailable ? '—' : collection.session[key];
    row.cells[2].textContent = collection.unavailable ? '—' : collection.pending[key];
  }
  const warnings = [];
  if (collection.unavailable) warnings.push('Counts unavailable');
  if (collection.gaps) warnings.push(`${collection.gaps} recording gap${collection.gaps === 1 ? '' : 's'}`);
  if (collection.logInterrupted) warnings.push('Log interrupted');
  collectionWarning.hidden = !warnings.length;
  collectionWarning.textContent = warnings.join(' · ');
  collectionNotice.hidden = !notice;
  collectionPanel.style.top = '';
  if (!selection) return;
  // A lookup can open in the gutter. Move below it if there is room, leaving
  // the popup above the HUD in stacking order even for a full-height article.
  const { left, top, height } = collectionPanel.getBoundingClientRect();
  positionCollection = popup => {
    let y = top;
    const blocked = [selection.box, popup].filter(box => box && box.x + box.width > left - 6);
    for (const box of blocked.sort((a, b) => a.y - b.y)) {
      if (y + height > box.y - 6 && y < box.y + box.height + 6) y = Math.ceil(box.y + box.height + 6);
    }
    const offset = y > top && y + height <= innerHeight - (status ? 110 : 12) ? `${y}px` : '';
    if (collectionPanel.style.top !== offset) collectionPanel.style.top = offset;
  };
  positionCollection(document.querySelector('iframe[data-shizuru-popup-ready]')?.getBoundingClientRect());
}

function drawScene() {
  if (!pendingScene || innerWidth !== pendingScene.width || innerHeight !== pendingScene.height) return;
  const { token, width, height, boundaries, indices, cells = [], status, statusTop, wheel, selection, notice, targetBanner,
    collection, subtitle, subtitlePage, subtitleStatus = status } = pendingScene;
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
      const y = statusTop ? 8 : Math.max(2, height - panelHeight - 8);
      context.fillStyle = 'rgba(5, 23, 26, 0.83)';
      context.fillRect(8, y, panelWidth, panelHeight);
      context.fillStyle = '#b4fff4';
      status.forEach((line, index) => context.fillText(line, 16, y + 6 + index * 14, Math.max(1, panelWidth - 16)));
    }
  }
  if (notice && !collection) {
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
  if (bounds || subtitlePage) {
    window.shizuru.subtitleBounds(token, bounds, subtitlePage ? {
      edge: officialSubtitle.hidden ? null : officialSubtitle.dataset.position,
      empty: !officialSubtitle.textContent.trim(),
    } : undefined);
  }
  setLookupSelection(selection, wheel);
  drawCollection(collection, notice, selection, status);
  // Tag this bitmap so paint events from older scenes cannot present stale cells.
  const marker = context.createImageData(1, 1);
  marker.data.set([token >> 16, (token >> 8) & 0xff, token & 0xff, 255]);
  context.putImageData(marker, 0, 0);
}

if (typeof window === 'undefined') {
  module.exports = { subtitleText };
} else {
  canvas = document.querySelector('canvas');
  context = canvas.getContext('2d');
  officialSubtitle = document.getElementById('official-subtitle');
  collectionPanel = document.getElementById('collection');
  collectionWarning = document.getElementById('collection-warning');
  collectionNotice = document.getElementById('collection-notice');
  window.addEventListener('resize', drawScene);
  window.shizuru.dismissLookup(() => { pendingScene = null; });
  window.shizuru.onScene(scene => {
    pendingScene = scene;
    if (!scene) {
      drawSubtitle(null, null);
      drawCollection(null);
      context.clearRect(0, 0, canvas.width, canvas.height);
      return;
    }
    drawScene();
  });
}
