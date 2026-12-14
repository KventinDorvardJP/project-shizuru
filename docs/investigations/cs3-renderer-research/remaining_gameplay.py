"""Audit full collection-off logs by attachment and page. Print no dialogue or asset bytes."""

import argparse
from collections import Counter, defaultdict
from datetime import datetime
from functools import lru_cache
from hashlib import sha256
from importlib import import_module
import json
from pathlib import Path
from statistics import median
import subprocess

from shizuru.engines.phyre.sen3.sen3 import IMAGE_SHA256
from shizuru.engines.phyre.sen3.sen3_identity import FILENAME, PREFIX
from shizuru.engines.phyre.sen3.sen3_localization import image_stamp
from shizuru.engines.phyre.sen3.sen3_localization_pages import selected_page
from shizuru.engines.phyre.sen3.sen3_localization_prepare import SenScriptsDecoder
from shizuru.engines.phyre.sen3.sen3_script import Script
from shizuru.engines.phyre.sen3.sen3_specimen_replay import read_specimen

ranking = import_module("rank-mechanisms")


class Sources:
    def __init__(self, store, game, decoder):
        image_stamp(game)
        self.game = game
        self.decoder = SenScriptsDecoder(decoder)
        self.by_capture = defaultdict(set)
        self.by_source = {}
        self.receipts = defaultdict(list)
        for path, _, _, _, decision in ranking.admission(sorted(store.glob("*.json.gz"))):
            packet = read_specimen(path)
            record = packet["native"]
            if not decision["captureMatches"] or packet["session"]["executable_sha256"] != IMAGE_SHA256:
                raise ValueError("archive mismatch")
            # Include the preceding separator in the key. This compares page-local source policies.
            raw = bytes.fromhex(record["prepared"]["hex"])
            admitted = bool(decision["ordinary"] or decision["preparedEntry"])
            if self.by_source.setdefault(raw, admitted) != admitted:
                raise ValueError("inconsistent source decision")
            self.by_capture[record["capture_text"]].add(raw)
            self.receipts[raw].append((packet["session"]["session_id"], record["record_id"]))

    @lru_cache(maxsize=64)
    def resource(self, family, filename, digest, size):
        if family not in ("scena", "talk") or not FILENAME.fullmatch(filename):
            raise ValueError("unexpected identity")
        data = (self.game / "data/scripts" / family / "dat" / filename).read_bytes()
        if len(data) != size or sha256(data).hexdigest() != digest:
            raise ValueError("installed resource mismatch")
        return Script(data), self.decoder.bind(data)

    @lru_cache(maxsize=512)
    def command(self, family, filename, digest, size, pc):
        script, decode = self.resource(family, filename, digest, size)
        function = script.function(script.containing(pc), decode)
        command, = (raw for address, raw in function.talks.values() if address == pc)
        return command

    def source(self, identity):
        i = identity
        raw = self.command(i["family"], i["filename"], i["resource_sha256"], i["resource_size"], i["pc"])
        if i["executable_sha256"] != IMAGE_SHA256 or raw[0] != i["opcode"]:
            raise ValueError("image or opcode mismatch")
        page = selected_page(raw, 0, len(raw), i["page_start"], i["page_end"], project=False)
        operand = raw[PREFIX[raw[0]]:]
        if operand[page.end - 1] != i["page_boundary"]:
            raise ValueError("boundary mismatch")
        return operand[page.start - bool(page.start):page.end]


def log_events(path):
    pages = defaultdict(list)
    sessions = []
    for line in path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        kind = row["type"]
        if kind == "log-start":
            if row["mode"] != "full":
                raise ValueError("requires a full log")
            head = row["configuration"]["git_head"]
        elif kind == "capture-start":
            sessions.append(row["session_id"])
            if row["executable_sha256"] != IMAGE_SHA256:
                raise ValueError("unexpected game build")
        elif kind == "session-summary":
            summary = row
        elif kind == "console":
            for message in row["message"].splitlines():
                if not message.startswith("{"):
                    continue
                event = json.loads(message)
                if event["type"] in ("active-page", "script-identity"):
                    pages[event["session_id"], event["page_id"]].append(dict(event, timestamp=row["timestamp"]))
        elif "page_id" in row and "session_id" in row:
            pages[row["session_id"], row["page_id"]].append(row)
    if summary["observed"] != len(pages) or summary["exit_code"] != 0:
        raise ValueError("incomplete denominator or unclean shutdown")
    if set(s for s, _ in pages) - set(sessions):
        raise ValueError("unknown attachment")
    for sid in sessions:
        local = {pid: rows for (s, pid), rows in pages.items() if s == sid}
        if sorted(local) != list(range(1, len(local) + 1)):
            raise ValueError("nonconsecutive display ids")
        yield head, sid, local


