const { OverlayState } = require('./state.cjs');
const { LookupState } = require('./lookup-state.cjs');
const { statusPanel } = require('./subtitle-placement.js');
const { musicOffset, musicSize } = require('./music.cjs');

// Match the Rewrite+ host. Transit time consumes the lease. Never buy
// additional time from a small Windows clock skew or a wall clock adjustment.
const MAX_AGE_MS = 300;
const englishLabels = new Map([
  ['exact-structure', 'EXACT STRUCTURE · SCRIPT ONLY'],
  ['unique-voice', 'UNIQUE VOICE · SCRIPT ONLY'],
  ['anchored-structure', 'INFERRED POSITION — PAGE UNVERIFIED'],
  ['record-only', 'RECORD ONLY — PAGE UNVERIFIED'],
  ['narration-candidate', 'NARRATION — PAGE UNVERIFIED'],
  ['voiced-candidate', 'VOICED CANDIDATE — PAGE UNVERIFIED'],
]);
const evaluationOnly = new Set(['record-only', 'narration-candidate', 'voiced-candidate']);

function validMap({ cells, lookup_text: text, lookup_indices: projection }, view, lookup) {
  if (!Array.isArray(cells) || !cells.length || cells.length > 128 || projection !== undefined) return false;
  if (lookup && (typeof text !== 'string' || text.length !== cells.length ||
      /[\ud800-\udfff]/.test(text) || /[\p{C}\p{M}\p{Zl}\p{Zp}]/u.test(text))) return false;
  let top = -1, right = 0, bottom = 0;
  for (const [i, cell] of cells.entries()) {
    if (cell?.index !== i || cell.lookupIndex !== undefined) return false;
    const { x, y, width, height } = cell;
    if (![x, y, width, height].every(Number.isSafeInteger) || width <= 0 || height <= 0 ||
        x < 0 || y < 0 || x + width > view.Width || y + height > view.Height ||
        (y === top ? x < right : y < bottom)) return false;
    top = y;
    right = x + width;
    bottom = Math.max(bottom, y + height);
  }
  return true;
}

// The session and window tracker are shared. Siglus supplies client-local
// rectangles and a revocable map for one occurrence, with no OCR revisions.
class RewriteState extends OverlayState {
  get map() {
    return this.page?.state === 'sampled' ? this.page : null;
  }

  retire(reason) {
    if (!this.page || this.page.state === 'invalidated') return;
    this.page = { page_id: this.page.page_id, state: 'invalidated', reason };
    this.official = null;
    this.positionRevision = 0;
  }

  expire(now = Date.now(), tick = performance.now()) {
    if (!this.map || (now < this.map.expires && tick < this.map.deadline)) return false;
    this.retire('map expired');
    return true;
  }

  viewport(view) {
    const previous = this.view;
    super.viewport(view);
    if (this.view === view && previous && (previous.epoch !== view.epoch || previous.hwnd !== view.hwnd ||
        previous.Width !== view.Width || previous.Height !== view.Height || this.presentation())) {
      this.retire('viewport changed');
    }
  }

  viewportStatus() {
    const status = super.viewportStatus();
    if (!this.view || !this.options.fullClient ||
        !['windowed', 'fullscreen-window'].includes(this.view.State)) return status;

    const { State, Width, Height, Dpi, rewriteClient: logical } = this.view;
    const measured = logical && [logical.width, logical.height, logical.awareness, logical.monitorDpi]
      .every(Number.isSafeInteger);
    if (status === 'full-client windowed' || status === 'full-client fullscreen-window') {
      if (logical === undefined || (measured && logical.width === Width && logical.height === Height)) return status;
      return 'logical and physical client sizes must match for 1:1';
    }
    if (State !== 'windowed' || Width !== 1600 || Height !== 900) return status;
    if (logical === undefined) return 'missing Rewrite+ DPI measurements, rebuild the native presenter';
    if (!measured || logical.width !== 1280 || logical.height !== 720) {
      return '1600×900 physical client requires a measured 1280×720 logical client';
    }
    if (![0, 1].includes(logical.awareness) || Dpi !== 96 || logical.monitorDpi !== 120 ||
        Width * Dpi !== logical.width * logical.monitorDpi || Height * Dpi !== logical.height * logical.monitorDpi) {
      return '1600×900 physical client requires DPI virtualization (window 96, monitor 120)';
    }
    return 'full-client windowed';
  }

