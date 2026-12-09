const MAX_WIDTH = 1920;
const MAX_HEIGHT = 1080;
const NATIVE_FAILURE_NOTICE_MS = 2500;

function viewportStatus(view, fullClient) {
  if (!view) return 'waiting for window';
  if (view.State !== 'windowed' && view.State !== 'fullscreen-window') return view.State;
  if (!fullClient) return 'full-client viewport unconfirmed';
  if (view.Width === MAX_WIDTH && view.Height === MAX_HEIGHT) return `full-client ${view.State}`;
  if (view.State === 'windowed' && view.Width === 1280 && view.Height === 720) return 'full-client windowed';
  return 'unsupported client size';
}

function admittedViewport(status) {
  return status === 'full-client windowed' || status === 'full-client fullscreen-window';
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
    this.official = null;
    this.notice = null;
    this.positionRevision = 0;
  }

  end() {
    this.session = this.view = this.page = this.notice = this.official = null;
    this.positionRevision = 0;
    this.revision++;
  }

  backend(event, now = performance.now()) {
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
    if (event.type === 'position-native') {
      this.nativeFailure(event, now);
      return;
    }
    if (event.type === 'translation-page') {
      if (this.options.subtitlePosition && event.output === 'official-en' &&
          this.page && this.page.state !== 'invalidated' && event.page_id === this.page.page_id) {
        this.official = event;
      }
      return;
    }
    if (event.type !== 'active-page' || !Number.isSafeInteger(event.page_id) || event.page_id <= 0) return;
    if (event.state === 'pending') {
      if (this.page && event.page_id <= this.page.page_id) return;
      const openedNs = event.captured_ns === null ? null : BigInt(event.captured_ns ?? event.received_ns);
      this.page = { ...event, openedNs };
      this.official = null;
      this.notice = null;
      this.positionRevision = 0;
    } else if (event.page_id === this.page?.page_id && this.page.state !== 'invalidated') {
      if (event.state === 'invalidated') {
        this.page = { ...event, openedNs: this.page.openedNs };
        this.official = null;
        this.notice = null;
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
      this.nativeFailure(event, now);
    }
  }

  nativeFailure(event, now) {
    if (!this.options.gameplay || this.notice || !this.page || event.page_id !== this.page.page_id ||
        this.page.state === 'invalidated' || event.state !== 'unavailable' ||
        (event.position_source ?? 'native-qualified') !== 'native-qualified' ||
        ['prepared page changed during sampling', 'bound textbox changed during sampling'].includes(event.detail) ||
        (event.viewport_epoch !== undefined && event.viewport_epoch !== this.view?.epoch) ||
        this.presentation()) return;
    this.notice = { epoch: this.view.epoch, expires: now + NATIVE_FAILURE_NOTICE_MS };
  }

  viewport(view) {
    if (view.revision === this.revision && view.pid === this.session?.pid &&
        (!this.view || view.epoch >= this.view.epoch)) this.view = view;
  }

  pagePresentation() {
    const { view, page, options } = this;
    const viewport = viewportStatus(view, options.fullClient);
    if (!admittedViewport(viewport)) return viewport;
    if (page && (page.openedNs === null || page.openedNs <= BigInt(view.epoch_ns))) return 'waiting for a fresh page';
    return null;
  }

  presentation() {
    const suppression = this.pagePresentation();
    if (suppression) return suppression;
    const { page, view } = this;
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

  scene(selection = null, now = performance.now()) {
    const { view, page, session, options } = this;
    if (!session || !view) return null;
    // A debug panel can explain a missing operator confirmation in an otherwise suitable window.
    const viewport = viewportStatus(view, true);
    if (!admittedViewport(viewport)) return null;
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
    if (suppression) selection = null;
    const notice = !suppression && this.notice?.epoch === view.epoch && now < this.notice.expires
      ? this.notice : null;
    const subtitle = options.subtitlePosition && this.official?.state === 'available' &&
      typeof this.official.text === 'string' && this.official.text.trim() && !this.pagePresentation()
      ? { text: this.official.text, position: options.subtitlePosition } : null;
    if (!options.status && !cells.length && !selection && !notice && !subtitle) return null;
    const sceneIdentity = [this.revision, view.epoch, selection?.id, notice?.expires];
    if (subtitle) sceneIdentity.push([page.page_id, subtitle.position, subtitle.text]);
    if (!options.gameplay) sceneIdentity.push(page?.page_id, this.positionRevision, outcome, binding, detail,
      page?.visits, suppression);
    return {
      key: JSON.stringify(sceneIdentity),
      epoch: view.epoch,
      width: view.Width,
      height: view.Height,
      boundaries: options.boundaries,
      indices: options.indices,
      cells,
      selection,
      notice,
      subtitle,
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
