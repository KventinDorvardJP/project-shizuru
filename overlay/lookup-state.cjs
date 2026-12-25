function lookupCells({ text, indices, cells }) {
  const characters = Array.from(text ?? '');
  const projected = indices === undefined ? null : new Map();
  if (Array.isArray(indices) && indices.length === characters.length &&
      indices.every((index, i) => Number.isSafeInteger(index) && index >= 0 && (i === 0 || index > indices[i - 1]))) {
    indices.forEach((index, i) => projected.set(index, i));
  }
  return cells.flatMap(cell => {
    const index = projected ? projected.get(cell.index) : cell.index;
    const character = characters[index];
    if (!character || /^[\r\n]$/u.test(character)) return [];
    return [projected ? { ...cell, lookupIndex: index } : cell];
  }).sort((left, right) => left.index - right.index);
}

// Clip the visible entry to whole pixels inside the physical client.
function popupRect(bounds, view) {
  if (!bounds || !view) return null;
  const { x, y, width, height } = bounds;
  if (![x, y, width, height].every(Number.isFinite)) return null;
  const left = Math.max(0, Math.ceil(x)), right = Math.min(view.Width, Math.floor(x + width));
  const top = Math.max(0, Math.ceil(y)), bottom = Math.min(view.Height, Math.floor(y + height));
  return right > left && bottom > top ? [left, top, right - left, bottom - top] : null;
}

function contains(box, x, y) {
  return x >= box.x && x < box.x + box.width && y >= box.y && y < box.y + box.height;
}

class LookupState {
  page = null;
  gate = 0;
  request = 0;
  position = -1;
  popup = false;
  pointerSelected = false;

  setPage(page, key = page?.key) {
    // A map can still need a revocable presentation gate without a dictionary.
    if (this.key === key) return false;
    clearTimeout(this.hover);
    this.key = key;
    // The keyboard traverses blocks in display order. Scalar offsets and the
    // text passed to Yomitan always belong to one block.
    const cells = page?.blocks
      ? page.blocks.flatMap((block, blockIndex) =>
        block ? lookupCells(block).map(cell => ({ ...cell, blockIndex })) : [])
      : page && lookupCells(page);
    this.page = cells?.length ? { ...page, cells } : null;
    this.gate++;
    this.pointerSelected = false;
    this.select(-1);
    return true;
  }

  select(position) {
    if (position === this.position) return;
    this.position = position;
    this.popup = false;
    this.popupBounds = null;
    this.request++;
  }

  clearPointer() {
    clearTimeout(this.hover);
    if (!this.pointerSelected) return;
    this.pointerSelected = false;
    this.select(-1);
  }

  // Allow crossing empty space to an entry. As in Rewrite Reader, let
  // movement settle on a different cell and recheck any popup that arrived
  // during the hover. Keyboard input and release always take effect now.
  route(input, getRect, submit, retainOffCell = false) {
    if (!this.page || input.lookupInput !== this.gate || !Number.isSafeInteger(input.lookupHold) ||
        input.lookupHold < 0) return;
    const { pointer, shift, wheel, keys } = input;
    if (wheel !== undefined && (!shift || !input.pointerActive || !this.popup || !getRect() ||
        input.request !== this.request || !Number.isSafeInteger(wheel))) return;
    clearTimeout(this.hover);
    if (!shift || !pointer || wheel !== undefined) return submit(input);
    const [x, y] = pointer;
    const onText = this.page.cells.some(box => contains(box, x, y));
    const keepSelection = () => {
      const rect = getRect();
      if (!onText && (retainOffCell || rect)) return true;
      return rect && x >= rect[0] && x < rect[0] + rect[2] && y >= rect[1] && y < rect[1] + rect[3];
    };
    if (keepSelection()) return submit({ ...input, pointer: null });
    if (this.position < 0 || keys.length) return submit(input);
    this.hover = setTimeout(() => { if (!keepSelection()) submit(input); }, 45);
  }

  input({ lookupInput, shift, keys, pointer, pointerActive = false, request, wheel }) {
    if (!this.page || lookupInput !== this.gate) return 0;
    clearTimeout(this.hover);
    if (wheel !== undefined) {
      return shift && pointerActive && this.popup && request === this.request && Number.isSafeInteger(wheel)
        ? -wheel / 120 : 0;
    }
    if (!shift) {
      this.pointerSelected = false;
      this.select(-1);
      return 0;
    }
    if (pointerActive && pointer) {
      const [x, y] = pointer;
      const hits = this.page.cells.filter(box => contains(box, x, y));
      this.pointerSelected = hits.length === 1;
      this.select(this.pointerSelected ? this.page.cells.indexOf(hits[0]) : -1);
    }
    if (!pointerActive && this.position < 0) this.select(0);
    let scroll = 0;
    for (const key of keys) {
      if (key === 'left' || key === 'right') {
        this.pointerSelected = false;
        const next = this.position < 0 ? 0 : this.position + (key === 'left' ? -1 : 1);
        this.select(Math.max(0, Math.min(this.page.cells.length - 1, next)));
      }
      if (this.popup && key === 'up') scroll--;
      if (this.popup && key === 'down') scroll++;
    }
    return this.popup ? scroll : 0;
  }

  setPopup(id, visible, bounds) {
    if (this.position < 0 || id !== this.request) return false;
    this.popup = visible;
    this.popupBounds = visible ? bounds ?? {} : null;
    return true;
  }

  selection() {
    if (this.position < 0) return null;
    const box = this.page.cells[this.position];
    const { text } = this.page.blocks ? this.page.blocks[box.blockIndex] : this.page;
    return { id: this.request, text, box };
  }
}

module.exports = { LookupState, popupRect };
