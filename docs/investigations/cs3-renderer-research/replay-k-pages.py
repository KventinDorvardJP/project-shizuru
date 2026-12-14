"""Compare exact-start #4K and qualified #3K pages in one private specimen store."""

import argparse
from collections import Counter
from pathlib import Path

from body_correspondence import compare
from shizuru.engines.phyre.sen3.sen3_specimen_replay import read_specimen


def prefix(record):
    prepared = record["prepared"]
    span = prepared.get("span") or {}
    text = record.get("capture_text")
    if (prepared["state"] != "observed" or span.get("separator") is not None
            or span.get("start") != prepared["start"] or span.get("end") != prepared["end"]
            or (record.get("display") or {}).get("source_offset") != prepared["start"]
            or span.get("boundary") != 2 or span.get("sourceControl") is not None
            or not text or "#" in text):
        return None
    source = bytes.fromhex(prepared["hex"])
    tag = source[:3]
    if tag in (b"#3K", b"#4K") and source == tag + text.encode().replace(b"\n", b"\x01") + b"\x02":
        return tag.decode()
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    paths = sorted(args.directory.glob("*.json.gz"))
    if not paths:
        parser.error("no specimen metadata found in the input directory")
    seen = set()
    for path in paths:
        packet = read_specimen(path)
        record = packet["native"]
        tag = prefix(record)
        if not tag:
            continue
        key = packet["session"]["session_id"], record["record_id"]
        if key in seen:
            raise ValueError("multiple versions of one record in input directory")
        seen.add(key)
        outcomes = Counter()
        layouts = set()
        for invocation in record["invocations"]:
            outcome, cells = compare(record, invocation, 3)
            outcomes[outcome] += 1
            if cells:
                layouts.add(cells)
        print(key[0][:8], key[1], record["page_id"], tag, dict(outcomes),
              "distinct layouts", len(layouts), "cell counts", sorted({len(cells) for cells in layouts}))


if __name__ == "__main__":
    main()
