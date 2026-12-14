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
    this.request++;
  }

  clearPointer() {
    if (!this.pointerSelected) return;
    this.pointerSelected = false;
    this.select(-1);
  }

  input({ lookupInput, shift, keys, pointer, pointerActive = false }) {
    if (!this.page || lookupInput !== this.gate) return 0;
    if (!shift) {
      this.pointerSelected = false;
      this.select(-1);
      return 0;
    }
    if (pointerActive && pointer) {
      const [x, y] = pointer;
      const hits = this.page.cells.filter(box => x >= box.x && x < box.x + box.width &&
        y >= box.y && y < box.y + box.height);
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

  setPopup(id, visible) {
    if (this.position < 0 || id !== this.request) return false;
    this.popup = visible;
    return true;
  }

  selection() {
    if (this.position < 0) return null;
    const box = this.page.cells[this.position];
    const { text } = this.page.blocks ? this.page.blocks[box.blockIndex] : this.page;
    return { id: this.request, text, box };
  }
}

module.exports = { LookupState };
