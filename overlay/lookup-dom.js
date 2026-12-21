// Invisible range positioning adapted from kiseki-texthooker/lookup/surface.js.
const lookupLine = document.getElementById('lookup-line');
const lookupBefore = document.getElementById('lookup-before');
const lookupTarget = document.getElementById('lookup-target');
const graphemes = new Intl.Segmenter('ja', { granularity: 'grapheme' });
const gsmControl = 'gsm-yomitan-control';
const lookupAttribute = 'data-gsm-yomitan-lookup-target';
const popupFrame = () => document.querySelector('iframe.yomitan-popup');
let request;
let result;
let lastVisible;
let trackBounds;
let lastBounds;
let positionCollection;

function utf16Offset(text, index) {
  return Array.from(text).slice(0, index).join('').length;
}

function updatePopup() {
  const frame = popupFrame();
  const visible = request !== undefined && result?.id === request && result.ready &&
    frame && getComputedStyle(frame).visibility === 'visible';
  frame?.toggleAttribute('data-shizuru-popup-ready', Boolean(visible));
  positionCollection?.(visible ? frame.getBoundingClientRect() : null);
  if (request === undefined || (Boolean(visible) === lastVisible && !(visible && trackBounds))) return;
  const { x, y, width, height } = visible ? frame.getBoundingClientRect() : {};
  const bounds = visible ? { x, y, width, height } : null;
  const key = trackBounds && JSON.stringify(bounds);
  if (Boolean(visible) === lastVisible && key === lastBounds) return;
  lastVisible = Boolean(visible);
  lastBounds = key;
  window.shizuru.popup({ id: request, visible: lastVisible, query: visible ? result.query : null,
    bounds });
}

function setLookupSelection(selection, watchBounds = false) {
  if (request === selection?.id) return;
  request = selection?.id;
  trackBounds = watchBounds;
  result = undefined;
  lastVisible = undefined;
  updatePopup();
  lookupTarget.removeAttribute(lookupAttribute);
  document.title = selection ? `Shizuru lookup ${request}` : 'Shizuru lookup';
  window.postMessage({ type: gsmControl, action: 'hide-popup' }, '*');
  if (!selection) {
    lookupBefore.textContent = lookupTarget.textContent = '';
    return;
  }
  const { text, box } = selection;
  const offset = utf16Offset(text, box.lookupIndex ?? box.index);
  // Flatten authored row breaks for scanning across lines while keeping surrounding text.
  lookupBefore.textContent = text.slice(0, offset).replace(/[\r\n]/gu, '');
  lookupTarget.textContent = text.slice(offset).replace(/[\r\n]/gu, '');
  lookupLine.style.fontSize = lookupLine.style.lineHeight = `${box.height}px`;
  lookupLine.style.transform = 'none';
  const prefixWidth = lookupBefore.getBoundingClientRect().width;
  const range = document.createRange();
  range.setStart(lookupTarget.firstChild, 0);
  range.setEnd(lookupTarget.firstChild, graphemes.segment(lookupTarget.textContent).containing(0).segment.length);
  const scale = box.width / Math.max(1, range.getBoundingClientRect().width);
  lookupLine.style.left = `${box.x - prefixWidth * scale}px`;
  lookupLine.style.top = `${box.y}px`;
  lookupLine.style.transform = `scaleX(${scale})`;
  lookupTarget.setAttribute(lookupAttribute, String(request));
  window.postMessage({ type: gsmControl, action: 'lookup-point', targetId: String(request) }, '*');
}

window.shizuru.dismissLookup(() => setLookupSelection(null));
window.addEventListener('message', ({ source, origin, data }) => {
  if (source !== popupFrame()?.contentWindow || !origin.startsWith('chrome-extension://') ||
      data?.type !== 'shizuru-yomitan-content' || data.id !== request) return;
  result = data;
  updatePopup();
});
new MutationObserver(updatePopup).observe(document.body, {
  subtree: true, childList: true, attributes: true, attributeFilter: ['style', 'class'],
});
