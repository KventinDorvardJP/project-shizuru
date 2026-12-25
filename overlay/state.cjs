const MAX_WIDTH = 1920;
const MAX_HEIGHT = 1080;
const NATIVE_FAILURE_NOTICE_MS = 2500;
const DESCRIPTION_LABELS = { notebook: 'Notebook', battle: 'Battle', book: 'Book', profile: 'Profile', quest: 'Quest', vm: 'VM' };
const { vmPreview, vmSubtitle, vmViewport } = require('./vm.cjs');
const prefixCompositions = require('../shizuru/engines/phyre/sen3/sen3_prefix_compositions.json');

function pendingTier(total) {
  if (total >= 200) return 'orange';
  if (total >= 100) return 'yellow';
  if (total >= 50) return 'green';
  return 'neutral';
}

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

function validArea(area) {
  return area && [area.left, area.top, area.right, area.bottom].every(Number.isFinite) &&
    area.left >= 0 && area.top >= 0 && area.right <= MAX_WIDTH && area.bottom <= MAX_HEIGHT &&
    area.right > area.left && area.bottom > area.top;
}

function validCells(cells) {
  return Array.isArray(cells) && cells.length > 0 && cells.length <= 4096 && cells.every(cell =>
    validArea(cell) && Number.isSafeInteger(cell.char_index) && cell.char_index >= 0);
}

function nativeTextArea(cells) {
  const rowHeight = Math.max(...cells.map(cell => cell.bottom - cell.top));
  const xPad = Math.max(96, 2 * rowHeight);
  const yPad = Math.max(64, 2 * rowHeight);
  return {
    left: Math.max(0, Math.min(...cells.map(cell => cell.left)) - xPad),
    top: Math.max(0, Math.min(...cells.map(cell => cell.top)) - yPad),
    right: Math.min(MAX_WIDTH, Math.max(...cells.map(cell => cell.right)) + xPad),
    bottom: Math.min(MAX_HEIGHT, Math.max(...cells.map(cell => cell.bottom)) + yPad),
  };
}

function positionRevision(event, previous, legacyUnavailable) {
  // Older diagnostic traces may contain a single recovery without a revision.
  if (event.position_revision === undefined) {
    return previous === 0 || (legacyUnavailable && event.state === 'sampled') ? previous + 1 : null;
  }
  return Number.isSafeInteger(event.position_revision) && event.position_revision > previous
    ? event.position_revision : null;
}

function lookupBlock(block, view) {
  return {
    text: block.lookup_text,
    ...(block.lookup_indices === undefined ? {} : { indices: block.lookup_indices }),
    cells: block.cells.map(cell => projectCell(cell, view)),
  };
}

class OverlayState {
  constructor(options) {
    this.options = options;
    this.revision = 0;
    this.session = null;
    this.view = null;
    this.page = null;
    this.resetDescriptions();
    this.official = null;
    this.activeVoice = null;
    this.subtitleArea = null;
    this.notice = null;
    this.collection = null;
    this.positionRevision = 0;
  }

  resetDescriptions() {
    this.lastDescriptionId = {};
    for (const surface of Object.keys(DESCRIPTION_LABELS)) {
      this[surface] = null;
      this.lastDescriptionId[surface] = 0;
    }
  }

  end() {
    this.session = this.view = this.page = this.notice = this.official = this.subtitleArea = null;
    this.activeVoice = null;
    this.resetDescriptions();
    this.positionRevision = 0;
    this.revision++;
  }

