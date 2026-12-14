"""Replay current-body evidence in the private #21 chapter 2 snapshot."""

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
from statistics import median
import struct
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from shizuru.engines.phyre.sen3.sen3_specimen_replay import active_bytes, operands, read_specimen, renderer_cells, source_candidates
from shizuru.engines.phyre.sen3.sen3_localization import OfficialEnglishReader, OfficialPage
from variant10_replay import measured_extent, study_window, trial_area

DEFAULT = ROOT / ".local/i21-chapter2-evidence"
GAME = Path("C:/Program Files (x86)/Steam/steamapps/common/The Legend of Heroes Trails of Cold Steel III")
EXAMPLES = (5, 19, 28, 34, 151, 153, 178, 238, 249, 252, 264, 382)


def log_events(path):
    by_page = defaultdict(list)
    session = None
    for line in path.read_text(encoding="utf-8").splitlines():
        event = json.loads(line)
        if event["type"] == "capture-start":
            if session is not None:
                raise ValueError("expected a single attachment")
            session = event["session_id"]
        if event["type"] == "console":
            if event["source"] != "backend":
                continue
            for message in event["message"].splitlines():
                try:
                    obj = json.loads(message)
                except ValueError:
                    continue
                if isinstance(obj, dict) and obj.get("session_id") == session:
                    by_page[obj.get("page_id", obj.get("pageId"))].append({**obj, "timestamp": event["timestamp"]})
        elif "page_id" in event and event.get("session_id") == session:
            by_page[event["page_id"]].append(event)
    return session, by_page


def owned_entry(record, inv):
    """Evidence knowable on the first matching dispatch. No invocation result or exit."""
    prep = record["prepared"]
    span = prep["span"]
    owner = inv.get("binding") or {}
    first = next(iter(inv["dispatch"]), None)
    if not first or not span or inv["caller_rva"] != 0x3019c5 or inv["mode"] != 3:
        return False
    start = inv["source_offset_in_preparation"]
    raw = bytes.fromhex(prep.get("hex") or "")
    return (prep["state"] == "observed" and (span["boundary"], span["end"]) == (2, prep["end"])
            and len(raw) == prep["end"] - prep["start"] and raw[-1:] == b"\x02"
            and (span["separator"] is None or (span["separator"] == prep["start"] and raw[:1] == b"\x03"))
            and start in (span["start"], span["separator"]) and first["offset"] == 0
            and first["cursor"] == inv["effective_source"] == owner.get("effective")
            and int(inv["effective_source"], 16) == int(prep["address"], 16) + start - prep["start"]
            and owner.get("current") is True and owner.get("typed") is True
            and inv.get("active_source") == {"state": "matches-prepared", "bytes": prep["end"] - start})


def trial_band(y, rows):
    # Hypothesis only. Full width, size through 48, nominal pitch size+4,
    # and two maximum row heights on either end for annotations/name and uncertainty.
    return {"left": 0, "top": max(0, y - 96), "right": 1920, "bottom": min(1080, y + 48 + 52 * (rows - 1) + 96)}


