"""Private #53 parity check and comparison with an in-memory bilingual copy."""

import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from statistics import median
from time import perf_counter

import storage
from study import EVALUATION, connect, english, identity, provenance, records


# First ten #51 observations in reverse, then the two #52 narration reconstructions.
CONTROLS = (1199156, 1198937, 1198718, 1198371, 1198024, 1197899, 1197552, 1197427,
            1197080, 1196733, 1208042, 1210102)


def timed(call, *args):
    start = perf_counter()
    result = call(*args)
    return result, (perf_counter() - start) * 1000


def measure(call, keys):
    times, results = [], []
    for key in keys * 10:
        result, ms = timed(call, key)
        times.append(ms)
        results.append(result)
    return results, dict(first_ms=round(times[0], 4), warm_median_ms=round(median(times[1:]), 4))


def benchmark(db, memory, image, scope, keys):
    reader, opened = timed(english.open_official_english, image, EVALUATION)
    index, validated = timed(lambda: storage.Lookup(db, provenance(scope), reader))
    if not index.compatible:
        raise ValueError("rebuild the index first")

    # Same #52 validation of full fresh keys and file stamps for this fixed slot.
    # Only this simulation trusts previously copied literal bodies in place of archive reads.
    def bilingual(key):
        if not english._valid(key) or key["prefixSha256"] != reader.jp.prefix_sha256:
            raise ValueError("invalid modeled key")
        row = memory.execute("""
            SELECT b.en_pc, b.method, et.body
            FROM baseline b JOIN scene_pair s USING(jp_slot)
            JOIN jp_record j ON j.jp_slot=b.jp_slot AND j.pc=b.jp_pc
            JOIN jp_text jt ON jt.slot=j.jp_slot AND jt.pc=j.pc
            JOIN en_text et ON et.slot=s.en_slot AND et.pc=b.en_pc
            WHERE j.jp_slot=:scene AND j.pc=:pc AND j.string_id=:stringId AND j.line=:line
              AND j.read_flag=:readFlag AND j.string_offset=:stringOffset AND j.units=:units
              AND s.jp_digest=:sceneSha256 AND s.jp_bytes=:sceneBytes AND jt.body=:text
        """, key).fetchone()
        if not row or not english._unchanged(reader.files):
            raise ValueError("failed text model control")
        return row

    reference, runtime = measure(reader, keys)
    replay, metadata = measure(lambda key: index.lookup(key, EVALUATION), keys)
    copied, text = measure(bilingual, keys)
    for a, b, c in zip(reference, replay, copied, strict=True):
        if (a["source"]["english"]["pc"], a["method"], a["text"]) != c or (
                b["en_pc"], b["method"], b["text"]) != c:
            raise ValueError("benchmark paths disagree")
    return dict(resource_open_ms=round(opened, 3), index_check_ms=round(validated, 3),
                runtime=runtime, metadata=metadata, memory_text=text)


def replay(db, memory, image, scope):
    reader = english.open_official_english(image, EVALUATION)
    strict = english._Reader(reader.jp, reader.en, reader.files, "strict")
    index = storage.Lookup(db, provenance(scope), reader)
    if not index.compatible:
        raise ValueError("incompatible index")
    db.backup(memory)
    memory.execute("PRAGMA temp_store=MEMORY")
    for side in ("jp", "en"):
        memory.execute(f"""CREATE TABLE {side}_text (
            slot INTEGER, pc INTEGER, body TEXT NOT NULL, PRIMARY KEY(slot, pc)
        ) WITHOUT ROWID""")
    counts, controls = Counter(), {}
    for slot, peer in db.execute("SELECT jp_slot,en_slot FROM scene_pair ORDER BY jp_slot"):
        if reader.jp.names[slot] != reader.en.names[peer]:
            raise ValueError("scene name mismatch")
        left, right = reader.jp.scene(slot), reader.en.scene(peer)
        strict.cached = reader.cached = slot, left, right, english._align(left, right)
        for side, scene in (("jp", left), ("en", right)):
            rows = ((r.scene, r.pc, scene.literal(r) if r.units else "")
                    for r in records(scene) if r.string_id is not None)
            memory.executemany(f"INSERT INTO {side}_text VALUES(?,?,?)", rows)
        for record in records(left):
            if not record.units or record.string_id is None:
                counts["no-direct-span"] += 1
                continue
            key = identity(reader, left, record)
            if slot == 69 and record.pc in CONTROLS:
                controls[record.pc] = key
            for original in (strict, reader):
                result = original(key)
                stored = index.lookup(key, original.policy)
                if (stored["state"] != result["state"] or stored.get("method") != result.get("method")
                        or stored.get("text") != result.get("text")
                        or stored.get("en_pc") != result.get("source", {}).get("english", {}).get("pc")):
                    raise ValueError(f"parity failure at JP {slot}/{record.pc}")
                counts[original.policy + "/" + result["state"]] += 1
        reader.cached = strict.cached = None
        del left, right
    memory.commit()
    for side in ("jp", "en"):
        counts[side + "-text"] = memory.execute(f"SELECT count(*) FROM {side}_text").fetchone()[0]
    counts["bilingual-bytes"] = (memory.execute("PRAGMA page_count").fetchone()[0]
                                 * memory.execute("PRAGMA page_size").fetchone()[0])
    return counts, [controls[pc] for pc in CONTROLS]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path)
    parser.add_argument("--pilot", action="store_true")
    args = parser.parse_args()
    scope = "pilot" if args.pilot else "full"
    image = args.game / "SiglusEngine.exe"
    with closing(sqlite3.connect(":memory:")) as memory:
        with closing(connect(scope)) as db:
            counts, keys = replay(db, memory, image, scope)
        print(json.dumps(counts), flush=True)
        for _ in range(3):
            db, ms = timed(connect, scope)
            with closing(db):
                result = benchmark(db, memory, image, scope, keys)
                print(json.dumps(dict(index_open_ms=round(ms, 3), **result)), flush=True)


if __name__ == "__main__":
    main()