  backend(event, now = performance.now()) {
    // Collection spans attachments. The first snapshot can precede session-start.
    if (event.type === 'collection-counts') {
      if (this.options.collection) {
        const { session, pending, gaps, unavailable } = event;
        this.collection = { session, pending, gaps, unavailable, tier: pendingTier(unavailable ? 0 : pending.total) };
      }
      return;
    }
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
    if (event.type === 'vm') {
      // A preview arrives in one event. A rejected replacement or a retirement
      // still consumes its ID, so a late copy cannot reopen an old target.
      const id = event.occurrence_id;
      if ((!this.options.lookup && !this.options.subtitlePosition) ||
          !Number.isSafeInteger(id) || id <= 0 || id < this.lastDescriptionId.vm) return;
      if (event.state === 'invalidated') {
        this.lastDescriptionId.vm = id;
        this.vm = null;
      } else if (event.state === 'displayed' && id > this.lastDescriptionId.vm) {
        this.lastDescriptionId.vm = id;
        this.vm = vmPreview(event, this.view, this.options);
      }
      return;
    }
    if (event.type === 'translation-battle' || event.type === 'translation-quest') {
      const surface = event.type === 'translation-quest' ? 'quest' : 'battle';
      const current = this[surface];
      if (this.options.subtitlePosition && event.output === 'official-en' && event.provider === `cs3-${surface}` &&
          current && event.occurrence_id === current.occurrence_id) current.official = event;
      return;
    }
    if (Object.hasOwn(DESCRIPTION_LABELS, event.type)) {
      const surface = event.type;
      const quest = surface === 'quest';
      const grouped = surface === 'book' || surface === 'profile' || quest;
      const current = this[surface];
      const id = event.occurrence_id;
      if ((!this.options.lookup && !((surface === 'battle' || quest) && this.options.subtitlePosition)) ||
          !Number.isSafeInteger(id) || id <= 0) return;
      if (event.state === 'pending' && id > this.lastDescriptionId[surface]) {
        this.lastDescriptionId[surface] = id;
        const stamp = event.captured_ns;
        const openedNs = typeof stamp === 'string' && /^\d{1,20}$/.test(stamp) ? BigInt(stamp) : null;
        const count = event.block_count;
        this[surface] = event.dismissal_bound === true && openedNs !== null &&
          (!quest || ['notebook', 'envelope', 'sheet'].includes(event.surface)) &&
          (!grouped || (Number.isSafeInteger(count) && count >= (quest ? 0 : 1) && count <= 4096)) &&
          (!this.view || openedNs > BigInt(this.view.epoch_ns))
          ? { ...event, openedNs, position_revision: 0, official: null,
            ...(grouped ? { blocks: Array(count).fill(null), cells: [] } : {}) } : null;
      } else if (current?.occurrence_id === id) {
        if (event.state === 'invalidated') {
          this[surface] = null;
          return;
        }
        const index = event.block_index;
        if (grouped && (!Number.isSafeInteger(index) || index < 0 || index >= current.blocks.length)) return;
        const previous = grouped ? current.blocks[index] : current;
        if (!this.options.lookup || event.state !== 'sampled' || event.dismissal_bound !== true ||
            typeof event.lookup_text !== 'string' ||
            !validCells(event.cells) || !Number.isSafeInteger(event.position_revision) ||
            event.position_revision <= (previous?.position_revision ?? 0) ||
            !['ocr', 'native-qualified'].includes(event.position_source) || (quest && event.position_source === 'ocr') ||
            (event.position_source === 'ocr' && previous?.position_source === 'native-qualified') ||
            ((event.position_source === 'ocr' || event.viewport_epoch !== undefined) &&
              (!this.view || this.view.epoch !== event.viewport_epoch))) return;
        if (grouped) {
          // Each block has its own native/OCR revision. Any accepted change
          // revokes the old input gate for the displayed set as a whole.
          current.blocks[index] = event;
          current.state = 'sampled';
          current.position_revision++;
          current.cells = current.blocks.flatMap(block => block?.cells ?? []);
          current.position_source = current.blocks.some(block => block && block.position_source !== event.position_source)
            ? 'mixed' : event.position_source;
          return;
        }
        this[surface] = { ...event, openedNs: current.openedNs, official: current.official };
      }
      return;
    }
    if (event.type === 'active-voice' || event.type === 'translation-active-voice') {
      const id = event.occurrence_id;
      if (!this.options.subtitlePosition || !Number.isSafeInteger(id) || id <= 0) return;
      const current = this.activeVoice;
      if (event.type === 'translation-active-voice') {
        if (event.output === 'official-en' && event.provider === 'cs3-active-voice' &&
            current?.id === id && current.openedNs !== null) current.official = event;
      } else if (event.state === 'pending' && id > (current?.id ?? 0)) {
        const stamp = event.captured_ns;
        const openedNs = typeof stamp === 'string' && /^\d{1,20}$/.test(stamp) ? BigInt(stamp) : null;
        this.activeVoice = { id, openedNs };
      } else if (event.state === 'invalidated' && current?.id === id) {
        // Retain the ID so a delayed duplicate start cannot reopen a retired line.
        this.activeVoice = { id, openedNs: null };
      }
      return;
    }
    if (event.type === 'translation-page') {
      if (this.options.subtitlePosition && event.output === 'official-en' &&
          this.page && this.page.state !== 'invalidated' && event.page_id === this.page.page_id) {
        this.official = event;
      }
      return;
    }
    if (event.type === 'subtitle-area') {
      const revision = event.area_revision ?? event.attempt;
      if (this.options.subtitlePosition === 'auto' && this.page && this.page.state !== 'invalidated' &&
          event.page_id === this.page.page_id && event.viewport_epoch === this.view?.epoch &&
          !this.pagePresentation() && Number.isSafeInteger(revision) &&
          revision > (this.subtitleArea?.area_revision ?? 0)) {
        this.subtitleArea = { ...event, area_revision: revision };
      }
      return;
    }
    if (event.type !== 'active-page' || !Number.isSafeInteger(event.page_id) || event.page_id <= 0) return;
    if (event.state === 'pending') {
      if (this.page && event.page_id <= this.page.page_id) return;
      const openedNs = event.captured_ns === null ? null : BigInt(event.captured_ns ?? event.received_ns);
      this.page = { ...event, openedNs };
      this.official = null;
      this.subtitleArea = null;
      this.notice = null;
      this.positionRevision = 0;
    } else if (event.page_id === this.page?.page_id && this.page.state !== 'invalidated') {
      if (event.state === 'invalidated') {
        this.page = { ...event, openedNs: this.page.openedNs };
        this.official = null;
        this.subtitleArea = null;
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
    if (!(this.options.gameplay || this.options.collection) || this.notice || !this.page || event.page_id !== this.page.page_id ||
        this.page.state === 'invalidated' || event.state !== 'unavailable' ||
        (event.position_source ?? 'native-qualified') !== 'native-qualified' ||
        ['prepared page changed during sampling', 'bound textbox changed during sampling'].includes(event.detail) ||
        (event.viewport_epoch !== undefined && event.viewport_epoch !== this.view?.epoch) ||
        this.presentation(this.page)) return;
    this.notice = { epoch: this.view.epoch, expires: now + NATIVE_FAILURE_NOTICE_MS };
  }

  viewport(view) {
    if (view.revision === this.revision && view.pid === this.session?.pid &&
        (!this.view || view.epoch >= this.view.epoch)) {
      this.view = view;
      if (this.vm && (!vmViewport(view) || this.vm.viewport_epoch !== view.epoch)) this.vm = null;
      for (const surface of Object.keys(DESCRIPTION_LABELS)) {
        if (this[surface] && this[surface].openedNs <= BigInt(view.epoch_ns)) this[surface] = null;
      }
    }
  }

  viewportStatus() {
    return viewportStatus(this.view, this.options.fullClient);
  }

  pagePresentation(page = this.page) {
    const viewport = this.viewportStatus();
    if (!admittedViewport(viewport)) return viewport;
    if (page && (page.openedNs === null || page.openedNs <= BigInt(this.view.epoch_ns))) return 'waiting for a fresh page';
    return null;
  }

  // A displayed description owns lookup even while OCR is pending. Dialogue
  // keeps its own positioning, translation and retirement state underneath.
  get description() {
    return this.vm ?? this.quest ?? this.notebook ?? this.battle ?? this.book ?? this.profile;
  }

  get reading() {
    return this.description ?? this.page;
  }

  get readingId() {
    const description = this.description;
    return description ? `${description.type}:${description.occurrence_id}` : this.page?.page_id;
  }

  get readingRevision() {
    return this.description?.position_revision ?? this.positionRevision;
  }

  presentation(page = this.reading) {
    const suppression = this.pagePresentation(page);
    if (suppression) return suppression;
    const { view } = this;
    if (page?.viewport_epoch !== undefined && page.viewport_epoch !== view.epoch) {
      return 'waiting for a current position result';
    }
    if (page?.state === 'sampled' && page.dismissal_bound === true && !validCells(page.cells)) {
      return 'invalid cell bounds';
    }
    return null;
  }

  lookupPage() {
    const { reading: page, view, session, options } = this;
    if (!options.lookup || !session || page?.state !== 'sampled' || page.dismissal_bound !== true ||
        this.presentation()) return null;
    const key = `${session.session_id}:${this.readingId}:${view.epoch}:${this.readingRevision}`;
    if (page.blocks) return { key, blocks: page.blocks.map(block => block && lookupBlock(block, view)) };
    return typeof page.lookup_text === 'string' ? { key, ...lookupBlock(page, view) } : null;
  }

  testTarget() {
    const { page, options } = this;
    if (this.description || !options.testTarget || page?.position_source !== 'native-qualified') return null;
    const { presentation, voice_entry: voice } = page;
    const voiceLabel = voice ? 'Voiced' : 'Unvoiced';
    let form, start;
    if (options.testTarget === 'p-prefix' && presentation?.family === 'P' &&
        presentation.entry === 'exact-start' && (voice === undefined || voice === 'exact-start') &&
        (voice ? ['1', '2', '4', '7'] : ['1', '2']).includes(presentation.value)) {
      form = `${voiceLabel} #${presentation.value}P`;
      start = 3;
    } else if (options.testTarget === 'prefix-composition' && presentation?.family === 'prefix-composition') {
      const { entry, prefix, capture_prefix } = presentation;
      const key = `${entry}:${voiceLabel.toLowerCase()}`;
      if (!['exact-start', 'separator'].includes(entry) || (voice !== undefined && voice !== entry) ||
          !(prefixCompositions[key].includes(prefix) || prefixCompositions['popup:' + key].includes(prefix)) ||
          !Number.isSafeInteger(capture_prefix) || capture_prefix < 0 || capture_prefix > prefix.length) return null;
      form = `${entry === 'separator' ? 'Separator' : 'Exact start'} · ${voiceLabel} ${prefix}`;
      start = capture_prefix;
    } else return null;
    const lookup = this.lookupPage();
    if (!lookup) return null;
    const characters = Array.from(lookup.text);
    const indices = characters.map((_, index) => index + start);
    if (start ? !Array.isArray(lookup.indices) || indices.length !== lookup.indices.length ||
        !indices.every((index, i) => lookup.indices[i] === index) : lookup.indices !== undefined) return null;
    const visible = indices.filter((_, i) => !/[\r\n]/u.test(characters[i]));
    if (!visible.length || visible[0] !== start || visible.length !== lookup.cells.length ||
        !visible.every((index, i) => lookup.cells[i].index === index)) return null;
    return form;
  }

  usesNativeSubtitleArea() {
    const { page } = this;
    return page.state === 'sampled' && page.dismissal_bound === true &&
      (page.position_source ?? 'native-qualified') === 'native-qualified' && !this.presentation(page);
  }

  hasFallbackArea() {
    return this.subtitleArea?.viewport_epoch === this.view.epoch && validArea(this.subtitleArea.area);
  }

  musicObstacles({ reopening = false } = {}) {
    if (!this.view?.musicLayer || !admittedViewport(this.viewportStatus()) ||
        this.description || this.activeVoice?.openedNs != null) return null;
    const { page } = this;
    if (!page || page.state === 'invalidated') return [];
    // The adapter can identify an unbound menu heading that has no close
    // event. It must not reserve the corner indefinitely, even across focus
    // changes. Ordinary dialogue can produce the same failure without the hint.
    if (page.music_menu_heading === true && page.state === 'unavailable' &&
        page.position_source === 'native-qualified' && page.position_revision === 1 &&
        page.dismissal_bound === false && page.visits === 0 && Array.isArray(page.cells) && !page.cells.length &&
        this.official?.state !== 'available' && this.subtitleArea?.viewport_epoch !== this.view.epoch) {
      // The pending measurement can have hidden the preceding track before
      // the music observer sees a transition. Never redisplay that card.
      return reopening ? null : [];
    }
    // A pending page or a failed map has no safe default corner. Protect
    // measured dialogue even in gameplay mode with boundaries switched off.
    if (this.pagePresentation()) return null;
    if (page.state === 'sampled' && page.dismissal_bound === true && !this.presentation()) {
      return [this.projectArea(nativeTextArea(page.cells))];
    }
    return this.hasFallbackArea() ? [this.projectArea(this.subtitleArea.area)] : null;
  }

  projectArea(area) {
    const scale = this.view.Width / MAX_WIDTH;
    return {
      left: Math.floor(area.left * scale), top: Math.floor(area.top * scale),
      right: Math.ceil(area.right * scale), bottom: Math.ceil(area.bottom * scale),
    };
  }

  subtitle() {
    const { official, page, options } = this;
    const position = options.subtitlePosition;
    if (!position || official?.state !== 'available' || typeof official.text !== 'string' ||
        !official.text.trim() || this.pagePresentation()) return null;
    if (position !== 'auto') return { text: official.text, position };

    let area;
    if (this.usesNativeSubtitleArea()) {
      area = nativeTextArea(page.cells);
    } else if (this.hasFallbackArea()) {
      area = this.subtitleArea.area;
    }
    if (!area) return null;
    // These are protected rectangles in the same client-local units as the subtitle DOM.
    return { text: official.text, position, area: this.projectArea(area) };
  }

  fixedSubtitle(occurrence) {
    const result = occurrence?.official;
    if (result?.state !== 'available' || typeof result.text !== 'string' || !result.text.trim() ||
        this.pagePresentation(occurrence)) return null;
    return { text: result.text, position: 'top' };
  }

  scene(selection = null, now = performance.now(), { lookupHeld = false, lookupBlocked = false,
    logInterrupted = false, popupBounds = null } = {}) {
    const { view, reading: page, session, options, vm } = this;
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
    const notice = !this.description && !suppression && this.notice?.epoch === view.epoch && now < this.notice.expires
      ? this.notice : null;
    // A foreground preview or quest owns the English layer, even when its
    // resource is unavailable. Keep the underlying dialogue independent.
    const foreground = vm ?? this.quest;
    const ordinary = foreground ? null : this.subtitle();
    const voice = foreground ? null : this.fixedSubtitle(this.activeVoice);
    const subtitle = vm ? vmSubtitle(vm, popupBounds) : this.quest ? this.fixedSubtitle(this.quest)
      : ordinary ?? voice ?? this.fixedSubtitle(this.battle);
    const target = lookupBlocked ? null : this.testTarget();
    const targetBanner = target && !lookupHeld && !selection ? `${target} · Page ${page.page_id}` : null;
    const collection = this.collection && logInterrupted ? { ...this.collection, logInterrupted } : this.collection;
    if (!options.status && !cells.length && !selection && !notice && !subtitle && !collection) return null;
    const overlayIdentity = [this.revision, view.epoch, selection?.id, notice?.expires];
    const subtitleKey = subtitle && JSON.stringify([this.revision, view.epoch,
      foreground ? this.readingId : ordinary ? this.page.page_id :
        voice ? `active-voice:${this.activeVoice.id}` : `battle:${this.battle.occurrence_id}`,
      subtitle.position, subtitle.text, options.status]);
    if (!options.gameplay) overlayIdentity.push(this.readingId, this.readingRevision, outcome, binding, detail,
      page?.visits, suppression);
    if (options.testTarget) overlayIdentity.push(target, targetBanner, page?.position_source);
    const overlayKey = options.status || cells.length || selection || notice ? JSON.stringify(overlayIdentity) : null;
    const collectionKey = collection && JSON.stringify([this.revision, view.epoch, collection]);
    const contentKey = JSON.stringify(collection ? [overlayKey, subtitleKey, collectionKey] : [overlayKey, subtitleKey]);
    return {
      key: subtitle?.area ? JSON.stringify([contentKey, subtitle.area]) : contentKey,
      contentKey,
      subtitleKey,
      overlayKey,
      epoch: view.epoch,
      width: view.Width,
      height: view.Height,
      boundaries: options.boundaries,
      indices: options.indices,
      ...(vm && eligible && options.indices ? { vmRows: vm.rows } : {}),
      cells,
      selection,
      target,
      targetBanner,
      notice,
      ...(collection ? { collection, collectionKey } : {}),
      ...(options.collection && ordinary ? { subtitlePage: this.page.page_id } : {}),
      subtitle,
      status: options.status ? [
        `Session ${session.session_id}   ${this.description
          ? `${DESCRIPTION_LABELS[page.type]} ${page.occurrence_id}` : `Page ${page?.page_id ?? '—'}`}${vm ? `   Key ${vm.card_key}` : ''}`,
        `Backend ${outcome}${page?.position_source === 'ocr' ? ' (OCR)' : page?.position_source === 'mixed' ? ' (native + OCR)' : ''}   Cells ${page?.cells?.length ?? 0}   Visits ${page?.visits ?? '—'}   Dismissal ${binding}`,
        `Overlay ${suppression ?? (eligible ? 'eligible' : 'waiting for bound cells')}   ${viewport}   ${view.Width}×${view.Height}   DPI ${view.Dpi}`,
        !vm ? 'Native visibility unverified' : !vm.cells.length ? 'VM English only'
          : `VM estimated positions   ${selection ? `Block ${selection.box.blockIndex}   Index ${selection.box.index}` : 'No selection'}`,
        ...(detail ? [`Backend detail ${detail}`] : []),
        ...(options.testTarget ? [`Test target ${options.testTarget}   ${target ?? 'Waiting'}   Source ${page?.position_source ?? '—'}`] : []),
      ] : null,
    };
  }
}

module.exports = { OverlayState, positionRevision, projectCell, viewportStatus, MAX_WIDTH, MAX_HEIGHT };
