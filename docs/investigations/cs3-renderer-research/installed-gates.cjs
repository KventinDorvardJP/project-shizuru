// Input is a private list of installed page slices, including any preceding separator.
const { readFileSync } = require("node:fs");
const { decodePages } = require("../../../shizuru/engines/phyre/sen3/sen3.js");
const { pointer } = require("./offline-decoder.cjs");

const gates = JSON.parse(readFileSync(0, "utf8")).map(hex => {
    const raw = Buffer.from(hex, "hex");
    const pages = decodePages(pointer(Buffer.concat([raw, Buffer.from([0])])), false, {});
    const [page] = pages;
    if (pages.length !== 1 || page.sourceSpan.start !== Number(raw[0] === 3) ||
        page.sourceSpan.end !== raw.length) throw new Error("unexpected installed page boundary");
    return Boolean(page.ordinary || page.preparedEntry);
});
process.stdout.write(JSON.stringify(gates));
