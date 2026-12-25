// Only the normal selected match preview has been registered against the
// installed strips. Neither the opening hand nor the detail panel uses it.
const { crc32 } = require('node:zlib');
const emptySlots = new Set([5, 11, 17, 25, 30, 33]);
const strip = { left: 1495, top: 660, right: 1795, bottom: 820 };
const english = { position: 'vm', left: strip.left, top: strip.bottom + 25 };

function vmViewport(view) {
  return view?.State === 'fullscreen-window' && view.Width === 1920 && view.Height === 1080 &&
    Number.isSafeInteger(view.epoch) && view.epoch > 0 && typeof view.epoch_ns === 'string' &&
    /^\d{1,20}$/.test(view.epoch_ns) && BigInt(view.epoch_ns) > 0n;
}

function vmBlocks(input) {
  // One or two audited bodies, at most four printed rows. Every nonblank
  // scalar must have one ordered box. Horizontal gaps are not targets.
  if (!Array.isArray(input) || input.length > 2) return null;
  const blocks = [], rows = [];
  let previous;
  for (const block of input) {
    const text = block?.lookup_text;
    if (typeof text !== 'string' || !text.isWellFormed() || !Array.isArray(block.cells) ||
        !block.cells.length || block.lookup_indices !== undefined) return null;
    let cursor = 0, row;
    for (const [i, character] of Array.from(text).entries()) {
      if (character === '\n') row = null;
      if (/\s/u.test(character)) continue;
      const cell = block.cells[cursor++];
      if (cell?.char_index !== i) return null;
      const { left, top, right, bottom } = cell;
      if (![left, top, right, bottom].every(Number.isInteger) || left < strip.left || top < strip.top ||
          right > strip.right || bottom > strip.bottom || left >= right || top >= bottom) return null;
      if (!row) {
        if (rows.length === 4 || (previous && top < previous.bottom)) return null;
        row = { block: blocks.length, labels: [] };
        rows.push(row);
      } else if (top !== previous.top || bottom !== previous.bottom || left < previous.right) return null;
      row.labels.push({ index: i, x: (left + right) / 2 });
      previous = cell;
    }
    if (cursor !== block.cells.length) return null;
    blocks.push({ block_index: blocks.length, lookup_text: text, cells: block.cells,
      position_revision: 1, position_source: 'estimated' });
  }
  // Keep 10px digits and the 12px highlight apart, reserving the left
  // gutter for the block number. Only label centres move, never hit boxes.
  for (const { labels } of rows) {
    let minimum = strip.left + 35;
    for (const [i, label] of labels.entries()) {
      const maximum = strip.right - 6 - 14 * (labels.length - i - 1);
      if (maximum < minimum) return null;
      label.x = Math.min(maximum, Math.max(minimum, Math.round(label.x)));
      minimum = label.x + 14;
    }
  }
  return { blocks, rows };
}

function validImage(encoded) {
  if (typeof encoded !== 'string') return false;
  // The installed reader emits exactly three chunks. Reject truncated or
  // damaged data before a browser decoder can return a partial image.
  const png = Buffer.from(encoded, 'base64');
  if (png.length < 57 || png.toString('base64') !== encoded || png.toString('hex', 0, 8) !== '89504e470d0a1a0a' ||
      png.readUInt32BE(8) !== 13 || png.readUInt32BE(16) !== 300 || png.readUInt32BE(20) !== 160 ||
      png[24] !== 8 || png[25] !== 6 || png[26] || png[27] || png[28]) return false;
  let offset = 8;
  for (const name of ['IHDR', 'IDAT', 'IEND']) {
    if (offset + 12 > png.length) return false;
    const size = png.readUInt32BE(offset);
    const end = offset + 8 + size;
    if (end + 4 > png.length || png.toString('latin1', offset + 4, offset + 8) !== name ||
        (name === 'IEND' && size !== 0) || crc32(png.subarray(offset + 4, end)) !== png.readUInt32BE(end)) return false;
    offset = end + 4;
  }
  return offset === png.length;
}

function vmPreview(event, view, options) {
  const { card_key, occurrence_id, session_id, captured_ns, viewport_epoch } = event;
  if (!options.fullClient || !vmViewport(view) || viewport_epoch !== view.epoch ||
      typeof captured_ns !== 'string' || !/^\d{1,20}$/.test(captured_ns) || BigInt(captured_ns) <= BigInt(view.epoch_ns) ||
      event.dismissal_bound !== true || !Number.isSafeInteger(card_key) || card_key < 0 || card_key > 43 ||
      emptySlots.has(card_key) || !Object.keys(strip).every(edge => event.strip?.[edge] === strip[edge])) return null;

  const japanese = options.lookup ? vmBlocks(event.blocks) : null;
  const blocks = japanese?.blocks ?? [];
  const subtitle = options.subtitlePosition && validImage(event.english_png) ? { ...english, png: event.english_png } : null;
  if (!blocks.length && !subtitle) return null;
  return {
    type: 'vm', session_id, occurrence_id, card_key, viewport_epoch, openedNs: BigInt(captured_ns),
    state: blocks.length ? 'sampled' : 'unavailable', dismissal_bound: true,
    position_source: blocks.length ? 'estimated' : undefined, position_revision: 1,
    blocks, cells: blocks.flatMap(block => block.cells),
    rows: japanese?.rows ?? [], subtitle,
  };
}

function vmSubtitle(vm, popup) {
  // The strip sits below the preview over the deck backs. Leave space for
  // the border and yield to an overlapping or unmeasurable dictionary.
  if (!vm.subtitle || !popup) return vm.subtitle;
  const { x, y, width, height } = popup;
  if (![x, y, width, height].every(Number.isFinite) || width <= 0 || height <= 0) return null;
  const { left, top } = english;
  return x + width <= left - 4 || y + height <= top - 4 || x >= left + 304 || y >= top + 164 ? vm.subtitle : null;
}

module.exports = { vmPreview, vmSubtitle, vmViewport };
