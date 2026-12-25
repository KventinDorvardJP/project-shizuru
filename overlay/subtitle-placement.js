function pickSubtitlePosition(bounds, area) {
  if (!bounds || !area) return null;
  const fits = box => box && (box.right <= area.left || box.left >= area.right ||
    box.bottom <= area.top || box.top >= area.bottom);
  if (fits(bounds.top)) return 'top';
  return fits(bounds.bottom) ? 'bottom' : null;
}

function sameVisibleSubtitle(presented, next) {
  if (!presented?.subtitleKey || presented.subtitleKey !== next?.subtitleKey) return false;
  if (next.subtitle.position !== 'auto') return true;
  const bounds = presented.subtitleBounds;
  const position = pickSubtitlePosition(bounds, presented.subtitle.area);
  return position !== null && position === pickSubtitlePosition(bounds, next.subtitle.area);
}

// Both the canvas and the card placement check use this physical strip.
function statusPanel(lines, atTop, width, height) {
  const panelHeight = 12 + lines * 14;
  const top = atTop ? 8 : Math.max(2, height - panelHeight - 8);
  return { left: 8, right: width - 8, top, bottom: top + panelHeight };
}

// Only needed if the composited subtitle arrives before the DOM bounds.
// The main process has already checked dimensions and erased the 1px token.
function subtitlePixelBounds(bitmap, width, height) {
  let left = width, right = 0, top = height, bottom = 0;
  for (let y = 0; y < height; y++) {
    const alpha = y * width * 4 + 3;
    let first = 0;
    while (first < width && !bitmap[alpha + first * 4]) first++;
    if (first === width) continue;
    let last = width - 1;
    while (last > first && !bitmap[alpha + last * 4]) last--;
    left = Math.min(left, first);
    right = Math.max(right, last + 1);
    top = Math.min(top, y);
    bottom = y + 1;
  }
  return bottom ? { left, right, top, bottom } : null;
}

if (typeof module !== 'undefined') module.exports = { pickSubtitlePosition, sameVisibleSubtitle, statusPanel, subtitlePixelBounds };