def snapshot_candidates(spec):
    n = spec["native"]
    capture = int(n["display"]["captured_ns"])
    viewport = spec["viewport"]
    view = viewport.get("at_capture")
    # This replay is intentionally limited to the original full-client 1080p attachment.
    if not (view and view["full_client"] and view["state"] == "fullscreen-window"
            and (view["Width"], view["Height"]) == (1920, 1080) and int(view["epoch_ns"]) < capture
            and int(view["observed_ns"]) <= capture and view["pid"] == spec["session"]["pid"]):
        return None, None, []
    cutoff = [int(c["epoch_ns"]) for c in viewport["changes"] if c["epoch"] != view["epoch"]]
    for event in (n.get("binding_change"), n.get("retirement")):
        if event:
            cutoff.append(int(event["qpc_ns"]))
    end = min(cutoff, default=math.inf)
    origins, anchors, boxes = [], [], []
    for inv in n["invocations"]:
        if not owned_entry(n, inv):
            continue
        first = inv["dispatch"][0]
        dispatch_ns = int(first["qpc_ns"])
        if not capture <= dispatch_ns < end:
            continue
        locals_hex = first.get("parser_locals_hex")
        if locals_hex:
            y, = struct.unpack_from("<f", bytes.fromhex(locals_hex), 0x80 - 0x64)
            if math.isfinite(y) and 0 <= y < 1080:
                origins.append((dispatch_ns, y))
        for draw in inv["draws"]:
            stamp = int(draw["qpc_ns"])
            if not dispatch_ns <= stamp < end:
                continue
            m = operands(draw)
            if draw["buffer"] not in ("body", "auxiliary") or m["state"] != "recomputed":
                continue
            x, y = m["origin"]
            # Keep even non-anchored/partial runs for later falsification. Do not
            # discard differing positions or require an eventual terminal invocation.
            boxes.append((stamp, draw["buffer"], y, y + m["height"], x, x + sum(m["advances"])))
            if draw["buffer"] != "body" or m["font_key_matches"] != m["glyphs"] or draw.get("command_flag") != 0:
                continue
            scratch = bytes.fromhex(draw["scratch"]["hex"])
            # The verified partial flush calls the wrapper directly. The newline
            # and terminal routes use the flush helper and its distinct saved cursor.
            if draw["route"].get("wrapper_return_rva") not in (0x304fc5, 0x304aa4):
                continue
            span = source_candidates(active_bytes(n, inv), scratch, draw["route"])["anchored_span"]
            text, body_text = n["capture_text"], scratch.decode()
            if (span and 0 <= y < y + m["height"] <= 1080 and 0 <= text.find(body_text) == text.rfind(body_text)):
                anchors.append((stamp, y, m["height"], draw["route"]["flush_return_rva"], x, x + m["advances"][0]))
    return min(origins, default=None), min(anchors, default=None), boxes


def summarize(spec, *, check_edge=False):
    n = spec["native"]
    cap = int(n["display"]["captured_ns"])
    first, anchor, boxes = snapshot_candidates(spec)
    rows = n["capture_text"].count("\n") + 1
    row = {"stable": bool(renderer_cells(n)), "rows": rows, "origin": None, "draw": None}
    if anchor:
        stamp, y, height, route, left, right = anchor
        after = [b for b in boxes if b[0] > stamp]
        # The early glyph could belong to any authored row, including the last.
        band = trial_band(y, rows)
        band["top"] = max(0, y - 96 - 52 * (rows - 1))
        row.update(draw=y, draw_ms=(stamp - cap) / 1e6, flush=hex(route),
                   draw_area=band, draw_later=len(after),
                   draw_band_miss=any(b[2] < band["top"] or b[3] > band["bottom"] for b in after),
                   first_box_miss=any(b[2] < y or b[3] > y + height for b in after),
                   padded_box_miss=any(b[2] < y - 2 * height or b[3] > y + 3 * height for b in after))
        if check_edge:
            row["control"] = {"first": dict(left=left, right=right, top=y, bottom=y+height),
                              "runs": sorted({b[2:] for b in boxes if b[0] >= stamp})}
    if not first:
        return row
    stamp, y = first
    area = trial_band(y, rows)
    later = [b for b in boxes if b[0] > stamp]
    body = [b for b in later if b[1] == "body"]
    aux = [b for b in later if b[1] == "auxiliary"]
    def outside(lo, hi):
        return lo < area["top"] or hi > area["bottom"]
    epoch = spec["viewport"]["at_capture"]["epoch"]
    cells = [c for a in spec.get("ocr_frame", {}).get("attempts", ())
             if a.get("binding_at_request") and a["viewport_epoch"] == epoch and int(a.get("compositor_ns") or 0) > stamp
             and a["disposition"] in ("published", "geometry-replaced") for c in a["cells"]]
    row.update(origin=y, origin_ms=(stamp - cap) / 1e6, area=area, body_draws=len(body), aux_draws=len(aux),
               body_extent=[min(b[2] for b in body), max(b[3] for b in body)] if body else None,
               body_miss=any(outside(b[2], b[3]) for b in body),
               aux_miss=any(outside(b[2], b[3]) for b in aux), ocr_cells=len(cells),
               ocr_miss=any(outside(c["top"], c["bottom"]) for c in cells))
    return row


