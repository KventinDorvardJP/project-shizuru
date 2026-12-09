function pickSubtitlePosition(bounds, area) {
  if (!bounds || !area) return null;
  const fits = box => box && (box.right <= area.left || box.left >= area.right ||
    box.bottom <= area.top || box.top >= area.bottom);
  if (fits(bounds.top)) return 'top';
  return fits(bounds.bottom) ? 'bottom' : null;
}

function sameVisibleSubtitle(presented, next) {
  if (!presented?.subtitleKey || presented.subtitleKey !== next?.subtitleKey ||
      presented.selection?.id !== next.selection?.id) return false;
  if (next.subtitle.position !== 'auto') return true;
  const bounds = presented.subtitleBounds;
  const position = pickSubtitlePosition(bounds, presented.subtitle.area);
  return position !== null && position === pickSubtitlePosition(bounds, next.subtitle.area);
}

if (typeof module !== 'undefined') module.exports = { pickSubtitlePosition, sameVisibleSubtitle };
