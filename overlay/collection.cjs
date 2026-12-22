const childProcess = require('node:child_process');
const { randomBytes } = require('node:crypto');
const { isAbsolute, join } = require('node:path');
const { subtitleText } = require('./surface.js');

// The panel bitmap includes its transparent 12px top/right inset. The notice
// lives on the ordinary overlay so it remains readable with Left Ctrl up.
function collectionSize(clientWidth) {
  return { width: clientWidth === 1280 ? 268 : 334, height: 320 };
}

function collectionOffset(panel, overlay) {
  const left = panel.clientWidth - panel.width;
  const start = overlay?.notice ? 34 : 0; // 28px mapping notice plus 6px gap.
  let y = start;
  const blocked = [overlay?.selection?.box, overlay?.collectionPopup]
    .filter(box => box && box.x + box.width > left - 6).sort((a, b) => a.y - b.y);
  for (const box of blocked) {
    if (y + panel.pixelHeight > box.y - 6 && y + 12 < box.y + box.height + 6) {
      y = Math.ceil(box.y + box.height + 6) - 12;
    }
  }
  return y + panel.pixelHeight <= panel.clientHeight - (overlay?.status ? 110 : 12) ? y : start;
}

function collectionSettings(values, root, env = process.env) {
  if (!values.specimens || values.game === 'rewrite' || values['yomitan-settings']) return null;
  const isolated = env.SHIZURU_COLLECTION_ROOT;
  if (isolated !== undefined && !isAbsolute(isolated)) throw new Error('SHIZURU_COLLECTION_ROOT must be absolute.');
  return {
    launch: randomBytes(16).toString('hex'),
    logs: join(isolated || join(root, '.local'), 'logs'),
    logMode: values.log ?? 'failed',
  };
}

function collectionEnvironment(settings, log, position) {
  return {
    ...process.env,
    SHIZURU_COLLECTION_LAUNCH: settings.launch,
    SHIZURU_COLLECTION_PID: String(process.pid),
    SHIZURU_COLLECTION_LOG: log.path ?? '',
    SHIZURU_SUBTITLE_POSITION: position ?? 'off',
  };
}

function finalizeCollection(python, cwd, env) {
  return new Promise((resolve, reject) => {
    const child = childProcess.spawn(python, ['-m', 'shizuru.sen3_archive', 'finalize', env.SHIZURU_COLLECTION_LAUNCH],
      { env, cwd, windowsHide: true, stdio: ['ignore', 'inherit', 'inherit'] });
    child.once('error', reject);
    child.once('exit', code => {
      if (code === 0) resolve();
      else reject(new Error(`Archive finalization exited with code ${code}.`));
    });
  });
}

// Only ordinary official-en pages have specimen IDs. Foreground quests can
// reserve the layer. Voice and battle fallbacks never supply page evidence.
function placement(state, scene) {
  const { page, session, view, official, options } = state;
  const position = options.subtitlePosition;
  if (!position || !session || !page || page.state === 'invalidated' || official?.state !== 'available') return null;
  const detail = { session_id: session.session_id, page_id: page.page_id, position,
    viewport_epoch: view?.epoch ?? null, position_revision: state.positionRevision, eligible: false };
  const result = (state, reason) => ({ ...detail, state, reason });
  if (typeof official.text !== 'string' || !official.text.trim()) return result('suppressed', 'empty-english');
  if (state.quest) return result('suppressed', 'quest-priority');
  const suppression = state.pagePresentation();
  if (suppression) return result('suppressed', suppression);
  detail.eligible = true;
  if (position === 'auto') {
    if (state.usesNativeSubtitleArea()) {
      detail.source = 'native-qualified';
    } else {
      const area = state.subtitleArea;
      if (!area || area.viewport_epoch !== view.epoch) return result('pending', 'awaiting-area');
      detail.source = area.source;
      detail.attempt = area.attempt;
      detail.area_revision = area.area_revision;
      // A timed out worker, a disabled component or a missing result does
      // not establish that the placement search found no usable area.
      if (area.area === null && area.reason === 'no-reliable-area') {
        // No subtitle scene reaches the renderer in this case. Apply its
        // exact printable-control projection before classifying a miss.
        if (!subtitleText(official.text).trim()) {
          detail.eligible = false;
          return result('suppressed', 'empty-projection');
        }
        return result('unavailable', area.reason);
      }
      if (!state.hasFallbackArea()) return result('unknown', area.reason ?? 'area-unobserved');
    }
    detail.area_available = true;
  }
  if (scene?.subtitlePage !== page.page_id) return result('unknown', 'no-current-scene');
  detail.token = scene.token;
  detail.area = scene.evidenceArea ?? scene.subtitle.area;
  detail.bounds = scene.subtitleBounds;
  const decision = scene.subtitleDecision;
  if (decision?.empty) {
    detail.eligible = false;
    return result('suppressed', 'empty-projection');
  }
  if (position === 'auto' && decision?.edge === null && detail.bounds) return result('unavailable', 'no-safe-edge');
  detail.edge = decision?.edge;
  if (scene.frameError) return result('unknown', scene.frameError);
  if (!decision?.edge) return scene.submitted ? result('unknown', 'no-renderer-decision') : result('pending', 'awaiting-renderer');
  if (!scene.submitted) return result('pending', 'awaiting-bitmap');
  // This is only the presenter pipe write. We cannot observe screen visibility.
  return result('submitted', 'bitmap-submitted');
}

class PlacementRecorder {
  constructor(emit) {
    this.emit = emit;
  }

  observe(state, scene) {
    const current = placement(state, scene);
    const last = this.last;
    if (last && (last.session_id !== current?.session_id || last.page_id !== current?.page_id)) {
      const reason = last.session_id !== state.session?.session_id ? 'session-ended'
        : last.page_id !== state.page?.page_id ? 'page-replaced'
        : state.page.state === 'invalidated' ? 'page-invalidated' : 'english-withdrawn';
      this.clear(reason);
    }
    if (!current) return;
    const key = JSON.stringify(current);
    if (this.key === key) return;
    this.key = key;
    if (current.state === 'submitted' && this.last?.state === 'submitted' && this.last.token === current.token) {
      current.reason = 'bitmap-reused';
    }
    this.last = current;
    this.emit({ type: 'subtitle-placement', ...current, elapsed_ms: Math.round(performance.now()) });
  }

  clear(reason) {
    if (!this.last) return;
    const { session_id, page_id, position, viewport_epoch } = this.last;
    this.last = this.key = null;
    this.emit({ type: 'subtitle-placement', session_id, page_id, position, viewport_epoch,
      state: 'cleared', reason, eligible: false, elapsed_ms: Math.round(performance.now()) });
  }
}

module.exports = { collectionSize, collectionOffset, collectionSettings, collectionEnvironment, finalizeCollection, PlacementRecorder };
