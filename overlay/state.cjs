const MAX_WIDTH = 1920;
const MAX_HEIGHT = 1080;

function viewportStatus(view, fullClient, lookup = false) {
  if (!view) return 'waiting for window';
  if (view.State !== 'windowed') return view.State;
  if (!fullClient) return 'full-client viewport unconfirmed';
  if (lookup && (view.Width !== 1280 || view.Height !== 720)) return 'lookup trial requires 1280×720';
  if (!((view.Width === 1280 && view.Height === 720) ||
        (view.Width === MAX_WIDTH && view.Height === MAX_HEIGHT))) {
    return 'unsupported client size';
  }
  return 'full-client windowed';
}

function projectCell(cell, view) {
  // Same scale as sen3_positioning.ViewportTransform. ClientToScreen supplies the desktop
  // offset to the presenter. Canvas units are already physical overlay-local pixels.
  const scale = view.Width / MAX_WIDTH;
  return {
    index: cell.char_index,
    x: cell.left * scale,
    y: cell.top * scale,
    width: (cell.right - cell.left) * scale,
    height: (cell.bottom - cell.top) * scale,
  };
}

function validCells(cells) {
  return Array.isArray(cells) && cells.length > 0 && cells.length <= 4096 && cells.every(cell =>
    cell && Number.isSafeInteger(cell.char_index) && cell.char_index >= 0 &&
    [cell.left, cell.top, cell.right, cell.bottom].every(Number.isFinite) &&
    cell.left >= 0 && cell.top >= 0 && cell.right <= MAX_WIDTH && cell.bottom <= MAX_HEIGHT &&
    cell.right > cell.left && cell.bottom > cell.top);
}

function positionRevision(event, previous, legacyUnavailable) {
  // Older diagnostic traces may contain a single recovery without a revision.
  if (event.position_revision === undefined) {
    return previous === 0 || (legacyUnavailable && event.state === 'sampled') ? previous + 1 : null;
  }
  return Number.isSafeInteger(event.position_revision) && event.position_revision > previous
    ? event.position_revision : null;
}

class OverlayState {
  constructor(options) {
    this.options = options;
    this.revision = 0;
    this.session = null;
    this.view = null;
    this.page = null;
    this.positionRevision = 0;
  }

  end() {
    this.session = this.view = this.page = null;
    this.positionRevision = 0;
    this.revision++;
  }

  backend(event) {
    if (event.type === 'session-start') {
      if (this.session?.session_id === event.session_id) return;
      this.end();
      this.session = event;
      return;
    }
    if (!this.session || event.session_id !== this.session.session_id) return;
    if (event.type === 'session-end') {
      this.end();
      return;
    }
    if (event.type !== 'active-page' || !Number.isSafeInteger(event.page_id) || event.page_id <= 0) return;
    if (event.state === 'pending') {
      if (this.page && event.page_id <= this.page.page_id) return;
      const openedNs = event.captured_ns === null ? null : BigInt(event.captured_ns ?? event.received_ns);
      this.page = { ...event, openedNs };
      this.positionRevision = 0;
    } else if (event.page_id === this.page?.page_id && this.page.state !== 'invalidated') {
      if (event.state === 'invalidated') {
        this.page = { ...event, openedNs: this.page.openedNs };
        return;
      }
      if (!['sampled', 'unavailable'].includes(event.state)) return;
      const source = event.position_source ?? 'native-qualified';
      if (!['native-qualified', 'ocr'].includes(source)) return;
      if (source === 'ocr' && this.page.state === 'sampled' && this.page.dismissal_bound === true && validCells(this.page.cells) &&
          (this.page.position_source ?? 'native-qualified') === 'native-qualified') return;
      if ((source === 'ocr' || event.viewport_epoch !== undefined) &&
          (!this.view || event.viewport_epoch !== this.view.epoch)) return;
      const revision = positionRevision(event, this.positionRevision,
        this.page.state === 'unavailable' && this.page.position_revision === undefined);
      if (revision === null) return;
      this.positionRevision = revision;
      this.page = { ...event, openedNs: this.page.openedNs };
    }
  }

  viewport(view) {
    if (view.revision === this.revision && view.pid === this.session?.pid &&
        (!this.view || view.epoch >= this.view.epoch)) this.view = view;
  }

  presentation() {
    const { view, page, options } = this;
    const viewport = viewportStatus(view, options.fullClient, options.lookup);
    if (viewport !== 'full-client windowed') return viewport;
    if (page && (page.openedNs === null || page.openedNs <= BigInt(view.epoch_ns))) return 'waiting for a fresh page';
    if (page?.viewport_epoch !== undefined && page.viewport_epoch !== view.epoch) {
      return 'waiting for a current position result';
    }
    if (page?.state === 'sampled' && page.dismissal_bound === true && !validCells(page.cells)) {
      return 'invalid cell bounds';
    }
    return null;
  }

  lookupPage() {
    const { page, view, session, options } = this;
    if (!options.lookup || !session || page?.state !== 'sampled' || page.dismissal_bound !== true ||
        typeof page.lookup_text !== 'string' || this.presentation()) return null;
    return {
      key: `${session.session_id}:${page.page_id}:${view.epoch}:${this.positionRevision}`,
      text: page.lookup_text,
      ...(page.lookup_indices === undefined ? {} : { indices: page.lookup_indices }),
      cells: page.cells.map(cell => projectCell(cell, view)),
    };
  }

  scene(selection = null) {
    const { view, page, session, options } = this;
    if (!session || !view || view.State !== 'windowed') return null;
    const viewport = viewportStatus(view, options.fullClient, options.lookup);
    // The experimental renderer is sized to the client so GSM positions within it.
    if (options.lookup && (view.Width !== 1280 || view.Height !== 720)) return null;
    const sampled = page?.state === 'sampled';
    const bound = sampled && page.dismissal_bound === true;
    const suppression = this.presentation();
    const eligible = bound && !suppression;
    const outcome = page?.state || 'waiting for dialogue';
    const binding = page?.dismissal_bound === true ? 'bound'
      : page?.dismissal_bound === false ? 'unbound' : 'unknown';
    const detail = page?.detail || page?.reason;
    const cells = eligible && (options.boundaries || options.indices)
      ? page.cells.map(cell => projectCell(cell, view)) : [];
    if (!options.status && !cells.length && !selection) return null;
    return {
      key: JSON.stringify([this.revision, view.epoch, page?.page_id, this.positionRevision, outcome, binding, detail, page?.visits,
        suppression, selection?.id]),
      epoch: view.epoch,
      width: Math.min(view.Width, MAX_WIDTH),
      height: Math.min(view.Height, MAX_HEIGHT),
      boundaries: options.boundaries,
      indices: options.indices,
      cells,
      selection,
      status: options.status ? [
        `Session ${session.session_id}   Page ${page?.page_id ?? '—'}`,
        `Backend ${outcome}${page?.position_source === 'ocr' ? ' (OCR)' : ''}   Cells ${page?.cells?.length ?? 0}   Visits ${page?.visits ?? '—'}   Dismissal ${binding}`,
        `Overlay ${suppression ?? (eligible ? 'eligible' : 'waiting for bound cells')}   ${viewport}   ${view.Width}×${view.Height}   DPI ${view.Dpi}`,
        'Native visibility unverified',
        ...(detail ? [`Backend detail ${detail}`] : []),
      ] : null,
    };
  }
}

module.exports = { OverlayState, positionRevision, projectCell, viewportStatus, MAX_WIDTH, MAX_HEIGHT };
