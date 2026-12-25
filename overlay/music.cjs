const { createHash } = require('node:crypto');
const { lstat, open, realpath } = require('node:fs/promises');
const { join } = require('node:path');

const DISPLAY_MS = 5000; // Includes the native 250 ms fade.
// Both Windows clocks used by the Python 3.12 observer report a 15.625 ms
// resolution. Allow at most one tick, rounded up for integer milliseconds.
const CLOCK_TICK_MS = 16;
// The pre-opening trace had a 3 s gap. Allow a poll at either edge.
const REACQUIRE_MS = 3500;
const MAX_BYTES = 2 * 1024 * 1024;

function label(text) {
  return typeof text === 'string' && text.length <= 512 && text.trim() && !/\p{Cc}/u.test(text) ? text : null;
}

// The observer owns evidence and identity. Keep its most recent track even
// after the short notification has disappeared. Renewals extend the evidence
// deadline only, never restart a card or initiate another artwork read.
class MusicCards {
  constructor({ distinctVariants = false } = {}) {
    this.distinctVariants = distinctVariants;
  }

  reset(session) {
    this.session = session;
    this.sequence = -1;
    this.last = this.card = null;
  }

  observe(event, wall = Date.now(), clock = performance.now()) {
    if (!this.session || event.session_id !== this.session ||
        !Number.isSafeInteger(event.sequence) || event.sequence <= this.sequence) return;
    this.sequence = event.sequence;
    const { observed_ms: observed, expires_ms: expires, track } = event;
    if (event.state !== 'candidate' || !label(track) || !Number.isSafeInteger(observed) ||
        !Number.isSafeInteger(expires) || observed < 0 || observed - wall > CLOCK_TICK_MS ||
        expires <= observed || expires <= wall) {
      this.card = null;
      if (event.state === 'stopped') this.last = null;
      // A queued clear can predate receipt. A rejected candidate must not
      // backdate the gap and rearm the same track on its next renewal.
      const cleared = event.state === 'unknown' && Number.isSafeInteger(observed) && observed >= 0 ? observed : wall;
      if (this.last) this.last.end = Math.min(this.last.end, cleared, wall);
      return;
    }
    // Clamp a small forward skew to receipt and subtract it from expiry too.
    // A delayed event still loses the full time it spent in transit.
    const lead = Math.max(0, observed - wall);
    const start = observed - lead;
    const end = expires - lead;
    // Sen3 deliberately groups edits by track. Other providers can
    // distinguish versions by source key, or an additional variant.
    const variant = this.distinctVariants ? label(event.variant) : null;
    const continuous = track === this.last?.track && variant === this.last.variant &&
      start - this.last.end <= REACQUIRE_MS;
    this.last = { track, variant, end };
    const title = label(event.title);
    const album = label(event.album);
    const current = this.current(wall, clock);
    if (!title) this.card = null;
    else if (continuous) {
      if (current && current.title === title && current.album === album) {
        current.expires = end;
        current.deadline = clock + (end - wall);
      } else this.card = null;
    } else {
      const until = start + DISPLAY_MS;
      this.card = until <= wall ? null : { id: this.sequence, title, album, until, expires: end,
        deadline: clock + (end - wall), limit: clock + (until - wall) };
    }
  }

  current(wall = Date.now(), clock = performance.now()) {
    const card = this.card;
    if (card && (wall >= Math.min(card.expires, card.until) || clock >= Math.min(card.deadline, card.limit))) {
      this.card = null;
    }
    return this.card;
  }
}

// An album key never supplies a path, URL or MIME type. Verify the actual
// bytes being sent to the sandboxed decoder, including on every fresh return.
async function readCover(root, { album, cover, hashes }) {
  if (!label(album) || typeof cover !== 'string' || !/^[a-z0-9-]{1,100}$/.test(cover) ||
      /^(con|prn|aux|nul|com\d|lpt\d)$/.test(cover) ||
      !Array.isArray(hashes) || !hashes.length ||
      !hashes.every(hash => typeof hash === 'string' && /^[0-9a-f]{64}$/.test(hash))) return null;
  try {
    let path = await realpath(root);
    for (const segment of ['.local', 'ost-art']) {
      path = join(path, segment);
      if (!(await lstat(path)).isDirectory()) return null;
    }
    path = join(path, cover + '.img');
    const info = await lstat(path);
    if (!info.isFile() || info.size < 8 || info.size > MAX_BYTES || await realpath(path) !== path) return null;
    const file = await open(path, 'r');
    try {
      const actual = await file.stat();
      if (!actual.isFile() || actual.ino !== info.ino || actual.dev !== info.dev || actual.size !== info.size) return null;
      const bytes = Buffer.alloc(info.size);
      const result = await file.read(bytes);
      if (result.bytesRead !== bytes.length ||
          !hashes.includes(createHash('sha256').update(bytes).digest('hex'))) return null;
      if (bytes.readUInt16BE() === 0xffd8 || bytes.toString('hex', 0, 8) === '89504e470d0a1a0a') return bytes;
    } finally { await file.close(); }
  } catch { /* Optional private artwork. Missing or unreadable is a text-only card. */ }
  return null;
}

function musicSize(clientWidth) {
  return clientWidth === 1280 ? { width: 400, height: 108 } : { width: 496, height: 128 };
}

// Reserve the top-left third. The right-side tracker and notices, centre
// test banner and bottom status never enter this column of the upper third.
function musicOffset(clientWidth, obstacles, bottom = clientWidth * 9 / 16 / 3) {
  if (![1280, 1600, 1920].includes(clientWidth)) return null;
  const { width, height } = musicSize(clientWidth);
  const inset = clientWidth === 1280 ? 12 : 18;
  let y = inset;
  const boxes = obstacles.filter(box => box != null);
  if (boxes.some(box => ![box.left, box.top, box.bottom].every(Number.isFinite) ||
      box.bottom <= box.top || (box.right !== undefined && (!Number.isFinite(box.right) || box.right <= box.left)))) {
    return null;
  }
  for (const box of boxes.sort((a, b) => a.top - b.top)) {
    if (box.left < inset + width + 8 && box.bottom > y - 8 && box.top < y + height + 8) {
      y = Math.ceil(box.bottom) + 8;
    }
  }
  return y + height <= bottom ? y : null;
}

module.exports = { MusicCards, readCover, musicSize, musicOffset };
