const { closeSync, mkdirSync, openSync, writeSync } = require('node:fs');
const { join } = require('node:path');
const { StringDecoder } = require('node:string_decoder');
const { positionRevision } = require('./state.cjs');

function openSessionLog(directory, mode, now, fs) {
  const timestamp = [
    [now.getFullYear(), now.getMonth() + 1, now.getDate()],
    [now.getHours(), now.getMinutes(), now.getSeconds()],
  ].map(parts => parts.map(part => String(part).padStart(2, '0')).join('-')).join('_');
  fs.mkdirSync(directory, { recursive: true });
  for (let index = 0; ; index++) {
    const path = join(directory, `${timestamp}_${mode}${index ? `_${index}` : ''}.log`);
    try {
      return { path, fd: fs.openSync(path, 'wx') };
    } catch (error) {
      if (error.code !== 'EEXIST') throw error;
    }
  }
}

// Decode incrementally so a pipe chunk boundary can never split a Japanese code point.
function forwardStream(input, output, record) {
  const decoder = new StringDecoder('utf8');
  input.on('data', chunk => {
    if (!output.write(chunk)) {
      input.pause();
      output.once('drain', () => input.resume());
    }
    const message = decoder.write(chunk);
    if (message) record(message);
  });
  input.once('close', () => {
    const message = decoder.end();
    if (message) record(message);
  });
}

const reasons = new Map([
  ['page uses controls outside the ordinary geometry path', 'unsupported-controls'],
  ['renderer correspondence for capture-only controls is unverified', 'unsupported-controls'],
  ['renderer correspondence for #M_A pages is unverified', 'unsupported-controls'],
  ['could not verify the prepared page entry', 'unverified-prepared-entry'],
  ['decoded page contains an empty line', 'empty-line'],
  ['decoded page contains repeated lines', 'repeated-lines'],
  ['decoded page exceeds 128 lines', 'too-many-lines'],
  ['run does not have a positive fixed advance', 'fixed-advance'],
  ['no complete corresponding body draw within sampling limits', 'sampling-exhausted'],
  ['prepared page changed during sampling', 'prepared-page-changed'],
  ['bound textbox changed during sampling', 'bound-textbox-changed'],
]);

function increment(counts, key) {
  counts[key] = (counts[key] ?? 0) + 1;
}

class DiagnosticLog {
  constructor(directory, mode, configuration, report, {
    now = () => new Date(), fs = { closeSync, mkdirSync, openSync, writeSync },
  } = {}) {
    this.mode = mode;
    this.report = report;
    this.now = now;
    this.fs = fs;
    this.totals = {
      observed: 0, sampled_bound: 0, sampled_unbound: 0, sampled_binding_unknown: 0,
      failed: 0, failed_by_reason: Object.create(null), retired_or_interrupted: 0,
      unresolved_at_shutdown: 0, suppressed_occurrences: 0,
      suppressed_by_reason: Object.create(null),
    };
    try {
      Object.assign(this, openSessionLog(directory, mode, now(), fs));
    } catch (error) {
      this.report(`Cannot create diagnostic log in ${directory}: ${error.message}`);
      return;
    }
    this.record('log-start', { mode, configuration });
    if (this.fd !== undefined) this.report(`Diagnostic log: ${this.path}`);
  }

  record(type, fields) {
    if (this.fd === undefined) return;
    try {
      const bytes = Buffer.from(JSON.stringify({ timestamp: this.now().toISOString(), type, ...fields }) + '\n');
      for (let offset = 0; offset < bytes.length;) {
        const written = this.fs.writeSync(this.fd, bytes, offset, bytes.length - offset);
        if (!written) throw new Error('No bytes written.');
        offset += written;
      }
    } catch (error) {
      this.report(`Diagnostic log write failed (${this.path}): ${error.message}`);
      this.closeFile();
    }
  }

  console(source, stream, message, fullOnly = false) {
    if (!fullOnly || this.mode === 'full') this.record('console', { source, stream, message });
  }

  finishPage(pendingOutcome) {
    if (!this.page) return;
    const { outcome, failure } = this.page;
    this.totals[outcome ?? pendingOutcome]++;
    if (outcome === 'failed') {
      increment(this.totals.failed_by_reason, failure.reason);
      this.record('geometry-failure', failure);
    }
    this.page = null;
  }

