const { decodePages } = require("../../../shizuru/engines/phyre/sen3/sen3.js");

const utf8 = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true });
function pointer(bytes, i = 0) {
    function slice(n) {
        if (i < 0 || n < 0 || i + n > bytes.length) throw new Error("outside saved input");
        return bytes.subarray(i, i + n);
    }
    return {
        add: n => pointer(bytes, i + n),
        readU8: () => bytes.readUInt8(i),
        readUtf8String: n => utf8.decode(slice(n)),
        readByteArray: n => Uint8Array.from(slice(n)).buffer,
    };
}

if (require.main === module) {
    // Called over private stdin/stdout by the offline replay experiment.
    const source = Buffer.from(require("node:fs").readFileSync(0, "utf8").trim(), "base64");
    const pages = decodePages(pointer(Buffer.concat([source, Buffer.from([0])])));
    if (pages.length !== 1) throw new Error("expected one decoded page");
    process.stdout.write(JSON.stringify({ text: pages[0].text, slots: pages[0].rubyPlan }));
}
module.exports = { pointer, utf8 };
