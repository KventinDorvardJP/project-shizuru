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

if (typeof module !== 'undefined') module.exports = { pickSubtitlePosition, sameVisibleSubtitle, statusPanel };