  backend(event) {
    const { type, session_id, page_id, state } = event;
    if (type === 'session-start') {
      if (this.session === session_id) return;
      this.finishPage('retired_or_interrupted');
      this.session = session_id;
      this.lastPage = 0;
      this.record('capture-start', { session_id, pid: event.pid, game: event.game ?? 'unknown',
        executable: event.executable ?? 'unknown', executable_sha256: event.executable_sha256 ?? 'unknown' });
      return;
    }
    if (!this.session || this.session !== session_id) return;
    if (type === 'session-end') {
      this.finishPage('retired_or_interrupted');
      this.session = null;
      this.record('capture-end', { session_id, pid: event.pid });
      return;
    }
    if (type === 'position-shadow' && this.page && page_id === this.lastPage) {
      const { type: _, ...fields } = event;
      this.record('position-shadow', fields);
      return;
    }
    if (type !== 'active-page' || !Number.isSafeInteger(page_id) || page_id <= 0) return;
    if (state === 'pending' && page_id > this.lastPage) {
      this.finishPage('retired_or_interrupted');
      this.lastPage = page_id;
      this.page = { suppressions: new Set(), revision: 0 };
      this.totals.observed++;
    } else if (this.page && page_id === this.lastPage) {
      if (state === 'invalidated') {
        this.finishPage('retired_or_interrupted');
        return;
      }
      if (!['sampled', 'unavailable'].includes(state)) return;
      const revision = positionRevision(event, this.page.revision, this.page.legacyUnavailable);
      if (revision === null) return;
      this.page.revision = revision;
      this.page.legacyUnavailable = state === 'unavailable' && event.position_revision === undefined;
      if (state === 'sampled') {
        if (this.page.failure) {
          const { text: _, ...failure } = this.page.failure;
          this.record('geometry-recovered', { ...failure, position_revision: revision });
        }
        const bound = event.dismissal_bound;
        this.page.outcome = bound === true ? 'sampled_bound'
          : bound === false ? 'sampled_unbound' : 'sampled_binding_unknown';
        this.page.failure = null;
      } else {
        this.page.outcome = 'failed';
        this.page.failure = {
          session_id, page_id, outcome: 'unavailable',
          reason: event.reason ?? reasons.get(event.detail) ?? (event.detail ? 'other-diagnostic' : 'unspecified'),
          detail: event.detail ?? null,
          text: typeof event.text === 'string' ? event.text : null,
          visits: event.visits ?? null,
          dismissal_bound: event.dismissal_bound ?? null,
        };
      }
    }
  }

  suppression(session_id, page_id, reason) {
    if (!this.page || this.session !== session_id || this.lastPage !== page_id ||
        this.page.suppressions.has(reason)) return;
    if (!this.page.suppressions.size) this.totals.suppressed_occurrences++;
    this.page.suppressions.add(reason);
    increment(this.totals.suppressed_by_reason, reason);
  }

  closeFile() {
    if (this.fd === undefined) return;
    const fd = this.fd;
    this.fd = undefined;
    try {
      this.fs.closeSync(fd);
    } catch (error) {
      this.report(`Diagnostic log close failed (${this.path}): ${error.message}`);
    }
  }

  finish(exit_code) {
    this.finishPage('unresolved_at_shutdown');
    const t = this.totals;
    const sampled = t.sampled_bound + t.sampled_unbound + t.sampled_binding_unknown;
    const conclusive = sampled + t.failed;
    const failures = Object.entries(t.failed_by_reason).map(([reason, count]) => `${reason}=${count}`).join(', ');
    const message = `Sampled ${sampled}/${t.observed} observed and ${sampled}/${conclusive} conclusive ` +
      `(${t.sampled_bound} bound, ${t.sampled_unbound} unbound, ${t.sampled_binding_unknown} unknown binding). ` +
      `Failed ${t.failed}${failures ? ` (${failures})` : ''}, retired/interrupted ${t.retired_or_interrupted}, ` +
      `unresolved at shutdown ${t.unresolved_at_shutdown}. Presentation suppressed for ${t.suppressed_occurrences} occurrences.`;
    this.record('session-summary', { ...t, sampled, conclusive, exit_code, message });
    this.closeFile();
  }
}

module.exports = { DiagnosticLog, forwardStream };