  presentation() {
    // The host binds a fresh start to a viewport epoch before sending pending.
    return this.pagePresentation(null);
  }

  backend(event, now = Date.now(), tick = performance.now()) {
    if (event.type === 'session-start' || event.type === 'session-end') {
      if (event.game === 'rewrite') super.backend(event);
      return;
    }
    const { page_id, session_id, viewport_epoch, state, at } = event;
    if (!this.session || session_id !== this.session.session_id ||
        !Number.isSafeInteger(page_id) || page_id <= 0 || page_id < this.page?.page_id) return;
    this.expire(now, tick);
    const current = this.view && viewport_epoch === this.view.epoch && !this.presentation();
    if (event.type === 'translation-page') {
      const policy = this.options.rewritePolicy;
      if (!policy || !current || this.map?.page_id !== page_id || this.map.viewport_epoch !== viewport_epoch ||
          event.provider !== 'rewrite-local' || event.output !== 'official-en') return;
      // The host makes one request per map. Resource loss can withdraw that
      // result while the Japanese map and a visible popup remain valid.
      if (state === 'unavailable') this.official = event;
      else if (!this.official && state === 'available' && englishLabels.has(event.method) &&
          (!evaluationOnly.has(event.method) || policy === 'record-candidate') &&
          Number.isSafeInteger(event.source?.storage_generation) && event.source.storage_generation > 0 &&
          typeof event.text === 'string' && event.text.trim() && page_id <= 0xffffffff &&
          /^[a-f0-9]{32}$/.test(session_id)) this.official = event;
      return;
    }
    if (event.type !== 'active-page') return;
    const age = now - at;
    const fresh = Number.isSafeInteger(at) && age >= -16 && age < MAX_AGE_MS;
    if (page_id !== this.page?.page_id) {
      this.page = { page_id, state: 'pending', viewport_epoch, at };
      this.official = null;
      this.positionRevision = 0;
      if (state !== 'pending' || !current || !fresh) this.retire('no fresh start');
      return;
    }
    if (this.page.state === 'invalidated' || state === 'pending') return;
    if (state === 'invalidated') return this.retire(event.reason ?? 'native invalidation');
    if (!current || !fresh || viewport_epoch !== this.page.viewport_epoch || event.position_revision !== 1 ||
        at < this.page.at) return this.retire('stale or mismatched map');

    if (state === 'renewed') {
      if (!this.map || event.cells !== undefined || event.lookup_text !== undefined) {
        return this.retire('invalid renewal');
      }
      if (at === this.map.at) return;
    } else {
      if (state !== 'sampled' || this.map || event.position_source !== 'native' ||
          event.dismissal_bound !== true || !validMap(event, this.view, this.options.lookup)) {
        return this.retire('invalid native map');
      }
      this.positionRevision = event.position_revision;
      this.page = { ...event, key: [session_id, page_id, viewport_epoch, this.positionRevision].join(':') };
    }
    const remaining = MAX_AGE_MS - Math.max(0, age);
    Object.assign(this.page, { at, expires: now + remaining, deadline: tick + remaining });
  }

  lookupPage() {
    const page = this.map;
    return this.options.lookup && page ? { key: page.key, text: page.lookup_text, cells: page.cells } : null;
  }

