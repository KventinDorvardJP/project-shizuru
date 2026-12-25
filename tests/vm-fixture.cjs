const { crc32, deflateSync } = require('node:zlib');

// Synthetic RGBA strip with a clear first row and a solid colour below.
function png(red = 0x12) {
  function chunk(name, data) {
    const bytes = Buffer.alloc(12 + data.length);
    bytes.writeUInt32BE(data.length);
    bytes.write(name, 4);
    data.copy(bytes, 8);
    bytes.writeUInt32BE(crc32(bytes.subarray(4, -4)), bytes.length - 4);
    return bytes;
  }
  const header = Buffer.alloc(13);
  header.writeUInt32BE(300);
  header.writeUInt32BE(160, 4);
  header.set([8, 6], 8);
  const pixels = Buffer.alloc(1201 * 160);
  for (let y = 1; y < 160; y++) pixels.fill(Buffer.from([red, 0x34, 0x56, 255]), 1201 * y + 1, 1201 * (y + 1));
  return Buffer.concat([Buffer.from('89504e470d0a1a0a', 'hex'), chunk('IHDR', header),
    chunk('IDAT', deflateSync(pixels)), chunk('IEND', Buffer.alloc(0))]).toString('base64');
}

const english_png = png();
const cell = (char_index, left, top) => ({ char_index, left, top, right: left + 16, bottom: top + 18 });

function preview(occurrence_id, fields = {}) {
  return { type: 'vm', state: 'displayed', occurrence_id, card_key: 0, session_id: 'a',
    captured_ns: '101', viewport_epoch: 1, dismissal_bound: true,
    strip: { left: 1495, top: 660, right: 1795, bottom: 820 },
    blocks: [
      { lookup_text: '𠮷野\n川', cells: [cell(0, 1540, 696), cell(1, 1558, 696), cell(3, 1540, 716)] },
      { lookup_text: '空', cells: [cell(0, 1540, 767)] },
    ], english_png, ...fields };
}

module.exports = { preview, png };
