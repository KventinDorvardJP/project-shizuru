let canvas, context, officialSubtitle, pendingScene;
let collectionPanel, collectionWarning;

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

function drawCollection(collection) {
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
}

function drawVmIndices(rows, selection) {
  // The printed rows have too little leading for inline labels. Match the
  // reading order in a small guide over the deck backs.
  context.save();
  context.fillStyle = 'rgba(5, 23, 26, .94)';
  context.fillRect(1491, 1014, 308, rows.length * 14 + 4);
  context.font = '11px Consolas, monospace';
  context.textAlign = 'center';
  rows.forEach(({ block, labels }, row) => {
    const y = 1017 + row * 14;
    context.fillStyle = '#a9fff5';
    context.fillText(`B${block}`, 1508, y);
    for (const { x, index } of labels) {
      const active = selection?.box.blockIndex === block && selection.box.index === index;
      if (active) {
        context.fillStyle = '#fff0a1';
        context.fillRect(x - 6, y - 1, 12, 13);
      }
      context.fillStyle = active ? '#05171a' : '#e3fffc';
      context.fillText(String(index), x, y, 10);
    }
  });
  context.restore();
}

function drawScene() {
  if (!pendingScene || innerWidth !== pendingScene.width || innerHeight !== pendingScene.height) return;
  if (pendingScene.subtitle?.position === 'vm' && !pendingScene.image) return;
  const { token, width, height, boundaries, indices, cells = [], status, statusTop, watchPopup, selection, notice, targetBanner,
    collection, subtitle, subtitlePage, subtitleStatus = status, watchMusic, vmRows, image } = pendingScene;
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
    if (indices && !vmRows) {
      context.strokeStyle = '#072627';
      context.strokeText(String(cell.index), cell.x + 2, cell.y + 1);
      context.fillText(String(cell.index), cell.x + 2, cell.y + 1);
      context.strokeStyle = 'rgba(44, 235, 226, 0.85)';
    }
  }
  if (vmRows) drawVmIndices(vmRows, selection);
  if (status) {
    context.font = '11px Consolas, monospace';
    const { left, right, top, bottom } = statusPanel(status.length, statusTop, width, height);
    const panelWidth = Math.min(right - left, Math.ceil(Math.max(...status.map(line => context.measureText(line).width))) + 16);
    if (panelWidth > 0) {
      context.fillStyle = 'rgba(5, 23, 26, 0.83)';
      context.fillRect(left, top, panelWidth, bottom - top);
      context.fillStyle = '#b4fff4';
      status.forEach((line, index) => context.fillText(line, left + 8, top + 6 + index * 14, Math.max(1, panelWidth - 16)));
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
  if (image) {
    // The atlas carries translucent paper and lettering. Give it an opaque
    // backing so deck graphics cannot show through. Keep the pixels at 1:1.
    const { left, top } = subtitle;
    context.fillStyle = '#191410';
    context.fillRect(left - 4, top - 4, image.width + 8, image.height + 8);
    context.fillStyle = '#efe6d8';
    context.fillRect(left, top, image.width, image.height);
    context.drawImage(image, left, top);
    image.close();
  }
  const bounds = drawSubtitle(image ? null : subtitle, subtitleStatus);
  if (bounds || subtitlePage || watchMusic) {
    const visibleBox = watchMusic && !officialSubtitle.hidden ? officialSubtitle.getBoundingClientRect().toJSON() : null;
    window.shizuru.subtitleBounds(token, bounds, subtitlePage ? {
      edge: officialSubtitle.hidden ? null : officialSubtitle.dataset.position,
      empty: !officialSubtitle.textContent.trim(),
    } : undefined, visibleBox);
  }
  setLookupSelection(selection, watchPopup);
  drawCollection(collection);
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
  window.addEventListener('resize', drawScene);
  window.shizuru.dismissLookup(() => { pendingScene?.image?.close(); pendingScene = null; });
  window.shizuru.onScene(async scene => {
    pendingScene?.image?.close();
    pendingScene = scene;
    if (!scene) {
      drawSubtitle(null, null);
      drawCollection(null);
      context.clearRect(0, 0, canvas.width, canvas.height);
      return;
    }
    if (scene.subtitle?.position === 'vm') {
      // Never tag a bitmap until this very scene has finished decoding.
      context.clearRect(0, 0, canvas.width, canvas.height);
      drawSubtitle(null, null);
      let image;
      try {
        const bytes = Uint8Array.fromBase64(scene.subtitle.png);
        image = await createImageBitmap(new Blob([bytes], { type: 'image/png' }));
      } catch { /* Withhold the image and report only the scene token. */ }
      if (pendingScene !== scene) {
        image?.close();
        return;
      }
      if (image?.width !== 300 || image.height !== 160) {
        image?.close();
        pendingScene = null;
        window.shizuru.subtitleBounds(scene.token, null, { invalidStrip: true });
        return;
      }
      scene.image = image;
    }
    drawScene();
  });
}
