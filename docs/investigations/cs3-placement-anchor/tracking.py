"""Count descriptor and tracking evidence at the earliest retained qualified dispatch."""

from collections import Counter
import json
import struct

from replay import DEFAULT, owned_entry, read_specimen


def first_mode(native):
    entries = (inv for inv in native["invocations"] if owned_entry(native, inv))
    first = min(entries, key=lambda inv: int(inv["dispatch"][0]["qpc_ns"]), default=None)
    if first is None:
        return "no qualified dispatch"
    flags = first["binding"]["flags"]
    raw = bytes.fromhex(first["dispatch"][0].get("parser_locals_hex", ""))
    tracking = "on" if flags & 0x40 else "off"
    if len(raw) != 0x80:
        return tracking, "unknown"
    # RBP-0x18 in a snapshot beginning at RBP-0x80. Only presence is reported.
    descriptor, = struct.unpack_from("<Q", raw, 0x68)
    return tracking, "present" if descriptor else "null"


if __name__ == "__main__":
    manifest = json.loads((DEFAULT / "manifest.json").read_text(encoding="utf-8"))
    counts = Counter()
    for item in manifest["files"]:
        if item["copy"].endswith(".json.gz"):
            specimen = read_specimen(DEFAULT / item["copy"])
            if specimen["session"]["session_id"] != manifest["session_id"]:
                raise ValueError("specimen belongs to a different attachment")
            counts[first_mode(specimen["native"])] += 1
    for state, count in counts.items():
        print(state, count)
