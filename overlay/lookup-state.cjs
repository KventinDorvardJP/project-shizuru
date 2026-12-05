class LookupState {
  page = null;
  gate = 0;
  request = 0;
  position = -1;
  popup = false;

  setPage(page) {
    if (this.page?.key === page?.key) return false;
    const characters = Array.from(page?.text ?? '');
    const cells = page?.cells.filter(cell => {
      const character = characters[cell.index];
      return character && !/^[\r\n]$/u.test(character);
    }).sort((left, right) => left.index - right.index);
    this.page = cells?.length ? { ...page, cells } : null;
    this.gate++;
    this.select(-1);
    return true;
  }

  select(position) {
    if (position === this.position) return;
    this.position = position;
    this.popup = false;
    this.request++;
  }

  input({ lookupInput, shift, keys }) {
    if (!this.page || lookupInput !== this.gate) return 0;
    if (!shift) {
      this.select(-1);
      return 0;
    }
    if (this.position < 0) this.select(0);
    let scroll = 0;
    for (const key of keys) {
      if (key === 'left') this.select(Math.max(0, this.position - 1));
      if (key === 'right') this.select(Math.min(this.page.cells.length - 1, this.position + 1));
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
    return { id: this.request, text: this.page.text, box: this.page.cells[this.position] };
  }
}

module.exports = { LookupState };
