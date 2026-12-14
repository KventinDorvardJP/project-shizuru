// Decode one saved preparation slice per packet; a trailing zero only stops the reader.
const { readFileSync } = require("node:fs");
const { gunzipSync } = require("node:zlib");
const { decodePages } = require("../../../shizuru/engines/phyre/sen3/sen3.js");
const { pointer } = require("./offline-decoder.cjs");

if (process.argv.length < 3) throw new Error("expected a private specimen filename");
for (const file of process.argv.slice(2)) {
    const { schema, version, native, session } = JSON.parse(gunzipSync(readFileSync(file)));
    if (schema !== "shizuru.cs3-native-specimen" || ![1, 2].includes(version)) {
        throw new Error("unsupported specimen format");
    }
    const { prepared } = native;
    if (prepared.state !== "observed" || !prepared.span || !native.display) {
        console.log(session.session_id.slice(0, 8), native.record_id, "missing source or display");
        continue;
    }
    const slice = Buffer.from(prepared.hex, "hex");
    const pages = decodePages(pointer(Buffer.concat([slice, Buffer.from([0])])), false, {});
    const page = pages.find(p => p.sourceSpan.start + prepared.start === prepared.span.start &&
        p.sourceSpan.end + prepared.start === prepared.span.end);
    const entry = page?.preparedEntry;
    console.log(session.session_id.slice(0, 8), native.record_id, native.page_id,
        JSON.stringify({ captureMatches: page?.text === native.capture_text,
            ordinary: page?.ordinary, preparedEntry: entry?.presentation ?? entry?.voiceEntry ?? Boolean(entry),
            detail: page?.geometryDetail, displayOffset: native.display.source_offset - prepared.start }));
}