def ms_between(first, last):
    return (datetime.fromisoformat(last["timestamp"]) - datetime.fromisoformat(first["timestamp"])).total_seconds() * 1000


def audit(sources, head, sid, pages, details):
    stats, baseline, outcomes, ends = Counter(), Counter(), Counter(), Counter()
    use, fallback, native, association = Counter(), Counter(), Counter(), Counter()
    ocr_ms, en_ms, interrupted_ms = [], [], []
    installed = {}
    for pid, rows in pages.items():
        for r in rows:
            if r["type"] == "script-identity" and r["state"] == "qualified":
                raw = sources.source(r["script_identity"])
                if installed.setdefault(pid, raw) != raw:
                    raise ValueError("conflicting installed source")
    missing = sorted(set(installed.values()) - sources.by_source.keys())
    if missing:
        reader = Path(__file__).with_name("installed-gates.cjs")
        result = subprocess.run(["node", reader], input=json.dumps([raw.hex() for raw in missing]),
                                text=True, capture_output=True, check=True)
        sources.by_source.update(zip(missing, json.loads(result.stdout), strict=True))
    for pid, rows in pages.items():
        def events(kind):
            return [r for r in rows if r["type"] == kind]
        active = events("active-page")
        pending, = (r for r in active if r["state"] == "pending")
        retired = [r for r in active if r["state"] == "invalidated"]
        end = (retired[-1].get("reason") or "unspecified") if retired else "no invalidation"
        ends[end] += 1
        published = [r for r in active if r["state"] == "sampled" and r["cell_count"] > 0 and r["dismissal_bound"]]
        sequence = tuple(dict.fromkeys(r["position_source"] for r in published))
        outcomes[sequence or ("none",)] += 1
        decisions = [r for r in active + events("position-native") if r.get("position_source") == "native-qualified"]
        errors = {r["detail"] for r in decisions if r["state"] == "unavailable"}
        if not decisions:
            native["no terminal native decision"] += 1
            if retired and not published:
                interrupted_ms.append(ms_between(pending, retired[0]))
        for err in errors:
            native[err] += 1
        failures = events("geometry-failure")
        admitted, source = "unknown", "unavailable"
        matches = []
        if pid in installed:
            raw = installed[pid]
            source = "installed"
            admitted = sources.by_source[raw]
        elif failures:
            candidates = sources.by_capture.get(failures[0].get("text"), ())
            if len(candidates) == 1:
                raw, = candidates
                source = "capture match only"
                matches = sources.receipts[raw]
                association[("0b" if raw.removeprefix(b"\x03").startswith(b"\x0b") else "other",
                             sources.by_source[raw])] += 1
        baseline[source, admitted] += 1
        for pos in {r["source"] for r in events("lookup-first-popup")}:
            use[pos] += 1
        for r in events("position-ocr"):
            fallback[r["disposition"], r["reason"], r.get("provider")] += 1
            if r["disposition"] == "published":
                ocr_ms.append(r["total_ms"])
        english = [r for r in events("translation-page") if r["state"] == "available"]
        if english:
            en_ms.append(ms_between(pending, english[0]))
        for key, condition in (
            ("OCR attempted", bool(events("position-ocr"))),
            ("area localized", any(r["reason"] == "localized" for r in events("subtitle-area"))),
            ("area attempted", bool(events("subtitle-area"))),
        ):
            stats[key] += bool(condition)
        if details:
            print("page", sid, pid, sequence, "gate", source, admitted, sorted(errors),
                  "pending to invalidation ms", round(ms_between(pending, retired[0])) if retired else None,
                  "archive capture matches", matches)
    print(head, sid, "pages", len(pages), "publication order", dict(outcomes), "retired", dict(ends))
    print("current gate by source evidence", dict(baseline), "text-only associations", dict(association))
    print("native withheld", dict(native), "popup pages by source", dict(use), dict(stats))
    print("OCR attempts", dict(fallback))
    for name, values in (("published OCR attempt ms", ocr_ms), ("pending to first English ms", en_ms),
                         ("no decision or cells, pending to invalidation ms", interrupted_ms)):
        if values:
            print(name, "count/min/median/max", len(values), *(round(n, 1) for n in (min(values), median(values), max(values))))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("store", type=Path)
    parser.add_argument("game", type=Path)
    parser.add_argument("logs", nargs="+", type=Path)
    parser.add_argument("--decoder", type=Path, default=Path(".local/cs3-decoder/cs3_decoder.dll"))
    parser.add_argument("--details", action="store_true")
    args = parser.parse_args()
    sources = Sources(args.store, args.game, args.decoder)
    for path in args.logs:
        for head, sid, pages in log_events(path):
            audit(sources, head, sid, pages, args.details)


if __name__ == "__main__":
    main()