def image_rows(spec):
    """First three zero-rotation Windows lines from the exact sidecar attempt, in client y."""
    ocr = spec.get("ocr_frame", {})
    image = ocr.get("image", {})
    if image.get("state") != "stored":
        return []
    attempt = next(a for a in ocr["attempts"] if a["attempt"] == image["attempt"])
    stages = [s for s in attempt["frame"].get("stages", ()) if s.get("provider") == "windows"
              and s.get("lines") and s.get("angle") in (0, None)]
    if not stages:
        return []
    stage = next((s for s in stages if s["crop"] == [0, 0, 1920, 1080]), stages[0])
    y = stage["crop"][1]
    return [(y + min(w[2] for w in line), y + max(w[2] + w[4] for w in line)) for line in stage["lines"][:3] if line]


def live_timings(events):
    read_costs, poll_totals, poll_count = [], [], 0
    for page, history in sorted(events.items()):
        bind = next((e for e in history if e.get("phase") == "bind"), None)
        if not bind:
            continue
        opened = next(e for e in history if e.get("state") == "pending")
        def from_pending(event):
            return round((datetime.fromisoformat(event["timestamp"]) -
                          datetime.fromisoformat(opened["timestamp"])).total_seconds() * 1000)
        english = next((e for e in history if e["type"] == "translation-page" and e["state"] == "available"), None)
        area = next((e for e in history if (e["type"] == "subtitle-area" and e["area"])
                     or (e.get("position_source") == "native-qualified" and e["state"] == "sampled"
                         and e["dismissal_bound"] and e["cell_count"])), None)
        capture = int(bind["captured_ns"])
        read_costs.append(bind["readNs"] / 1000)
        polls = [e for e in history if e.get("phase") == "poll"]
        if polls:
            poll_count += polls[-1]["polls"]
            poll_totals.append(polls[-1]["readNs"] / 1000)
        print(page, "bind/receipt/official/area ms",
              round((int(bind["observedNs"]) - capture) / 1e6, 3), round((int(bind["received_ns"]) - capture) / 1e6, 3),
              from_pending(english) if english else None, from_pending(area) if area else None,
              "y/size/variant", bind["parserY"], bind["panelY"], bind["sizeY"], bind["variant"],
              "observed changes", sum(bool(e["changed"]) for e in polls))
    print("bind read/clock microseconds", read_costs, "bracketed poll totals us", poll_totals, "poll count", poll_count)