  // Bind both a waiting announcement and an already submitted frame to
  // the first fresh page they encounter. A different or failed page cannot
  // inherit the right to resume a hidden card.
  bindMusicPage(card) {
    const { page } = this;
    if (!page || page.state === 'invalidated') {
      return card.pageId === undefined && (!page || page.reason === 'native invalidation');
    }
    card.pageId ??= page.page_id;
    return card.pageId === page.page_id;
  }

  musicOffset(obstacles, subtitle) {
    const { Width, Height, rewriteMusicPlacement } = this.view;
    const original = musicOffset(Width, obstacles);
    if (!subtitle || !this.map) return original;
    const offset = musicOffset(Width, [...obstacles, subtitle], rewriteMusicPlacement === true ? Height : undefined);
    if (offset === null || offset === original) return offset;
    // Only a move for English needs additional space above the dialogue.
    // Never jump past the first line into the Japanese text box, even
    // when the visible characters start to the right of the card.
    return offset + musicSize(Width).height <= this.map.cells[0].y - 8 ? offset : null;
  }

  musicObstacles({ reopening = false } = {}) {
    // The host has projected the validated half-open edges to physical
    // client pixels already. Never run these through the CS3 transform.
    if (reopening || this.view?.musicLayer !== true || this.presentation()) return null;
    const { page, map, view } = this;
    if (page && !map && page.reason !== 'native invalidation') return null;
    const obstacles = [];
    if (this.options.status) {
      // The panel always starts inside the card column. Reserve its full
      // row span even when the canvas hasn't measured the text width yet.
      obstacles.push(statusPanel(this.scene().status.length, true, view.Width, view.Height));
    }
    if (map) {
      const { cells } = map;
      obstacles.push({
        left: Math.min(...cells.map(cell => cell.x)),
        top: Math.min(...cells.map(cell => cell.y)),
        right: Math.max(...cells.map(cell => cell.x + cell.width)),
        bottom: Math.max(...cells.map(cell => cell.y + cell.height)),
      });
    }
    return obstacles;
  }

  scene(selection) {
    const { session, view, page, map, options, official } = this;
    if (!session || !view || this.presentation()) return null;
    if (!map) selection = null;
    const cells = map && (options.indices || options.boundaries) ? map.cells : [];
    const subtitle = map && official?.state === 'available' ? {
      text: official.text, position: 'top', rewrite: true,
      uncertain: evaluationOnly.has(official.method) || official.method === 'anchored-structure',
    } : null;
    const subtitleKey = subtitle && JSON.stringify([map.key, official.source.storage_generation, official.method]);
    // Never repaint a popup just because the English result changed.
    const english = options.status && !selection && official
      ? 'English ' + (subtitle ? englishLabels.get(official.method) : 'unavailable') : null;
    const overlayKey = selection || cells.length || options.status
      ? JSON.stringify([this.revision, view.epoch, page?.page_id, page?.state, selection?.id, english]) : null;
    if (!subtitle && !overlayKey) return null;
    return {
      overlayKey, subtitleKey, subtitle, epoch: view.epoch, width: view.Width, height: view.Height,
      cells, boundaries: options.boundaries, indices: options.indices, selection, mapped: Boolean(map),
      statusTop: true,
      status: options.status ? [
        'Rewrite+   Session ' + session.session_id + '   Page ' + (page?.page_id ?? '—'),
        'Native ' + (page?.state ?? 'waiting for dialogue') + '   Cells ' + (map?.cells.length ?? 0) +
          '   Yomitan ' + (options.lookup ? 'enabled' : 'unavailable'),
        ...(english ? [english] : []),
        ...(page?.reason ? [page.reason] : []),
      ] : null,
    };
  }
}

class RewriteLookup extends LookupState {
  route(input, getRect, submit) {
    // Siglus moves the cursor with the arrows. Only its resulting position
    // should target text, including when an older presenter also sends keys.
    if (input.shift && !input.pointer && input.wheel === undefined) return;
    super.route({ ...input, pointerActive: true, keys: [] }, getRect, submit, true);
  }
}

module.exports = { RewriteState, RewriteLookup };
