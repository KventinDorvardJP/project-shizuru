const { LookupState } = require('../../../overlay/lookup-state.cjs');

class PointerLookup extends LookupState {
  input(event) {
    if (!event.pointer) return super.input(event);
    if (!event.shift || !this.page || event.lookupInput !== this.gate) return 0;
    const [x, y] = event.pointer;
    const cells = this.page.cells;
    const hits = cells.filter(box => x >= box.x && x < box.x + box.width &&
      y >= box.y && y < box.y + box.height);
    const target = hits.length === 1 ? hits[0] : null;
    // Keep Shift-only keyboard entry if the initial cursor is in empty space.
    if (!event.initial || target) {
      const previous = this.position;
      this.select(target ? cells.indexOf(target) : -1);
      if (target && previous !== this.position) {
        console.error(`Pointer hit ${this.page.key} captured index ${target.index} at ${x},${y}, request ${this.request}.`);
      }
    }
    return 0;
  }
}

module.exports = { PointerLookup };