def official(reader, events, logged):
    identity = next(e["script_identity"] for e in reversed(events) if e.get("script_identity"))
    result = reader.lookup(identity)
    if not (isinstance(result, OfficialPage) and asdict(result.source) == logged["source"]
            and (result.method, result.command_method, result.page_method) ==
                (logged["method"], logged["command_method"], logged["page_method"])):
        raise ValueError("installed page did not reproduce logged source and methods")
    return result.text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, default=DEFAULT)
    parser.add_argument("--game", type=Path, default=GAME)
    parser.add_argument("--index", type=Path, default=ROOT / ".local/cs3-localization.json.gz")
    parser.add_argument("--verify", action="store_true", help="verify every private manifest receipt, including pixels")
    parser.add_argument("--renderer-input", action="store_true", help="private input for wrap.cjs over its local pipe")
    parser.add_argument("--live-log", type=Path, help="measure the live diagnostic's initial panel hypotheses")
    args = parser.parse_args()
    live = args.live_log is not None
    session, events = log_events(args.live_log if live else next(args.snapshot.glob("*_full.log")))
    reader = OfficialEnglishReader(args.game, args.index) if args.renderer_input else None
    pages = {}
    if not live:
        manifest = json.loads((args.snapshot / "manifest.json").read_text(encoding="utf-8"))
        if session != manifest["session_id"]:
            raise ValueError("log and manifest attachment mismatch")
        for item in manifest["files"]:
            path = args.snapshot / item["copy"]
            if args.verify:
                with path.open("rb") as f:
                    if path.stat().st_size != item["bytes"] or hashlib.file_digest(f, "sha256").hexdigest() != item["sha256"]:
                        raise ValueError(f"snapshot mismatch: {path.name}")
            if path.name.endswith(".json.gz"):
                spec = read_specimen(path)
                page = spec["native"]["page_id"]
                if session != spec["session"]["session_id"] or page in pages or page not in events:
                    raise ValueError("ambiguous specimen join")
                pages[page] = summarize(spec, check_edge=args.renderer_input)
                if page in EXAMPLES:
                    pages[page]["image_rows"] = image_rows(spec)
    wrapped = []
    for page, history in events.items():
        if not any(e.get("state") == "pending" and e["type"] == "active-page" for e in history):
            continue
        row = pages.setdefault(page, {})
        en = next((e for e in history if e["type"] == "translation-page" and e["state"] == "available"), None)
        had_area = any((e["type"] == "subtitle-area" and e["area"]) or
                       (e["type"] == "active-page" and e.get("position_source") == "native-qualified"
                        and e["state"] == "sampled" and e["dismissal_bound"] and e["cell_count"]) for e in history)
        row["group"] = "covered" if en and had_area else "gap" if en else "no-english"
        study, stop = study_window(history) if live else (None, None)
        if live:
            bind = next((e for e in history if e["type"] == "research-origin" and e["phase"] == "bind"), None)
            if bind:
                # Use observed layout fields only on the one style seen live.
                if bind["variant"] == 10 and bind["sizeY"] > 0 and bind["parserY"] == bind["panelY"] + bind["bodyOffsetY"]:
                    row["area"] = dict(left=0, right=1920, top=max(0, min(bind["parserY"]-96, bind["panelY"]-96)),
                                       bottom=min(1080, bind["panelY"]+bind["sizeY"]+96))
        if reader and en:
            areas = {}
            if "area" in row:
                areas["panel" if live else "origin"] = row["area"]
            if "draw_area" in row:
                areas["draw"] = row["draw_area"]
            if (band := trial_area(study)) is not None:
                areas["variant10"] = band
            if areas:
                wrapped.append(dict(page=page, group=row["group"], text=official(reader, history, en),
                                    areas=areas, control=row.get("control"), measured=measured_extent(stop)))
        if study and not reader:
            print("variant10", page, "bind band", trial_area(study), "observed draw extent", measured_extent(stop),
                  "end", stop and stop["reason"], "complete passes", stop and stop["complete"],
                  "layout changes", stop and stop["changed"], "unclassified", stop and stop["unknown"])
    if args.renderer_input:
        print(json.dumps(wrapped))
        return
    if live:
        live_timings(events)
        return
    for group in ("gap", "covered", "no-english"):
        items = [r for r in pages.values() if r["group"] == group]
        counts = Counter({k: sum(bool(r.get(k)) for r in items) for k in (
            "stable", "first_box_miss", "padded_box_miss", "body_draws", "aux_draws", "body_miss", "aux_miss",
            "ocr_cells", "ocr_miss", "draw_later", "draw_band_miss")})
        print(group, len(items), dict(counts))
        for key in ("origin_ms", "draw_ms"):
            times = [r[key] for r in items if key in r]
            print(key, len(times), [round(f(times), 2) for f in (min, median, max)] if times else [])
        print("stable without origin", sum(1 for r in items if r.get("stable") and r.get("origin") is None))
        print("later body/auxiliary runs and OCR cells",
              [sum(r.get(k, 0) for r in items) for k in ("body_draws", "aux_draws", "ocr_cells")])
    for page in EXAMPLES:
        print(page, pages.get(page))
    print("padded single-draw misses", sorted(p for p,r in pages.items() if r.get("padded_box_miss")))


if __name__ == "__main__":
    main()
